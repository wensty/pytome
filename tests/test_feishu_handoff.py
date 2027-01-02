"""Offline checks for the isolated, Google-reviewed Feishu handoff."""
from dataclasses import replace
from datetime import datetime, timezone
import unittest

from tools import feishu_import_zh as zh
from tools.feishu_check import ProbeError
from tools.feishu_demo import sample_url
from tools.feishu_form import EFFECTS
from tools.feishu_handoff import READY, Receipt, submission
from tools.feishu_pilot import Draft, ticket_label
from tools.feishu_sync import queue_row, sync_queue
from tools.feishu_publish import manifest, pack, unpack, plan, prepare_jumps, write_changes
from tools.feishu_live import Live, zh as label
from tools.feishu_form import catalog
from tools.feishu_labels import canonical
from unittest.mock import Mock, patch


def draft(status=READY, media=''):
    fields = [''] * 83
    fields[0], fields[1], fields[3], fields[4] = 'FS-001', status, media, 'Water'
    fields[11], fields[12], fields[20] = sample_url(), '2026-12-31', 1
    levels = [''] * 49
    levels[:2] = ['FS-001', 'Healing III']
    return Draft('FS-001', 6, 8, tuple(fields), tuple(levels), '')


class HandoffTests(unittest.TestCase):
    def test_manual_native_jump_survives_a_later_link_check(self):
        pt = 'PT-00001'
        api = Mock()
        base = 'https://example.feishu.cn/wiki/demo'
        cell = {'type': 'url', 'text': pt, 'link': base + '?sheet=lib&range=QTY'}
        api.send.return_value = {'valueRanges': [{'range': 'result!L5:L5', 'values': [[[cell]]]}]}
        changes = []
        records = {'2/5': (2, 5, {12: {'jump': pt}}, [])}
        args = (api, {17: 'lib', 2: 'result'}, changes, {pt: [17, 5, '']}, records, base)
        prepare_jumps(*args)
        self.assertEqual(changes[0][2][12]['link'], base + '?sheet=lib&range=QTU')
        cell.update(changes[0][2][12])
        changes.clear()
        prepare_jumps(*args)
        self.assertEqual(changes, [])
        cell.update(link='', cellPosition={'sheetId': 'lib', 'rangeId': 'QTU'})
        self.assertEqual(prepare_jumps(*args), ([], []))
        self.assertEqual(changes, [])

    def test_publisher_skips_matching_native_link_and_splits_ranges(self):
        # A sort on Google did not move the pinned Feishu library row.
        pt='PT-00001'
        ids={18:'lib',3:'salt'}
        baseline={pt:(18,51,{1:pt},[]),'3/72':(3,72,{11:'水',12:{'jump':pt},13:1},[])}
        prior=manifest(baseline,{})
        after={pt:(18,62,{1:pt},[]),'3/72':(3,72,{11:'油',12:{'jump':pt},13:2},[])}
        changes,state=plan(after,prior,ids,'https://example.feishu.cn/wiki/test')
        api=Mock()
        native={'type':'url','text':pt,'link':'','cellPosition':{'sheetId':'lib','rangeId':'QTUx'}}
        expected=['salt!K72:K72','salt!M72:M72']
        api.send.side_effect=[
            {'valueRanges':[{'range':'salt!L72:L72','values':[[[native]]]}]},
            {'responses':[{'updatedRange':r} for r in expected]},{}]
        prepare_jumps(api,ids,changes,state,after,'')
        write_changes(api,ids,changes,{'salt':{'column_count':77,'row_count':100}})
        self.assertEqual(api.send.call_count,3)
        blocks=api.send.call_args_list[1].args[3]['valueRanges']
        self.assertEqual([b['range'] for b in blocks],expected)
        self.assertEqual([b['values'] for b in blocks],[[['油']],[[2]]])
        self.assertEqual(after['3/72'][2][12],{'jump':pt})
        self.assertFalse(plan(after,state,ids,'')[0])

    def test_publisher_matches_both_label_and_physical_destination(self):
        api=Mock()
        ids={18:'lib',3:'salt',10:'machine'}
        pt='PT-00001'
        state={pt:[18,51,'digest']}
        native=dict(type='url',text=pt,cellPosition=dict(sheetId='lib',rangeId='QTUx'))
        target=dict(type='url',text=pt,link='https://example.feishu.cn/wiki/test?sheet=lib&range=QTUx')
        edits=[(3,n,{12:{'jump':pt}},[]) for n in (71,72,74,75,76)]
        edits.append((10,81,{12:{'jump':pt}},[]))
        cells=[[dict(native,text='PT-00002')],[dict(native,cellPosition=dict(sheetId='wrong',rangeId='QTUx'))],
               None,[dict(native,cellPosition=dict(sheetId='lib',rangeId='QTYz'))],None,[target]]
        api.send.return_value={'valueRanges':[
            {'range':'salt!L71:L76','values':[[c] for c in cells]},
            {'range':'machine!L81:L81','values':[[[native]]]}]}
        records={n:(p,n,dict(c),[]) for p,n,c,_ in edits}
        moves,missing=prepare_jumps(api,ids,edits,state,records,'')
        api.send.assert_called_once()
        self.assertFalse(missing)
        self.assertEqual(len(moves),5)
        self.assertTrue(all(src==(10,81) for src,_,_ in moves))
        self.assertTrue(all(12 not in row[2] for row in edits))
        api.send.reset_mock()
        write_changes(api,ids,edits[-1:],{})
        prepare_jumps(api,ids,[(18,51,{12:'水'},[]),(3,71,{12:None},[])],state,{},'')
        api.send.assert_not_called()

    def test_publisher_stops_before_overwriting_links_on_incomplete_read(self):
        api=Mock()
        ids={3:'salt'}
        edits=[(3,72,{12:{'jump':'PT-00001'}},[])]
        for response in ({}, {'valueRanges':[{'range':'salt!L72:L72','values':[]}]},
                         {'valueRanges':[{'range':'salt!L73:L73','values':[[None]]}]}):
            api.send.return_value=response
            with self.assertRaises(ProbeError):
                prepare_jumps(api,ids,edits,{'PT-00001':[18,51,'hash']},{'3/72':edits[0]},'')
            self.assertIn(12,edits[0][2])

    def test_precision_flag_only_leaves_native_master_row_untouched(self):
        pt='PT-00321'
        cells={1:pt,12:'酒'}
        old={pt:(17,15,cells,['#F5E4C4']*3)}
        prior=manifest(old,{})
        new={pt:(17,15,cells,['#F5E4C4']*4)}
        self.assertEqual(manifest(new,prior),prior)
        new[pt][3][3]='#EB8F41'
        changes,state=plan(new,prior,{17:'lib'},'')
        self.assertEqual(changes[0][2],{})
        api=Mock()
        write_changes(api,{17:'lib'},changes,{'lib':dict(row_count=15,column_count=132)})
        api.send.assert_called_once()
        self.assertEqual(api.send.call_args.args[3]['data'][-1],
                         {'ranges':['lib!F15:F15'],'style':{'backColor':'#EB8F41'}})

    def test_native_repair_and_missing_source(self):
        from tools.feishu_publish import prepare_jumps, copy_jump
        api=Mock()
        ids={3:'salt',18:'lib'}
        pt='PT-00001'
        state={pt:[18,51,'hash'],'PT-00002':[18,53,'hash']}
        native=dict(type='url',text=pt,cellPosition=dict(sheetId='lib',rangeId='QTUx'))
        changes=[(3,12,{12:{'jump':pt}},[]),(3,13,{12:{'jump':'PT-00002'}},[])]
        api.send.return_value={'valueRanges':[{'range':'salt!L11:L13','values':[[[native]],[None],[None]]}]}
        records={n:(p,n,dict(c),[]) for p,n,c,_ in changes}
        records[11]=(3,11,{12:{'jump':pt}},[])
        moves,missing=prepare_jumps(api,ids,changes,state,records,'https://example.feishu.cn/wiki/test')
        self.assertEqual(moves,[((3,11),(3,12),pt)])
        self.assertEqual(missing,['3/L13 PT-00002'])
        self.assertEqual(changes[0][2],{})
        self.assertEqual(changes[1][2][12]['text'],'PT-00002')
        api._key='test'
        api._auth='token'
        api.send.side_effect=[{'valueRanges':[{'range':f'salt!L{i}:L{i}','values':[[[native]]]}]}
                              for i in (11,12)]+[{}]
        with patch('tools.feishu_publish.feishu_check._send') as call:
            copy_jump(api,ids,state,*moves[0])
            api._request.assert_called_once()
            self.assertIs(api._request.call_args.args[0],call)
            self.assertIn(b'transform_range',api._request.call_args.args[4])
        api.send.side_effect=None
        api.send.return_value['valueRanges'][0]['values'][1]=[[dict(type='url',text=pt,link='https://example.org')]]
        self.assertEqual(prepare_jumps(api,ids,[],state,records,'')[0],moves)

    def test_wide_master_row_uses_one_batch_of_bounded_ranges(self):
        api = Mock()
        expected = ['s!A5:B5', 's!F5:DA5', 's!DB5:DZ5']
        api.send.return_value = {'responses':[{'updatedRange':r} for r in expected]}
        cells = {i:i for i in (1,2,*range(6,131))}
        cells[106] = None
        write_changes(api, {17:'s'}, [(17,5,cells,[])],
                      {'s':{'column_count':130,'row_count':5}})
        api.send.assert_called_once()
        blocks = api.send.call_args.args[3]['valueRanges']
        self.assertEqual([b['range'] for b in blocks], expected)
        self.assertEqual([len(b['values'][0]) for b in blocks], [2,100,25])
        self.assertEqual([v for b in blocks for v in b['values'][0]], list(cells.values()))

    def test_retirement_rechecks_both_tabs_without_repeating_the_wipe(self):
        d = draft()
        empty = replace(d, fields=(d.ticket,) + ('',)*82, levels=(d.ticket,) + ('',)*48)
        live = Mock()
        live.read_one.side_effect = [replace(empty, levels=d.levels), empty]
        with patch('tools.feishu_live.wipe') as wipe, patch('tools.feishu_live.unlock') as unlock, \
                patch('tools.feishu_live.time.sleep'):
            Live.finish(live, d, {'ids':['1','2']}, clear=True)
            wipe.assert_called_once_with(live.api, live.tabs, d)
            live.patch.assert_called_once_with(empty, {84:None,85:None})
            unlock.assert_called_once()

    def test_failed_clear_or_changed_draft_keeps_locks(self):
        for clear in (False, True):
            live = Mock()
            live.read_one.return_value = replace(draft(status=''), name='New input')
            with patch('tools.feishu_live.wipe') as wipe, patch('tools.feishu_live.unlock') as unlock, \
                    patch('tools.feishu_live.time.sleep'):
                with self.assertRaises(ProbeError):
                    Live.finish(live, draft(), {'ids':['1','2']}, clear=clear)
                self.assertEqual(wipe.call_count, int(clear))
                unlock.assert_not_called()

    def test_salt_tab_aliases_are_not_missing_pages(self):
        from tools.feishu_check import inspect_tabs, LIVE_NAMES, ZH_REQUIRED
        names=(ZH_REQUIRED-set(LIVE_NAMES.values()))|set(LIVE_NAMES)
        result=inspect_tabs('https://example.feishu.cn/wiki/abcdefgh',[{'title':n} for n in names])
        self.assertEqual(result['missing'],[])

    def test_local_names_and_all_presets_round_trip(self):
        for key in catalog(EFFECTS):
            self.assertEqual(canonical(label(key)),key)
        self.assertEqual(label('Hallucinations III'),'致幻 III')

    def test_same_version_is_only_sent_once_and_rejection_expires(self):
        d=draft()
        book=Mock()
        saved=['']*20
        def commit(changes):
            for change in changes:
                cell=change['updateCells']
                i=cell['start']['columnIndex']
                for j, v in enumerate(cell['rows'][0]['values'],i):
                    saved[j]=v.get('userEnteredValue',{}).get('stringValue','')
        book.commit.side_effect=commit
        book.read.side_effect=lambda:[saved.copy()]
        live=Mock(names=EFFECTS,tabs=('sub','editor'))
        live.read.return_value={d.ticket:d}
        live.seal.return_value={'version':'abcdef1234567890'}
        visible=['']
        live.patch.side_effect=lambda _,values:visible.__setitem__(0,values[84])
        now=datetime(2026,12,31,tzinfo=timezone.utc)
        with patch('tools.feishu_pilot.rows',side_effect=lambda *_:[[visible]]):
            self.assertEqual(sync_queue(live,book,True,now)['sent'],1)
            self.assertEqual(sync_queue(live,book,True,now)['sent'],0)
            saved[1]='Declined'
            sync_queue(live,book,True,now)
            self.assertEqual(saved[16],'delivered')
            from datetime import timedelta
            sync_queue(live,book,True,now+timedelta(hours=71))
            live.finish.assert_not_called()
            sync_queue(live,book,True,now+timedelta(hours=72))
            live.finish.assert_called_once()
            self.assertFalse(any(saved))

    def test_rows_follow_pt_not_google_sort_position(self):
        baseline={'PT-00001':(17,5,{1:'PT-00001'},[]),'PT-00002':(17,6,{1:'PT-00002'},[])}
        state=unpack(pack(manifest(baseline,{})))
        after={'PT-00002':(17,5,{1:'PT-00002'},[]),'PT-00003':(17,6,{1:'PT-00003'},[]),
               'PT-00001':(17,7,{1:'PT-00001',2:'Healing III'},[])}
        changes,updated=plan(after,state,{},'')
        self.assertEqual([item[1] for item in changes],[7,5])
        self.assertEqual(updated['PT-00002'][1],6)
        self.assertFalse(plan(after,updated,{},'')[0])
        with self.assertRaises(ProbeError):
            plan(baseline,updated,{},'')

    def test_only_confirmed_single_route_and_media(self):
        video = 'https://www.bilibili.com/video/BV123'
        receipt, data = submission(draft(media=video), EFFECTS, 'rev1')
        self.assertEqual(data['urls'], [sample_url(), video])
        self.assertEqual(data['date'], '2026-12-31')
        self.assertEqual(receipt.ticket, 'FS-001')
        self.assertNotEqual(receipt.digest, submission(draft(), EFFECTS, 'rev1')[0].digest)
        for invalid in [draft(''), draft('Reviewing'), draft(media=sample_url()),
                        draft(media=video+'\n'+video)]:
            with self.assertRaises(ProbeError):
                submission(invalid, EFFECTS, 'rev1')

    def test_clock_and_replay(self):
        start = Receipt('Feishu', 'FS-001', 'rev1', 'digest')
        reviewing = start.advance(replace(start, status='Reviewing'))
        accepted = reviewing.advance(replace(start, status='Accepted'))
        for pending in (start, reviewing, accepted):
            self.assertIsNone(pending.deadline())
        for status, pt in [('Filed', 'PT-01815'), ('Declined', '')]:
            done = reviewing.advance(replace(start, status=status, pt=pt,
                                             processed='2026-12-31T09:01:02+08:00'))
            self.assertEqual(done.deadline(), datetime(2027, 1, 3, 1, 1, 2, tzinfo=timezone.utc))
            self.assertIs(done.advance(done), done)
            for stale in (accepted, replace(done, processed='2027-01-01T00:00:00Z')):
                with self.assertRaises(ProbeError):
                    done.advance(stale)

    def test_receipt_binds_origin_ticket_revision_and_payload(self):
        pending = Receipt('Feishu', 'FS-001', 'rev1', 'digest')
        for field in ('origin', 'ticket', 'revision', 'digest'):
            with self.subTest(field=field), self.assertRaises(ProbeError):
                pending.advance(replace(pending, status='Reviewing', **{field: 'changed'}))
        for status, pt in [('Reviewing', ''), ('Filed', ''), ('Declined', 'PT-00001')]:
            with self.assertRaises(ProbeError):
                pending.advance(replace(pending, status=status, pt=pt,
                                        processed='2026-12-31T00:00:00Z'))

    def test_ticket_hyperlink_is_native_only(self):
        run = {'type': 'url', 'cellPosition': {'sheetId': 'editor'}, 'text': 'FS-001'}
        self.assertEqual(ticket_label([run]), 'FS-001')
        for extra in ({'link': 'https://example.org/'}, {'formula': '=1'}):
            self.assertNotEqual(ticket_label([{**run, **extra}]), 'FS-001')

    def test_populated_legacy_index_is_never_silently_dropped(self):
        key = 'xl/worksheets/sheet23.xml'
        xml = (f'<worksheet xmlns="{zh.x.M[1:-1]}"><sheetData><row r="5">'
               '<c r="A5"><v>1</v></c></row></sheetData></worksheet>')
        with self.assertRaisesRegex(ValueError, 'populated'):
            zh.drop_empty_index({key: xml.encode()}, None, {zh.x.MIRROR_TITLES[22]: key})
