"""Test importer DOCX/PPTX/EPUB và nối với chunker."""
from __future__ import annotations

import zipfile
from pathlib import Path

from kb.importers import import_document
from kb.md2chunk.chunker import chunk_book


def _docx(path: Path) -> None:
    document = """<?xml version="1.0" encoding="UTF-8"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Chương Một</w:t></w:r></w:p>
    <w:p><w:r><w:t>Định luật Newton thứ nhất.</w:t></w:r></w:p>
    <w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>Mục 1.1</w:t></w:r></w:p>
    <w:p><w:r><w:t>Vận tốc không đổi.</w:t></w:r></w:p>
    <w:tbl>
      <w:tr><w:tc><w:p><w:r><w:t>A</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>B</w:t></w:r></w:p></w:tc></w:tr>
      <w:tr><w:tc><w:p><w:r><w:t>1</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>2</w:t></w:r></w:p></w:tc></w:tr>
    </w:tbl>
  </w:body>
</w:document>"""
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("word/document.xml", document)


def _pptx(path: Path) -> None:
    pres = """<?xml version="1.0"?>
<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
 xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
 <p:sldIdLst><p:sldId id="256" r:id="rId1"/></p:sldIdLst>
</p:presentation>"""
    rels = """<?xml version="1.0"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
 <Relationship Id="rId1" Type="slide" Target="slides/slide1.xml"/>
</Relationships>"""
    slide = """<?xml version="1.0"?>
<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
 xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
 <p:cSld><p:spTree>
  <p:sp><p:nvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>
   <p:txBody><a:p><a:r><a:t>Bài giảng 1</a:t></a:r></a:p></p:txBody></p:sp>
  <p:sp><p:nvSpPr><p:nvPr/></p:nvSpPr>
   <p:txBody><a:p><a:r><a:t>Nội dung slide</a:t></a:r></a:p></p:txBody></p:sp>
 </p:spTree></p:cSld>
</p:sld>"""
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("ppt/presentation.xml", pres)
        zf.writestr("ppt/_rels/presentation.xml.rels", rels)
        zf.writestr("ppt/slides/slide1.xml", slide)


def _epub(path: Path) -> None:
    container = """<?xml version="1.0"?>
<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0">
 <rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>"""
    opf = """<?xml version="1.0"?>
<package xmlns="http://www.idpf.org/2007/opf" version="2.0">
 <manifest><item id="c1" href="ch1.xhtml" media-type="application/xhtml+xml"/></manifest>
 <spine><itemref idref="c1"/></spine>
</package>"""
    chapter = """<?xml version="1.0"?>
<html xmlns="http://www.w3.org/1999/xhtml"><body>
<h1>Chương EPUB</h1><p>Đoạn văn thứ nhất.</p>
<h2>Mục nhỏ</h2><ul><li>Ý một</li><li>Ý hai</li></ul>
<table><tr><th>X</th><th>Y</th></tr><tr><td>1</td><td>2</td></tr></table>
</body></html>"""
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip")
        zf.writestr("META-INF/container.xml", container)
        zf.writestr("OEBPS/content.opf", opf)
        zf.writestr("OEBPS/ch1.xhtml", chapter)


def test_import_docx_blocks_and_chapters(tmp_path):
    path = tmp_path / "bai.docx"
    _docx(path)
    doc = import_document(path, book_id="docx-1", subject="physics")
    assert doc.kind == "docx"
    texts = [b["markdown"] for b in doc.blocks]
    assert any("Chương Một" in t for t in texts)
    assert any("| A | B |" in t for t in texts)
    assert doc.chapters[0]["title"] == "Chương Một"
    assert doc.chapters[0]["sections"][0]["title"] == "Mục 1.1"
    chunks = chunk_book(doc.book(), doc.blocks)
    assert chunks and all(c["chapter"] == 1 for c in chunks)


def test_import_pptx_uses_slide_order(tmp_path):
    path = tmp_path / "slide.pptx"
    _pptx(path)
    doc = import_document(path, book_id="ppt-1", subject="physics")
    assert doc.kind == "pptx"
    text = "\n".join(b["markdown"] for b in doc.blocks)
    assert "Bài giảng 1" in text and "Nội dung slide" in text


def test_import_epub_headings_lists_table(tmp_path):
    path = tmp_path / "sach.epub"
    _epub(path)
    doc = import_document(path, book_id="epub-1", subject="physics")
    assert doc.kind == "epub"
    text = "\n".join(b["markdown"] for b in doc.blocks)
    assert "# Chương EPUB" in text
    assert "- Ý một" in text
    assert "| X | Y |" in text
    assert doc.chapters[0]["title"] == "Chương EPUB"
