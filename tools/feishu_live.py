"""Install or operate the native Chinese submission pair on one pinned mirror."""
from dataclasses import replace
from datetime import datetime
import json
import os
from pathlib import Path
from secrets import token_hex
import time
from urllib.parse import urlsplit

from .feishu_form import (catalog, dimension, fingerprint, install_menus, lock,
                          menu_check, menus, preview, save, verify)
from .feishu_import_zh import EFFECTS, MARKS, SALTS
from .feishu_labels import canonical, display
from .feishu_pilot import batch, rows, snapshot, LOCAL, fill
from .feishu_submission import inputs, Worker, pair_locks, FormSession, stamp, wipe
from .feishu_handoff import READY, submission
from .feishu_form import WITHDRAW, unlock
from .feishu_check import ProbeError
from .feishu_trial import inventory, require

LOCAL_STATE = Path('build/mirror/online-zh/form.json')


def zh(v):
    head, _, tier = v.rpartition(' ')
    if head in EFFECTS and tier in ('I','II','III'):
        return EFFECTS[head] + ' ' + tier
    if v in EFFECTS:
        return EFFECTS[v]
    s = MARKS.get(v, display(v))
    for old, new in SALTS.items():
        if s.startswith(old + '-'):
            return new + s[len(old):]
    return s


def schema(api):
    pages = api.sheets()
    ids = {title:key for key,title in inventory(pages).items()}
    pair = (ids['配方投稿'], ids['效果编辑'])
    for sid, height, width in [(pair[0],105,91),(pair[1],205,96)]:
        g = next(p['grid_properties'] for p in pages if p['sheet_id']==sid)
        require(g['row_count']>=height and g['column_count']>=width, 'Incomplete form')
    names = tuple(map(canonical,rows(api,[(pair[1],'I3:AW3',1,41)])[0][0]))
    return pair, names, catalog(names)


def guards(pair):
    # B can only request transport. C and CF:CM display/hold server receipts.
    sub, fx = pair
    out = [dimension(s,'ROWS',1,5,'Headers') for s in pair]
    for sid, regions in [(sub, [(1,1),(3,3),(6,11),(14,15),(19,19),(84,91)]),
                         (fx, [(1,1),(4,8),(50,96)])]:
        out.extend(dimension(sid,'COLUMNS',a,b,'Managed fields') for a,b in regions)
    return out


def options(pair,picks,names):
    expected = menus(pair, picks, names)
    expected[0] = (pair[0], 'B6:B105', ('草稿','待上传'))
    return [(sid,a,tuple(zh(v) for v in opts)) for sid,a,opts in expected]


def check_pair(drafts):
    require(len(drafts)==100 and all(
        (d.ticket,d.row,d.effect)==(f'FS-{i+1:03}',6+i,6+2*i)
        for i,d in enumerate(drafts.values())), 'FS rows moved')


def checked(api, state, *, initial=False):
    pair,names,picks = schema(api)
    require(state['target']==fingerprint([api._key,pair]) and (initial or state.get('ready')),
            'Wrong document or incomplete installation')
    specs = guards(pair)
    owners = [verify(api,specs[i:i+5],state['locks'][i:i+5]) for i in range(0,len(specs),5)]
    require(len(set(owners))==1 and state.get('owner',owners[0])==owners[0],'Check form owner')
    return pair,names,picks,owners[0]


def validate(api,state):
    pair,names,picks,_ = checked(api,state,initial=True)
    require(not menu_check(api,pair,options(pair,picks,names)), 'Dropdown mismatch')
    d = snapshot(api,pair)
    check_pair(d)
    require(all(all(str(t.fields[i-1]).startswith('=') for i in (3,6,7,8,9,10,11,14,15,19))
                for t in d.values()),'Missing preview')
    final,ref = rows(api,[(pair[1],'I6:AW205',200,41),(pair[1],'AX6:CM160',155,42)])
    require(ref==[(zh(k),*v) for k,v in picks.items()], 'Preset mismatch')
    require(all(str(v).startswith('=') for r in final[1::2] for v in r), 'Missing final tiers')
    print('Verified 100 pairs, 155 presets, 206 menus and 4100 computed tiers.',flush=True)


def install(api, url, expected):
    pair,names,picks = schema(api)
    sub,fx=pair
    require(expected==fingerprint([api._key,pair]), 'Target mismatch')
    d=snapshot(api,pair)
    check_pair(d)
    require(all(not r.status and all(x=='' for x in inputs(r)) and not r.levels[2]
                for r in d.values()), 'Active drafts found')
    if not LOCAL_STATE.exists():
        helper = rows(api,[(fx,'AX1:CR205',205,47),(sub,'CF6:CM105',100,8)])
        require(not any(x!='' for block in helper for r in block for x in r), 'Helper area occupied')
        require(all(not any(r.fields[i-1]!='' for i in (3,6,7,8,9,10,11,14,15,19))
                    for r in d.values()), 'Existing preview')
        state=dict(target=expected,url=url,locks=[],ready=False)
        save(state,LOCAL_STATE)
    state=json.loads(LOCAL_STATE.read_text('utf8'))
    require(state['target']==expected and not state['ready'], 'Already installed or wrong target')
    specs=guards(pair)
    while len(state['locks'])<len(specs):
        i=len(state['locks'])
        state['locks']+=lock(api,specs[i:i+5])
        save(state,LOCAL_STATE)
    state['owner']=checked(api,state,initial=True)[-1]
    save(state,LOCAL_STATE)
    print('Static locks verified',len(specs),flush=True)
    expected_menus=options(pair,picks,names)
    require(all(canonical(zh(k))==k for k in picks),'Check translated presets')
    install_menus(api,pair,expected_menus)
    batch(api,[(fx,'AX6:CM160',[[zh(k),*v] for k,v in picks.items()])])
    for i in range(0,100,5):
        batch(api,[b for j in range(i,i+5) for b in preview(pair,j,'',chinese=True,native=True)])
        if i%20==15:
            print('Previews',i+5,flush=True)
    validate(api,state)
    state['ready']=True
    save(state,LOCAL_STATE)


class Live(Worker):
    """B requests a lock only. Never use a contributor-editable cell as approval."""
    def __init__(self,api,state):
        pair,names,picks,owner=checked(api,state)
        super().__init__(api,setup=(pair,names,picks,dict(state,locale='zh')))

    def record(self,d):
        raw=rows(self.api,[(self.tabs[0],f'CG{d.row}:CG{d.row}',1,1)])[0][0][0]
        if not raw:
            return None
        entry=json.loads(raw)
        self.guard(d,entry)
        return entry

    def guard(self,d,entry):
        require(stamp(d)==entry['stamp'] and d.status==READY, 'Changed under lock')
        specs=pair_locks(self.tabs,d,entry['version'])
        require(verify(self.api,specs,entry['ids'])==self.state['owner'],'Check protection owner')
        self.unchanged(d)
        return specs

    def seal(self,d):
        require(d.status==READY,'Explicit request needed')
        existing=self.record(d)
        if existing:
            return existing
        nonce=token_hex(12)
        try:
            _,data=submission(d,self.names,nonce)
            require(len(json.dumps(data,ensure_ascii=False).encode())<48000,'Too long')
        except (ProbeError,ValueError,TypeError):
            self.patch(d,{2:'草稿',84:'请核对效果、用量、日期和链接'})
            return None
        self.unchanged(d)
        specs=pair_locks(self.tabs,d,nonce)
        ids=lock(self.api,specs)
        entry=dict(ids=ids,version=nonce,stamp=stamp(d))
        try:
            self.guard(d,entry)
            require(self.record(d) is None,'Concurrent lock')
        except Exception:
            unlock(self.api,specs,ids)
            raise
        self.patch(d,{84:'已锁定，待上传',85:json.dumps(entry,separators=(',',':'))})
        require(self.record(d)==entry,'Check saved lock')
        return entry

    def finish(self,d,entry,clear):
        specs=self.guard(d,entry)
        if clear:
            wipe(self.api,self.tabs,d)
        else:
            self.patch(d,{2:'草稿'})
        # The two tabs can briefly return different revisions after a batch.
        # Re-read only. Never repeat a wipe or release an unconfirmed pair.
        for delay in (0, 0.8, 1.6):
            if delay:
                time.sleep(delay)
            after=self.read_one(d)
            if not after.status and (all(v=='' for v in inputs(after)) if clear
                                     else inputs(after)==inputs(d)):
                break
        else:
            raise ProbeError('Check return before unlocking')
        self.patch(after,{84:None if clear else '请修改后重新提交',85:None})
        unlock(self.api,specs,entry['ids'])

    def tick(self):
        current=self.read()
        for ticket,d in current.items():
            old=self.previous[ticket]
            if d==old:
                continue
            if d.status==READY:
                self.armed.pop(ticket,None)
                self.seal(d)
            elif d.status:
                continue
            elif d.levels[2] in WITHDRAW:
                if d.levels[2]==WITHDRAW[0] and old.levels[2]!=WITHDRAW[0]:
                    self.armed[ticket]=(stamp(d),time.monotonic()+120)
                elif d.levels[2]==WITHDRAW[1]:
                    key,until=self.armed.pop(ticket,(None,0))
                    if (old.levels[2]==WITHDRAW[0] and key==stamp(d) and time.monotonic()<until
                            and '[occupied]' not in inputs(d) and not self.record(d)):
                        self.unchanged(d)
                        spec=pair_locks(self.tabs,d,token_hex(12))
                        ids=lock(self.api,spec)
                        try:
                            require(verify(self.api,spec,ids)==self.state['owner'],'Check draft lock')
                            self.unchanged(d)
                            wipe(self.api,self.tabs,d)
                            after=self.read_one(d)
                            require(all(x=='' for x in inputs(after)), 'Check withdrawal')
                            self.patch(after,{84:None})
                        finally:
                            unlock(self.api,spec,ids)
            else:
                self.armed.pop(ticket,None)
                changes=fill(old,d,datetime.now(LOCAL).date().isoformat())
                if changes:
                    self.patch(d,changes)
            current[ticket]=self.read_one(d)
        self.previous=current


def serve():
    from .feishu_events import configuration,start_listener
    if os.getenv('TOME_FEISHU_MIRROR'):
        from .feishu_check import mirror_url
        from .feishu_login import Login
        state=json.loads(os.environ['TOME_FEISHU_MIRROR'])
        login=Login(mirror_url(state['url']),os.environ['TOME_FEISHU_APP_ID'],os.environ['TOME_FEISHU_APP_SECRET'])
    else:
        state=json.loads(LOCAL_STATE.read_text('utf8'))
        login=configuration()
    require(urlsplit(login.url).hostname==urlsplit(state['url']).hostname,'Different organization')
    login=replace(login,url=state['url'])
    api=FormSession(login,True)
    live=Live(api,state)
    changes=start_listener(login,api._key,reconcile=True)
    print('Connected. Listening for mirror edits.',flush=True)
    renewed=time.monotonic()
    while True:
        changes.wait(None)
        require(not changes.failed.is_set(),'Event connection closed')
        time.sleep(1)
        changes.wait(0)
        if time.monotonic()-renewed>3600:
            new=FormSession(login,True)
            require(api._key==new._key,'Target changed')
            live.api=new
            renewed=time.monotonic()
        live.tick()


if __name__=='__main__':
    try:
        serve()
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        raise SystemExit('Listener stopped: '+type(exc).__name__) from None
