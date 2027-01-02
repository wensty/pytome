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
from .feishu_form import cell_url, formula, range_code
from . import feishu_check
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


def read_book(source, layout=None):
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
        if layout is not None:
            layout.collect(role,sheet,strings,parts,p)
        rel={r.get('Id'):r.get('Target','') for r in x.read(parts,x.relpath(p))} if x.relpath(p) in parts else {}
        links={h.get('ref'):rel.get(h.get(x.R+'id'),'') for h in sheet.iter(x.M+'hyperlink') if not h.get('location')}
        locale_index=list(x.ZH_TITLES).index(x.MIRROR_TITLES[role])
        precision=False
        for row in sheet.iter(x.M+'row'):
            n=int(row.get('r'))
            if role in MASTERS and n==4:
                header={x.address(c.get('r'))[0]:x.cell_text(c,strings) for c in row}
                precision=header.get(20)=='Amount'
                offset=int(precision)
                require(all(header.get(j+offset)==label for j,label in
                        [(12,'Base'),(13,'Plotter'),(14,'Date'),(15,'Media'),(19,'Amount')]),
                        'Unknown recipe library layout')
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
                flags=[color(cells[j]) if j in cells else '#F5E4C4' for j in range(3,7 if precision else 6)]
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
                # Keep the original logical columns for translations and PT hashes.
                physical=j+int(precision and j>=6)
                c=cells.get(physical)
                v=raw.get(physical,'')
                ref=column(j)+str(n)
                url=links.get(column(physical)+str(n))
                f=c.findtext(x.M+'f','') if c is not None else ''
                if role in MASTERS and 6<=j<=11 and f:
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
        # An unlit fourth marker is equivalent to the old three-marker baseline.
        key_flags=flags[:3] if flags[3:]==['#F5E4C4'] else flags
        digest=sha256(encode([values,key_flags]).encode()).hexdigest()[:32]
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
        if len(flags)==4 and prior.get(k)==[role,n,sha256(encode([values,flags[:3]]).encode()).hexdigest()[:32]]:
            cells={}  # A format-only backfill must not replace the PT row.
        for j,v in cells.items():
            if isinstance(v,dict) and 'jump' in v:
                require(j==12 and 2<=role<=15 and v['jump'] in state,'Invalid internal PT target')
        changes.append((role,n,cells,flags))
    return changes,state


def native_pt(runs, ids, state):
    if not isinstance(runs,list) or len(runs)!=1 or not isinstance(runs[0],dict):
        return
    current=runs[0]
    pt=current.get('text')
    if (current.get('type')!='url' or current.get('link') or not isinstance(pt,str)
            or not PT.fullmatch(pt) or pt not in state):
        return
    library,r,_=state[pt]
    if current.get('cellPosition')==dict(sheetId=ids[library],rangeId=range_code(f'A{r}')):
        return pt


def prepare_jumps(api,ids,changes,state,records,url):
    """Resolve dynamic PT links against the actual mirror, including unchanged rows.

    The Google manifest tracks recipe data, not Feishu’s link representation.
    Check only managed L cells, never a draft or an arbitrary pasted URL.
    """
    expected=defaultdict(dict)
    for p,n,values,_ in records.values():
        cell=values.get(12)
        if 2<=p<=15 and isinstance(cell,dict) and 'jump' in cell:
            pt=cell['jump']
            require(isinstance(pt,str) and PT.fullmatch(pt) and pt in state,'Invalid result PT')
            expected[p][n]=pt
    edits={(p,n):c for p,n,c,_ in changes if 2<=p<=15 and 12 in c}
    candidates=defaultdict(list)
    wanted={}
    areas=[(p,min(rows),max(rows)) for p,rows in expected.items()]
    for offset in range(0,len(areas),7):
        batch=areas[offset:offset+7]
        names=[f'{ids[p]}!L{a}:L{b}' for p,a,b in batch]
        result=api.send('Check PT links','GET','values_batch_get?ranges='+
                        ','.join(names)+'&valueRenderOption=Formula')
        blocks=result.get('valueRanges')
        require(isinstance(blocks,list) and len(blocks)==len(batch),'Missing PT link ranges')
        for (p,a,b),name,block in zip(batch,names,blocks,strict=True):
            rows=block.get('values')
            require(block.get('range')==name and block.get('majorDimension','ROWS')=='ROWS'
                    and isinstance(rows,list) and len(rows)==b-a+1,'Unexpected PT link range')
            for n,pt in expected[p].items():
                row=rows[n-a]
                require(isinstance(row,list) and len(row)==1,'Incomplete PT link read')
                current=row[0]
                key=(p,n)
                if native_pt(current,ids,state)==pt:
                    candidates[pt].append(key)
                    if key in edits:
                        del edits[key][12]  # Split the value ranges around L. Null would clear it.
                    continue
                # A URL label alone does not prove that the underlying PT row is correct.
                library,r,_=state[pt]
                target=cell_url(url,ids[library],'A'+str(r))
                same=(isinstance(current,list) and len(current)==1 and isinstance(current[0],dict)
                      and current[0].get('type')=='url' and current[0].get('text')==pt
                      and current[0].get('link')==target and not current[0].get('cellPosition'))
                wanted[key]=(pt,same)
    copies=[]
    missing=[]
    for (p,n),(pt,same) in wanted.items():
        if (p,n) in edits:
            del edits[p,n][12]
        if candidates[pt]:
            source=min(candidates[pt],key=lambda a:(a[0]!=p,(a[1]-n)%2))
            copies.append((source,(p,n),pt))
        else:
            library,r,_=state[pt]
            # Preserve the existing URL fallback only for a first appearance.
            # Do not remove a working URL or claim it is a native link.
            target=cell_url(url,ids[library],'A'+str(r))
            if not same:
                if (p,n) not in edits:
                    edits[p,n]={}
                    changes.append((p,n,edits[p,n],[]))
                edits[p,n][12]=dict(type='url',text=pt,link=target)
            missing.append(f'{p}/L{n} {pt}')
    return copies,missing


def copy_jump(api,ids,state,source,dest,pt):
    def check(location):
        p,n=location
        area=f'{ids[p]}!L{n}:L{n}'
        block=api.send('Check native PT','GET','values_batch_get?ranges='+area)['valueRanges'][0]
        require(block['range']==area and native_pt(block['values'][0][0],ids,state)==pt,
                'Check native PT position')
    check(source)
    s,r=source
    p,n=dest
    args=dict(excel_id=api._key,sheet_id=ids[s],operation='copy',range=f'L{r}',
              destination_sheet_id=ids[p],destination_range=f'L{n}')
    # V2 values writes cannot create cellPosition. The official CLI copies a native range.
    api._request(feishu_check._send,'Copy native PT','/sheet_ai/v2/spreadsheets/'+api._key+'/tools/invoke_write',
                       {'Authorization':'Bearer '+api._auth,'Content-Type':'application/json; charset=utf-8'},
                       json.dumps(dict(tool_name='transform_range',input=json.dumps(args))).encode(),
                       api._direct,method='POST',writing=True)
    check(dest)
    api.send('Style native PT','PUT','styles_batch_update',{'data':[{
        'ranges':[f'{ids[p]}!L{n}:L{n}'],'style':{'backColor':'#EBD5AE' if n%2 else '#DBC4A0',
        'font':{'bold':True},'hAlign':1,'vAlign':1}}]})


def result_styles(role,sid,n,cells,offset=0):
    def style(j,attrs):
        ref=column(j+offset)+str(n)
        return {'ranges':[f'{sid}!{ref}:{ref}'],'style':attrs}
    ss=role in (3,4)
    master=role in MASTERS
    if not master and not 2<=role<=15:
        return
    base=12 if master else 11 if ss else 9
    colors={'水':'#B4CEE6','油':'#EAC47F','酒':'#D8ACAD','未知':'#F1B077'}
    value=cells.get(base)
    if isinstance(value,str) and value in colors:
        yield style(base,dict(backColor=colors[value],font={'bold':True},hAlign=1,vAlign=1))
    first,last=(27,130) if master else (13,75) if ss else (14,76)
    refs=[f'{sid}!{column(j+offset)}{n}:{column(j+offset)}{n}' for j,v in cells.items()
          if first<=j<=last and type(v) in (int,float) and v>0]
    if refs:
        fmt=dict(font={'bold':True,'fontSize':'10pt/1.5'},hAlign=1,vAlign=1)
        if ss:
            fmt['formatter']='#,##0'
        for start in range(0,len(refs),40):
            yield {'ranges':refs[start:start+40],'style':fmt}


def write_changes(api,ids,changes,grid):
    ranges=[]
    styles=[]
    new_rows=defaultdict(int)
    for role,n,cells,flags in changes:
        if not cells and not flags:
            continue
        sid=ids[role]
        offset=int(len(flags)==4)
        if flags:
            require(grid[sid]['column_count']==131+offset,'Mismatch in mirror comparison columns')
        require(not any(isinstance(v,dict) and 'jump' in v for v in cells.values()),'Unresolved PT')
        if flags or role not in MASTERS:
            styles.extend(result_styles(role,sid,n,cells,offset))
        if offset:
            cells={j+int(j>=6):v for j,v in cells.items()}
        require(max(cells,default=0)<=grid[sid]['column_count'],'Mirror needs additional columns')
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
            if cells:
                d=column(14+offset)
                styles.append({'ranges':[f'{sid}!{d}{n}:{d}{n}'],'style':{'formatter':'yyyy-MM-dd'}})
                for j in range(16+offset,19+offset):
                    # The style endpoint rejects custom five-decimal formats (90204).
                    fmt={'hAlign':1,'vAlign':1,'font':{'bold':True}}
                    if j!=17+offset:
                        fmt['formatter']='#,##0.00'
                    styles.append({'ranges':[f'{sid}!{column(j)}{n}:{column(j)}{n}'],'style':fmt})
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
    from os import environ
    config=json.loads(environ['TOME_FEISHU_MIRROR'])
    from . import feishu_catalog as catalog
    catalog_config=environ.get('TOME_FEISHU_CATALOG')
    layout=catalog.Layout() if catalog_config else None
    records=read_book(source,layout)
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
    copies,missing=prepare_jumps(api,ids,changes,state,records,config['url'].split('?')[0])
    require(len(changes)<=400,'Review unusually large link repair')
    require(len(copies)<=100,'Review unusually large link repair')
    base=None
    if layout is not None:
        desired=catalog.projection(records,state,NAMES,layout)
        base=catalog.Catalogue(catalog.BaseClient(api,json.loads(catalog_config)),desired)
    for item in missing:
        print('No native PT source:',item)
    if apply:
        if base is not None:
            base.apply()
        if changes or copies:
            write_changes(api,ids,changes,grid)
            for source_cell,destination,pt in copies:
                copy_jump(api,ids,state,source_cell,destination,pt)
            grid.update({p['sheet_id']:p['grid_properties'] for p in api.sheets()})
            check_ids(state,False)
            verify=[]
            remaining,_=prepare_jumps(api,ids,verify,state,records,config['url'].split('?')[0])
            require(not verify and not remaining,'Unconfirmed PT links')
        if changes or not raw:
            chunks=pack(state)
            google.commit([update(i+5,17,[v]) for i,v in enumerate(chunks+['']*max(0,len(raw)-len(chunks)))])
            require(unpack([r[17] for r in google.read() if r[17]])==state,'Check baseline')
    return dict(PT=sum(1 for k in records if PT.fullmatch(k)),changedRows=len(changes),
                nativeLinksPlanned=len(copies),nativeLinksNeeded=len(missing),
                **(base.stats() if base is not None else {}))
