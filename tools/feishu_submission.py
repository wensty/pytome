"""Explicit opt-in to editing the configured Feishu form. Never files a real PT."""
from __future__ import annotations

import argparse
from datetime import datetime
from random import uniform
import re
from secrets import token_hex
import time
from urllib.parse import urlsplit

from src.pytome.challenges import normalize_code, DEFAULTS
from .feishu_check import ProbeError
from .feishu_events import configuration, start_listener
from .feishu_form import (ACTIONS, BASES, EFFECTS, WITHDRAW, connect_form, dimension,
                          fingerprint, install_menus, lock, menu_check, menus, preview,
                          protections, save, unlock, verify)
from .feishu_pilot import LOCAL, OPEN, batch, column, fill, rows, snapshot, read_draft
from .feishu_labels import display, header
from .feishu_trial import Session, require

class FormSession(Session):
    """Pace one form writer. A server rejection is distinct from an uncertain write."""
    next_start = 0
    retry_guard = None
    calls = 0
    retries = 0

    def _request(self, call, *args, writing=False, **kwargs):
        for attempt in range(6):
            delay = self.next_start - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            self.next_start = time.monotonic() + .7
            self.calls += 1
            try:
                return call(*args, **kwargs)
            except ProbeError as error:
                if not error.throttled or attempt == 5:
                    raise
                pause = max(error.retry_after, 2**attempt) + uniform(.1, .5)
                if pause > 120:
                    raise ProbeError('Long rate limit pause. Retry after the platform reset.') from None
                self.retries += 1
                print(f'Feishu rate limit. Waiting {pause:.1f}s.', flush=True)
                time.sleep(pause)
                if writing and self.retry_guard:
                    self.retry_guard()

    def send(self, stage, method, endpoint, body=None):
        return self._request(super().send, stage, method, endpoint, body, writing=method != 'GET')


def inputs(d):
    return (d.fields[3], d.fields[4], *d.fields[11:13], *(d.fields[i-1] for i in ACTIONS),
            *d.fields[20:], d.levels[1], *d.levels[8:], d.name)


def stamp(d):
    return fingerprint((d.ticket, d.row, d.effect, inputs(d)))


def valid_number(x, maximum):
    if x == '':
        return 0
    require(type(x) in (int, float, str) and (not isinstance(x, str) or
            re.fullmatch('[0-9]{1,16}', x)) and 0 <= float(x) <= maximum and float(x).is_integer(),
            'Expected an unsigned integer in the allowed range.')
    return int(x)


def normalized(d, names, picks):
    """Recompute from literal inputs. Ignore all labels, preview formulas and editable Final cells."""
    require('[occupied]' not in inputs(d), 'Use only literal inputs.')
    quick = d.levels[1]
    require(quick == '' or quick in picks, 'Invalid quick pick.')
    tiers = list(picks.get(quick, (0,) * len(names)))
    for i, x in enumerate(d.levels[8:]):
        if x != '':
            tiers[i] = valid_number(x, 3)
    items = [valid_number(x, 2**53-1) for x in d.fields[20:]]
    require(any(tiers) and (any(items[:58]) or items[62]), 'Missing effects or ingredients.')
    require(d.fields[4] in BASES, 'Missing base.')
    require(isinstance(d.name, str) and len(d.name) <= 120 and
            not re.search(r'[\x00-\x1f\x7f]', d.name) and not d.name.strip().startswith(('=', '+', '-', '@')),
            'Invalid custom name.')
    urls = []
    for i in (11, 3):
        require(isinstance(d.fields[i], str), 'Expected a plain URL.')
        for line in d.fields[i].splitlines():
            link = line.strip()
            if not link:
                continue
            try:
                parsed = urlsplit(link)
            except ValueError:
                raise ProbeError('Invalid link.') from None
            plot = parsed.netloc in ('potionous.app','beta.potionous.app') and parsed.path == '/plotter'
            video = parsed.netloc in ('bilibili.com','www.bilibili.com','m.bilibili.com','b23.tv')
            require(parsed.scheme == 'https' and (plot or (i == 3 and video)) and
                    not re.search(r'[\s"\\<>]', link) and len(link) < 48000, 'Check media or Plotter link.')
            if link not in urls:
                urls.append(link)
    require(len(urls) <= 10, 'Too many links.')
    codes = []
    for col, field in ACTIONS.items():
        try:
            code = normalize_code(field, d.fields[col-1]) or DEFAULTS[field]
        except ValueError:
            raise ProbeError('Invalid challenge.') from None
        require(not (field == 'Stir' and code == 'A'), 'Unsupported stir code.')
        codes.append(code)
    return dict(base=BASES.index(d.fields[4]), tiers=[tiers[names.index(n)] for n in EFFECTS],
                items=items, actions=codes, urls=urls, name=d.name.strip())


def pair_locks(tabs, d, nonce):
    tag = d.ticket + ' ' + nonce
    return [dimension(tabs[0], 'ROWS', d.row, d.row, tag),
            dimension(tabs[1], 'ROWS', d.effect, d.effect+1, tag)]


def write_cells(api, sid, row, changes):
    if changes:
        batch(api, [(sid, f'{column(c)}{row}:{column(c)}{row}', [[x]]) for c, x in changes.items()])


def wipe(api, tabs, d, *, clear_receipt=False):
    main, editor = tabs
    r, y = d.row, d.effect
    areas = [(main,r,2,2),(main,r,4,5),(main,r,12,13),(main,r,16,18),
             (main,r,20,83),(editor,y,2,3),(editor,y,9,49),(editor,y+1,2,2)]
    if clear_receipt:
        areas.append((main,r,84,85))
    batch(api, [(sid, f'{column(a)}{row}:{column(b)}{row}', [[None] * (b-a+1)])
                for sid, row, a, b in areas])


class Worker:
    def __init__(self, api, *, setup=None):
        self.api = api
        self.tabs, self.names, self.picks, self.state = setup or connect_form(api)
        require(self.state['ready'], 'Installation incomplete.')
        self.armed = {}
        self.previous = self.read()

    def read(self):
        current = snapshot(self.api, self.tabs)
        require(all(d.ticket == f'FS-{i+1:03}' and (d.row, d.effect) == (i+6, i*2+6)
                    for i,d in enumerate(current.values())), 'Stop. Ticket order changed.')
        return current

    def read_one(self, d):
        # Recheck the two inputs before each write without fetching the other
        # 99 drafts and their 4,059 calculated tier cells a second time.
        r, y = d.row, d.effect
        main, fx = rows(self.api, [(self.tabs[0], f'A{r}:CE{r}', 1, 83),
                                   (self.tabs[1], f'A{y}:AW{y+1}', 2, 49)])
        require(main[0][0] == fx[0][0] == d.ticket and header(fx[1][0], 'Final'), 'Ticket moved.')
        return read_draft(d.ticket, r, y, main[0], fx[0], fx[1][1])

    def unchanged(self, d):
        require(self.read_one(d) == d, 'Draft changed. Retry after checking both rows.')

    def patch(self, d, changes):
        self.unchanged(d)
        self.api.retry_guard = lambda: self.unchanged(d)
        try:
            if self.state.get('locale') == 'zh':
                changes = {c:display(x) if c in (2, 5) else x for c, x in changes.items()}
            write_cells(self.api, self.tabs[0], d.row, changes)
        finally:
            self.api.retry_guard = None

    def guards(self, d):
        entry = self.state['reviews'][d.ticket]
        specs = pair_locks(self.tabs, d, entry['version'])
        require(verify(self.api, specs, entry['ids']) == self.state['owner'], 'Review owner changed.')
        return entry, specs

    def freeze(self, d):
        require(d.ticket not in self.state['reviews'], 'Already locked.')
        self.unchanged(d)
        nonce = token_hex(8)
        ids = lock(self.api, pair_locks(self.tabs, d, nonce))
        self.state['reviews'][d.ticket] = dict(ids=ids, version=nonce, digest=stamp(d), confirmed=False)
        save(self.state)
        entry, _ = self.guards(d)
        self.unchanged(d)
        entry['confirmed'] = True
        save(self.state)

    def release(self, d):
        entry, specs = self.guards(d)
        self.unchanged(d)
        unlock(self.api, specs, entry['ids'])
        del self.state['reviews'][d.ticket]
        save(self.state)

    def approved(self, d):
        require(d.status == 'Accepted' and d.ticket in self.state['reviews'], 'Review lock required.')
        require(verify(self.api, protections(self.tabs)[:3], self.state['locks'][:3]) == self.state['owner'],
                'Review column protection changed.')
        entry, _ = self.guards(d)
        require(entry['confirmed'] and stamp(d) == entry['digest'], 'Changed after review.')
        self.unchanged(d)
        return dict(origin='Feishu', ticket=d.ticket, revision=entry['version'],
                    **normalized(d, self.names, self.picks))

    def review(self, ticket, status):
        """Local operator fallback when the app owns the protected Review column."""
        require(ticket in self.previous, 'Check the ticket number.')
        d = self.previous[ticket]
        if status == 'Reviewing':
            require(d.status in OPEN and any(x != '' for x in inputs(d)), 'Expected an open draft.')
        else:
            require(ticket in self.state['reviews'], 'Lock the ticket for review first.')
            entry, _ = self.guards(d)
            if status != 'Needs edits':
                require(d.status == 'Reviewing' and entry['confirmed'] and stamp(d) == entry['digest'],
                        'Draft changed under review.')
                if status == 'Accepted':
                    normalized(d, self.names, self.picks)
        self.patch(d, {2:status})
        require(self.read_one(d).status == status, 'Review was not saved.')
        return self.tick(ticket)

    def tick(self, only=None):
        current = self.read()
        changes = []
        for ticket,d in current.items():
            if only and ticket != only:
                continue
            old = self.previous[ticket]
            held = ticket in self.state['reviews']
            if d.status == 'Reviewing' and not held:
                self.armed.pop(ticket, None)
                self.freeze(d)
                changes.append((ticket, 'locked'))
            elif d.status == 'Needs edits' and held:
                self.release(d)
                changes.append((ticket, 'released'))
            elif d == old:
                continue
            elif held or d.status not in OPEN:
                self.armed.pop(ticket, None)
                if d.status == 'Accepted':
                    self.approved(d)
                changes.append((ticket, 'review'))
            elif d.levels[2] == WITHDRAW[0]:
                if old.levels[2] != WITHDRAW[0]:
                    self.armed[ticket] = (stamp(d), time.monotonic()+120)
                changes.append((ticket, 'withdraw requested'))
            elif d.levels[2] == WITHDRAW[1]:
                key, until = self.armed.pop(ticket, (None, 0))
                if not (old.levels[2] == WITHDRAW[0] and key == stamp(d) and
                        time.monotonic() < until and '[occupied]' not in inputs(d)):
                    changes.append((ticket, 'withdrawal ignored, clear and retry'))
                    continue
                self.freeze(d)
                self.unchanged(d)
                wipe(self.api, self.tabs, d)
                after = self.read_one(d)
                require(not any(x != '' for x in inputs(after)) and not after.status and not after.levels[2],
                        'Check withdrawal before unlocking.')
                self.release(after)
                current[ticket] = after
                changes.append((ticket, 'withdrawn'))
            else:
                self.armed.pop(ticket, None)
                patch = fill(old, d, datetime.now(LOCAL).date().isoformat())
                if patch:
                    self.patch(d, patch)
                    after = self.read_one(d)
                    require(all(after.fields[n-1] == v for n,v in patch.items()), 'Could not confirm fill.')
                    current[ticket] = after
                    changes.append((ticket, 'filled'))
        if only:
            self.previous[only] = current[only]
        else:
            self.previous = current
        return changes


def install(api, url):
    tabs, names, picks, state = connect_form(api, True)
    require(not state['ready'], 'Already installed. Use --verify.')
    sub, fx = tabs
    install_menus(api, tabs, menus(tabs, picks, names))
    batch(api, [(fx, 'AX6:CM160', [[label,*tiers] for label,tiers in picks.items()])])
    for start in range(0, 100, 5):
        blocks = [b for i in range(start, start+5) for b in preview(tabs, i, url)]
        batch(api, blocks)
        if start % 20 == 15:
            print('Installed previews', start + 5, flush=True)
    write_headers(api, tabs)
    check_install(api, tabs, names, picks)
    state['ready'] = True
    save(state)


def write_headers(api, tabs):
    sub, fx = tabs
    captions = [(sub, {
        'D1':'飞书投稿 · 试运行', 'B2':'点 C 编辑效果 →', 'B3':'仅供测试。服务在线时自动填入日期和路径用量。',
        'B4':'D 列可补充 B 站或其他 Plotter 链接，每行一条。',
        'L2':'L 贴路径，M 填日期。请核对实测盐量。',
        'L3':'首次粘贴只补空项。手动更正后以实测为准。',
        'N2':'数量、种类和盐由用量计算。加热、加基底、研磨和搅拌可选。'
    }), (fx, {
        'A2':'在 B 列快选，C 列定位效果或撤回。下行 B 列可填自定义名称。',
        'A3':'上行填 1–3，0 移除，清空恢复预设。下行显示最终等级。',
        'D2':'前五级预览 · 保留全部等级'
    })]
    batch(api, [(sid, f'{c}:{c}', [[v]]) for sid, lines in captions for c,v in lines.items()])


def check_install(api, tabs, names, picks):
    main, editor = tabs
    chinese = rows(api, [(main, 'A5:A5', 1, 1)])[0][0][0] == '投稿编号'
    require(not menu_check(api, tabs, menus(tabs, picks, names, chinese=chinese)), 'Check dropdowns.')
    drafts = snapshot(api, tabs)
    for d in drafts.values():
        require(all(str(d.fields[k-1]).startswith('=') for k in (3,6,7,8,9,10,11,14,15,19)),
                'Missing main formula.')
    levels, lookup = rows(api, [(editor,'I6:AW205',200,41), (editor,'AX6:CM160',155,42)])
    require(lookup == [(display(k) if chinese else k,*v) for k,v in picks.items()], 'Preset table changed.')
    require(all(str(v).startswith('=') for r in levels[1::2] for v in r), 'Check Final formulas.')
    print('Verified 100 form pairs, 155 presets, 206 menus and 4,100 Final cells.', flush=True)


def serve(login, api, direct, seconds):
    changes = start_listener(login, api._key)
    worker = Worker(api)
    start = renewed = time.monotonic()
    print('Listening. New edits only. Press Ctrl+C to stop.', flush=True)
    while not seconds or time.monotonic() - start < seconds:
        remaining = max(0, seconds - (time.monotonic() - start)) if seconds else None
        if not changes.wait(remaining):
            break
        require(not changes.failed.is_set(), 'Event connection closed.')
        time.sleep(1.5)
        changes.wait(0)
        if seconds and time.monotonic()-start >= seconds:
            break
        if time.monotonic() - renewed >= 3600:
            new = FormSession(login, direct)
            require(api._key == new._key, 'Target changed.')
            worker.api = new
            renewed = time.monotonic()
        before = worker.api.calls
        for event in worker.tick():
            print(*event, flush=True)
        print('Form requests this cycle:', worker.api.calls - before, 'retries since renewal:',
              worker.api.retries, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    for operation in ('install','serve','verify'):
        modes.add_argument('--'+operation, action='store_true')
    modes.add_argument('--review', metavar='FS-001')
    parser.add_argument('--decision', choices=('Reviewing','Accepted','Rejected','Needs edits'))
    parser.add_argument('--direct', action='store_true')
    parser.add_argument('--seconds', type=int, default=0)
    args = parser.parse_args()
    if bool(args.review) != bool(args.decision):
        parser.error('Use --review and --decision together.')
    login = configuration()
    api = FormSession(login, args.direct)
    if args.install:
        install(api, login.url.split('?')[0])
    if args.verify:
        tabs, names, picks, state = connect_form(api)
        check_install(api, tabs, names, picks)
        require(state['ready'], 'Finish installation.')
    if args.serve:
        serve(login, api, args.direct, args.seconds)
    if args.review:
        print(Worker(api).review(args.review, args.decision))


if __name__ == '__main__':
    try:
        main()
    except ProbeError as err:
        raise SystemExit(str(err)) from None
