"""Append Markdown-style notes to the end of a Word file (or create a new one).

Supported Markdown: # / ## / ### headings, "- " bullets, "> " notes (gray),
| tables | with a header row, **bold** inside text, plain paragraphs.

  python notes_to_docx.py notes.md handout.docx            # append after a page break
  python notes_to_docx.py notes.md new.docx --title "Lecture notes"
  python notes_to_docx.py notes.md handout.docx --replace-from "Lecture notes"

--replace-from TEXT removes an earlier appended section that starts with a
heading containing TEXT, so re-running does not duplicate it.
Requires python-docx (pip install python-docx).
"""
import argparse
import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ACCENT = RGBColor(0x1F, 0x4E, 0x79)
GRAY = RGBColor(0x59, 0x59, 0x59)


class Writer:
    def __init__(self, doc, latin, east_asian):
        self.doc, self.latin, self.ea = doc, latin, east_asian

    def font(self, run, size=None, bold=None, color=None):
        run.font.name = self.latin
        rpr = run._element.get_or_add_rPr()
        rf = rpr.find(qn("w:rFonts"))
        if rf is None:
            rf = OxmlElement("w:rFonts"); rpr.insert(0, rf)
        for k in ("w:ascii", "w:hAnsi", "w:cs"):
            rf.set(qn(k), self.latin)
        rf.set(qn("w:eastAsia"), self.ea)
        if size: run.font.size = Pt(size)
        if bold is not None: run.font.bold = bold
        if color is not None: run.font.color.rgb = color

    def runs(self, p, text, size=11, bold=False, color=None):
        for part in re.split(r"(\*\*.+?\*\*)", text):
            if not part:
                continue
            b = bold
            if part.startswith("**") and part.endswith("**"):
                part, b = part[2:-2], True
            self.font(p.add_run(part), size, b, color)

    def para(self, text, style=None, size=11, bold=False, color=None, before=0, after=4):
        p = self.doc.add_paragraph(style=style)
        f = p.paragraph_format
        f.space_before, f.space_after, f.line_spacing = Pt(before), Pt(after), 1.3
        self.runs(p, text, size, bold, color)

    def heading(self, text, level):
        size = {1: 15, 2: 12.5, 3: 11.5}[level]
        h = self.doc.add_heading(level=level)
        f = h.paragraph_format
        f.space_before, f.space_after, f.keep_with_next = Pt(12 if level > 1 else 6), Pt(4), True
        self.font(h.add_run(text), size, True, ACCENT)

    def table(self, rows):
        cols = max(len(r) for r in rows)
        rows = [r + [""] * (cols - len(r)) for r in rows]
        t = self.doc.add_table(rows=len(rows), cols=cols)
        t.style = "Table Grid"; t.alignment = WD_TABLE_ALIGNMENT.CENTER
        usable = 16.6
        first = min(4.0, usable / cols) if cols > 2 else usable / cols
        widths = [first] + [(usable - first) / (cols - 1)] * (cols - 1) if cols > 1 else [usable]
        for i, r in enumerate(rows):
            for j, val in enumerate(r):
                c = t.cell(i, j); c.width = Cm(widths[j])
                p = c.paragraphs[0]; p.paragraph_format.space_after = Pt(0)
                self.runs(p, val, 10, i == 0)
                if i == 0:
                    shd = OxmlElement("w:shd")
                    for k, v in (("w:val", "clear"), ("w:color", "auto"), ("w:fill", "DCE6F1")):
                        shd.set(qn(k), v)
                    c._element.get_or_add_tcPr().append(shd)
        hdr = OxmlElement("w:tblHeader"); hdr.set(qn("w:val"), "true")
        t.rows[0]._tr.get_or_add_trPr().append(hdr)
        self.doc.add_paragraph().paragraph_format.space_after = Pt(2)


def remove_section(doc, marker):
    body = doc.element.body
    for p in doc.paragraphs:
        if marker in p.text and p.style.name.startswith("Heading"):
            el, prev = p._element, p._element.getprevious()
            while el is not None and el.tag != qn("w:sectPr"):
                nxt = el.getnext(); body.remove(el); el = nxt
            if prev is not None and "w:br" in prev.xml and not "".join(prev.itertext()).strip():
                body.remove(prev)
            return True
    return False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("notes"); ap.add_argument("docx")
    ap.add_argument("--title", help="title paragraph for a new document")
    ap.add_argument("--replace-from", help="remove an earlier section whose heading contains this text")
    ap.add_argument("--no-page-break", action="store_true")
    ap.add_argument("--font", default="Calibri"); ap.add_argument("--east-asian-font", default="Microsoft JhengHei")
    a = ap.parse_args()

    target = Path(a.docx)
    new = not target.exists()
    doc = Document() if new else Document(str(target))
    w = Writer(doc, a.font, a.east_asian_font)
    if new:
        s = doc.sections[0]
        s.page_width, s.page_height = Cm(21), Cm(29.7)
        s.left_margin = s.right_margin = s.top_margin = s.bottom_margin = Cm(2.2)
        if a.title:
            w.heading(a.title, 1)
    else:
        if a.replace_from and remove_section(doc, a.replace_from):
            print(f"[info] replaced the earlier section '{a.replace_from}'")
        if not a.no_page_break:
            doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    lines = Path(a.notes).read_text(encoding="utf-8").splitlines()
    i = 0
    while i < len(lines):
        ln = lines[i].rstrip()
        if not ln.strip():
            i += 1; continue
        if ln.lstrip().startswith("|"):
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                    rows.append(cells)
                i += 1
            if rows:
                w.table(rows)
            continue
        m = re.match(r"^(#{1,3})\s+(.*)", ln)
        if m:
            w.heading(m.group(2), len(m.group(1)))
        elif ln.startswith(("- ", "* ")):
            w.para(ln[2:], style="List Bullet", after=2)
        elif ln.startswith("> "):
            w.para(ln[2:], size=10, color=GRAY, after=6)
        else:
            w.para(ln, after=3)
        i += 1
    doc.save(str(target))
    print(f"[saved] {target}")


if __name__ == "__main__":
    main()
