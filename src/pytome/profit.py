from ctypes import c_float
from enum import IntEnum
from math import floor

from .effects import Effects
from .ingredients import Ingredients, Salts
from .recipes import Recipe
from .requirements import ExtraEffects, Requirements, StrongRecipe, WeakRecipe


def _f32(value: float) -> float:
    """Keep Unity's single-precision rounding at transaction boundaries."""
    return c_float(value).value


HAGGLE_RATES = (0, 20, 30, 40, 45, 50)


def _haggle_floor(amount: float) -> int:
    """Snap a bonus less than 0.0001 below an integer to that integer."""
    whole = floor(amount)
    return whole + int(whole + 1 - amount < 0.0001)


def settle_deal(sales: float, purchases: float = 0, *, haggle: int = 0) -> int:
    """Signed gold for one trade. Levels 1–5 assume a perfect haggle, 0 skips it."""
    if not 0 <= haggle < len(HAGGLE_RATES):
        raise ValueError("Haggle level must be in [0, 5].")
    sales, purchases = _f32(sales), _f32(purchases)
    before = floor(_f32(sales - purchases))
    if not haggle:
        return before
    # Unity subtracts 1 from the stored multiplier. The achieved rate passes through decimal.
    rate = HAGGLE_RATES[haggle] / 100
    limit = _f32(_f32(1 + rate) - 1)
    achieved = min(1, _f32(_f32(rate) / limit))
    gross = _f32(abs(sales) + abs(purchases))
    maximum = _haggle_floor(_f32(gross * limit))
    return before + _haggle_floor(_f32(maximum * achieved))


class Difficulty(IntEnum):
    Explorer = 0
    Classic = 1
    Grandmaster = 2
    Suffering = 3


class ProfitStat:
    def __init__(
        self,
        difficulty=Difficulty.Explorer,
        *,
        popularity=0,
        trading=0,
        sell_potions_to_merchant=0,
        potion_promotion=0,
        great_potion_demand=0,
        customers_served=0,
        potions_sold_yesterday=None,
        talented_potion_seller=0,
    ) -> None:
        self.difficulty = difficulty
        assert 0 <= popularity
        self.popularity = popularity
        assert 0 <= trading <= 20
        self.trading = trading
        assert 0 <= sell_potions_to_merchant <= 2
        self.sell_potions_to_merchant = sell_potions_to_merchant
        assert 0 <= potion_promotion <= 5
        self.potion_promotion = potion_promotion
        assert 0 <= great_potion_demand <= 2
        self.great_potion_demand = great_potion_demand
        # Keep the original keyword for callers using older versions of pyTome.
        if potions_sold_yesterday is not None:
            customers_served = potions_sold_yesterday
        assert 0 <= customers_served
        self.customers_served = customers_served
        assert 0 <= talented_potion_seller
        self.talented_potion_seller = talented_potion_seller

    @classmethod
    def fully_talented_stat(
        cls, difficulty=Difficulty.Explorer, *, popularity=0, customers_served=0, potions_sold_yesterday=None, talented_potion_seller=0
    ) -> "ProfitStat":
        return cls(
            difficulty=difficulty,
            popularity=popularity,
            trading=20,
            sell_potions_to_merchant=2,
            potion_promotion=5,
            great_potion_demand=2,
            customers_served=customers_served,
            potions_sold_yesterday=potions_sold_yesterday,
            talented_potion_seller=talented_potion_seller,
        )

    @property
    def is_valid(self) -> bool:
        return (
            0 <= self.popularity
            and 0 <= self.trading <= 20
            and 0 <= self.sell_potions_to_merchant <= 2
            and 0 <= self.potion_promotion <= 5
            and 0 <= self.great_potion_demand <= 2
            and 0 <= self.customers_served
            and 0 <= self.talented_potion_seller
        )

    @property
    def potions_sold_yesterday(self) -> int:
        return self.customers_served

    @property
    def _mult_popularity(self) -> float:
        multiplier = 1.0
        for tier in (2, 5, 7, 10, 13, 15):
            if self.popularity >= tier:
                multiplier = _f32(multiplier + _f32(0.1))
        for _ in range(15, min(self.popularity, 15 + 999)):
            multiplier = _f32(multiplier + _f32(0.01))
        return multiplier

    @property
    def _greed(self) -> float:
        greed = _f32(4 - _f32(self.trading / 10))
        difficulty = _f32((1, 1, 0.4, 0.1)[self.difficulty])
        return _f32(greed / difficulty)

    @property
    def _sale_factor(self) -> float:
        return _f32(1 / self._greed)

    def material_cost(self, recipe: Recipe, *, bulk: int = 0, half_price: bool = False, haggle: int = 0) -> float:
        """Estimate one bottle's share of a separate ingredient purchase and crafted salts."""
        if not 0 <= bulk <= 7:
            raise ValueError("Bulk brewing level must be in [0, 7].")
        count = 5 if bulk else 1
        discount = (0, 20, 25, 30, 35, 40, 45, 50)[bulk]

        def used(units: int) -> int:
            amount = units * count
            return amount - (amount * discount + 49) // 100

        greed = self._greed
        cost = 0.0
        for ingredient in Ingredients:
            qty = used(recipe.ingredient_num_list[ingredient])
            if qty:
                price = _f32(_f32(ingredient.price / 4) * greed)
                cost = _f32(cost + _f32(price * qty))
        paid = -settle_deal(0, cost / 2 if half_price else cost, haggle=haggle)
        salts = sum(used(recipe.salt_grain_list[salt]) * round(salt.gold_per_grain, 2) for salt in Salts)
        return (paid + salts) / count

    def customer_offer(self, base: int, requests: float = 1.0) -> float:
        promotion = _f32(self._mult_popularity + _f32(self.potion_promotion / 20))
        seller = _f32(promotion + _f32(self.talented_potion_seller * _f32(0.01)))
        demand = _f32(_f32(self.great_potion_demand / 100) * self.potions_sold_yesterday)
        price = _f32(_f32(base * _f32(seller + demand)) * requests)
        if self.difficulty == Difficulty.Explorer:
            price *= 2
        return _f32(price * self._sale_factor)

    def merchant_offer(self, base: int) -> float:
        price = _f32(_f32(base * (1 + self.sell_potions_to_merchant / 4)) * _f32(0.2))
        return _f32(price * self._sale_factor)

    @property
    def mult_customers(self) -> float:
        return self.customer_offer(1)

    def mult_merchant(self) -> float:
        return self.merchant_offer(1)


def calculate_profit(
    recipe: Recipe, profit_stat: ProfitStat, *, required_effects: list[Effects] | None = None, requests: list[Requirements] | None = None
) -> float:
    """Return the unrounded unit offer. Use settle_deal on the complete trade."""
    base = recipe.base_price(required_effects)
    if required_effects is None:
        if requests is not None:
            raise ValueError("Merchants do not make extra requests.")
        return profit_stat.merchant_offer(base)
    if requests and len(requests) > 4:
        raise ValueError("Customers can only make up to 4 requests.")
    bonus = 1.0
    for request in requests or ():
        # Searches may accept a partially specified recipe. Sales always use the actual potion.
        if isinstance(request, (WeakRecipe, StrongRecipe, ExtraEffects)):
            request = type(request)(required_effects, exact=True)
        if request.is_satisfied(recipe):
            bonus = _f32(bonus * request.mult)
    return profit_stat.customer_offer(base, bonus)


if __name__ == "__main__":
    from .effects import PotionBases
    from .ingredients import NUMBER_OF_INGREDIENTS
    from .recipes import EffectTierList, IngredientNumList, SaltGrainList

    _recipe = Recipe(
        base=PotionBases.Water,
        effect_tier_list=EffectTierList.from_name(Curse=2, Rage=3),
        ingredient_num_list=IngredientNumList([0] * NUMBER_OF_INGREDIENTS),
        salt_grain_list=SaltGrainList([0, 0, 0, 0, 0]),
        hidden=False,
    )
    _profit_stat = ProfitStat(
        difficulty=Difficulty.Classic,
        popularity=24,
        trading=20,
        sell_potions_to_merchant=2,
        potion_promotion=5,
        great_potion_demand=1,
        potions_sold_yesterday=18,
        talented_potion_seller=84,
    )
    print(ProfitStat)
    print(_recipe.base_price([Effects.Curse, Effects.Rage]))
    print(_recipe.base_price())
    print(_profit_stat.mult_customers)
    print(_profit_stat.mult_merchant())
    print(calculate_profit(_recipe, _profit_stat, required_effects=[Effects.Curse, Effects.Rage]))
    print(calculate_profit(_recipe, _profit_stat))
