import pickle
import re
from hashlib import md5
from pathlib import Path

import openpyxl

from . import legendary as Legendary
from . import single_effect as SingleEffect
from .common import (
    ASSET_DATA_DIR,
    PlotterPayloadError,
    decode_plotter_data,
    effect_md5s,
    extract_plotter_encoded_segment_from_url,
    parse_potionous_plotter_decoded_text,
)
from .effects import NUMBER_OF_EFFECTS, Effects
from .recipes import (
    LOWLANDER_STATUS_RGB,
    NUMBER_OF_INGREDIENTS,
    NUMBER_OF_SALTS,
    Comment,
    CommentType,
    DullLowlanderCellStatus,
    DullLowlanderComment,
    IngredientNumList,
    Ingredients,
    LinkType,
    Potion,
    PotionBases,
    Recipe,
    RecipeLink,
    SaltGrainList,
    Salts,
)
from .tome_rules import title, withdrawn
from .utility import SheetImageLoader

# Numerical = Union[int, float]
_PLOTTER_BASE_BY_LC = {"water": PotionBases.Water, "oil": PotionBases.Oil, "wine": PotionBases.Wine}

# URL-safe base64 + optional padding / percent-encoding (plotter ?data= payload)
_PLOTTER_PAYLOAD_TEXT = re.compile(r"^[A-Za-z0-9_%+\.\?&=:-]+$")


def _plotter_link_from_cell(cell) -> str:
    """
    Prefer the worksheet hyperlink target; fall back to visible cell text.

    Salty Skirt column G often shows a plotter URL without a stored hyperlink, so
    ``cell.hyperlink`` is empty while ``cell.value`` holds the address.
    """
    hl = getattr(cell, "hyperlink", None)
    if hl is not None:
        target = (hl.target or "").strip()
        if target:
            return target
    raw = getattr(cell, "value", None)
    if raw is None:
        return ""
    s = str(raw).strip()
    if not s:
        return ""
    low = s.lower()
    if low.startswith(("http://", "https://")):
        return s
    if "potionous.app" in low:
        return s
    if "plotter" in low and "data=" in low:
        return s
    if len(s) >= 40 and _PLOTTER_PAYLOAD_TEXT.fullmatch(s):
        return s
    return ""


def _decode_potionous_plotter_url(plotter_link: str, *, row_context: str = "") -> tuple[PotionBases, str | None]:
    """Decode Potionous plotter URL to base + ``datasetId``. Returns ``(Unknown, None)`` on failure."""
    if not (plotter_link or "").strip():
        return PotionBases.Unknown, None
    segment = extract_plotter_encoded_segment_from_url(plotter_link)
    if not segment:
        return PotionBases.Unknown, None
    decoded = decode_plotter_data(segment)
    if not decoded:
        return PotionBases.Unknown, None
    try:
        base_lc, _dataset_id, _parsed = parse_potionous_plotter_decoded_text(decoded)
    except PlotterPayloadError as exc:
        suffix = f" [{row_context}]" if row_context else ""
        print(f"Plotter payload invalid{suffix}: {exc}")
        return PotionBases.Unknown, None
    return _PLOTTER_BASE_BY_LC[base_lc], _dataset_id


def to_int(x):
    if isinstance(x, int | float):
        return int(x)
    if isinstance(x, str) and x.isnumeric():
        return int(x)
    return 0


def _potion_from_effect_icon_row(image_loader: SheetImageLoader, row: int) -> Potion:
    col_letters = "ABCDE"
    effect_tiers = [0] * NUMBER_OF_EFFECTS
    for col in range(5):
        addr = f"{col_letters[col]}{row}"
        if image_loader.image_in(addr):
            effect_icon = image_loader.get(addr)
            effect_md5 = md5(pickle.dumps(effect_icon)).hexdigest()
            effect = effect_md5s[effect_md5]
            effect_tiers[effect] += 1
    return Potion(effect_tiers)


def _append_note_and_salt_comments(
    sheet,
    row: int,
    recipe: Recipe,
    comments: list[Comment],
    *,
    plotter_cell,
    note_col: int,
    salt_comment_cols: dict[int, CommentType],
) -> None:
    comment_plotter = plotter_cell.comment
    if comment_plotter is not None:
        comment_text = comment_plotter.text
        comment_author = comment_plotter.author if comment_plotter.author else "Anonymous"
        comments.append(Comment(recipe, CommentType.Plotter, comment_author, comment_text))

    note_cell = sheet.cell(row, note_col)
    recipe_note = note_cell.value
    if recipe_note:
        comments.append(Comment(recipe, CommentType.Note, "Anonymous", str(recipe_note)))

    recipe_note_comment = note_cell.comment
    if recipe_note_comment is not None:
        comment_text = recipe_note_comment.text
        comment_author = recipe_note_comment.author if recipe_note_comment.author != "None" else "Anonymous"
        comments.append(Comment(recipe, CommentType.NoteComment, comment_author, comment_text))

    recipe_note_link = note_cell.hyperlink
    if recipe_note_link:
        comments.append(Comment(recipe, CommentType.NoteLink, "Anonymous", recipe_note_link.target or ""))

    for col, comment_type in salt_comment_cols.items():
        salt_comment = sheet.cell(row, col).comment
        if salt_comment is None:
            continue
        comment_text = salt_comment.text
        comment_author = salt_comment.author if salt_comment.author != "None" else "Anonymous"
        comments.append(Comment(recipe, comment_type, comment_author, comment_text))


def read_tome_recipes(tome_path: str | Path | None = None):
    source_path = Path(tome_path) if tome_path is not None else ASSET_DATA_DIR / "tome.xlsx"
    tome = openpyxl.open(source_path, data_only=True)
    recipe_dump: set[Recipe] = set()
    comments: list[Comment] = []
    links: list[RecipeLink] = []

    ## Reading RecipeDump page
    tome_recipe_dump = tome["Recipe Dump"]
    recipe_dump_count = 0
    row = 2  # First meaningful row.
    while True:
        row += 1
        recipe_title = tome_recipe_dump.cell(row, 1).value
        if recipe_title is not None:
            recipe_title = title(str(recipe_title))
            legendary_pattern = re.compile(r"^([a-zA-Z]*) ([a-zA-Z]*)-(\d*)('?)$")
            single_effect_pattern = re.compile(r"^([a-zA-z]*) ?((?:[a-zA-z]*)?)('?)$")
            legendary_match = re.match(legendary_pattern, recipe_title)
            if legendary_match is not None:
                groups = legendary_match.groups()
                key = f"{groups[0]}{groups[1]}_{groups[2]}"
                # print(key)
                potion = Legendary.__dict__[key]
                # Only the explicit special marker denotes hidden recipes.
                hidden = bool(groups[3])
            else:
                single_effect_match = re.match(single_effect_pattern, recipe_title)
                if single_effect_match is not None:
                    groups = single_effect_match.groups()
                    key = "".join([groups[0], groups[1]])
                    tier = tome_recipe_dump.cell(row, 2).value
                    if isinstance(tier, int | float):
                        tier = int(tier)
                        if not 1 <= tier <= 3:
                            print(f"Unexpected tier {tier} for single effects found at row {row}.")
                            continue
                    else:
                        print(f"Tier for single effect potion is not a number at row {row}.")
                        continue
                    key = ["Weak", "", "Strong"][tier - 1] + key
                    potion = SingleEffect.__dict__[key]
                    # Only the explicit special marker denotes hidden recipes.
                    hidden = bool(groups[2])
                else:
                    # These recipes are temperarily removed because difficulty to makein real game.
                    print(f"Potion title matched neither legendary potions nor single effect potions at row {row}.")
                    continue
            base_title = tome_recipe_dump.cell(row, 3).value
            match base_title:
                case "Wa":
                    base = PotionBases.Water
                case "O":
                    base = PotionBases.Oil
                case "Wi":
                    base = PotionBases.Wine
                case _:
                    print(f"Unexpected baseTitle {base_title} assigned at row {row}.")
                    continue

            ingredient_num_list = IngredientNumList(to_int(tome_recipe_dump.cell(row, col).value) for col in range(20, 78))
            salt_grain_list = SaltGrainList(to_int(tome_recipe_dump.cell(row, col).value) for col in range(78, 83))
            if withdrawn(recipe_title, tome_recipe_dump.cell(row, 2).value, base_title,
                         (*ingredient_num_list, *salt_grain_list)):
                continue
            plotter_link = tome_recipe_dump.cell(row, 84).value
            plotter_link = str(plotter_link) if plotter_link else ""
            discord_link = tome_recipe_dump.cell(row, 17).hyperlink
            discord_link = discord_link.target or "" if discord_link else ""
            if hidden:
                print(f"Info: row {row} is a hidden recipe.")
            recipe = Recipe(
                base,
                potion,
                ingredient_num_list,
                salt_grain_list,
                hidden=hidden,
            )
            if recipe in recipe_dump:
                print(f"row {row} records an identical recipe recorded before.")
            else:
                recipe_dump.add(recipe)
                recipe_dump_count += 1
            if plotter_link:
                _, plotter_ds = _decode_potionous_plotter_url(plotter_link)
                links.append(RecipeLink(recipe, LinkType.Plotter, plotter_link, plotter_tool_dataset_id=plotter_ds))
            if discord_link:
                links.append(RecipeLink(recipe, LinkType.Discord, discord_link))
            # read comments. This page contains only plotter comments.
            comment = tome_recipe_dump.cell(row, 16).comment
            if comment is not None:
                comment_text = comment.text
                comment_author = comment.author if comment.author != "None" else "Anonymous"
                comment = Comment(recipe, CommentType.Plotter, comment_author, comment_text)
                comments.append(comment)
        else:
            # last recipe row.
            break
    print(f"Reading {recipe_dump_count} recipes from recipe dump page.")

    ### Reading SaltySkirt page.
    tome_salty_skirt = tome["Salty Skirt"]
    image_loader = SheetImageLoader(tome_salty_skirt)
    salty_skirt_count = 0
    salty_skirt_unknown_base = 0

    for row in range(10, 204):  # currently not collecting backups.
        if image_loader.image_in(f"A{row}"):  # recipe row.
            potion = _potion_from_effect_icon_row(image_loader, row)
            # We can not retrieve the base from the page itself.
            _ingredient_nums = [0] * NUMBER_OF_INGREDIENTS
            _ingredient_nums[Ingredients.PhantomSkirt] += to_int(tome_salty_skirt.cell(row, 16).value)
            _ingredient_nums[Ingredients.GraveTruffle] += to_int(tome_salty_skirt.cell(row, 17).value)
            _ingredient_nums[Ingredients.Watercap] += to_int(tome_salty_skirt.cell(row, 18).value)
            _ingredient_nums[Ingredients.Goldthorn] += to_int(tome_salty_skirt.cell(row, 19).value)
            _ingredient_nums[Ingredients.Boombloom] += to_int(tome_salty_skirt.cell(row, 20).value)
            _ingredient_nums[Ingredients.RainbowCap] += to_int(tome_salty_skirt.cell(row, 21).value)
            _ingredient_nums[Ingredients.FrostSapphire] += to_int(tome_salty_skirt.cell(row, 22).value)
            ingredient_num_list = IngredientNumList(_ingredient_nums)
            _salt_grains = [0] * NUMBER_OF_SALTS
            _salt_grains[Salts.Moon] += to_int(tome_salty_skirt.cell(row, 13).value)
            _salt_grains[Salts.Sun] += to_int(tome_salty_skirt.cell(row, 14).value)
            _salt_grains[Salts.Life] += to_int(tome_salty_skirt.cell(row, 15).value)
            salt_grain_list = SaltGrainList(_salt_grains)
            plotter_cell = tome_salty_skirt.cell(row, 7)
            plotter_link = _plotter_link_from_cell(plotter_cell)
            base, plotter_ds = _decode_potionous_plotter_url(plotter_link, row_context=f"Salty Skirt row {row}")
            recipe = Recipe(base, potion, ingredient_num_list, salt_grain_list, hidden=False)
            if recipe not in recipe_dump:
                recipe_dump.add(recipe)
                salty_skirt_count += 1
            if base == PotionBases.Unknown:
                salty_skirt_unknown_base += 1
            if plotter_link:
                links.append(RecipeLink(recipe, LinkType.Plotter, plotter_link, plotter_tool_dataset_id=plotter_ds))
            # read comments.
            comment_plotter = plotter_cell.comment
            if comment_plotter is not None:
                comment_text = comment_plotter.text
                comment_author = comment_plotter.author if comment_plotter.author else "Anonymous"
                comment = Comment(recipe, CommentType.Plotter, comment_author, comment_text)
                comments.append(comment)

            recipe_note = tome_salty_skirt.cell(row, 8).value
            if recipe_note:
                comment = Comment(recipe, CommentType.Note, "Anonymous", str(recipe_note))
                comments.append(comment)

            recipe_note_comment = tome_salty_skirt.cell(row, 8).comment
            if recipe_note_comment is not None:
                comment_text = recipe_note_comment.text
                comment_author = recipe_note_comment.author if recipe_note_comment.author != "None" else "Anonymous"
                comment = Comment(recipe, CommentType.NoteComment, comment_author, comment_text)
                comments.append(comment)

            recipe_note_link = tome_salty_skirt.cell(row, 8).hyperlink
            if recipe_note_link:
                comment = Comment(recipe, CommentType.NoteLink, "Anonymous", recipe_note_link.target or "")
                comments.append(comment)

            recipe_moon_salt_comment = tome_salty_skirt.cell(row, 13).comment
            if recipe_moon_salt_comment is not None:
                comment_text = recipe_moon_salt_comment.text
                comment_author = recipe_moon_salt_comment.author if recipe_moon_salt_comment.author != "None" else "Anonymous"
                comment = Comment(recipe, CommentType.MoonSalt, comment_author, comment_text)
                comments.append(comment)

            recipe_sun_salt_comment = tome_salty_skirt.cell(row, 14).comment
            if recipe_sun_salt_comment is not None:
                comment_text = recipe_sun_salt_comment.text
                comment_author = recipe_sun_salt_comment.author if recipe_sun_salt_comment.author != "None" else "Anonymous"
                comment = Comment(recipe, CommentType.SunSalt, comment_author, comment_text)
                comments.append(comment)

            recipe_other_comment = tome_salty_skirt.cell(row, 22).comment
            if recipe_other_comment is not None:
                comment_text = recipe_other_comment.text
                comment_author = recipe_other_comment.author if recipe_other_comment.author != "None" else "Anonymous"
                comment = Comment(recipe, CommentType.Other, comment_author, comment_text)
                comments.append(comment)
        else:
            continue
    print(f"Completed reading {salty_skirt_count} additional recipes from salty skirt page.")
    if salty_skirt_unknown_base:
        print(
            f"Note: {salty_skirt_unknown_base} Salty Skirt row(s) use Unknown base "
            "(column G had no usable plotter URL in the hyperlink or cell text, or decoding failed)."
        )

    ### Reading Salty X (manually gold-optimized legendary recipes).
    # Layout: A–E effect icons, G plotter (text/hyperlink may both be empty), H notes,
    # L/M/N Moon/Sun/Life salt, O–BT all 58 herbs, BU/BV Void/Philo salt.
    # Rows 204+ ("Backups") are skipped, matching Salty Skirt.
    salty_x_name = "Salty X (Gold cost, under test)"
    salty_x_count = 0
    salty_x_unknown_base = 0
    salty_x_missing_plotter = 0
    if salty_x_name not in tome.sheetnames:
        print(f"Sheet {salty_x_name!r} not found; skipping.")
    else:
        tome_salty_x = tome[salty_x_name]
        image_loader_x = SheetImageLoader(tome_salty_x)
        salty_x_salt_cols = {
            Salts.Moon: 12,
            Salts.Sun: 13,
            Salts.Life: 14,
            Salts.Void: 73,
            Salts.Philosopher: 74,
        }
        salty_x_salt_comment_types = {
            12: CommentType.MoonSalt,
            13: CommentType.SunSalt,
            14: CommentType.LifeSalt,
            73: CommentType.VoidSalt,
            74: CommentType.PhiloSalt,
        }
        for row in range(8, 204):
            if not image_loader_x.image_in(f"A{row}"):
                continue
            potion = _potion_from_effect_icon_row(image_loader_x, row)
            _ingredient_nums = [to_int(tome_salty_x.cell(row, 15 + idx).value) for idx in range(NUMBER_OF_INGREDIENTS)]
            ingredient_num_list = IngredientNumList(_ingredient_nums)
            _salt_grains = [0] * NUMBER_OF_SALTS
            for salt, col in salty_x_salt_cols.items():
                _salt_grains[int(salt)] += to_int(tome_salty_x.cell(row, col).value)
            salt_grain_list = SaltGrainList(_salt_grains)
            plotter_cell = tome_salty_x.cell(row, 7)
            plotter_link = _plotter_link_from_cell(plotter_cell)
            if not plotter_link:
                salty_x_missing_plotter += 1
            base, plotter_ds = _decode_potionous_plotter_url(plotter_link, row_context=f"Salty X row {row}")
            recipe = Recipe(base, potion, ingredient_num_list, salt_grain_list, hidden=False)
            if recipe not in recipe_dump:
                recipe_dump.add(recipe)
                salty_x_count += 1
            if base == PotionBases.Unknown:
                salty_x_unknown_base += 1
            if plotter_link:
                links.append(RecipeLink(recipe, LinkType.Plotter, plotter_link, plotter_tool_dataset_id=plotter_ds))
            _append_note_and_salt_comments(
                tome_salty_x,
                row,
                recipe,
                comments,
                plotter_cell=plotter_cell,
                note_col=8,
                salt_comment_cols=salty_x_salt_comment_types,
            )
        print(f"Completed reading {salty_x_count} additional recipes from salty X page.")
        if salty_x_missing_plotter:
            print(
                f"Note: {salty_x_missing_plotter} Salty X row(s) have no plotter text or hyperlink "
                "(still imported; base is Unknown unless a URL could be decoded)."
            )
        if salty_x_unknown_base:
            print(
                f"Note: {salty_x_unknown_base} Salty X row(s) use Unknown base "
                "(column G had no usable plotter URL in the hyperlink or cell text, or decoding failed)."
            )

    print(f"Read {len(comments)} comments in total.")
    print(f"Read {len(links)} links in total.")
    return recipe_dump, comments, links


def read_tome_dull_lowlander_comments(tome_path: str | Path | None = None):
    recipe_comments: list[Comment] = []
    dull_lowlander_comments: list[DullLowlanderComment] = []

    _bases = [PotionBases.Water, PotionBases.Oil, PotionBases.Wine]
    _row_starts = [4, 46, 68]
    _row_ends = [45, 67, 89]
    tome_path = tome_path if tome_path is not None else ASSET_DATA_DIR / "tome.xlsx"

    # find first sheet name that contains "Testing Dull Lowlander"
    sheet_name_regex_pattern = re.compile(r"Testing Dull Lowlander.*")
    ingredinent_num_regex_pattern = re.compile(r"^(\d*)(\**)$")
    tome = openpyxl.open(tome_path, data_only=True)
    sheet = None
    for sheet_name in tome.sheetnames:
        if sheet_name_regex_pattern.match(sheet_name):
            sheet = tome[sheet_name]
            break
    assert sheet is not None
    sheet_image_loader = SheetImageLoader(sheet)
    # iterating over all base-effect-ingredient combinations
    for base, row_start, row_end in zip(_bases, _row_starts, _row_ends):
        for row in range(row_start, row_end):
            assert sheet_image_loader.image_in(f"B{row}")
            effect_image = sheet_image_loader.get(f"B{row}")
            effect_md5 = md5(pickle.dumps(effect_image)).hexdigest()
            effect = Effects(effect_md5s[effect_md5])
            for col in range(5, 63):
                # read Comments
                ingredient = Ingredients(col - 5)
                comment = sheet.cell(row, col).comment
                if comment is not None:
                    comment_text = comment.text
                    comment_author = comment.author if comment.author != "None" else "Anonymous"
                    value = sheet.cell(row, col).value
                    if value is not None:
                        # if number of ingredients detected:
                        # the comment can be linked to a recipe.
                        match = ingredinent_num_regex_pattern.match(str(value))
                        if match is not None:
                            groups = match.groups()
                            ingredient_num = int(groups[0])
                            ingredient_num_stars = len(groups[1])
                            _dull_reachable_tier = effect.dull_reachable_tier(base)
                            # the stars means that the recipe reaches less than best dull reachable tier.
                            _potion = Potion.from_name(**{effect.name: _dull_reachable_tier if ingredient_num_stars == 0 else ingredient_num_stars})
                            _ingredient_nums = [0] * NUMBER_OF_INGREDIENTS
                            _ingredient_nums[ingredient] = ingredient_num
                            ingredient_num_list = IngredientNumList(_ingredient_nums)
                            _salt_grains = [0] * NUMBER_OF_SALTS
                            salt_grain_list = SaltGrainList(_salt_grains)
                            recipe = Recipe(base, _potion, ingredient_num_list, salt_grain_list)
                            recipe_comments.append(Comment(recipe, CommentType.Plotter, comment_author, comment_text))
                        # else: the value does not match the pattern.
                        # the comment is saved as a dull lowlander comment.
                        else:
                            dull_lowlander_comments.append(DullLowlanderComment(base, effect, ingredient, comment_author, comment_text))
                    # else: here has no value.
                    else:
                        dull_lowlander_comments.append(DullLowlanderComment(base, effect, ingredient, comment_author, comment_text))
    return recipe_comments, dull_lowlander_comments


def read_tome_dull_lowlander_statuses(tome_path: str | Path | None = None) -> list[DullLowlanderCellStatus]:
    statuses: list[DullLowlanderCellStatus] = []
    _bases = [PotionBases.Water, PotionBases.Oil, PotionBases.Wine]
    _row_starts = [4, 46, 68]
    _row_ends = [45, 67, 89]
    source_path = Path(tome_path) if tome_path is not None else ASSET_DATA_DIR / "tome.xlsx"

    sheet_name_regex_pattern = re.compile(r"Testing Dull Lowlander.*")
    tome = openpyxl.open(source_path, data_only=True)
    sheet = None
    for sheet_name in tome.sheetnames:
        if sheet_name_regex_pattern.match(sheet_name):
            sheet = tome[sheet_name]
            break
    assert sheet is not None
    sheet_image_loader = SheetImageLoader(sheet)

    for base, row_start, row_end in zip(_bases, _row_starts, _row_ends):
        for row in range(row_start, row_end):
            assert sheet_image_loader.image_in(f"B{row}")
            effect_image = sheet_image_loader.get(f"B{row}")
            effect_md5 = md5(pickle.dumps(effect_image)).hexdigest()
            effect = Effects(effect_md5s[effect_md5])
            for col in range(5, 63):
                ingredient = Ingredients(col - 5)
                cell = sheet.cell(row, col)
                color_rgb = None
                fill = cell.fill
                if fill is not None:
                    color_rgb = str(fill.fgColor.rgb)
                status = LOWLANDER_STATUS_RGB.get(color_rgb) if color_rgb else None
                statuses.append(DullLowlanderCellStatus(base, effect, ingredient, status))
    return statuses


if __name__ == "__main__":
    # recipe_dump, comment_dump, link_dump = read_tome_recipes()
    # print(recipe_dump.pop())
    # print(f"Read {len(recipe_dump)} recipes, {len(comment_dump)} comments and {len(link_dump)} links.")
    # print(comment_dump)
    # with open("recipe_dump.pkl", "wb") as f:
    #     pickle.dump(recipe_dump, f)
    # with open("comment_dump.pkl", "wb") as f:
    #     pickle.dump(comment_dump, f)
    # recipe_comments, dull_lowlander_comments = read_tome_dull_lowlander_comments()
    # print(recipe_comments)
    # print(dull_lowlander_comments)
    statuses = read_tome_dull_lowlander_statuses()
    print(statuses)
