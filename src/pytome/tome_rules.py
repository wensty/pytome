"""Source conventions shared by V3.1 import and the workbook publisher."""

from .ingredients import NUMBER_OF_INGREDIENTS, NUMBER_OF_SALTS, Ingredients, Salts

ALIASES = {"Rejuvination": "Rejuvenation", "Stentch": "Stench", "Slow": "Slowness"}


def title(text: str) -> str:
    """Correct the effect, keeping the trailing suppression mark."""
    name = text.strip()
    hidden = name.endswith(("'", "’"))
    if hidden:
        name = name[:-1].rstrip()
    return ALIASES.get(name, name) + ("'" if hidden else "")


def withdrawn(name, tier, base, amounts):
    """Only the disputed water Slowness III route, not its 425-grain variant."""
    return (
        title(name).removesuffix("'") == "Slowness" and tier == 3 and base == "Wa"
        and len(amounts) == NUMBER_OF_INGREDIENTS + NUMBER_OF_SALTS
        and amounts[Ingredients.PhantomSkirt] == 1
        and amounts[NUMBER_OF_INGREDIENTS + Salts.Sun] == 424
        and sum(v != 0 for v in amounts) == 2
    )
