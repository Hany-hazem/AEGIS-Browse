"""Builds the hackathon proposal as a Word file from proposal.md (the single source of truth).

usage: python build_proposal.py [out.docx]   (needs python-docx >= 1.1; run with the docs venv)

proposal.md markers this builder understands:
  # Title / ## Section / ### Subsection     headings (TOC picks up H1/H2)
  | a | b |                                 pipe tables; an empty header row means no header row
  - item / 1. item                          bullets and numbered lists
  > note                                    indented italic note paragraphs
  ---                                       skipped (sections carry the spacing)
  **bold**, *italic*, `code`, [text](url)   inline styles and real Word hyperlinks

The output carries a "Page X of Y" footer, a document header, a TOC field Word refreshes on
opening (w:updateFields is set), and core properties. Same recipe as the ELsayes report build
(structured text -> styled docx via python-docx + raw OOXML), adapted to this project: no
university template here, so the styles are created in code (AEGIS deep teal on white).
"""
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

HERE = Path(__file__).parent
SRC = HERE / "proposal.md"

TEAL_DARK = RGBColor(0x0F, 0x4C, 0x5C)
TEAL = RGBColor(0x12, 0x70, 0x7F)
GREY = RGBColor(0x5F, 0x6B, 0x70)
HEAD_FILL = "DCE9EC"  # header-row shading, a pale AEGIS teal
INLINE = re.compile(r"(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`|\[[^\]]+\]\([^)]+\)|https?://[^\s)\]]+)")
TABLE_SEP = re.compile(r"^\s*\|?[\s:|-]+\|[\s:|-]*$")


# --- low-level helpers (same techniques as the ELsayes docx_build.py) -----------------------------------------

def add_runs(para, text, size=None, base_bold=False, italic_all=False):
    """**bold**, *italic*, `code`, [text](url) and bare http(s) URLs. Local links (docs/) render as
    'text (path)' so nothing points at a file the reviewer does not have."""
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            r = para.add_run(part[2:-2])
            r.bold = True
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            r = para.add_run(part[1:-1])
            r.italic = True
        elif part.startswith("`") and part.endswith("`"):
            r = para.add_run(part[1:-1])
            r.font.name = "Consolas"
            r._element.rPr.rFonts.set(qn("w:hAnsi"), "Consolas")
        elif part.startswith("["):
            m = re.match(r"\[([^\]]+)\]\(([^)]+)\)", part)
            if m:
                txt, url = m.group(1), m.group(2)
                if url.startswith("http"):
                    add_hyperlink(para, url, txt, size=size, bold=base_bold, italic=italic_all)
                    continue
                name = url.rstrip("/").split("/")[-1]
                r = para.add_run(txt if (name and name in txt) else f"{txt} ({url})")
            else:
                r = para.add_run(part)
        elif part.startswith("http"):
            add_hyperlink(para, part, part, size=size, bold=base_bold, italic=italic_all)
            continue
        else:
            r = para.add_run(part)
        if base_bold:
            r.bold = True
        if italic_all:
            r.italic = True
        if size:
            r.font.size = Pt(size)
    return para


def add_hyperlink(para, url, text, size=None, bold=False, italic=False):
    rid = para.part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    hl = OxmlElement("w:hyperlink")
    hl.set(qn("r:id"), rid)
    r = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")
    if bold:
        rPr.append(OxmlElement("w:b"))
    if italic:
        rPr.append(OxmlElement("w:i"))
    colors = OxmlElement("w:color")
    colors.set(qn("w:val"), "0563C1")
    u = OxmlElement("w:u")
    u.set(qn("w:val"), "single")
    rPr.append(colors)
    rPr.append(u)
    if size:
        sz = OxmlElement("w:sz")
        sz.set(qn("w:val"), str(int(size * 2)))  # half-points
        rPr.append(sz)
    r.append(rPr)
    t = OxmlElement("w:t")
    t.set(qn("xml:space"), "preserve")
    t.text = text
    r.append(t)
    hl.append(r)
    para._p.append(hl)


def set_cell_shading(cell, hex_fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fill)
    tcPr.append(shd)


def set_borders(table, color="9AA5A9", size=4):
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{edge}")
        e.set(qn("w:val"), "single")
        e.set(qn("w:sz"), str(size))
        e.set(qn("w:space"), "0")
        e.set(qn("w:color"), color)
        borders.append(e)
    table._tbl.tblPr.append(borders)


def tight(para, size=None, align=None):
    pf = para.paragraph_format
    pf.first_line_indent = Cm(0)
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.line_spacing = 1.0
    if align is not None:
        para.alignment = align
    if size:
        for r in para.runs:
            r.font.size = Pt(size)


def repeat_header(row):
    h = OxmlElement("w:tblHeader")
    h.set(qn("w:val"), "true")
    row._tr.get_or_add_trPr().append(h)


def no_split(row):
    row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))


def field(par, instr, placeholder="…"):
    """A Word field (TOC, PAGE, NUMPAGES) with a cached placeholder run."""
    r1, r2, r3 = par.add_run(), par.add_run(), par.add_run()
    b = OxmlElement("w:fldChar")
    b.set(qn("w:fldCharType"), "begin")
    r1._r.append(b)
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = instr
    r2._r.append(it)
    s = OxmlElement("w:fldChar")
    s.set(qn("w:fldCharType"), "separate")
    r3._r.append(s)
    ph = par.add_run(placeholder)
    e = par.add_run()
    f = OxmlElement("w:fldChar")
    f.set(qn("w:fldCharType"), "end")
    e._r.append(f)
    for r in (r1, r2, r3, ph, e):
        r.font.size = Pt(9)
        r.font.color.rgb = GREY


# --- blocks ----------------------------------------------------------------------------------------------------

def body_par(doc, text):
    para = doc.add_paragraph()
    para.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    para.paragraph_format.space_after = Pt(6)
    add_runs(para, text)
    return para


def centered_par(doc, text):
    para = doc.add_paragraph()
    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    para.paragraph_format.space_after = Pt(2)
    add_runs(para, text)
    for r in para.runs:
        r.font.size, r.font.color.rgb = Pt(11), GREY
    return para


def list_item(doc, text, numbered):
    para = doc.add_paragraph(style="List Number" if numbered else "List Bullet")
    para.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    para.paragraph_format.space_after = Pt(3)
    add_runs(para, text)
    return para


def note_par(doc, text):
    para = doc.add_paragraph()
    pf = para.paragraph_format
    pf.left_indent = Cm(0.6)
    pf.space_after = Pt(6)
    add_runs(para, text, italic_all=True)
    for r in para.runs:
        r.font.color.rgb = GREY
        r.font.size = Pt(9.5)
    pPr = para._p.get_or_add_pPr()
    pbdr = OxmlElement("w:pBdr")
    left = OxmlElement("w:left")
    left.set(qn("w:val"), "single")
    left.set(qn("w:sz"), "12")
    left.set(qn("w:space"), "4")
    left.set(qn("w:color"), "12707F")
    pbdr.append(left)
    pPr.append(pbdr)
    return para


def data_table(doc, rows):
    """rows: every parsed pipe-table row. An all-empty first row means 'no header row' and is dropped;
    otherwise row 0 is the header (bold, shaded, repeats across pages)."""
    ncols = len(rows[0])
    has_header = any(c.strip() for c in rows[0])
    body = rows if has_header else rows[1:]
    small = 8.5 if ncols >= 5 else 9
    t = doc.add_table(rows=len(body), cols=ncols)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = True
    set_borders(t)
    for i, row in enumerate(body):
        is_head = has_header and i == 0
        for j, val in enumerate(row[:ncols]):
            cell = t.cell(i, j)
            p = cell.paragraphs[0]
            add_runs(p, val, size=small, base_bold=is_head or (not has_header and j == 0))
            tight(p, size=small, align=WD_ALIGN_PARAGRAPH.LEFT)
            if is_head:
                set_cell_shading(cell, HEAD_FILL)
        if is_head:
            repeat_header(t.rows[0])
        no_split(t.rows[i])
    if not has_header:  # label/value table: keep the label column narrow
        t.columns[0].width = Cm(4.2)
        for row in t.rows:
            row.cells[0].width = Cm(4.2)
    gap = doc.add_paragraph()
    tight(gap)
    return t


def heading(doc, level, text):
    h = doc.add_heading(level=level)
    add_runs(h, text)
    pf = h.paragraph_format
    pf.keep_with_next = True
    pf.space_before = Pt(14 if level == 1 else 10)
    pf.space_after = Pt(5)
    for r in h.runs:
        r.font.color.rgb = TEAL_DARK if level == 1 else TEAL
    return h


def insert_toc(doc):
    t = doc.add_paragraph()
    r = t.add_run("Table of Contents")
    r.font.size, r.font.bold, r.font.color.rgb = Pt(13), True, TEAL_DARK
    t.paragraph_format.space_before = Pt(12)
    t.paragraph_format.keep_with_next = True
    field(doc.add_paragraph(), 'TOC \\o "1-2" \\h \\z \\u',
          "Right-click and choose “Update Field” — Word refreshes it on open.")


# --- the build -----------------------------------------------------------------------------------

def parse(src):
    """proposal.md -> [(kind, payload)] in file order."""
    out, lines = [], src.read_text(encoding="utf-8").splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        if not line.strip():
            i += 1
            continue
        if line.startswith("|"):  # pipe table
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                raw = lines[i]
                if TABLE_SEP.match(raw) and "-" in raw:  # a real |---|---| separator
                    i += 1
                    continue
                rows.append([c.strip() for c in raw.strip().strip("|").split("|")])
                i += 1
            out.append(("table", rows))
            continue
        if line.startswith("# "):
            out.append(("title", line[2:].strip()))
        elif line.startswith("## "):
            out.append(("h1", line[3:].strip()))
        elif line.startswith("### "):
            out.append(("h2", line[4:].strip()))
        elif line.startswith("> "):
            out.append(("note", line[2:].strip()))
        elif line.strip() == "---":
            pass
        elif re.match(r"^\d+\.\s", line.strip()):
            out.append(("num", re.sub(r"^\d+\.\s+", "", line.strip())))
        elif line.startswith("- "):
            out.append(("bullet", line[2:].strip()))
        else:
            out.append(("para", line.strip()))
        i += 1
    return out


def style_doc(doc):
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)
    normal.element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    for name, size, color in (("Heading 1", 15, TEAL_DARK), ("Heading 2", 12.5, TEAL), ("Heading 3", 11, TEAL)):
        st = doc.styles[name]
        st.font.name = "Calibri"
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = color
        st.element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)  # A4
    for attr, val in (("top_margin", 2.0), ("bottom_margin", 2.0), ("left_margin", 2.2), ("right_margin", 2.2)):
        setattr(sec, attr, Cm(val))
    # running header
    hp = sec.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = hp.add_run("AEGIS-Browse — hackathon proposal · 10 Dec 2026")
    r.font.size, r.font.color.rgb, r.italic = Pt(8.5), GREY, True
    # footer: "Page X of Y"
    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    field(fp, "PAGE", "1")
    r = fp.add_run(" of ")
    r.font.size = Pt(9)
    field(fp, "NUMPAGES", "1")


def build(out_path):
    doc = Document()
    style_doc(doc)
    blocks = parse(SRC)
    title = next((t for k, t in blocks if k == "title"), "AEGIS-Browse")
    first_h1 = next((i for i, (k, _) in enumerate(blocks) if k == "h1"), len(blocks))

    for idx, (kind, payload) in enumerate(blocks):
        if kind == "title":
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(payload)
            r.font.size, r.font.bold, r.font.color.rgb = Pt(20), True, TEAL_DARK
            p.paragraph_format.space_after = Pt(6)
        elif idx == first_h1:  # the TOC goes in front of the first numbered section
            insert_toc(doc)
            heading(doc, 1, payload)
        elif kind == "h1":
            heading(doc, 1, payload)
        elif kind == "h2":
            heading(doc, 2, payload)
        elif kind == "table":
            data_table(doc, payload)
        elif kind == "bullet":
            list_item(doc, payload, numbered=False)
        elif kind == "num":
            list_item(doc, payload, numbered=True)
        elif kind == "note":
            note_par(doc, payload)
        elif idx < first_h1:  # front matter: the event / track / theme lines, centred
            centered_par(doc, payload)
        else:
            body_par(doc, payload)

    settings = doc.settings.element  # Word refreshes TOC + page fields when the file opens
    uf = OxmlElement("w:updateFields")
    uf.set(qn("w:val"), "true")
    settings.append(uf)
    doc.core_properties.title = f"{title} — AOU Egypt AI Hackathon 2026, Track 2"
    doc.core_properties.author = "Hany Hazem Elbegarmy"
    doc.core_properties.last_modified_by = doc.core_properties.author
    doc.core_properties.modified = datetime.now(timezone.utc).replace(microsecond=0)
    doc.save(out_path)
    print(f"wrote {out_path}")


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else str(HERE / "AEGIS-Browse_Proposal.docx"))