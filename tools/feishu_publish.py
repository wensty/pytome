"""One-way incremental publication. Keep the physical Feishu row of every PT.

Only the Google-owned manifest (compressed hashes, no URLs or cell text) is
used as a baseline. A failed run replays deterministic value writes only.
"""
import base64
from collections import defaultdict
from hashlib import sha256
import json
import re
import zlib
from urllib.parse import urlsplit

from . import build_mirror as x
from .feishu_check import LIVE_NAMES
from .feishu_form import cell_url, formula
from .feishu_import_zh import content, OLD, SALTS
from .feishu_pilot import column, rows
from .feishu_trial import inventory, require
from .feishu_sync import encode, update

MASTERS=(17,18,19)
PT=re.compile(r'PT-[0-9]{5,10}')
ROLES=[*MASTERS, *range(16)]
NAMES={k:x.ZH_TITLES[x.MIRROR_TITLES[k]] for k in ROLES}


def pack(state):
    text=base64.b64encode(zlib.compress(encode(state).encode(),9)).decode()
    require(len(text)<3000000,'Manifest size')
    return ['v1:'+text[i:i+30000] for i in range(0,len(text),30000)]


def unpack(block):
    require(block and all(s.startswith('v1:') for s in block),'Missing baseline')
    return json.loads(zlib.decompress(base64.b64decode(''.join(s[3:] for s in block),validate=True)))


def addresses(parts):
    b='xl/workbook.xml'
    mapping={r.get('Id'):x.internal(b,r.get('Target')) for r in x.read(parts,x.relpath(b))}
    return {x.TABS[t.get('name')]:mapping[t.get(x.R+'id')] for t in x.read(parts,b).iter(x.M+'sheet')
            if t.get('name') in x.TABS}


def icon(ref):
    col,n=x.address(ref.replace('$',''))
    require(col==2 and 5<=n<=45, 'Unknown effect icon')
    return formula(f"'图标对照'!$B${n-1}")


def read_book(source):
    parts=x.load(source)
    paths=addresses(parts)
    strings=list(x.read(parts,'xl/sharedStrings.xml'))
    styles=x.read(parts,'xl/styles.xml')
    def color(c):
        idx=int(styles.find(x.M+'cellXfs')[int(c.get('s','0'))].get('fillId','0'))
        fg=styles.find(x.M+'fills')[idx].find('.//'+x.M+'fgColor')
        return '#'+fg.get('rgb','')[-6:] if fg is not None else '#F5E4C4'
    records={}
    for role in ROLES:
        p=paths[role]
        sheet=x.read(parts,p)
        rel={r.get('Id'):r.get('Target','') for r in x.read(parts,x.relpath(p))} if x.relpath(p) in parts else {}
        links={h.get('ref'):rel.get(h.get(x.R+'id'),'') for h in sheet.iter(x.M+'hyperlink') if not h.get('location')}
        locale_index=list(x.ZH_TITLES).index(x.MIRROR_TITLES[role])
        for row in sheet.iter(x.M+'row'):
            n=int(row.get('r'))
            if n < (3 if role in (3,4) else 5):
                continue
            cells={x.address(c.get('r'))[0]:c for c in row}
            raw={j:x.cell_text(c,strings) for j,c in cells.items()}
            key=f'{role}/{n}'
            flags=[]
            if role in MASTERS:
                key=raw.get(1,'')
                if not key:
                    continue
                require(PT.fullmatch(key) and key not in records,'Duplicate or invalid PT')
                flags=[color(cells[j]) if j in cells else '#F5E4C4' for j in (3,4,5)]
                require(all(re.fullmatch('#[A-Fa-f0-9]{6}',v) for v in flags),'Missing flag color')
                cols=[1,2,*range(6,131)]
            elif role==0:
                if 13<=n<=17:
                    cols=[3,5,7,8]
                elif n in range(47,66,3):
                    cols=range(1,9)
                else:
                    continue
            elif role==1:
                cols=range(6,64)
            elif role in (3,4):
                if n in range(3,8):
                    cols=[2,3,4,6,8,10,11,*range(13,max(cells)+1)]
                elif PT.fullmatch(raw.get(12,'')):
                    cols=[*range(10,max(cells)+1)]
                elif raw.get(11,'').startswith('Pre-batch'):
                    cols=list(range(13,max(cells)+1))
                else:
                    continue
            else:
                if PT.fullmatch(raw.get(12,'')) or role in (2,5,6,7,8,9) and 5<=n<=45:
                    cols=[1,*range(8,77)]
                elif role>=10 and raw.get(9) in ('Stage','Total'):
                    cols=[10,11,*range(13,77)]
                else:
                    continue
            out={}
            for j in cols:
                c=cells.get(j)
                v=raw.get(j,'')
                ref=column(j)+str(n)
                url=links.get(ref)
                f=c.findtext(x.M+'f','') if c is not None else ''
                if role in MASTERS and 6<=j<=10 and f:
                    v=icon(f.removeprefix("'Normal III'!"))
                elif url and (x.bilibili(url) or urlsplit(url).hostname in ('potionous.app','beta.potionous.app')):
                    require(url.startswith('https://') and not re.search(r'[\s"<>\\]',url),'Check route')
                    label='打开' if role in MASTERS and j==13 else '哔哩哔哩' if j==15 and role in MASTERS else content(locale_index,ref,v)
                    v={'type':'url','link':url,'text':label}
                elif role in MASTERS and j in (13,15):
                    v='—' if j==13 else None
                elif v and c.get('t','n')=='n':
                    num=float(v)
                    v=int(num) if num.is_integer() else num
                elif v:
                    require(c.get('t')!='e' and not v.startswith(('=', '+','@')),'Check source cell')
                    if j==12 and PT.fullmatch(v):
                        v={'jump':v}
                    else:
                        v=OLD.sub(lambda m:SALTS[m[0]],content(locale_index,ref,v))
                else:
                    v=None
                out[j]=v
            records[key]=(role,n,out,flags)
    require(all(any(t==role for t,_,_,_ in records.values()) for role in ROLES),'Missing update area')
    return records


def locations(records,prior):
    # New PT records are appended; moving existing IDs would strand local comments.
    assigned={k:(v[0],v[1]) for k,v in prior.items() if PT.fullmatch(k)}
    require(all(k in records and records[k][0]==role for k,(role,_) in assigned.items()),
            'Review a removed PT or a change of library')
    ends={t:max([4]+[r for role,r in assigned.values() if role==t]) for t in MASTERS}
    for k,(t,r,_,_) in records.items():
        if t in MASTERS and k not in assigned:
            ends[t]+=1
            assigned[k]=(t,ends[t] if prior else r)
    return assigned


def manifest(records,prior):
    coords=locations(records,prior)
    out={}
    for key,(role,n,values,flags) in records.items():
        pos=coords.get(key,(role,n))
        digest=sha256(encode([values,flags]).encode()).hexdigest()[:32]
        out[key]=[*pos,digest]
    return out


def groups(values):
    # Feishu validates each value range separately. A full F:DZ library
    # block is 125 columns, and the API rejects 101 or more with 90202.
    block=[]
    for j in sorted(values):
        if len(block)==100 or (block and j!=block[-1]+1):
            yield block
            block=[]
        block.append(j)
    if block:
        yield block


def plan(records,prior,ids,url):
    state=manifest(records,prior)
    changes=[]
    for k,(role,n,digest) in state.items():
        if state[k]==prior.get(k):
            continue
        _,_,values,flags=records[k]
        cells=dict(values)
        for j,v in cells.items():
            if isinstance(v,dict) and 'jump' in v:
                pt=v['jump']
                t,r,_=state[pt]
                cells[j]={'type':'url','text':pt,'link':cell_url(url,ids[t],'A'+str(r))}
        changes.append((role,n,cells,flags))
    return changes,state


def write_changes(api,ids,changes,grid):
    ranges=[]
    styles=[]
    new_rows=defaultdict(int)
    for role,n,cells,flags in changes:
        sid=ids[role]
        require(max(cells)<=grid[sid]['column_count'],'Mirror needs additional columns')
        if n>grid[sid]['row_count']:
            require(role in MASTERS,'Unexpected result expansion')
            new_rows[sid]=max(new_rows[sid],n-grid[sid]['row_count'])
        for block in groups(cells):
            area=f'{sid}!{column(block[0])}{n}:{column(block[-1])}{n}'
            ranges.append({'range':area,'values':[[cells[j] for j in block]]})
        if flags:
            for j,c in enumerate(flags,3):
                a=f'{column(j)}{n}'
                styles.append({'ranges':[f'{sid}!{a}:{a}'],'style':{'backColor':c}})
            styles.append({'ranges':[f'{sid}!N{n}:N{n}'],'style':{'formatter':'yyyy-MM-dd'}})
    for sid,length in new_rows.items():
        api.send('Extend library','POST','dimension_range',
                 {'dimension':{'sheetId':sid,'majorDimension':'ROWS','length':length}})
    while ranges:
        chunk=[]
        size=0
        while ranges and len(chunk)<40 and size<500000:
            v=ranges.pop(0)
            chunk.append(v)
            size+=len(encode(v).encode())
        result=api.send('Publish snapshot','POST','values_batch_update',{'valueRanges':chunk})
        require({v['updatedRange'] for v in result['responses']}=={v['range'] for v in chunk},'Partial publish')
    for i in range(0,len(styles),40):
        api.send('Comparison colors','PUT','styles_batch_update',{'data':styles[i:i+40]})


def refresh(api,google,source,apply):
    pages=api.sheets()
    grid={p['sheet_id']:p['grid_properties'] for p in pages}
    by_name={LIVE_NAMES.get(v,v):k for k,v in inventory(pages).items()}
    require(len(by_name)==len(pages),'Ambiguous tab names')
    ids={r:by_name[t] for r,t in NAMES.items()}
    raw=[r[17] for r in google.read() if r[17]]
    prior=unpack(raw) if raw else {}
    records=read_book(source)
    from os import environ
    config=json.loads(environ['TOME_FEISHU_MIRROR'])
    state=manifest(records,prior)
    if not prior:
        require(sha256(encode(state).encode()).hexdigest()==config['baseline'],'Unverified initial state')
        prior=state
    changes,state=plan(records,prior,ids,config['url'].split('?')[0])
    require(len(changes)<=400,'Review unusually large change')
    def check_ids(expected,allow_new):
        for role in MASTERS:
            sid=ids[role]
            last=grid[sid]['row_count']
            values=rows(api,[(sid,f'A5:A{last}',last-4,1)])[0]
            actual={i:v[0] for i,v in enumerate(values,5) if v[0]}
            want={v[1]:k for k,v in expected.items() if v[0]==role}
            require(all(actual.get(r)==k for r,k in want.items()) and
                    all(want.get(r)==k or (allow_new and state.get(k,[])[:2]==[role,r]) for r,k in actual.items()),
                    'Check destination PT order')
    check_ids(prior,True)
    if apply:
        if changes:
            write_changes(api,ids,changes,grid)
            grid.update({p['sheet_id']:p['grid_properties'] for p in api.sheets()})
            check_ids(state,False)
        if changes or not raw:
            chunks=pack(state)
            google.commit([update(i+5,17,[v]) for i,v in enumerate(chunks+['']*max(0,len(raw)-len(chunks)))])
            require(unpack([r[17] for r in google.read() if r[17]])==state,'Check baseline')
    return dict(PT=sum(1 for k in records if PT.fullmatch(k)),changedRows=len(changes))
