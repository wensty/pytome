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
from tools.feishu_publish import manifest, pack, unpack, plan, write_changes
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
