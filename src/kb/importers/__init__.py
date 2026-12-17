"""M5: nhập DOCX / PPTX / EPUB / Markdown / TXT, chỉ dùng thư viện chuẩn.

Các định dạng Office và EPUB đều là ZIP + XML nên không cần phụ thuộc ngoài.
Nội dung được chuẩn hóa thành block giống S3 để dùng chung C1/C4/S8.
Giới hạn có chủ đích: chưa dựng lại bảng phức tạp, chưa xuất ảnh nhúng, và
công thức OMML của Word chỉ lấy phần chữ, có gắn cảnh báo.
"""
from __future__ import annotations

import html
import json
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable
from xml.etree import ElementTree as ET

from ..core.paths import LIBRARY_DIR
from ..core.schema import sha256_file, sha256_text, utc_iso, write_json
from ..core.errors import ProbeError

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"

SUPPORTED = {".docx", ".pptx", ".epub", ".md", ".markdown", ".txt"}


@dataclass
class ImportedDoc:
    source_path: Path
    book_id: str
    subject: str
    title: str
    lang: str
    kind: str
    blocks: list[dict[str, Any]]
    chapters: list[dict[str, Any]]
    page_count: int
    source_sha256: str
    warnings: list[str] = field(default_factory=list)

    def book(self) -> dict[str, Any]:
        return {
            "schema_version": "book.v1",
            "book_id": self.book_id,
            "source_id": f"import-{self.book_id}",
            "subject": self.subject,
            "title": self.title,
            "lang": self.lang,
            "source_path": str(self.source_path),
            "source_sha256": self.source_sha256,
            "page_count": self.page_count,
            "page_label": "mục" if self.kind in ("docx", "epub", "md", "txt") else "slide",
            "status": "imported",
            "kind": self.kind,
            "outline": {"count": len(self.chapters), "levels": {}, "items": []},
            "chapters": self.chapters,
            "page_map": _page_map(self.chapters, self.page_count),
            "stats": {
                "parts": 0,
                "chapters": len(self.chapters),
                "sections": sum(len(c.get("sections", [])) for c in self.chapters),
                "mapped_pages": self.page_count,
                "orphan_pages": 0,
            },
            "warnings": list(self.warnings),
            "generated_at": utc_iso(),
        }


class _Builder:
    def __init__(self, title: str) -> None:
        self.title = title
        self.blocks: list[dict[str, Any]] = []
        self.chapters: list[dict[str, Any]] = []
        self._page = 0
        self._chapter_no = 0
        self._section_no = 0
        self._chapter: dict[str, Any] | None = None
        self._section: dict[str, Any] | None = None
        self._seq = 0

    def _ensure_chapter(self) -> dict[str, Any]:
        if self._chapter is None:
            self._chapter_no += 1
            self._chapter = {
                "chapter_id": f"ch{self._chapter_no:02d}",
                "number": self._chapter_no,
                "title": self.title,
                "page_start": max(1, self._page),
                "page_end": max(1, self._page),
                "sections": [],
            }
            self.chapters.append(self._chapter)
        return self._chapter

    def _ensure_section(self) -> dict[str, Any] | None:
        if self._section is None:
            return None
        return self._section

    def heading(self, level: int, text: str) -> None:
        text = text.strip()
        if not text:
            return
        self._page += 1
        if level <= 1:
            self._chapter_no += 1
            self._section_no = 0
            self._chapter = {
                "chapter_id": f"ch{self._chapter_no:02d}",
                "number": self._chapter_no,
                "title": text,
                "page_start": self._page,
                "page_end": self._page,
                "sections": [],
            }
            self.chapters.append(self._chapter)
            self._section = None
        else:
            chapter = self._ensure_chapter()
            self._section_no += 1
            cnum = chapter.get("number") or self._chapter_no
            self._section = {
                "section_id": f"{cnum}.{self._section_no}",
                "title": text,
                "page_start": self._page,
                "page_end": self._page,
            }
            chapter["sections"].append(self._section)
        self._add("heading", "#" * min(6, max(1, level)) + " " + text)

    def paragraph(self, text: str, kind: str = "text") -> None:
        text = text.strip()
        if not text:
            return
        if self._page == 0:
            self._page = 1
        self._ensure_chapter()
        if kind != "table":
            text = re.sub(r"[ \t]+\n", "\n", text)
        self._add(kind, text)

    def _add(self, kind: str, markdown: str) -> None:
        chapter = self._chapter or self._ensure_chapter()
        chapter["page_end"] = max(int(chapter.get("page_end") or 1), self._page)
        section = self._section
        if section:
            section["page_end"] = max(int(section.get("page_end") or 1), self._page)
        flags: list[str] = []
        if kind == "table":
            flags.append("simple_table")
        self.blocks.append(
            {
                "page": max(1, self._page),
                "block": self._seq,
                "kind": kind,
                "markdown": markdown,
                "confidence": 0.99,
                "flags": flags,
                "chapter_id": chapter.get("chapter_id"),
                "chapter_number": chapter.get("number"),
                "chapter_title": chapter.get("title"),
                "section_id": (section or {}).get("section_id"),
                "section_title": (section or {}).get("title"),
            }
        )
        self._seq += 1

    def finalize(self) -> None:
        if not self.blocks:
            return
        if not self.chapters:
            self._ensure_chapter()
        for chapter in self.chapters:
            chapter["page_start"] = min(int(chapter.get("page_start") or 1), self._page or 1)
            chapter["page_end"] = max(int(chapter.get("page_end") or 1), int(chapter.get("page_start") or 1))


def _page_map(chapters: list[dict[str, Any]], page_count: int) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for page in range(1, max(1, page_count) + 1):
        chapter = next(
            (c for c in chapters if int(c.get("page_start") or 1) <= page <= int(c.get("page_end") or 1)),
            None,
        )
        section = None
        if chapter:
            section = next(
                (s for s in chapter.get("sections", []) if int(s.get("page_start") or 1) <= page <= int(s.get("page_end") or 1)),
                None,
            )
        out.append(
            {
                "page": page,
                "chapter_id": (chapter or {}).get("chapter_id"),
                "section_id": (section or {}).get("section_id"),
                "orphan": chapter is None,
            }
        )
    return out


# --------------------------------------------------------------------- DOCX
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"

_ACCENTS = {
    "\u20d7": "vec",
    "\u2192": "vec",
    "\u0302": "hat",
    "\u0303": "tilde",
    "\u0304": "bar",
    "\u00af": "bar",
    "\u0305": "overline",
}
_NARY = {"\u2211": r"\sum", "\u220f": r"\prod", "\u222b": r"\int"}
_LATEX_ESCAPE = {
    "\\": r"\backslash ",
    "{": r"\{",
    "}": r"\}",
    "$": r"\$",
    "%": r"\%",
    "#": r"\#",
    "&": r"\&",
    "_": r"\_",
}


def _mm_text(node: ET.Element) -> str:
    return "".join((el.text or "") for el in node.iter() if el.tag in (M + "t", W + "t"))


def _mm_escape(text: str) -> str:
    return "".join(_LATEX_ESCAPE.get(ch, ch) for ch in text)


def _mm_val(node: ET.Element | None, tag: str, default: str = "") -> str:
    if node is None:
        return default
    child = node.find(M + tag)
    if child is None:
        return default
    return child.get(M + "val") or default


def omml_to_latex(element: ET.Element) -> tuple[str, list[str]]:
    """Chuyển một phần tử OMML sang LaTeX; trả (latex, danh sách tag chưa hỗ trợ)."""
    unsupported: list[str] = []

    def walk(node: ET.Element) -> str:
        tag = node.tag
        if tag in (M + "oMath", M + "oMathPara", M + "e", M + "num", M + "den", M + "sub", M + "sup", M + "deg", M + "fName"):
            return "".join(walk(child) for child in node)
        if tag in (M + "r", W + "r"):
            text = _mm_text(node)
            return _mm_escape(text) if text else ""
        if tag == M + "t" or tag == W + "t":
            return _mm_escape(node.text or "")
        if tag == M + "f":
            fpr = node.find(M + "fPr")
            kind = _mm_val(fpr, "type", "bar")
            num = walk(node.find(M + "num")) if node.find(M + "num") is not None else ""
            den = walk(node.find(M + "den")) if node.find(M + "den") is not None else ""
            if kind == "lin":
                return f"{num}/{den}"
            return rf"\frac{{{num}}}{{{den}}}"
        if tag == M + "sSub":
            base = walk(node.find(M + "e")) if node.find(M + "e") is not None else ""
            sub = walk(node.find(M + "sub")) if node.find(M + "sub") is not None else ""
            return f"{base}_{{{sub}}}"
        if tag == M + "sSup":
            base = walk(node.find(M + "e")) if node.find(M + "e") is not None else ""
            sup = walk(node.find(M + "sup")) if node.find(M + "sup") is not None else ""
            return f"{base}^{{{sup}}}"
        if tag == M + "sSubSup":
            base = walk(node.find(M + "e")) if node.find(M + "e") is not None else ""
            sub = walk(node.find(M + "sub")) if node.find(M + "sub") is not None else ""
            sup = walk(node.find(M + "sup")) if node.find(M + "sup") is not None else ""
            return f"{base}_{{{sub}}}^{{{sup}}}"
        if tag == M + "rad":
            radpr = node.find(M + "radPr")
            deg_hidden = _mm_val(radpr, "degHide", "0") in ("1", "on", "true")
            body = walk(node.find(M + "e")) if node.find(M + "e") is not None else ""
            deg = "" if deg_hidden else (walk(node.find(M + "deg")) if node.find(M + "deg") is not None else "")
            return rf"\sqrt[{deg}]{{{body}}}" if deg else rf"\sqrt{{{body}}}"
        if tag == M + "nary":
            narypr = node.find(M + "naryPr")
            char = _mm_val(narypr, "chr", "\u222b")
            sub = walk(node.find(M + "sub")) if node.find(M + "sub") is not None else ""
            sup = walk(node.find(M + "sup")) if node.find(M + "sup") is not None else ""
            body = walk(node.find(M + "e")) if node.find(M + "e") is not None else ""
            op = _NARY.get(char, _mm_escape(char))
            if sub:
                op += f"_{{{sub}}}"
            if sup:
                op += f"^{{{sup}}}"
            return f"{op} {body}"
        if tag == M + "d":
            dpr = node.find(M + "dPr")
            beg = _mm_val(dpr, "begChr", "(")
            end = _mm_val(dpr, "endChr", ")")
            sep = _mm_val(dpr, "sepChr", "|")
            parts = [walk(child) for child in node.findall(M + "e")]
            inner = f" {sep} ".join(parts) if sep.strip() else "".join(parts)
            return rf"\left{beg} {inner} \right{end}"
        if tag == M + "func":
            name = walk(node.find(M + "fName")) if node.find(M + "fName") is not None else ""
            body = walk(node.find(M + "e")) if node.find(M + "e") is not None else ""
            if name.strip() and not name.startswith("\\"):
                name = rf"\operatorname{{{name.strip()}}}"
            return f"{name} {body}"
        if tag == M + "acc":
            accpr = node.find(M + "accPr")
            char = _mm_val(accpr, "chr", "\u0302")
            body = walk(node.find(M + "e")) if node.find(M + "e") is not None else ""
            command = _ACCENTS.get(char)
            return rf"\{command}{{{body}}}" if command else body
        if tag == M + "m":
            rows = []
            for row in node.findall(M + "mr"):
                cells = [walk(cell) for cell in row.findall(M + "e")]
                rows.append(" & ".join(cells))
            return r"\begin{matrix} " + r" \\ ".join(rows) + r" \end{matrix}"
        if tag == M + "eqArr":
            rows = [walk(cell) for cell in node.findall(M + "e")]
            return r"\begin{aligned} " + r" \\ ".join(rows) + r" \end{aligned}"
        if tag == M + "bar":
            body = walk(node.find(M + "e")) if node.find(M + "e") is not None else ""
            return rf"\overline{{{body}}}"
        # Bỏ qua prop/control, còn lại là phần tử chưa hỗ trợ.
        if tag.endswith("Pr"):
            return ""
        name = tag.split("}")[-1] if "}" in tag else tag
        if name not in unsupported:
            unsupported.append(name)
        return f"⟦omml:{name}⟧"

    latex = walk(element).strip()
    return latex, unsupported


def _docx_text(node: ET.Element, unsupported: set[str] | None = None) -> str:
    parts: list[str] = []
    for el in node:
        if el.tag == W + "t" and el.text:
            parts.append(el.text)
        elif el.tag == W + "tab":
            parts.append("\t")
        elif el.tag in (W + "br", W + "cr"):
            parts.append("\n")
        elif el.tag in (W + "oMath", M + "oMath"):
            latex, missing = omml_to_latex(el)
            if unsupported is not None:
                unsupported.update(missing)
            parts.append(f"${latex}$")
        else:
            parts.append(_docx_text(el, unsupported))
    return "".join(parts)


def _docx_table(node: ET.Element, unsupported: set[str] | None = None) -> str:
    rows: list[list[str]] = []
    for tr in node.iter(W + "tr"):
        cells = [_docx_text(tc, unsupported).strip().replace("\n", " ") for tc in tr.findall(W + "tc")]
        if any(cells):
            rows.append(cells)
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    lines = ["| " + " | ".join(rows[0]) + " |", "| " + " | ".join(["---"] * width) + " |"]
    for row in rows[1:]:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def import_docx(path: Path, *, book_id: str, subject: str, title: str, lang: str) -> ImportedDoc:
    with zipfile.ZipFile(path) as zf:
        xml = zf.read("word/document.xml")
        media = [n for n in zf.namelist() if n.startswith("word/media/")]
    root = ET.fromstring(xml)
    body = root.find(W + "body")
    builder = _Builder(title)
    blocks_seen = 0
    unsupported: set[str] = set()
    for child in list(body) if body is not None else []:
        if child.tag == W + "p":
            text = _docx_text(child, unsupported)
            style = ""
            ppr = child.find(W + "pPr")
            if ppr is not None:
                pstyle = ppr.find(W + "pStyle")
                style = (pstyle.get(W + "val") if pstyle is not None else "") or ""
            match = re.match(r"(?i)^heading\s*(\d+)$", style.strip())
            if match:
                builder.heading(int(match.group(1)), text)
            elif style.strip().lower() == "title" and not builder.blocks:
                builder.heading(1, text)
            elif text.strip():
                builder.paragraph(text)
                blocks_seen += 1
        elif child.tag == W + "tbl":
            table = _docx_table(child, unsupported)
            if table:
                builder.paragraph(table, kind="table")
    builder.finalize()
    warnings: list[str] = []
    if not builder.chapters:
        warnings.append("no_heading: dùng ch00 tổng hợp")
    if media:
        warnings.append(f"images_not_extracted:{len(media)}")
    if "oMath" in xml.decode("utf-8", errors="ignore"):
        if unsupported:
            warnings.append("omml_unsupported:" + ",".join(sorted(unsupported)))
            warnings.append("omml_partial: một số cấu trúc Word chưa chuyển được")
        else:
            warnings.append("omml_converted: công thức Word đã chuyển sang LaTeX")
    return _finish(path, book_id, subject, title, lang, "docx", builder, warnings)


# --------------------------------------------------------------------- PPTX
def _slide_order(zf: zipfile.ZipFile) -> list[str]:
    try:
        pres = ET.fromstring(zf.read("ppt/presentation.xml"))
        rels = ET.fromstring(zf.read("ppt/_rels/presentation.xml.rels"))
    except KeyError:
        return sorted(n for n in zf.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n))
    rel_map = {rel.get("Id"): rel.get("Target") for rel in rels}
    order: list[str] = []
    for sld in pres.iter(P + "sldId"):
        target = rel_map.get(sld.get(R + "id"))
        if target:
            target = target.lstrip("/")
            order.append(target if target.startswith("ppt/") else "ppt/" + target)
    return order or sorted(n for n in zf.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n))


def _pptx_shape_text(shape: ET.Element) -> str:
    tx = shape.find(P + "txBody")
    if tx is None:
        return ""
    paras = []
    for para in tx.findall(A + "p"):
        text = "".join((r.find(A + "t").text or "") for r in para.findall(A + "r") if r.find(A + "t") is not None)
        if text.strip():
            paras.append(text.strip())
    return "\n".join(paras)


def _pptx_tables(shape: ET.Element) -> list[str]:
    out: list[str] = []
    for tbl in shape.iter(A + "tbl"):
        rows: list[list[str]] = []
        for tr in tbl.findall(A + "tr"):
            cells = []
            for tc in tr.findall(A + "tc"):
                cells.append("".join((t.text or "") for t in tc.iter(A + "t")).strip())
            if any(cells):
                rows.append(cells)
        if rows:
            width = max(len(r) for r in rows)
            rows = [r + [""] * (width - len(r)) for r in rows]
            lines = ["| " + " | ".join(rows[0]) + " |", "| " + " | ".join(["---"] * width) + " |"]
            for row in rows[1:]:
                lines.append("| " + " | ".join(row) + " |")
            out.append("\n".join(lines))
    return out


def import_pptx(path: Path, *, book_id: str, subject: str, title: str, lang: str) -> ImportedDoc:
    with zipfile.ZipFile(path) as zf:
        slides = _slide_order(zf)
        builder = _Builder(title)
        for number, name in enumerate(slides, start=1):
            try:
                root = ET.fromstring(zf.read(name))
            except (KeyError, ET.ParseError):
                continue
            title_text = ""
            body: list[str] = []
            tables: list[str] = []
            for shape in root.iter(P + "sp"):
                ph = shape.find(f"{P}nvSpPr/{P}nvPr/{P}ph")
                kind = ph.get("type") if ph is not None else ""
                text = _pptx_shape_text(shape)
                if kind in ("title", "ctrTitle") and text:
                    title_text = text
                elif text:
                    body.append(text)
                tables.extend(_pptx_tables(shape))
            for frame in root.iter(P + "graphicFrame"):
                tables.extend(_pptx_tables(frame))
            builder._page = number - 1  # heading() tự tăng lên đúng số slide
            if title_text:
                builder.heading(2, title_text)
            else:
                builder.heading(2, f"Slide {number}")
            for text in body:
                builder.paragraph(text)
            for table in tables:
                builder.paragraph(table, kind="table")
            if not body and not tables and title_text:
                builder.paragraph(title_text)
            notes = f"ppt/notesSlides/notesSlide{number}.xml"
            try:
                notes_xml = zf.read(notes)
                notes_text = " ".join(
                    (t.text or "").strip() for t in ET.fromstring(notes_xml).iter(A + "t")
                ).strip()
                if notes_text:
                    builder.paragraph(notes_text)
            except (KeyError, ET.ParseError):
                pass
    builder.finalize()
    warnings = ["slide_layout_flat: mỗi slide thành một mục"] if builder.chapters else []
    return _finish(path, book_id, subject, title, lang, "pptx", builder, warnings)


# --------------------------------------------------------------------- EPUB
_STRIP_BLOCK = re.compile(r"(?is)<(script|style|head|nav)\b.*?</\1>")
_HEADING = re.compile(r"(?is)<h([1-6])[^>]*>(.*?)</h\1>")
_LIST_ITEM = re.compile(r"(?is)<li[^>]*>(.*?)</li>")
_ROW = re.compile(r"(?is)<tr[^>]*>(.*?)</tr>")
_CELL = re.compile(r"(?is)<t[hd][^>]*>(.*?)</t[hd]>")
_BREAK = re.compile(r"(?i)<br\s*/?>|</p>|</div>|</blockquote>|</pre>|</li>|</tr>")


def _clean_html(value: str) -> str:
    value = _BREAK.sub("\n", value)
    value = re.sub(r"(?s)<[^>]+>", "", value)
    value = html.unescape(value)
    value = value.replace("\xa0", " ")
    value = re.sub(r"[ \t]+", " ", value)
    value = re.sub(r"\n\s*\n+", "\n\n", value)
    return "\n".join(line.strip() for line in value.splitlines()).strip()


def _epub_spine(zf: zipfile.ZipFile) -> list[str]:
    container = ET.fromstring(zf.read("META-INF/container.xml"))
    rootfile = None
    for el in container.iter():
        if el.tag.endswith("rootfile"):
            rootfile = el.get("full-path")
            break
    if not rootfile:
        raise ProbeError("EPUB thiếu META-INF/container.xml/rootfile")
    opf = ET.fromstring(zf.read(rootfile))
    manifest = {}
    for el in opf.iter():
        if el.tag.endswith("item"):
            manifest[el.get("id")] = el.get("href")
    base = str(Path(rootfile).parent).replace("\\", "/")
    order: list[str] = []
    for el in opf.iter():
        if el.tag.endswith("itemref"):
            href = manifest.get(el.get("idref"))
            if not href:
                continue
            full = f"{base}/{href}" if base and base != "." else href
            order.append(full.replace("//", "/"))
    return order


def import_epub(path: Path, *, book_id: str, subject: str, title: str, lang: str) -> ImportedDoc:
    with zipfile.ZipFile(path) as zf:
        spine = _epub_spine(zf)
        builder = _Builder(title)
        for name in spine:
            try:
                raw = zf.read(name).decode("utf-8", errors="replace")
            except KeyError:
                continue
            raw = _STRIP_BLOCK.sub("", raw)
            for match in _HEADING.finditer(raw):
                builder.heading(int(match.group(1)), _clean_html(match.group(2)))
            raw = _HEADING.sub("\n\n", raw)
            for row in _ROW.findall(raw):
                cells = [_clean_html(c) for c in _CELL.findall(row)]
                if any(cells):
                    builder.paragraph("| " + " | ".join(cells) + " |", kind="table")
            raw = _ROW.sub("\n\n", raw)
            for item in _LIST_ITEM.findall(raw):
                text = _clean_html(item)
                if text:
                    builder.paragraph("- " + text)
            raw = _LIST_ITEM.sub("\n\n", raw)
            for chunk in re.split(r"\n\s*\n", _clean_html(raw)):
                if chunk.strip():
                    builder.paragraph(chunk)
    builder.finalize()
    warnings = ["cover_not_parsed"] if builder.chapters else ["no_text"]
    return _finish(path, book_id, subject, title, lang, "epub", builder, warnings)


# --------------------------------------------------------------- markdown/txt
def import_text(path: Path, *, book_id: str, subject: str, title: str, lang: str) -> ImportedDoc:
    text = path.read_text(encoding="utf-8", errors="replace")
    builder = _Builder(title)
    for line in text.splitlines():
        match = re.match(r"^(#{1,6})\s+(.*)$", line)
        if match:
            builder.heading(len(match.group(1)), match.group(2))
            continue
        if line.strip():
            builder.paragraph(line)
    builder.finalize()
    return _finish(path, book_id, subject, title, lang, path.suffix.lstrip(".").lower() or "txt", builder, [])


# --------------------------------------------------------------------- common
def _finish(
    path: Path,
    book_id: str,
    subject: str,
    title: str,
    lang: str,
    kind: str,
    builder: _Builder,
    warnings: list[str],
) -> ImportedDoc:
    page_count = max([int(b["page"]) for b in builder.blocks] + [1])
    return ImportedDoc(
        source_path=path,
        book_id=book_id,
        subject=subject,
        title=title,
        lang=lang,
        kind=kind,
        blocks=builder.blocks,
        chapters=builder.chapters,
        page_count=page_count,
        source_sha256=sha256_file(path),
        warnings=warnings,
    )


def import_document(
    path: str | Path,
    *,
    book_id: str | None = None,
    subject: str = "unknown",
    title: str | None = None,
    lang: str = "",
) -> ImportedDoc:
    path = Path(path)
    if not path.exists():
        raise ProbeError(f"Không thấy file: {path}")
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED:
        raise ProbeError(f"Chưa hỗ trợ {suffix}. Hỗ trợ: {', '.join(sorted(SUPPORTED))}")
    book_id = book_id or _slug(path.stem)
    title = title or path.stem
    lang = lang or ("vie" if re.search(r"[ăâđêôơưàáảãạ]", path.stem.lower()) else "")
    if suffix == ".docx":
        return import_docx(path, book_id=book_id, subject=subject, title=title, lang=lang)
    if suffix == ".pptx":
        return import_pptx(path, book_id=book_id, subject=subject, title=title, lang=lang)
    if suffix == ".epub":
        return import_epub(path, book_id=book_id, subject=subject, title=title, lang=lang)
    return import_text(path, book_id=book_id, subject=subject, title=title, lang=lang)


def _slug(value: str, limit: int = 60) -> str:
    value = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return (value or "doc")[:limit].strip("-")


def render_markdown(doc: ImportedDoc) -> str:
    lines = [f"# {doc.title}", ""]
    for block in doc.blocks:
        text = str(block.get("markdown") or "").strip()
        if not text:
            continue
        lines.append(text)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_import(doc: ImportedDoc, *, library_dir: Path | None = None) -> dict[str, Any]:
    root = (library_dir or LIBRARY_DIR) / doc.subject / doc.book_id
    root.mkdir(parents=True, exist_ok=True)
    markdown = render_markdown(doc)
    (root / "source.md").write_text(markdown, encoding="utf-8")
    book = doc.book()
    write_json(root / "book.v1.json", book)
    return {
        "book_id": doc.book_id,
        "subject": doc.subject,
        "directory": str(root),
        "markdown": str(root / "source.md"),
        "book": book,
        "blocks": len(doc.blocks),
        "pages": doc.page_count,
        "warnings": list(doc.warnings),
        "sha256": sha256_text(markdown),
    }
