"""Daily mirror transfer. Public logs contain counts and stage names only."""
from datetime import datetime, timezone, timedelta
from hashlib import sha256
from io import BytesIO
import json
import os
import re
import sys

from .feishu_check import mirror_url
from .feishu_form import ACTIONS, BASES, CHALLENGES, EFFECTS
from .feishu_handoff import READY, STATUS, Receipt, submission
from .feishu_live import Live
from .feishu_login import Login
from .feishu_pilot import ITEMS
from .feishu_submission import FormSession, inputs
from .feishu_trial import require
from .tome_actions import access_token, publish, verify_owner

REVIEW = 722406344
ALLOWED = {'Pending','Reviewing','Accepted','Needs edits','Declined','Filed'}


def encode(data):
    return json.dumps(data, ensure_ascii=False, separators=(',',':'))


def queue_row(receipt, data):
    def quantities(amounts, labels):
        return ', '.join(f'{k} × {v}' for k,v in zip(labels,amounts,strict=True) if v)
    links = data['urls']
    plot = next((v for v in links if re.match(r'https://(?:beta\.)?potionous\.app/',v)), '')
    video = next((v for v in links if v!=plot), '')
    fx = ' + '.join(f"{e} {'I'*n}" for e,n in zip(EFFECTS,data['tiers'],strict=True) if n)
    rules = ', '.join(f'{key} {CHALLENGES[key][code]}' for key,code in zip(ACTIONS.values(),data['actions'],strict=True))
    visible = [data['name'], BASES[data['base']], fx, quantities(data['items'][:58],ITEMS[:58]),
               quantities(data['items'][58:],ITEMS[58:]), rules, plot, video, data['date']]
    payload=encode(data)
    require(len(payload.encode())<=48000, 'Payload too large')
    signature=sha256(encode([receipt.ticket,*visible,receipt.revision,payload]).encode()).hexdigest()
    return [receipt.ticket,'Pending','',*visible,'',receipt.revision,payload,signature,'']


def update(r,c,values):
    cells=[]
    for i,v in enumerate(values,c):
        cell={'userEnteredValue':{'stringValue':v}} if v else {}
        if v and i in (9,10):
            cell['userEnteredFormat']={'textFormat':{'link':{'uri':v}}}
        cells.append(cell)
    fields='userEnteredValue'
    if c<=9<c+len(values):
        fields+=',userEnteredFormat.textFormat.link'
    return {'updateCells':{'start':{'sheetId':REVIEW,'rowIndex':r-1,'columnIndex':c},
                            'rows':[{'values':cells}], 'fields':fields}}


class Google:
    def __init__(self, env, requests):
        self.http=requests
        self.book=env['TOME_SHEET_ID']
        token=access_token(env,requests.post)
        verify_owner(self.book,token,requests.get)
        self.auth={'Authorization':'Bearer '+token}
        self.url='https://sheets.googleapis.com/v4/spreadsheets/'+self.book

    def read(self):
        fields='spreadsheetId,sheets(properties(sheetId,title),protectedRanges,data(rowData(values(userEnteredValue))))'
        resp=self.http.get(self.url,params={'ranges':["'Mirror review'!A4:T104","'Submission'!A5:A5"],
                        'fields':fields},headers=self.auth,timeout=50,allow_redirects=False)
        resp.raise_for_status()
        doc=resp.json()
        require(doc['spreadsheetId']==self.book,'Wrong spreadsheet')
        pages={s['properties']['sheetId']:s for s in doc['sheets']}
        sheet=pages[REVIEW]
        def owner(sid,desc):
            p=next(p for p in pages[sid]['protectedRanges'] if p.get('description')==desc)
            e=p['editors']
            require(not p.get('warningOnly') and p['range']=={'sheetId':sid}
                    and not e.get('groups') and not e.get('domainUsersCanEdit')
                    and len(e['users'])==1 and (sid!=REVIEW or not p.get('unprotectedRanges')),
                    'Check owner protection')
            return e['users'][0]
        require(owner(REVIEW,'pyTome / Feishu owner review')==owner(722406340,'PyTome pilot · Submission'),
                'Different owners')
        data=[]
        for row in sheet['data'][0]['rowData']:
            values=[]
            for cell in row.get('values',[]):
                v=cell.get('userEnteredValue',{})
                require(not v or 'stringValue' in v,'Unexpected non-literal cell')
                values.append(v.get('stringValue',''))
            data.append(values+['']*(20-len(values)))
        require(data[0][0:2]==['Ticket','Review'] and data[0][15]=='Digest','Wrong review headers')
        if data[0][18]=='Mirror board':
            require(len(data)>1 and data[1][18], 'Missing mirror board configuration')
        return data[1:]+[['']*20 for _ in range(101-len(data))]

    def commit(self,req):
        require(0<len(encode(req).encode())<1800000,'Unexpected batch size')
        r=self.http.post(self.url+':batchUpdate',json={'requests':req},headers=self.auth,
                         allow_redirects=False,timeout=75)
        r.raise_for_status()
        require(len(r.json()['replies'])==len(req),'Incomplete Google batch')

    def export(self):
        resp=self.http.get('https://www.googleapis.com/drive/v3/files/'+self.book+'/export',
            params={'mimeType':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'},
            headers=self.auth,timeout=120,allow_redirects=False)
        resp.raise_for_status()
        return BytesIO(resp.content)


def sync_queue(live,google,write,now):
    queue=google.read()
    if queue and len(queue[0])>18 and queue[0][18]:
        from .feishu_board import sync_board
        return sync_board(live,google,queue,write,now)
    totals=dict(requests=0,sent=0,returned=0,closed=0,retired=0,held=0)
    for i,d in enumerate(live.read().values()):
        row=queue[i][:17]
        r=5+i
        if d.status!=READY:
            if any(row):
                # A crash after delivery/clearing can leave an acknowledged old receipt.
                require(row[0]==d.ticket and row[16]=='retiring', 'Review without locked source')
                if write:
                    google.commit([update(r,0,['']*17)])
            continue
        totals['requests']+=1
        if not write:
            continue
        entry=live.seal(d)
        if not entry:
            totals['held']+=1
            continue
        ticket,payload=submission(d,live.names,entry['version'])
        fresh=queue_row(ticket,payload)
        if not any(row):
            require(not any(google.read()[i][:17]),'Occupied review slot')
            live.guard(d,entry)
            google.commit([update(r,0,fresh)])
            row=google.read()[i][:17]
            totals['sent']+=1
        status=row[1]
        require(row[0]==d.ticket and status in ALLOWED and row[3:12]==fresh[3:12] and
                row[13:16]==fresh[13:16] and row[16] in ('','delivered','retiring'),
                'Stale or altered mirror ticket')
        if status=='Declined' and not row[12]:
            require(not row[2] and google.read()[i][:17]==row, 'Check decision')
            row[12]=now.isoformat()
            google.commit([update(r,12,[row[12]])])
        result=Receipt(ticket.origin,ticket.ticket,ticket.revision,ticket.digest,status,row[2],row[12])
        deadline=ticket.advance(result).deadline()
        require(google.read()[i][:17]==row,'Review changed')
        live.guard(d,entry)
        if row[16]=='retiring' or status=='Needs edits' or (deadline and now>=deadline and row[16]=='delivered'):
            require(status=='Needs edits' or (deadline and now>=deadline),'Not due')
            google.commit([update(r,16,['retiring'])])
            live.finish(d,entry,clear=status!='Needs edits')
            google.commit([update(r,0,['']*17)])
            totals['retired' if deadline else 'returned']+=1
            continue
        caption=STATUS[status]+(' '+row[2] if row[2] else '')
        if deadline:
            caption+=' · '+deadline.astimezone(timezone(timedelta(hours=8))).strftime('%m/%d %H:%M')+' 后回收'
            totals['closed']+=1
        from .feishu_pilot import rows
        def seen():
            return rows(live.api,[(live.tabs[0],f'CF{d.row}:CF{d.row}',1,1)])[0][0][0]
        if seen()!=caption:
            live.patch(d,{84:caption})
            require(seen()==caption,'Receipt readback failed')
        if deadline and not row[16]:
            google.commit([update(r,16,['delivered'])])
    return totals


def main():
    import requests
    from .feishu_publish import refresh
    env=os.environ
    stage='authorization'
    try:
        apply=publish(env)
        state=json.loads(env['TOME_FEISHU_MIRROR'])
        login=Login(mirror_url(state['url']),env['TOME_FEISHU_APP_ID'],env['TOME_FEISHU_APP_SECRET'])
        google=Google(env,requests)
        stage='mirror'
        api=FormSession(login,True)
        live=Live(api,state)
        stage='review'
        counts=sync_queue(live,google,apply,datetime.now(timezone.utc))
        stage='export'
        source=google.export()
        stage='display'
        stats=refresh(api,google,source,apply)
        message=('Feishu '+('applied' if apply else 'dry run')+' · '+
                 ' · '.join(f'{k} {int(v)}' for k,v in {**counts,**stats}.items()))
        print(message)
        with open(env['GITHUB_STEP_SUMMARY'],'a',encoding='utf8') as report:
            print('###',message,file=report)
    except Exception as e:
        tb=e.__traceback__
        frames=[]
        while tb:
            p=tb.tb_frame.f_code.co_filename.split('/')[-1]
            if re.fullmatch('feishu_[a-z_]+[.]py',p):
                frames.append(p+'/'+str(tb.tb_lineno))
            tb=tb.tb_next
        code=str(getattr(e,'code',0) or 0)
        sys.exit('Mirror stopped at '+stage+' '+' '.join(frames[-3:])+
                 ' (code '+(code if re.fullmatch(r'[0-9]{1,10}',code) else '0')+'). No draft data logged.')


if __name__=='__main__':
    main()
