"""Chinese display vocabulary for the Feishu mirror. Never translate free-form inputs."""
from __future__ import annotations

import re

EFFECT_NAMES = dict(zip(
    (s.replace('_', ' ') for s in (
        'Healing Poison Frost Fire Strength Wild_Growth Mana Explosion Dexterity Swiftness '
        'Stone_Skin Sleep Poison_Protection Light Lightning Gluing Stench Slowness Slipperiness '
        'Fragrance Acid Charm Acid_Protection Frost_Protection Fire_Protection Lightning_Protection '
        'Rage Curse Magical_Vision Rejuvenation Fear Libido Invisibility Enlargement Hallucinations '
        'Shrinking Levitation Inspiration Anti_Magic Luck Necromancy').split()),
    ('治疗 中毒 冰霜 火 力量 疯长 法力 爆炸 灵巧 加速 石肤 睡眠 防毒 光 闪电 胶着 恶臭 减速 润滑 香气 '
     '酸 魅惑 防酸 防冻 防火 防电 狂怒 诅咒 透视 回春 恐忧 性欲 隐形 巨化 幻觉 缩小 悬浮 灵感 反魔法 幸运 死灵术').split(),
    strict=True,
))
PRODUCTS = {'Void Salt':'虚空盐', 'Moon Salt':'月盐', 'Sun Salt':'日盐', 'Life Salt':'生命盐',
            'Philo Stone':'贤者之石', 'Philo Salt':'贤者之盐'}
HEADERS = {
    'Ticket':'投稿编号', 'Review':'审核状态', 'Map':'基底', 'Plotter URL':'Plotter 链接', 'Date':'日期',
    'Quick pick':'快速选择', 'Find effect':'定位效果 / 撤回', 'Final':'最终等级', 'Recipe ID':'配方编号',
    'Effect / tier':'效果与等级', 'Legendary slot':'炼金机槽位', 'Label':'配方名称', 'Base':'基底',
    'Media':'视频', 'Amount':'材料数量', 'Type':'材料种类', 'Heat':'加热', 'Base use':'加基底',
    'Grind':'研磨', 'Salt':'用盐', 'Stir':'搅拌',
}
OPTIONS = {
    'Water':'水', 'Oil':'油', 'Wine':'酒', 'Pending':'待审核', 'Reviewing':'审核中',
    'Needs edits':'待修改', 'Accepted':'已接受', 'Rejected':'已拒绝',
    'Withdraw draft':'撤回草稿', 'Confirm withdrawal':'确认撤回',
    'Cold':'不加热', 'Whirl':'仅沿漩涡移动', 'Teleport':'仅传送', 'Dry':'不加基底',
    'Salt-only':'纯盐', 'Whole':'整株', 'Full':'全磨', 'Crack':'撞碎', 'Whole+':'整株或撞碎',
    'Crack & Full':'撞碎或全磨', 'Extreme':'两端研磨', 'Extreme+':'两端或撞碎', 'Wasteless':'搅拌到底',
    'Zero':'零材料', 'Mono':'仅一份', 'Lowlander':'单种', 'Highlander':'每种至多一份',
    'Crystals':'晶体', 'Card. herbs':'基础草药', 'Card. fungi':'基础菌菇', 'Cardinal':'基础材料',
    'Herbs':'草药', 'Fungi':'菌菇', 'Organic':'草药或菌菇', 'None':'无盐', 'Void':'虚空盐',
    'Moon':'月盐', 'Sun':'日盐', 'Life':'生命盐', 'Philo':'贤者之盐', 'Moon & Sun':'日月盐',
    **EFFECT_NAMES,
}
PRESETS = {f'{n} {tier}':f'{v} {tier}' for n,v in EFFECT_NAMES.items() for tier in ('I','II','III')}
PRESETS.update({f'{n}-{i}':f'{v}-{i}' for n,v in PRODUCTS.items() for i in range(1,13)})
REVERSE = {v:k for k,v in (OPTIONS | PRESETS).items()}
REVERSE.update({'仅绕涡':'Whirl', '不磨':'Whole', '不磨或撞碎':'Whole+', '两端':'Extreme',
                '每种限一':'Highlander', '待上传':'Ready to upload', '待审核':'Pending'})
REVERSE['草稿'] = ''
for _local, _key in [('魅力','Charm'),('滑润','Slipperiness'),('臭味','Stench'),('致幻','Hallucinations')]:
    REVERSE[_local] = _key
    for _tier in ('I', 'II', 'III'):
        REVERSE[_local + ' ' + _tier] = _key + ' ' + _tier
for _local, _key in [('虚无之盐','Void Salt'),('月之盐','Moon Salt'),('日之盐','Sun Salt'),('生命之盐','Life Salt')]:
    for _slot in range(1, 8):
        REVERSE[f'{_local}-{_slot}'] = f'{_key}-{_slot}'


def display(value):
    return PRESETS.get(value, OPTIONS.get(value, value))


def canonical(value):
    return REVERSE.get(value, value)


def header(value, original):
    return value in (original, HEADERS.get(original, original)) or (
        original == 'Find effect' and value == '定位 / 撤回') or (
        original == 'Review' and value == '提交确认')


def translate_results(expression):
    """Translate only quoted output literals, leaving references and criteria unchanged."""
    return re.sub(r'"([^"]*)"', lambda m: '"' + display(m[1]) + '"', expression)
