"""Store the mirror icon key as Excel Place in Cell images (XLRICHVALUE).

Drawing anchors from the existing exporter identify the icon, not the column
number. Different worksheets use different effect orders. Never touch the VML
drawings used by the source notes.
"""
from xml.etree import ElementTree as ET

from . import build_mirror as x
from .feishu_pilot import column

RD = "{http://schemas.microsoft.com/office/spreadsheetml/2017/richdata}"
RD2 = "{http://schemas.microsoft.com/office/spreadsheetml/2017/richdata2}"
RV = "{http://schemas.microsoft.com/office/spreadsheetml/2022/richvaluerel}"
OFFICE = "http://schemas.microsoft.com/office/"
RICH_RELS = OFFICE + "2017/06/relationships/"
META = "xl/metadata.xml"
VALUES = "xl/richData/rdrichvalue.xml"
STRUCT = "xl/richData/rdrichvaluestructure.xml"
TYPES = "xl/richData/rdRichValueTypes.xml"
LINKS = "xl/richData/richValueRel.xml"
ICONS = tuple(f"{kind}{n:02d}" for kind, count in (("E", 41), ("I", 63))
              for n in range(1, count+1))


def source(key, absolute=False):
    if key not in ICONS:
        raise ValueError("Unknown icon")
    col = "B" if key[0] == "E" else "F"
    n = 3 + int(key[1:])
    return f"${col}${n}" if absolute else f"{col}{n}"


def embed(parts):
    """valueMetadata is one-based. Rich value, image and structure indices start at zero."""
    if META in parts or any(p.startswith("xl/richData/") for p in parts):
        raise ValueError("Existing cell metadata requires merging")
    book = x.read(parts, "xl/_rels/workbook.xml.rels")
    types = x.read(parts, "[Content_Types].xml")
    meta = ET.Element(x.M+"metadata")
    mdtypes = ET.SubElement(meta, x.M+"metadataTypes", count="1")
    flags = "copy pasteAll pasteValues merge splitFirst rowColShift clearFormats clearComments assign coerce"
    ET.SubElement(mdtypes, x.M+"metadataType", name="XLRICHVALUE", minSupportedVersion="120000",
                  **dict.fromkeys(flags.split(),"1"))
    count = str(len(ICONS))
    future = ET.SubElement(meta, x.M+"futureMetadata", name="XLRICHVALUE", count=count)
    metadata = ET.SubElement(meta, x.M+"valueMetadata", count=count)
    schema = ET.Element(RD+"rvStructures", count="1")
    local = ET.SubElement(schema, RD+"s", t="_localImage")
    for key in ("_rvRel:LocalImageIdentifier","CalcOrigin"):
        ET.SubElement(local, RD+"k", n=key, t="i")
    values = ET.Element(RD+"rvData", count=count)
    links = ET.Element(RV+"richValueRels")
    files = ET.Element(x.PK+"Relationships")
    for i, key in enumerate(ICONS):
        if not parts["xl/media/"+key+".png"].startswith(b"\x89PNG"):
            raise ValueError("Unexpected image format")
        block = ET.SubElement(future, x.M+"bk")
        ext = ET.SubElement(ET.SubElement(block,x.M+"extLst"),x.M+"ext",
                            uri="{3e2802c4-a4d2-4d8b-9148-e3be6c30e623}")
        ET.SubElement(ext, RD+"rvb", i=str(i))
        ET.SubElement(ET.SubElement(metadata,x.M+"bk"), x.M+"rc", t="1", v=str(i))
        rv = ET.SubElement(values, RD+"rv", s="0")
        ET.SubElement(rv, RD+"v").text = str(i)
        ET.SubElement(rv, RD+"v").text = "5"  # locally embedded
        rid = f"rId{i+1}"
        ET.SubElement(links, RV+"rel", {x.R+"id":rid})
        ET.SubElement(files, x.PK+"Relationship", Id=rid, Type=x.REL+"/image",
                      Target="../media/"+key+".png")
    parts[x.relpath(LINKS)] = x.xml(files)
    info = ET.Element(RD2+"rvTypesInfo")
    rules = ET.SubElement(ET.SubElement(info,RD2+"global"),RD2+"keyFlags")
    for name in ("_Self","_DisplayString","_Flags","_Format","_SubLabel","_Attribution",
                 "_Icon","_Display","_CanonicalPropertyNames","_ClassificationId"):
        key = ET.SubElement(rules,RD2+"key", name=name)
        if name == "_Self":
            ET.SubElement(key,RD2+"flag", name="ExcludeFromFile", value="1")
        ET.SubElement(key,RD2+"flag", name="ExcludeFromCalcComparison", value="1")
    for path, root, relation in (
        (META, meta, x.REL+"/sheetMetadata"),
        (LINKS, links, OFFICE+"2022/10/relationships/richValueRel"),
        (VALUES, values, RICH_RELS+"rdRichValue"),
        (STRUCT, schema, RICH_RELS+"rdRichValueStructure"),
        (TYPES, info, RICH_RELS+"rdRichValueTypes"),
    ):
        kind = relation.rsplit("/",1)[-1]
        ctype = ("openxmlformats-officedocument.spreadsheetml.sheetMetadata" if path == META
                 else "ms-excel."+kind.lower())
        ET.SubElement(book, x.PK+"Relationship", Id="mirror_"+kind, Type=relation, Target=path[3:])
        ET.SubElement(types, x.CT+"Override", PartName="/"+path, ContentType="application/vnd."+ctype+"+xml")
        parts[path] = x.xml(root)
    types[:] = [c for c in types if c.get("PartName","").lstrip("/") in parts or not c.get("PartName")]
    parts["xl/_rels/workbook.xml.rels"] = x.xml(book)
    parts["[Content_Types].xml"] = x.xml(types)


def convert(parts, path, sheet, cells, *, catalogue=False):
    """Replace the known anchor set with 104 source values and direct cell references."""
    node = sheet.find(x.M+"drawing")
    if node is None:
        return 0
    rels = x.read(parts, x.relpath(path))
    rel, = [r for r in rels if r.get("Id") == node.get(x.R+"id") and r.get("Type") == x.REL+"/drawing"]
    draw = x.internal(path,rel.get("Target"))
    pictures = x.read(parts,draw)
    targets = {r.get("Id"):x.internal(draw,r.get("Target")) for r in x.read(parts,x.relpath(draw))} if len(pictures) else {}
    used = set()
    for picture in pictures:
        start = picture.find(x.XD+"from")
        ref = column(1+int(start.findtext(x.XD+"col"))) + str(1+int(start.findtext(x.XD+"row")))
        rid = picture.find(".//"+x.A+"blip").get(x.R+"embed")
        key = rid[1:]
        if (key not in ICONS or targets[rid] != "xl/media/"+key+".png"
                or ref in used or ref not in cells or len(cells[ref])):
            raise ValueError("Unexpected or occupied picture anchor "+ref)
        used.add(ref)
        cell = cells[ref]
        if catalogue:
            if ref != source(key):
                raise ValueError("Unexpected icon order")
            # Excel uses the error sentinel for old clients that cannot render rich values.
            cell.attrib.update(t="e", vm=str(ICONS.index(key)+1))
            ET.SubElement(cell,x.M+"v").text = "#VALUE!"
        else:
            cell.attrib.pop("t",None)
            ET.SubElement(cell,x.M+"f").text = f"'{x.GUIDE_TITLES[1]}'!{source(key,True)}"
    if catalogue and len(used) != len(ICONS):
        raise ValueError("Incomplete icon catalogue")
    sheet.remove(node)
    rels.remove(rel)
    if len(rels):
        parts[x.relpath(path)] = x.xml(rels)
    else:
        del parts[x.relpath(path)]
    del parts[draw]
    parts.pop(x.relpath(draw),None)
    return len(used)
