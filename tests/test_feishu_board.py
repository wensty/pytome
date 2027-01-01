"""Regression tests for the protected mirror queue. No remote access."""
import json
from contextlib import ExitStack
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from unittest import TestCase
from unittest.mock import Mock, patch

from tools import feishu_board as b
from tools.feishu_pilot import Draft
from tools.feishu_sync import sync_queue
from tools.feishu_form import EFFECTS
from tools.feishu_handoff import READY
from tools.feishu_check import ProbeError


def sample(n=1, amount=1):
    slot = f'FS-{n:03}'
    row = [''] * 83
    levels = [''] * 49
    levels[0],levels[1] = slot,'Healing III'
    row[0],row[1],row[4],row[12],row[20] = slot,READY,'Water','2026-12-31',amount
    return Draft(slot,n+5,n*2+4,tuple(row),tuple(levels),'')


class Memory:
    def __init__(self):
        self.data = [['']*20 for _ in range(2)]
        self.data[0][17:19] = ['manifest','{}']

    def read(self):
        return [row.copy() for row in self.data]

    def commit(self,changes):
        for change in changes:
            req = change['updateCells']
            pos = req['start']
            row = self.data[pos['rowIndex']-4]
            for j,c in enumerate(req['rows'][0]['values'],pos['columnIndex']):
                row[j] = c.get('userEnteredValue',{}).get('stringValue','')


class BoardTests(TestCase):
    def setUp(self):
        self.g = Memory()
        self.when = datetime(2027,1,1,tzinfo=timezone.utc)
        self.drafts = {}
        self.live = Mock(names=EFFECTS)
        self.live.read.side_effect = lambda: self.drafts.copy()
        self.board = Mock(saved=[('',)*16]*2)
        def put(i,cells):
            self.board.saved[i] = b.plain(cells)
        self.board.put.side_effect = put
        patches = ExitStack()
        self.addCleanup(patches.close)
        patches.enter_context(patch.object(b, 'Board', return_value=self.board))
        self.release = patches.enter_context(patch.object(b, 'release'))

    def sync(self,hours=0,write=True):
        return sync_queue(self.live,self.g,write,self.when+timedelta(hours=hours))

    def test_detached_slots_and_revision_reuse(self):
        self.drafts = {'FS-001':sample()}
        self.assertEqual(self.sync(write=False)['requests'],1)
        self.live.patch.assert_not_called()
        self.assertEqual(self.sync()['sent'],1)
        first,second = self.g.data
        self.assertEqual(first[0],'M-001')
        version = first[13]
        first[1]='Declined'
        self.drafts['FS-001']=sample(amount=2)
        self.assertEqual(self.sync()['sent'],1)
        self.assertEqual(second[0],'M-002')
        self.assertEqual([json.loads(row[14])['items'][0] for row in self.g.data],[1,2])
        self.assertEqual(self.sync(71)['held'],1)
        result=self.sync(72)
        self.assertEqual((result['retired'],result['sent']),(1,1))
        self.assertEqual(first[0],'M-001')
        self.assertNotEqual(first[13],version)
        self.assertEqual(first[17:19],['manifest','{}'])
        self.live.seal.assert_not_called()

    def test_partial_delivery_resumes_without_duplicate(self):
        self.drafts={'FS-001':sample()}
        self.release.side_effect=RuntimeError('connection interrupted')
        with self.assertRaises(RuntimeError):
            self.sync()
        row=self.g.data[0]
        revision=row[13]
        self.assertEqual(row[16],'sending')
        self.release.side_effect=None
        self.assertEqual(self.sync()['sent'],0)
        self.assertEqual((row[16],row[13]),('received',revision))
        self.assertFalse(any(self.g.data[1]))
        self.drafts={}
        row[1]='Reviewing'
        self.sync()
        self.assertEqual(self.board.saved[0][1],'审核中')

    def test_wrong_snapshot_stops_before_release(self):
        self.drafts={'FS-001':sample()}
        self.sync()
        self.g.data[0][3]='Another name'
        with self.assertRaises(ProbeError):
            self.sync()
        self.release.assert_called_once()

    def test_return_uses_only_an_empty_pair(self):
        self.drafts={'FS-001':sample()}
        self.sync()
        self.g.data[0][1]='Needs edits'
        self.drafts['FS-001']=replace(sample(),fields=('FS-001','',*sample().fields[2:]))
        self.assertEqual(self.sync()['held'],1)
        empty=replace(sample(2),fields=('FS-002',)+('',)*82,levels=('FS-002',)+('',)*48)
        self.drafts['FS-002']=empty
        self.live.read_one.return_value=empty
        with patch.object(b,'marker',return_value=''),patch.object(b,'restore') as restore:
            self.assertEqual(self.sync()['returned'],1)
            self.assertEqual(restore.call_args.args[1],empty)
        self.assertFalse(any(self.g.data[0][:17]))


class ReleaseTests(TestCase):
    def test_new_draft_never_wiped_on_resume(self):
        live=Mock()
        with patch.object(b,'marker',return_value='send:new'),patch.object(b,'wipe') as clear:
            b.release(live,sample(),{},'old')
            clear.assert_not_called()
            live.patch.assert_not_called()

    def test_recheck_before_release_protects_changes(self):
        live=Mock()
        live.read_one.return_value=sample(amount=3)
        with patch.object(b,'marker',return_value='send:old'),patch.object(b,'wipe') as clear:
            b.release(live,sample(),{'stamp':b.stamp(sample())},'old')
            clear.assert_not_called()
            self.assertEqual(live.patch.call_args.args[1][2],'草稿')
