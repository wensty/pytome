"""Google-owned submissions and a statically protected Feishu receipt sheet."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
import re
from secrets import token_hex
import time

from src.pytome.challenges import DEFAULTS
from .feishu_check import ProbeError
from .feishu_form import ACTIONS, CHALLENGES, EFFECTS
from .feishu_handoff import READY, STATUS, Receipt, submission
from .feishu_import_zh import ITEMS, NAMES
from .feishu_live import zh
from .feishu_pilot import ITEMS as ORDER, batch, rows
from .feishu_submission import inputs, stamp, wipe
from .feishu_sync import ALLOWED, queue_row, update
from .feishu_trial import require

TITLE = '投稿同步'
HEADER = ('投稿号','审核进度','配方名称','效果','基底','来源位','收稿时间','入库编号',
          '回收时间','普通素材','盐量','操作挑战','路线','视频','配方日期','版本')
TZ = timezone(timedelta(hours=8))


def ticket(i):
    return f'M-{i+1:03}'


def checked_board(live, config):
    sid = config['sheet']
    meta = live.api.send('Check mirror protection','GET',
                         'metainfo?extFields=protectedRange&user_id_type=open_id')
    page = next((p for p in meta['sheets'] if p['sheetId']==sid), {})
    require(config['version']==1 and sid not in live.tabs and page.get('title')==TITLE
            and page['columnCount']>=len(HEADER) and page['rowCount']>=104
            and any(p.get('protectId')==config['static'] and p.get('sheetId')==sid
                    and not p.get('dimension') and p.get('lockInfo')=='投稿同步 · 自动更新'
                    for p in page.get('protectedRange',[])), 'Check protected mirror sheet')
    return sid


def local_date(value):
    return value.astimezone(TZ).strftime('%Y-%m-%d %H:%M')


def check_ticket(i, row):
    # The reviewer's decision, PT and timestamps are outside the signed payload.
    require(row[0]==ticket(i) and row[1] in ALLOWED and re.fullmatch('[a-f0-9]{24}',row[13]),
            'Invalid mirror ticket')
    data = json.loads(row[14])
    require(re.fullmatch(r'FS-(?:0[0-9]{2}|100)',data['source']) and data['source']!='FS-000' and
            re.fullmatch('[a-f0-9]{64}',data['stamp']), 'Invalid mirror source')
    receipt = Receipt('Feishu',row[0],row[13],row[15],row[1],row[2],row[12])
    expected = queue_row(receipt,data)
    require(row[3:12]==expected[3:12] and row[13:16]==expected[13:16],
            'Mirror snapshot changed')
    return data, receipt


def display_row(row, data, deadline):
    def quantities(names, values):
        return '、'.join(f'{ITEMS[k]} ×{v}' for k,v in zip(names,values,strict=True) if v) or '无'
    effects = '、'.join(f"{NAMES[k]} {'I'*v}" for k,v in zip(EFFECTS,data['tiers'],strict=True) if v)
    def url(value, label):
        return {'type':'url','link':value,'text':label} if value else None
    rules = '、'.join(zh(CHALLENGES[k][v]) for k,v in zip(ACTIONS.values(),data['actions'],strict=True)
                       if v!=DEFAULTS[k]) or '不限'
    return [row[0], STATUS[row[1]], data['name'] or effects, effects, NAMES[row[4]],
            data['source'],local_date(datetime.fromisoformat(data['submitted'])),row[2] or None,
            local_date(deadline) if deadline else None,quantities(ORDER[:58],data['items'][:58]),
            quantities(ORDER[58:],data['items'][58:]), rules,
            url(row[9],'打开路线'),url(row[10],'哔哩哔哩'),data['date'],row[13]]


def plain(cells):
    return tuple(c['link'] if isinstance(c,dict) else c or '' for c in cells)


class Board:
    def __init__(self, live, config):
        self.api = live.api
        self.sid = checked_board(live,config)
        header, *self.saved = rows(self.api,[(self.sid,'A4:P104',101,16)])[0]
        require(header==HEADER, 'Check receipt headers')

    def put(self, i, cells):
        expected = plain(cells)
        if self.saved[i]==expected:
            return
        area = f'A{i+5}:P{i+5}'
        batch(self.api, [(self.sid,area,[cells])])
        for delay in (0, .8, 1.6):
            if delay:
                time.sleep(delay)
            if rows(self.api,[(self.sid,area,1,16)])[0][0]==expected:
                self.saved[i]=expected
                return
        raise ProbeError('Check published mirror receipt')


def vacant(d):
    return not d.status and not d.levels[2] and all(v=='' for v in inputs(d))


def marker(live,d):
    return rows(live.api,[(live.tabs[0],f'CG{d.row}:CG{d.row}',1,1)])[0][0][0]


def release(live, d, data, revision):
    # A retry may see an already reused FS slot, even with identical content.
    if marker(live,d)!='send:'+revision:
        return
    d = live.read_one(d)
    if d.status!=READY or stamp(d)!=data['stamp']:
        live.patch(d,{84:'原稿已收，修改另存为草稿',85:None,**({2:'草稿'} if d.status==READY else {})})
        return
    live.unchanged(d)
    wipe(live.api,live.tabs,d,clear_receipt=True)
    for delay in (0,.8,1.6):
        if delay:
            time.sleep(delay)
        if not marker(live,d) and vacant(live.read_one(d)):
            return
    raise ProbeError('Confirm released draft slot')


def restore(live,d,row,data):
    """Restore the approved snapshot as editable inputs, never as a new upload."""
    require(vacant(live.read_one(d)), 'Draft slot in use')
    sub,fx = live.tabs
    r,y = d.row,d.effect
    tiers = dict(zip(EFFECTS,data['tiers'],strict=True))
    ops = [None if v==DEFAULTS[k] else zh(CHALLENGES[k][v]) for k,v in zip(ACTIONS.values(),data['actions'],strict=True)]
    batch(live.api,[
        (sub,f'B{r}:B{r}',[['草稿']]),(sub,f'D{r}:E{r}',[[row[10] or None,NAMES[row[4]]]]),
        (sub,f'L{r}:M{r}',[[row[9] or None,data['date']]]),(sub,f'P{r}:R{r}',[ops[:3]]),
        (sub,f'T{r}:CE{r}',[[ops[3],*[n or None for n in data['items']]]]),
        (fx,f'I{y}:AW{y}',[[tiers[n] or None for n in live.names]]),
        (fx,f'B{y+1}:B{y+1}',[[data['name'] or None]]),
        (sub,f'CF{r}:CG{r}',[[row[0]+' 已退回，请修改后重新提交','return:'+row[13]]])])
    # Do not clear the review snapshot until both editable rows round-trip.
    for delay in (0, .8, 1.6):
        if delay:
            time.sleep(delay)
        if restored(live,d,row,data):
            return
    raise ProbeError('Check returned draft before retiring')


def restored(live,d,row,data):
    if marker(live,d)!='return:'+row[13]:
        return False
    after=live.read_one(d)
    if after.status:
        return False
    check=replace(after,fields=(after.ticket,READY,*after.fields[2:]))
    try:
        _,values=submission(check,live.names,row[13])
    except (ProbeError,ValueError,TypeError):
        return False
    return all(data[k]==v for k,v in values.items())


def sync_board(live, google, queue, write, now):
    """Reconcile independent M slots. S5 pins the board. Never touch the R manifest."""
    board = Board(live,json.loads(queue[0][18]))
    drafts = live.read()
    totals = dict(requests=0,sent=0,returned=0,closed=0,retired=0,held=0)
    available = []
    reserved = set()
    def save(i,row,start,values):
        require(google.read()[i][:17]==row, 'Review changed before write')
        google.commit([update(i+5,start,values)])
        row[start:start+len(values)]=values
        require(google.read()[i][:17]==row, 'Check review write')

    def retire(i,row):
        if row[16]!='retiring':
            save(i,row,16,['retiring'])
        board.put(i,[None]*len(HEADER))
        save(i,row,0,['']*17)
        available.append(i)

    def handoff(i,row,data):
        board.put(i,display_row(row,data,None))
        source = data['source']
        reserved.add(source)
        release(live,drafts[source],data,row[13])
        save(i,row,16,['received'])

    for i,full in enumerate(queue):
        row = full[:17]
        if not any(row):
            require(not any(board.saved[i]),'Receipt without Google snapshot')
            available.append(i)
            continue
        data,receipt = check_ticket(i,row)
        local = board.saved[i]
        require(not any(local) or (local[0],local[15])==(row[0],row[13]),
                'Receipt belongs to another revision')
        if not write:
            continue
        if row[16]=='retiring':
            retire(i,row)
            totals['retired']+=1
            continue
        if row[16]=='sending':
            handoff(i,row,data)
        status = row[1]
        if status=='Declined' and not row[12]:
            require(not row[2], 'Declined ticket with a PT')
            save(i,row,12,[now.isoformat()])
            receipt = check_ticket(i,row)[1]
        deadline = receipt.deadline()
        if status=='Needs edits':
            if row[16].startswith('return:'):
                target = drafts[row[16].split(':')[1]]
            else:
                target = next((d for d in drafts.values() if d.ticket not in reserved and vacant(d)),None)
            if target is None:
                board.put(i,display_row(row,data,None))
                totals['held']+=1
                continue
            reserved.add(target.ticket)
            if not restored(live,target,row,data):
                if not vacant(live.read_one(target)):
                    save(i,row,16,['received'])
                    totals['held']+=1
                    continue
                save(i,row,16,['return:'+target.ticket])
                restore(live,target,row,data)
            retire(i,row)
            totals['returned']+=1
        elif deadline and now>=deadline and row[16]=='delivered':
            retire(i,row)
            totals['retired']+=1
        else:
            board.put(i,display_row(row,data,deadline))
            if deadline:
                if row[16]!='delivered':
                    save(i,row,16,['delivered'])
                totals['closed']+=1

    for d in drafts.values():
        if d.status!=READY or d.ticket in reserved:
            continue
        totals['requests']+=1
        if not write:
            continue
        if not available:
            totals['held']+=1
            continue
        i=available[0]
        revision=token_hex(12)
        try:
            _,data=submission(d,live.names,revision)
        except (ProbeError,ValueError,TypeError):
            live.patch(d,{2:'草稿',84:'请核对效果、用量、日期和链接'})
            totals['held']+=1
            continue
        data.update(source=d.ticket,stamp=stamp(d),submitted=now.isoformat())
        row=queue_row(Receipt('Feishu',ticket(i),revision,''),data)
        row[16]='sending'
        live.patch(d,{85:'send:'+revision})
        live.unchanged(d)
        save(i,['']*17,0,row)
        available.pop(0)
        handoff(i,row,data)
        totals['sent']+=1
    return totals
