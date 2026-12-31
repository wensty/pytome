"""Isolated Feishu handoff test. Only the Google-side receipt can close a ticket."""
from __future__ import annotations

from contextlib import ExitStack
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from secrets import token_hex
import re
from urllib.parse import urlsplit

from .feishu_demo import prepare, sample_url
from .feishu_form import catalog, fingerprint
from .feishu_import_zh import ITEMS, EFFECTS
from .feishu_pilot import ITEMS as ORDER, Pilot, batch, lock_pair, rows, snapshot
from .feishu_submission import normalized, stamp
from .feishu_trial import inventory, protect, require, temporary_tab, write

READY = 'Ready to upload'
STATUS = {'Pending': '已上传，待审核', 'Reviewing': '审核中', 'Accepted': '已接受，待入库',
          'Needs edits': '待修改', 'Filed': '已入库', 'Declined': '已拒绝'}
ALLOWED = {'Pending': {'Reviewing', 'Needs edits', 'Accepted', 'Filed', 'Declined'},
           'Reviewing': {'Needs edits', 'Accepted', 'Filed', 'Declined'},
           'Accepted': {'Filed', 'Needs edits', 'Declined'}}


@dataclass(frozen=True)
class Receipt:
    origin: str
    ticket: str
    revision: str
    digest: str
    status: str = 'Pending'
    pt: str = ''
    processed: str = ''

    def deadline(self):
        if self.status not in ('Filed', 'Declined'):
            require(not self.processed and not self.pt, 'A pending ticket has no archival date.')
            return None
        require(bool(re.fullmatch(r'PT-\d{5,10}', self.pt)) if self.status == 'Filed'
                else not self.pt, 'Unexpected PT on receipt.')
        when = datetime.fromisoformat(self.processed.replace('Z', '+00:00'))
        require(when.tzinfo is not None, 'Receipt needs a timestamp with timezone.')
        return when.astimezone(timezone.utc) + timedelta(hours=72)

    def advance(self, incoming):
        # The caller must read the receipt from the trusted review queue.
        require((self.origin, self.ticket, self.revision, self.digest) ==
                (incoming.origin, incoming.ticket, incoming.revision, incoming.digest),
                'Wrong ticket, stale version or mismatched payload.')
        incoming.deadline()
        if incoming == self:
            return self
        require(incoming.status in ALLOWED.get(self.status, set()), 'Stale or conflicting receipt.')
        return incoming


def submission(draft, names, revision):
    require(draft.status == READY, 'Only an explicit upload request may leave the mirror.')
    data = normalized(draft, names, catalog(names))
    for field, is_route in ((draft.fields[11], True), (draft.fields[3], False)):
        value = field.strip()
        if value:
            require(len(value.splitlines()) == 1 and
                    (urlsplit(value).hostname in ('potionous.app','beta.potionous.app')) == is_route,
                    'Use one route in L and one video in D.')
            require(bool(urlsplit(value).path.strip('/')) and (not is_route or
                    bool(urlsplit(value).query or urlsplit(value).fragment)), 'Incomplete route or video')
    day = draft.fields[12]
    if type(day) in (float, int) and 1 <= day <= 2958465 and int(day)==day:
        day = (date(1899,12,30)+timedelta(days=int(day))).isoformat()
    require(data['actions'][2] != 'P' or not any(data['items'][:58]), 'Check salt-only challenge.')
    require(data['name'] not in ('—','Add effects','Check both inputs','Pick effect','Choose tier','Check tier'),
            'Reserved name')
    require(isinstance(day, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', day), 'Check the date.')
    data['date'] = date.fromisoformat(day).isoformat()
    return Receipt('Feishu', draft.ticket, revision, fingerprint(data)), data


def exercise(api, url, exchange):
    """Require an isolated test harness. No real review queue or local state writes."""
    original = inventory(api.sheets())
    by_title = {v:k for k,v in original.items()}
    real = (by_title['配方投稿'], by_title['效果编辑'])
    drafts = snapshot(api, real)
    require(len(drafts) == 100, 'Unexpected form length.')
    header = rows(api, [(real[1], 'I3:AW3', 1, 41)])[0][0]
    reverse = {value:key for key,value in EFFECTS.items()}
    names = tuple(reverse[v] for v in header)
    catalog(names)
    print('Read 100 actual ticket pairs and 41 effect headings.', flush=True)
    with ExitStack() as stack:
        sheets = [stack.enter_context(temporary_tab(api, url)) for _ in range(2)]
        sub, fx = tabs = tuple(sid for sid,_ in sheets)
        prepare(api, tabs)
        batch(api, [
            (sub,'U3:CE3',[[ITEMS[v] for v in ORDER]]),
            (sub,'A5:E5',[['投稿编号','审核状态','配方与效果','补充链接','基底']]),
            (sub,'L5:M5',[['Plotter 链接','日期']]),
            (sub,'B6:B7',[[''],['']]),
            (fx,'I3:AW3',[list(header)]),
            (fx,'A5:C5',[['投稿编号','快速选择','定位 / 撤回']]),
            (fx,'A7:A7',[['最终等级']]), (fx,'A9:A9',[['最终等级']])])
        guards = [stack.enter_context(protect(api, sid, title, 'COLUMNS', 1))
                  for sid,title in sheets]
        pilot = Pilot(api, sheets, 2, guards, chinese=True)
        stack.callback(pilot.close)
        batch(api, [(sub,'L6:L6',[[sample_url()]]), (sub,'CB6:CB6',[[17]]),
                    (fx,'B8:B8',[['治疗 III']])])
        require(pilot.tick() == [('FS-001', 'fill 4 blanks')], 'Unexpected fill.')
        t = pilot.read()['FS-001']
        require(t.fields[4] == 'Water' and rows(api, [(sub,'E6:E6',1,1)])[0][0][0]=='水'
                and t.fields[12] and t.fields[20] == 1
                and t.fields[79:81] == (17,45) and t.effect == 8 and not pilot.tick(), 'Check fill.')
        print('Automatic base, date, ingredient, predicted sun salt, manual moon salt and idle replay verified.', flush=True)
        write(api, sub, 'B6:B6', [['待上传']])
        t = pilot.read()['FS-001']
        pilot.check_target(t)
        require(t.status == READY, 'Missing confirmation.')
        locks = stack.enter_context(lock_pair(api,tabs,t))
        def unchanged():
            for verify in locks:
                verify()
            now = pilot.read()[t.ticket]
            require(stamp(now)==stamp(t) and now.status==READY, 'Changed while locked.')
        unchanged()
        submission_id, data = submission(t, names, token_hex(12))
        require(data['tiers'][0] == 3 and sum(data['tiers']) == 3 and data['urls'] == [sample_url()],
                'Unexpected fixture input.')
        print('Source and editor rows locked and verified.', flush=True)
        last = submission_id
        for incoming in exchange(submission_id, data):
            unchanged()
            last = last.advance(incoming)
            expiry = last.deadline()
            result = [STATUS[last.status], last.pt, last.processed, expiry.isoformat() if expiry else '',
                      last.revision, last.digest]
            # Only these test columns on the isolated sheet are used for receipts.
            write(api, sub, 'F6:K6', [result])
            require(list(rows(api, [(sub,'F6:K6',1,6)])[0][0]) == result, 'Receipt readback failed.')
            print('Receipt verified:', last.status, '72h' if expiry else 'no countdown', flush=True)
        require(last.status == 'Filed' and last.advance(last) == last, 'Incomplete round trip.')
        unchanged()
    require(inventory(api.sheets()) == original and drafts == snapshot(api,real),
            'Check real form for concurrent edits.')
    print('Original sheets and ticket pairs verified unchanged.', flush=True)
