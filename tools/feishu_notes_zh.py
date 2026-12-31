"""Translate known generated notes in a local Feishu workbook.

A user's recipe or matrix annotation can contain exactly the same words as
a generated caption. Check both the template and its place in the workbook.
"""
from . import build_mirror as x


HOME = {
    'Gold per grain used in the library and single-potion tables. Multiply by the grains used and add ingredient costs.':
        '配方库和单瓶榜用这个价格折算盐的成本。每种盐的粒数乘以对应单价，再加上普通材料的价格，就是单瓶金币成本。',
    'For each salt, multiply its grain count by this rate. Add the ordinary ingredient count to get the ingredient equivalent.':
        '每种盐的粒数乘以对应的折算率，再加上普通材料的总份数，就是材料当量。',
    'Salty Skirt calculates how many grains one ingredient buys after accounting for all salt used in production.':
        '「制盐·材料（盐裙）」会计入制盐过程中消耗的盐。这里显示整批制作时，每份材料当量能产多少粒盐。',
    'Salty X calculates yield per Lifeleaf’s worth of gold. Both yield columns report optimized batches. They do not set the preset rates.':
        '「制盐·金币（盐X）」按一片生命叶的价格折算产量。右侧两列展示整批优化后的产率，不会改变左侧的预设盐价。',
    'With edit access, choose New entry on Submission. Check the ticket before typing. Drafts are shared, so anyone with edit access can change or withdraw an open draft. Use a recipe’s PT ID in the library for comments about that recipe.':
        '本版只供预览。开放投稿后，请先核对 FS 编号。有编辑权限的人都能修改或撤回未锁定的草稿。讨论已收录的配方时，请在配方库对应的 PT 编号上评论。',
}
LIBRARY = {
    'Use the PT ID for references and recipe comments. Rows can move as recipes are grouped. Each filed ticket gets its own PT. Purple in C marks matching inputs for comparison.':
        '新配方会按组排列，行号可能变化。每条入库记录都有独立的 PT 编号。引用或评论请用该编号。',
    'Use the PT ID for references and recipe comments. New recipes follow filing order. Each filed ticket gets its own PT. Purple in C marks matching inputs for comparison.':
        '新配方按入库顺序追加。每条入库记录都有独立的 PT 编号。引用或评论请用该编号。',
    'Use this PT ID for references and recipe comments. New recipes are grouped automatically. Row numbers can change. A duplicate keeps its original ID and can add another method.':
        '新配方会按组排列，行号可能变化。每条入库记录都有独立的 PT 编号。引用或评论请用该编号。',
    'Use this PT ID for references and recipe comments. New recipes are appended here in filing order. A duplicate keeps its original ID and can add another method.':
        '新配方按入库顺序追加。每条入库记录都有独立的 PT 编号。引用或评论请用该编号。',
    'An exact single-effect match goes here unless the contributor supplied a custom name. Recipes are grouped by effect, highest tier first, then by base.':
        '这里收录没有自定义名称的单效果配方。按效果分组，等级从高到低，同等级再按基底排列。',
    'An exact match to a legendary potion slot goes here unless the contributor supplied a custom name. Within each slot, recipes are grouped by base.':
        '效果和等级与传奇药剂槽位完全相符、且没有自定义名称的配方收录在这里。同一槽位内按基底分组。',
    'A custom name or an effect combination without a matching preset brings a new recipe here. The complete effect tiers still count in rankings and batch calculations.':
        '这里收录自定义名称或无法匹配预设的配方。排名和批量计算仍会使用完整的效果与等级。',
    'Same base, effect tiers, ingredients and salts as another PT. Compare the adjacent methods and sources. This marker does not indicate an error. Comment on the PT ID to share evidence.':
        '紫色表示另一条配方的基底、效果等级、材料和盐用量都相同。相邻配方的做法或信源可能不同。如有实测结果，请在 PT 编号上留言。',
    'Ordinary ingredients differ from the Plotter route in kind or quantity. The recipe may use a deliberate adjustment. This marker does not indicate an error. Comment on the PT ID to share evidence.':
        '绿色表示普通材料的种类或份数与 Plotter 路线有差异。作者可能有意调整过用量。标记仅供核对，实测结果可留在 PT 编号上。',
    'Void, Moon or Sun Salt differs from the Plotter route. Calculations use recorded amounts. Life and Philosopher’s Salt are not compared. This marker does not indicate an error. Comment on the PT ID to share evidence.':
        '蓝色表示虚无之盐、月之盐或日之盐的记录与 Plotter 预测有差异。计算以表中用量为准。生命之盐和贤者之盐不参与比较。标记仅供核对。',
    'Earliest known recipe date. New recipes use the date entered on Submission. Blank means unknown.':
        '旧配方取已知的最早日期。新配方沿用投稿时填写的日期。空白表示日期未知。',
    'Ingredient stress is the square root of the sum of squared ordinary ingredient quantities. It rises when a recipe uses many units of the same ingredient. Salt is excluded.':
        '将每种普通材料的份数分别平方，求和后开平方。总份数相同时，用料越集中，数值越大。盐不计入。',
    'Count ordinary ingredients only. Mono means exactly one unit. Zero uses no ordinary ingredients and requires Philosopher’s Salt. Both meet Highlander (at most one of each kind) and Lowlander (at most one kind). A dash allows any quantity.':
        '只统计普通材料。「每种限一」为每种至多一份，「单种」为至多一种。「仅一份」和「零材料」都满足这两项。零材料配方需要贤者之盐。「–」表示不限。',
    'Card. herbs and Card. fungi are the herbs and fungi among the eight cardinal ingredients. Organic allows herbs and fungi together. Crystals excludes both. Salt-only means no ordinary ingredients. A dash permits all types.':
        '八种基础材料可分为基础草药和基础菌菇。「草药或菌菇」允许混用两类，不能用晶体。「晶体」只允许晶体。「纯盐」不用普通材料。「–」表示不限。',
    'Whirl allows heating only to move along a whirlpool. Teleport allows heating only to teleport. Cold uses neither and meets both limits. A dash allows both uses.':
        '「仅绕涡」只允许为沿漩涡移动而加热。「仅传送」只允许为传送而加热。「不加热」同时满足这两项。「–」表示不限。',
    'Dry means no extra base was poured after the map was chosen. A dash permits pouring more base.':
        '「不加基底」指选定地图后不再倒入基底。起始选择的水、油或酒不算额外添加。「–」表示不限。',
    'Whole means unground. Full means fully ground. Crack means the ingredient’s own wall-crack limit, usually very low. Extreme allows Whole or Full. A plus sign also allows Crack. Crack & Full permits either of those two levels per portion. Salt-only has nothing to grind. A dash allows any level.':
        '每份材料单独判断。「两端」可选不磨或全磨。「撞碎」指撞墙能达到的研磨上限，因材料而异。「两端或撞碎」可选这三档。「撞碎或全磨」只能二选一。纯盐无需研磨。「–」表示不限。',
    'None means no salt and qualifies for every salt limit. Void, Moon, Sun, Life and Philo each allow only that salt. Philo stands for Philosopher’s Salt. Moon & Sun allows either or both. A dash allows any mix.':
        '单个盐名表示只允许该盐。「日月盐」允许日之盐、月之盐或两者混用。无盐配方满足所有限盐条件。「–」允许任意组合。',
    'Wasteless means finishing the path before using the bellows. A dash leaves stirring unrestricted. Legacy A preserves an older entry whose meaning is unconfirmed.':
        '「搅拌到底」要求在使用风箱前走完当前路径。「–」表示不限。「旧标 A」沿用旧记录，具体含义尚未确认。',
    'Additional recorded challenge combinations, if any.':
        '预留给同一配方的其他做法。每行记录一组完整的挑战标记。空白表示没有额外记录。',
    'Use the + above this column to show all 41 effect tiers. The icons on the left show the main effects.':
        '点本列上方的「＋」展开 41 种效果的等级。左侧图标用于快速查看主要效果。',
}
MATRIX = {
    'Comment on a grid cell to discuss that base, effect and ingredient. To discuss a specific recipe, follow the tier link and comment on its PT ID. A better route can replace the displayed result.':
        '讨论基底、效果和材料的组合时，可在交叉格上留言。讨论具体做法时，点等级链接到配方库，在 PT 编号上留言。以后格内可能改为显示更优配方。',
    'Compare one ingredient at a time. For example, 12 II means 12 units reach tier II. Only the target effect matters. You can skip other effects along the route. A blank cell means no route is on file.':
        '每列对应一种材料。12 II 表示用 12 份可达到二级。只看目标效果，沿途的其他效果可跳过。空白表示尚未收录路线。',
}
BATCH = {
    'Higher is better. This is the number of grains per ingredient equivalent. The solver balances salt inputs across orders independently of the Home presets.':
        '每份材料当量能产出的盐粒数，越高越好。计算时会平衡各批次的用盐，不使用主页的预设盐价。',
    'Higher is better. This is the number of grains per Lifeleaf’s worth of gold. The solver balances salt inputs across orders independently of the Home presets.':
        '每片生命叶等值的金币能产出的盐粒数，越高越好。计算时会平衡各批次的用盐，不使用主页的预设盐价。',
    'The batch calculation includes the salt needed to produce its own inputs. A newly filed route can change several orders.':
        '整批计算也包括生产所需盐料时消耗的盐。新增一条路线可能同时改变几种盐的用料。',
    'Select a salt to jump to its order. The summary shows rounded amounts for the entire batch. The slot rows below show one potion each.':
        '点击盐名跳到对应的配方组。上方汇总按整批用量取整，下方每个槽位按制作一瓶统计。',
    'Required · Rejuvenation III': '槽位要求回春 III。',
}
RANK = {
    'Open the PT ID to see the recipe and its methods. Comment there about a specific route. A new recipe can take this place after review.':
        '点 PT 编号查看配方和做法。讨论路线请在编号上留言。其他配方通过审核后可能替换当前结果。',
    'Select the PT ID to open the library. Comment on that ID to discuss this recipe even if another route later wins the slot.':
        '点 PT 编号进入配方库。在编号上留言，即使本槽位更换了优选路线，评论也仍对应原配方。',
    'Square root of the sum of squared ingredient counts. Salts are excluded. The total uses the combined quantities for all 41 potions.':
        '普通材料的份数分别平方，求和后开平方。合计先汇总 41 瓶药剂中每种材料的用量，再计算集中度。盐不计入。',
    'Square root of the sum of squared ingredient quantities.':
        '将每种普通材料的份数分别平方，求和后开平方。盐不计入。',
    'For a full batch, Salty Skirt minimizes ingredient use after pooling and rounding. The batch calculation also covers the cost of producing the salt it consumes.':
        '制作整批时，请看「制盐·材料（盐裙）」。它会合并同种材料的用量再取整，计入制盐本身的消耗，选出最省材料的组合。',
    'For a full batch, Salty X minimizes gold after pooling and rounding. The batch calculation also covers the cost of producing the salt it consumes.':
        '制作整批时，请看「制盐·金币（盐X）」。它会合并同种材料的用量再取整，计入制盐本身的消耗，选出最省金币的组合。',
    'The stage row sums its own potions. Total also includes prerequisites. The final line combines the Philosopher’s Stone and Philosopher’s Salt orders, including prerequisites. The amounts are for individual brews.':
        '阶段行只统计本阶段的药剂，合计行包含前置阶段。末行汇总贤者之石和贤者之盐及其前置用量。各槽位按一瓶计算。',
    'The stage row sums its own potions. Total also includes prerequisites. Sun Salt slot 3 and Life Salt slot 2 are impossible without salt. Partial totals skip those slots. The amounts are for individual brews.':
        '阶段行只统计本阶段的药剂，合计行包含前置阶段。日之盐第 3 槽与生命之盐第 2 槽无法无盐制作，部分合计跳过这两槽。各槽位按一瓶计算。',
    'No single base can reach both required tiers without salt.':
        '在不用盐的条件下，没有一种基底能同时达到要求的两个效果等级。',
}


def _ranking_notes():
    for gold in (False, True):
        metric = 'gold cost' if gold else 'ingredient equivalent'
        target = '金币成本' if gold else '材料当量'
        for dull in (False, True):
            only = 'Only salt-free routes qualify.' if dull else (
                'Gold includes ingredient prices and salt at the Home rates.' if gold else
                'Add ordinary ingredient units and salt converted at the Home rates.')
            rate = 'No salt costs enter this table.' if dull else (
                'Home supplies ingredient prices and gold per grain.' if gold else
                'Home supplies the ingredient equivalent per grain.')
            cost = '只比较无盐路线。' if dull else (
                '材料和盐按主页单价计入成本。' if gold else
                '普通材料按份计算，盐按主页预设值折算。')
            tie = '按未取整的数值比较，完全相同时优先保留当前配方。'
            yield (f'The lowest {metric} for the exact effect and tier wins. {only} The comparison uses unrounded values. Exact ties favor a current winner.',
                   f'效果和等级相同时，选{target}最低的配方。{cost}{tie}')
            yield (f'Rank each slot by the lowest unrounded {metric} for its exact effect tiers. Exact ties favor a current winner. {rate}',
                   f'逐槽核对完整效果和等级，选{target}最低的配方。{cost}{tie}')


RANK.update(_ranking_notes())


def translate(index, ref, text, items):
    col, row = x.address(ref)
    if index == 0:
        return HOME.get(text, text)
    if index in (2, 3, 4) and row <= 4:
        return LIBRARY.get(text, text)
    if index == 8 and ref in ('B4', 'C4'):
        return MATRIX.get(text, text)
    if index in (9, 10) and (row == 2 or col == 3):
        return BATCH.get(text, text)
    if 11 <= index <= 22:
        if row <= 4 or col == 9:
            return RANK.get(text, text)
        if col == 13 and ' × ' in text:
            # A list generated from the recipe rows. Do not alter mixed prose.
            portions = [s.partition(' × ') for s in text.split('  ·  ')]
            if all(name in items and sep and count.isdecimal() for name, sep, count in portions):
                return '  ·  '.join(items[name] + sep + count for name, sep, count in portions)
    return text


def localize(parts, path, index, items):
    """Leave authors, anchors, legacy VML and any non-template markup intact."""
    rels = x.relpath(path)
    if rels not in parts:
        return 0
    changes = 0
    for rel in x.read(parts, rels):
        if not rel.get('Type').endswith('/comments'):
            continue
        name = x.internal(path, rel.get('Target'))
        root = x.read(parts, name)
        changed = 0
        for comment in root.iter(x.M + 'comment'):
            body = comment.find(x.M + 'text')
            if body is None or len(body) != 1 or body[0].tag != x.M + 't':
                continue
            original = body[0].text or ''
            translated = translate(index, comment.get('ref'), original, items)
            if original != translated:
                body[0].text = translated
                changed += 1
        if changed:
            parts[name] = x.xml(root)
        changes += changed
    return changes
