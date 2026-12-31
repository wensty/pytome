"""Chinese display copy for the Feishu mirror, independent of user and recipe data."""
from pathlib import Path
import re

from .build_mirror import (GUIDE_TITLES, M, MIRROR_TITLES, R, TABS, address,
                           cell_text, internal, put_text, read, relpath, xml)
from .feishu_labels import EFFECT_NAMES, HEADERS, PRODUCTS
from .feishu_pilot import column
from .feishu_trial import require

ELEMENTS = dict(zip('Air Magic Water Life Earth Death Fire Explosion Universal Salts'.split(),
                    '风 魔法 水 生命 土 死亡 火 爆炸 万向 盐类'.split(), strict=True))
LIBRARY = ['单效果配方','传奇配方','自定义配方']
RULES = ['常规','无盐','每种限一份']


def caption_links(sheet, labels, titles):
    """Only edit display text. A location on a relationship can be an external fragment."""
    cells = {c.get('r'): c for c in sheet.iter(M+'c') if c.get('r') in labels}
    changed = 0
    for link in sheet.iter(M+'hyperlink'):
        ref = link.get('ref')
        if ref not in labels or R+'id' in link.attrib:
            continue
        tab, sep, target = link.get('location', '').rpartition('!')
        if tab.startswith("'") and tab.endswith("'"):
            tab = tab[1:-1].replace("''", "'")
        require(sep and tab in titles and re.fullmatch(r'[A-Z]{1,3}[1-9]\d*', target),
                'Check internal navigation at '+ref)
        cell = cells.get(ref)
        require(cell is not None and cell.get('t') in ('s', 'inlineStr', 'str')
                and cell.find(M+'f') is None, 'Expected a text caption at '+ref)
        put_text(cell, labels[ref])
        if 'display' in link.attrib:
            link.set('display', labels[ref])
        changed += 1
    return changed


def prepare_navigation(parts):
    """Localize the mirror's static navigation before Feishu imports the XLSX."""
    book = 'xl/workbook.xml'
    paths = {r.get('Id'): internal(book, r.get('Target')) for r in read(parts, relpath(book))}
    tabs = {s.get('name'): paths[s.get(R+'id')] for s in read(parts, book).iter(M+'sheet')}
    titles = [MIRROR_TITLES[n] for n in TABS.values()] + list(GUIDE_TITLES)
    require(set(tabs) == set(titles), 'Unexpected mirror sheet list.')
    strings = list(read(parts, 'xl/sharedStrings.xml'))
    count = 0
    for i, title in enumerate(titles):
        path = tabs[title]
        sheet = read(parts, path)
        # The copy tables use a few counters and section headings to build their labels.
        end = 4 if 2 <= i <= 4 else 192
        values = {c.get('r'): cell_text(c, strings) for row in sheet.iter(M+'row')
                  if int(row.get('r')) <= end for c in row.findall(M+'c')}
        labels = translations(i, values)
        labels.update(subheadings(i, values))
        changed = caption_links(sheet, labels, tabs)
        if changed:
            parts[path] = xml(sheet)
            count += changed
    return count


def guide():
    lines = Path(__file__).with_name('feishu_guide_zh.txt').read_text('utf8').splitlines()
    require(len(lines)==128, 'Unexpected guide size.')
    result = {}
    for i,line in enumerate(lines,1):
        columns = 'ABF'
        if i in (20,25,32,44,53,66,71,80,87,93,99,109,118):
            columns = 'AF'
        elif i == 1:
            columns = 'AEF'
        elif i == 2:
            columns = 'ABCDEF'
        elif i <= 19:
            columns = 'ACF'
        elif i in (21,22,23,24,128):
            columns = 'ACE'
        result.update({c+str(i):v for c,v in zip(columns,line.split('|'),strict=True)})
    return result


def home():
    updates = dict(
        G1='全部配方表 ↓', A3='配方速查', C3='收录范围', E3='如何使用',
        A4='无盐单材料', C4='991 种组合', E4='选基底和效果，横向对比每种材料能达到的最高无盐等级。',
        A5='常规三级药剂', C5='41 种强效药剂', E5='按下方预设盐价折算，查找每种三级效果使用材料最少的配方。',
        A6='制盐 · 材料', C6='171 个药剂槽位', E6='比较五种盐的整批用量，按合并取整后的材料消耗优化。',
        A7='配方库', C7=LIBRARY[0], E7=LIBRARY[1], G7=LIBRARY[2],
        A8='社区工具', A9='材料价格', C9='效果兼容性', E9='商人库存', G9='顾客需求',
        A10='元素潜力', C10='商人需求', E10='炼金术士之路', G10='炼金指南',
        A11='社区致谢 ↓', A12='盐价与产率', C12='预设金币 / 粒', E12='预设材料当量 / 粒',
        G12='粒 / 份材料', H12='粒 / 片生命叶',
        A18='单瓶按预设盐价计算。右侧两列为批量产率。点盐名查看材料优化，点每片生命叶的产量查看金币优化。',
        G18='制盐 · 材料', H18='制盐 · 金币', A20='元素配色　·　万向材料和盐沿用羊皮纸底色',
        A23='配方库与参考资料', A24=LIBRARY[0], C24='社区原版', E24='单瓶预设盐价', G24='批量优化产率',
        A25=LIBRARY[1], C25=LIBRARY[2], E25='效果编辑', G25='炼金地图',
        A26='这里是飞书镜像。配方以最近一次导入为准，路线和视频会在外部网站打开。', G26='飞书投稿 · 试运行',
        A28='配方表　·　按目标和限制选择', G28='↑ 顶部', A29='用途', C29='常规', E29='无盐', G29='每种材料限一份',
        A30='三级药剂 / 材料', A31='三级药剂 / 金币', A32='炼金机 / 材料', A33='炼金机 / 金币',
        A34='其他配方表', C34='无盐单材料', E34='制盐 · 材料', G34='制盐 · 金币',
        C35='飞书投稿区正在试运行。服务在线时可辅助填表，测试记录暂不自动送审或入库。',
        A36='常规允许全部材料和盐。无盐禁用所有盐。每种限一份时，同一瓶内每种普通材料至多使用一份，盐不限。',
        A37='单瓶排名', C37='三级药剂和炼金机均以预设盐价逐瓶比较。炼金机合计含前置阶段，无盐部分合计跳过必须用盐的槽位。',
        A38='整批制盐', C38='两张制盐表分别优化材料和金币。上方先合并整批用量再取整，下方按每槽一瓶统计。',
        A40='社区致谢', G40='原版致谢 ↗',
        A41='感谢每一位探索、验证和分享配方的《药剂工艺》社区成员。',
        A42='本表由 MasterDisaster 制作，Jee 暂代维护。感谢官方 Discord 社区的 Orchid、Siro、extranji、Pingu、Ghastly、Kenzo248、AverageHuman、Aedvantadge、Chi Tenshi、MattTheDuck、NotNotPanda、sariaz、Artery、BouncyKnight、w 和 Piger。本版由社区成员 w 制作。',
        A44='材料价格　·　每份所需金币', G44='↑ 返回顶部', A67='万向材料')
    for r in (21,45):
        for i,v in enumerate(list(ELEMENTS.values())[:8],1):
            updates[column(i)+str(r)] = v
    for i,salt in enumerate(['虚空盐','月盐','日盐','生命盐','贤者之盐'],13):
        updates['B'+str(i)] = salt
    for c,rule in zip('CEG',RULES):
        for r in range(30,34):
            updates[c+str(r)] = rule + (' · 省材料' if r%2==0 else ' · 省金币')
    return updates


def submission():
    sub = dict(A1='‹ 主页',B1='配方投稿',C1='投稿指南 ›',D1='飞书镜像　·　试运行',F1='效果预览　·　每格一级',
               K1='路线',L1='路线与日期',N1='社区挑战　·　选填',A2='‹ 填写区',
               B2='先在 C 列选效果，再填写基底和用量。', L2='L 列贴路线，M 列填日期。请核对实测盐量。',
               N2='材料数量、种类和用盐自动计算。加热、加基底、研磨和搅拌可留空。',
               A3='材料名',B3='服务在线时可补全日期和路线用量。仅供试用，暂不自动入库。',
               F3='每枚图标代表一级。这里最多显示五级，完整等级保存在效果编辑页。',
               L3='首次粘贴只补空项。请按实际用量更正。', A4='跳转 ›',
               B4='D 列可补充 B 站视频或其他 Plotter 路线，每行一条。',L4='‹ 返回填写区',
               A5='投稿编号',B5='审核状态',C5='配方与效果',D5='补充链接',E5='基底',K5='查看路线',
               L5='Plotter 链接',M5='日期',BY1='万向材料',BY2='‹ 填写区',CA1='盐　·　粒',
               CD1='‹ 返回填写区',CG1='图标对照　·　请勿修改',
               CA2='请核对虚空盐、月盐、日盐的建议值。生命盐和贤者之盐需手填。五种盐都以粒为单位。')
    for k,v in zip(('D2','E2','F2','H2','D4','E4','F4','H4','J2','J4'), ELEMENTS.values()):
        sub[k] = v
    for i,v in enumerate(list(ELEMENTS.values())[:8]):
        sub[column(21+i*7)+'1'] = v+'　·　材料'
        sub[column(25+i*7)+'1'] = '‹ 返回填写区'
        sub[column(21+i*7)+'2'] = '每瓶用量按整份填写。展开第 3 行可查材料名。\n请按实际制作情况核对用量，点「返回填写区」回到配方左侧。'
    for i,v in enumerate('材料数量 材料种类 加热 加基底 研磨 用盐 搅拌'.split(),14):
        sub[column(i)+'3'] = sub[column(i)+'5'] = v
    for i,v in enumerate('自动 自动 选填 选填 选填 自动 选填'.split(),14):
        sub[column(i)+'4'] = v
    for i,v in enumerate('虚空盐 月盐 日盐 生命盐 贤者之盐 月盐 日盐 生命盐 贤者之盐'.split(),79):
        sub[column(i)+'5'] = v
    fx = dict(A1='‹ 返回投稿',C1='编辑指南 ›',D1='效果编辑',
              A2='B 列快速选择，C 列定位效果或撤回。下行 B 列可填自定义名称。',
              D2='预览前五级，保存全部等级',A3='上行填 1–3，填 0 移除，清空恢复预设。下行显示最终等级。',
              D3='前五级预览', A4='下行 B 列填名称会归入自定义配方。希望自动归类时请留空。',D4='每格代表一级',
              A5='投稿编号',B5='快速选择',C5='定位效果 / 撤回')
    for c,span in zip(['I','Q','Y','AG','AO'],['治疗至灵巧','加速至减速','狂怒至防毒','防电至反魔法','缩小至诅咒']):
        fx[c+'1'] = '效果等级　·　'+span
        fx[c+'2'] = '在上行填 1–3 级。填 0 可移除该效果，清空则恢复预设。\n切换预设时会保留手填等级。请核对下行结果，再回到投稿页查找自己的 FS 编号。'
    return sub, fx


def translations(i, original):
    if i==0:
        return home()
    if i==1:
        return guide()
    if i in (6,7):
        return submission()[i-6]
    return other_pages(i,original)


def library(i, original):
    n = i-2
    order = ['按效果和等级分组','按炼金机槽位分组','按入库顺序排列'][n]
    label = ['效果与等级','炼金机槽位','配方名称'][n]
    count = re.fullmatch(r'([0-9,]+) recipes?',original['L1'])
    require(count,'Unexpected library count.')
    result = dict(A1='‹ 配方目录',B1='配方库指南 ›',C1='核对',F1=LIBRARY[n],L1=count[1]+' 条配方',
                  P1='主页盐价 ›',S1='社区挑战',X1='挑战规则 ›', AA1='每瓶用量　·　58 种材料与 5 种盐',
                  AP1='‹ 返回配方编号',CL1='完整效果与等级', EA2='效果等级',
                  A2='紫色　基底、效果与用料相同\n绿色　普通材料与预测不同\n蓝色　盐量与预测不同',
                  C2='颜色说明 ›',F2='单效果',H2='传奇',J2='自定义',
                  L2='M 看路线，O 看 B 站视频。\n点击链接数量选择信源。\n勘误请在 A 列编号上评论。',
                  P2='成本按主页盐价折算。\n集中度反映用料是否集中。\n展开 S–Z 查看挑战。',
                  S2='材料数量、种类和用盐按实测用量判断。「–」表示不限。\n用料相同时，可对照加热、加基底、研磨和搅拌来区分做法。',
                  AA2='每格表示一瓶的用量。第 3 行列出名称，AA–CF 为普通材料。\n绿、蓝标记用于对比实测与路线，存在差异不一定有误。',
                  AQ2='盐以粒为单位。万向材料与盐沿用羊皮纸底色。\n展开 CL–DZ 可查看全部效果等级。',
                  A3=order+'。\n引用配方请用 PT 编号，\n排序后行号可能改变。',L3='配方详情',P3='单瓶指标',
                  S3='七项挑战的判断方法和示例见上方「挑战规则」。',
                  A4='配方编号',B4=label,L4='基底',N4='日期',O4='视频',P4='金币',Q4='材料当量',R4='集中度',
                  Z4='其他做法的挑战标记')
    for c,key in zip('STUVWXY',('Amount','Type','Heat','Base use','Grind','Salt','Stir')):
        result[c+'4'] = HEADERS[key]
    for x in range(90,131):
        c = column(x)+'3'
        if original.get(c) in EFFECT_NAMES:
            result[c] = EFFECT_NAMES[original[c]]
    return result


def salt(i,original):
    gold = i==10
    count = re.fullmatch(r'Batch inputs\s*·\s*(\d+) ingredients and (\d+) salts in use',original['M1'])
    require(count,'Check salt input count.')
    return dict(A1='‹ 主页',C1='制盐指南 ›',D1='批量制盐　·　'+('金币' if gold else '材料'),
                J1='全部效果',K1='金币最少' if gold else '材料最少',
                M1=f'整批用量　·　{count[1]} 种材料与 {count[2]} 种盐',
                A2='目标盐',B2='槽数',C2='每批产量（粒）',D2='材料原价' if gold else '普通材料份数',
                F2='总金币' if gold else '总材料当量', H2='粒 / 片生命叶' if gold else '粒 / 份材料',
                J2='每批耗盐量',K2='盐量平衡',
                A8='每片生命叶等值的产盐量。\n一片生命叶值 24 金币。' if gold else '每份材料产盐越多越好。\n已计入耗盐的材料当量。',
                C8='材料榜 ›' if gold else '金币榜 ›',
                D8='点上方盐名查看对应配方组。\n点阶段查看路线，点 PT 编号查看配方。',
                J8='每格代表一级。超过五级时，+N 表示未显示的等级数。',
                K8='下方每槽一瓶。\n展开 J 列查看全部效果。',
                M8='第 3–7 行按每槽五瓶统计。每种用量先合并，再乘 2.5 并向上取整。\n下方每组标题按每槽一瓶、批量取整前统计。两处产量均含三倍制盐加成。',
                A10='目标盐',B10='槽位',C10='阶段',J10='效果与等级',K10='基底',L10='配方编号')


def ranking(i):
    machine, gold = i>=17, i%2==0
    group = (i-(17 if machine else 11))//2
    rule = RULES[group]
    metric = '金币' if gold else '材料'
    basis = 'K 列金币成本' if gold else 'J 列材料当量'
    kind = '炼金机' if machine else '三级药剂'
    rule_text = ['所有普通材料和盐均可用。','不使用任何盐。','每瓶每种普通材料至多一份，盐不限。'][group]
    details = rule_text+'\n只比较单效果三级配方。'
    if machine:
        details = '按单瓶'+basis[3:]+'排名。\n'+('日盐 3、生命盐 2 必须用盐。' if group==1 else '不计批量折扣和合并取整。')
    return dict(A1='‹ 配方目录',B1=kind+'指南 ›',H1='详情',I1='　·　'.join((kind,rule,metric)),
                N1='每瓶用量　·　普通材料按份，盐按粒',BY1='‹ 返回左侧',
                A2='查材料榜 ›' if gold else '查金币榜 ›',
                B2=rule_text+('\n部分合计跳过不可行槽位。' if machine and group==1 else ''),
                H2='展开 M 列查看用量。\n合计含前置阶段。' if machine else '每格一级。展开 M 列查看用量。',
                I2='按主页预设盐价，选'+basis+'最低的配方。\n点击'+('槽位' if machine else '效果')+'看路线，点击 PT 编号看配方。\n'+('合计包含前置阶段。' if machine else '每行对应一种三级效果。'),
                N2='普通材料按份，盐按粒。\n整批制作请看右侧制盐表，\n合并后再取整。' if machine else '第 3 行列出名称。盐按粒计算。\n单种材料消耗越多，集中度越高。',
                V2=('制盐金币榜 ›' if gold else '制盐材料榜 ›') if machine else '查看集中度 ›',
                BY2='普通材料',A3=details,H3='完整效果',
                I3='盐价见主页第 13–17 行。成本相同时优先保留仍符合规则的上榜配方。右侧列出单瓶用量。',
                BY3='数值越大，用量越集中于少数材料。',A4='阶段与槽位' if machine else '效果',
                H4='效果与等级',I4='基底',J4='材料当量',K4='金币成本',L4='配方编号',M4='单瓶用料',BY4='集中度')


def other_pages(i,original):
    if 2<=i<=4:
        return library(i,original)
    if i==5:
        return dict(A1='‹ 主页',B1='信源索引',D1='单效果',E1='传奇',F1='自定义',
                    A2='每行列出一条配方的同类信源。点链接编号打开，向右滚动可看更多链接。\n点 PT 编号可返回配方库。', F2='索引指南 ›',
                    A3='仅列出同类链接至少有两条的记录。其他链接直接在配方库打开。\n若索引为空，仍可用 M 列查看路线、O 列查看视频。',
                    A4='配方编号',B4='配方',C4='基底',D4='类型',E4='链接 1',F4='链接 2')
    if i==8:
        result = dict(A1='‹ 主页',C1='矩阵指南 ›',F1='无盐单材料',
                      A2='先选上方的水、油或酒，再按效果找行。\n左侧图标数为该基底无盐可达的最高等级。',
                      F2='15 III 表示用 15 份材料取得三级效果。\n有链接时点数量看路线，点等级看配方。\n优先选等级最高的，其次选用量最少的。',
                      Q2='第 3 行列出材料名。\n空白表示暂无记录。\n只需取得目标效果。',
                      X2='对角色块表示材料和效果的元素相同，其他组合也可能可行。\n发现新组合可在空格上评论。已有配方的勘误请写在对应 PT 编号上。',
                      A3='991 种组合\n\n沿途其他效果可以不取。空白表示尚未收录。',A4='基底',B4='效果',C4='最高等级')
        for c,base in zip('ORU','水油酒'):
            result[c+'1'] = base+'　·　'+original[c+'1'].split()[-1]
        return result
    if i in (9,10):
        return salt(i,original)
    if 11<=i<=22:
        return ranking(i)
    if i==23:
        return dict(B4=LIBRARY[0],B5=LIBRARY[1],B6=LIBRARY[2],B7='无盐单材料',B8='三级药剂 / 炼金机',
                    B9='制盐材料榜 / 金币榜',B10='信源索引',B13='主页',B14='路线与视频',B15='使用指南',
                    C8='材料榜按材料当量排名，金币榜按金币排名。可选择常规、无盐或每种材料限一份。',
                    C14='路线在 Plotter 打开，中文镜像的视频栏仅显示哔哩哔哩链接。',
                    C15='飞书投稿处于试运行阶段，暂不自动入库。反馈请引用 PT 编号，行号会随排序变化。',
                    A16='感谢所有记录、试验与分享配方的社区成员。完整致谢见主页第 40 行。')
    if i==24:
        return dict(A1='效果对照',E1='材料与盐', D3='英文名称', G3='英文名称')
    raise ValueError('Unknown tab')


def subheadings(i, original):
    """Only subtotal and instruction cells below the frozen bands are eligible."""
    updates = {}
    if i in (9,10):
        for j, (row,name) in enumerate(zip((9,21,46,80,129),
                ('虚空盐','月盐','日盐','生命盐','贤者之盐'))):
            salt = original[f'A{row}'].splitlines()
            require(len(salt)==2 and re.fullmatch(r'[0-9,]+ grains',salt[1]), 'Unexpected yield heading.')
            amounts = re.fullmatch(r'(\d+) slots\s*·\s*(\d+) ingredients',original[f'D{row}'])
            require(amounts, 'Unexpected order heading.')
            for c,v in {'A':name+'\n'+salt[1].split()[0]+' 粒','C':'↑ 批量汇总',
                        'D':f'{amounts[1]} 槽　·　{amounts[2]} 份材料',
                        'J':'效果详情','K':'单次合计'}.items():
                updates[c+str(row)] = v
            if j:
                for c,v in {'A':'目标盐','B':'槽位','C':'阶段','J':'效果与等级','K':'基底','L':'配方编号'}.items():
                    updates[c+str(row+1)] = v
        updates.update(A190='↑ 返回制盐汇总',D190='沿途可能还有其他效果。请按槽位所需的等级取用，勘误请点击 PT 编号后在配方上评论。',
                       A191='批量优化产率',D191=('总成本包含生产所用盐的费用。每片生命叶产盐量等于整批产量乘以主页生命叶单价，再除以总金币。'
                       if i==10 else '总材料当量包含生产所用盐的消耗。整批产量除以总材料当量，即为每份材料的产盐量。'),
                       A192='返回主页')
        return updates
    if 11<=i<=16:
        totals = {'One of each strong potion':'每种三级药剂各一瓶','41 potions':'41 瓶',
                  'Total':'合计','Totals':'总计'}
        for key in ('A46','H46','I46','L46','M46'):
            s = original.get(key) or ''
            if s in totals:
                updates[key] = totals[s]
            elif n:=re.fullmatch(r'(\d+) inputs\s*·\s*Hover for full list',s):
                updates[key] = n[1]+' 种用料 · 见右侧'
        if (original.get('A47') or '').startswith('Compare with '):
            updates['A47'] = '对照'+RULES[(i-11)//2]+('材料榜 ›' if i%2==0 else '金币榜 ›')
        return updates
    if not 17<=i<=22:
        return {}
    labels = {'This stage only':'仅本阶段', 'Stage':'阶段', 'Total':'合计', '↑ Top':'↑ 顶部',
              'Partial':'部分合计','Impossible':'不可行','Salt needed':'必须用盐',
              'Machine total':'炼金机总计','Stone + Philosopher’s Salt':'贤者之石与贤者之盐',
              'One Philosopher’s Stone plus one Philosopher’s Salt order, including all prerequisites.':
              '一块贤者之石与一轮贤者之盐，含全部前置阶段。',
              'No single base can reach both required tiers without salt.':'无盐时，没有一种基底能同时达到所需的两个等级。'}
    stages = {'Nigredo':'黑化','Albedo':'白化','Citrinitas':'黄化','Rubedo':'红化',
              'Philosopher’s Stone':'贤者之石',"Philosopher's Salt":'贤者之盐', **PRODUCTS}
    for row in range(5,119):
        if original.get(f'I{row}') not in ('Total','Stage','Partial','Impossible'):
            continue
        for c in 'ABHILM':
            addr = c+str(row)
            s = original.get(addr)
            if not isinstance(s,str):
                continue
            if s in labels:
                updates[addr] = labels[s]
            elif n:=re.fullmatch(r'(\d+) slots\s*·\s*this stage',s):
                updates[addr] = n[1]+' 槽 · 本阶段'
            elif n:=re.fullmatch(r'(\d+) of (\d+) slots\s*·\s*partial',s):
                updates[addr] = f'可行 {n[1]} / {n[2]} 槽'
            elif n:=re.fullmatch(r'(\d+) inputs\s*·\s*Hover for full list',s):
                updates[addr] = n[1]+' 种用料 · 见右侧'
            elif s.endswith(' · Total') and s[:-8] in stages:
                updates[addr] = stages[s[:-8]]+' · 合计'
            elif s.startswith('Only possible slots are included.'):
                updates[addr] = '仅合计可行的槽位。请检查标出的不可行项。'
            elif n:=re.fullmatch(r'Includes (.+?)( and its prerequisites\.)?( Excludes the impossible slot\.)?',s):
                if n[1] in stages:
                    updates[addr] = '含'+stages[n[1]]+('与前置阶段' if n[2] else '')+('，跳过不可行槽位' if n[3] else '')
    return updates
