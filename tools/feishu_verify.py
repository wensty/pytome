"""Compare imported library rows to the exact local mirror without logging cell data."""
from collections import Counter
from datetime import date
import re
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

if __package__:
    from . import build_mirror as mirror
    from .feishu_labels import header
else:
    import build_mirror as mirror
    from feishu_labels import header

LIBRARIES = tuple(mirror.MIRROR_TITLES[k] for k in (17, 18, 19))
ZH_LIBRARIES = tuple(mirror.ZH_TITLES[t] for t in LIBRARIES)
COLUMNS = "ABLMNO"
HEADERS = {"A": "Recipe ID", "L": "Base", "M": "Plotter", "N": "Date", "O": "Media"}
CHUNK = 400
MAX_ROWS = 20000


class VerificationError(Exception):
    """Only use messages with trusted labels and coordinates."""


def snapshot(path):
    """Read only the three known libraries of a locally generated mirror."""
    try:
        parts = mirror.load(path)
        book = "xl/workbook.xml"
        rels = {r.get("Id"): mirror.internal(book, r.get("Target")) for r in mirror.read(parts, mirror.relpath(book))}
        sheets = {s.get("name"): rels[s.get(mirror.R + "id")]
                  for s in mirror.read(parts, book).iter(mirror.M + "sheet")}
        strings = mirror.read(parts, "xl/sharedStrings.xml")
        result, seen = {}, set()
        if not set(mirror.GUIDE_TITLES).issubset(sheets):
            raise VerificationError("Use a generated Feishu mirror, not the Google export.")
        for title in (ZH_LIBRARIES if set(ZH_LIBRARIES).issubset(sheets) else LIBRARIES):
            part = sheets[title]
            root = mirror.read(parts, part)
            targets = {r.get("Id"): r.get("Target") for r in mirror.read(parts, mirror.relpath(part))
                       if r.get("Type") == mirror.REL + "/hyperlink" and r.get("TargetMode") == "External"}
            links = {h.get("ref"): targets.get(h.get(mirror.R + "id")) for h in root.iter(mirror.M + "hyperlink")}
            rows = result[title] = {}
            for row in root.iter(mirror.M + "row"):
                n = int(row.get("r"))
                if n < 4:
                    continue
                cells = {c.get("r"): c for c in row.iter(mirror.M + "c")}
                values = {col: mirror.cell_text(cells.get(f"{col}{n}"), strings) for col in COLUMNS}
                if n == 4:
                    if any(not header(values[col], heading) for col, heading in HEADERS.items()):
                        raise VerificationError("Unexpected local library columns.")
                elif not any(values.values()):
                    continue
                else:
                    pt = values["A"]
                    if not re.fullmatch(r"PT-\d{5,10}", pt) or pt in seen or n > MAX_ROWS:
                        raise VerificationError("Check the PT identifiers in the local mirror.")
                    seen.add(pt)
                    for col in "MO":
                        url = links.get(f"{col}{n}")
                        if not url and values[col] not in ("", "—", "-"):
                            raise VerificationError(f"Expected a direct source in {title} {col}{n}. "
                                                    "This check does not support grouped sources yet.")
                        if url and col == "O" and not mirror.bilibili(url):
                            raise VerificationError("Use the Bilibili-only mirror as the reference.")
                        values[col] = url or ""
                rows[n] = values
            if 4 not in rows or len(rows) < 2:
                raise VerificationError("The reference has an empty library or missing header.")
        return result
    except (OSError, BadZipFile, ParseError, KeyError, ValueError, TypeError, AttributeError, IndexError):
        raise VerificationError("Cannot read the reference. Use the local mirror XLSX imported into Feishu.") from None


def content(value):
    """Keep rich-text link destinations distinct from their visible text."""
    if value is None:
        return "", []
    if isinstance(value, list):
        spans = [content(x) for x in value]
        return "".join(s for s, _ in spans), [u for _, urls in spans for u in urls]
    if isinstance(value, dict):
        url = value.get("link") or value.get("url")
        text = value.get("text", value.get("formula", ""))
        if isinstance(url, str) and url:
            return str(text), [url]
        if not text:
            return "?", []
        return content(text)
    s = str(value)
    # Accept literal links only. Do not evaluate formulas or follow any URLs.
    match = re.fullmatch(r'=?HYPERLINK\(\s*"(https?://[^"]+)"\s*[,;]\s*"([^"]*)"\s*\)', s, re.I)
    if match:
        return match[2], [match[1]]
    return s, [s] if s.startswith(("https://", "http://")) else []


def day(value):
    try:
        return float(value)
    except ValueError:
        try:
            return (date.fromisoformat(value) - date(1899, 12, 30)).days
        except ValueError:
            return value


def read_rows(token, page, request):
    sheet = page.get("sheet_id")
    height = (page.get("grid_properties") or {}).get("row_count")
    if (not isinstance(sheet, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", sheet)
            or type(height) is not int or not 4 <= height <= MAX_ROWS):
        raise VerificationError("Missing or unexpected library grid metadata.")
    revision = None
    for start in range(4, height + 1, CHUNK):
        end = min(height, start + CHUNK - 1)
        ranges = [f"{sheet}!{a}{start}:{b}{end}" for a, b in ("AB", "LO")]
        path = f"/sheets/v2/spreadsheets/{token}/values_batch_get?ranges=" + ",".join(ranges)
        data = request("Read library", path).get("data")
        if not isinstance(data, dict) or not isinstance(data.get("valueRanges"), list):
            raise VerificationError("Expected ranges in the Feishu response.")
        if revision is not None and data.get("revision") != revision:
            raise VerificationError("The sheet changed during verification. Run again after editing stops.")
        revision = data.get("revision")
        if len(data["valueRanges"]) != 2:
            raise VerificationError("Incomplete Feishu range response.")
        rows = {}
        for block, name, columns in zip(data["valueRanges"], ranges, ("AB", "LMNO")):
            if (not isinstance(block, dict) or block.get("range") != name
                    or block.get("majorDimension", "ROWS") != "ROWS" or "values" not in block):
                raise VerificationError("Unexpected Feishu range or orientation.")
            values = block["values"] if block["values"] is not None else []
            if not isinstance(values, list) or len(values) > end - start + 1:
                raise VerificationError("Unexpected row count in the Feishu response.")
            for n, row in enumerate(values, start):
                if row is None:
                    continue
                if not isinstance(row, list) or len(row) > len(columns):
                    raise VerificationError("Unexpected column count in the Feishu response.")
                rows.setdefault(n, {}).update(zip(columns, row))
        yield from rows.items()


def verify(reference, pages, token, request):
    counts, issues, examples = Counter(), Counter(), []
    for title in (ZH_LIBRARIES if set(reference)==set(ZH_LIBRARIES) else LIBRARIES):
        matches = [page for page in pages if isinstance(page, dict) and page.get("title") == title]
        if len(matches) != 1:
            raise VerificationError("Missing or ambiguous library tab: " + title)
        actual = dict(read_rows(token, matches[0], request))
        for n in sorted(reference[title].keys() | actual.keys()):
            expected, row = reference[title].get(n, {}), actual.get(n, {})
            match_id = n > 4 and bool(expected) and expected["A"] == content(row.get("A"))[0]
            if n > 4 and expected:
                counts["recipes"] += 1
                counts["matched"] += int(match_id)
            for col in COLUMNS:
                want = expected.get(col, "")
                text, urls = content(row.get(col))
                if n == 4:
                    issue = None if header(text, want) else "heading"
                elif col in "MO":
                    name = "Plotter" if col == "M" else "Bilibili"
                    counts[name] += int(bool(want))
                    if want and urls == [want] and match_id:
                        counts[name + "_matched"] += 1
                        continue
                    if not want and not urls and text in ("", "-", "—"):
                        continue
                    if want and not urls and text not in ("", "-", "—"):
                        issue = name + " URL unverified"
                    else:
                        issue = name + " different or missing"
                elif col == "N":
                    issue = "date" if day(want) != day(text) else None
                else:
                    issue = {"A": "PT", "B": "name", "L": "base"}[col] if want != text else None
                if issue:
                    issues[issue] += 1
                    if len(examples) < 6:
                        examples.append(f"{title}!{col}{n} ({issue})")
    return counts, issues, examples
