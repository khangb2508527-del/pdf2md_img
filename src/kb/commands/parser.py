"""Khai báo toàn bộ subcommand của ``kb`` (tách khỏi cli.py)."""
from __future__ import annotations

import argparse


def build_parser() -> argparse.ArgumentParser:
    from ..cli import (
        VERSION,
        cmd_audit,
        cmd_batch,
        cmd_bench,
        cmd_check_golden,
        cmd_chunk,
        cmd_compose,
        cmd_describe,
        cmd_doctor,
        cmd_eval,
        cmd_figures,
        cmd_fontcensus,
        cmd_fontmap,
        cmd_formulas,
        cmd_import,
        cmd_index,
        cmd_merge,
        cmd_models,
        cmd_ocr,
        cmd_outline,
        cmd_pages,
        cmd_plan,
        cmd_probe,
        cmd_qa,
        cmd_quota,
        cmd_release,
        cmd_report,
        cmd_review,
        cmd_run,
        cmd_search,
        cmd_show,
        cmd_stats,
        cmd_status,
        cmd_structure,
        cmd_summarize,
        cmd_text,
        cmd_verify,
        cmd_vision,
    )

    p = argparse.ArgumentParser(prog="kb", description="pdf2md + md2chunk (M0)")
    p.add_argument("--version", action="version", version=f"kb {VERSION}")
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("doctor", help="kiểm tra môi trường, key, catalog, quota")
    d.add_argument("--online", action="store_true", help="gọi /key để đọc hạn mức thật")
    d.add_argument("--offline", action="store_true", help="không gọi mạng")
    d.add_argument("--refresh", action="store_true", help="tải lại catalog")
    d.add_argument("--json", action="store_true")
    d.set_defaults(func=cmd_doctor)

    g = sub.add_parser("check-golden", help="chạy bộ golden (pipeline thật) và chấm điểm theo nhóm lỗi")
    g.add_argument("--cases", help="thư mục case (mặc định tests/golden/cases)")
    g.add_argument("--only", help="chỉ chạy các case id này, cách nhau bằng dấu phẩy")
    g.add_argument("--pdf-dir", help="thư mục chứa PDF thật cho case local (hoặc biến KB_GOLDEN_PDFS)")
    g.add_argument("--require-local", action="store_true", help="case local thiếu PDF thì tính là hỏng thay vì bỏ qua")
    g.add_argument("--timeout", type=int, default=1800, help="giây tối đa cho lần chạy pipeline")
    g.add_argument("--keep", help="giữ dữ liệu trung gian ở thư mục này để soi lỗi")
    g.add_argument("--out", help="ghi báo cáo JSON ra file")
    g.add_argument("--json", action="store_true")
    g.set_defaults(func=cmd_check_golden)

    m = sub.add_parser("models", help="liệt kê model free/vision/text")
    m.add_argument("--free", action="store_true")
    m.add_argument("--vision", action="store_true")
    m.add_argument("--text", action="store_true")
    m.add_argument("--refresh", action="store_true")
    m.add_argument("--offline", action="store_true")
    m.add_argument("--json", action="store_true")
    m.set_defaults(func=cmd_models)

    q = sub.add_parser("quota", help="xem ledger/ngân sách ngày")
    q.add_argument("--online", action="store_true")
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_quota)

    pr = sub.add_parser("probe", help="S0: khám nghiệm PDF, 0 request")
    pr.add_argument("pdf")
    pr.add_argument("--source-id")
    pr.add_argument("--book")
    pr.add_argument("--out")
    pr.add_argument("--sample", type=int)
    pr.add_argument("--no-drawings", action="store_true")
    pr.add_argument("--no-save", action="store_true")
    pr.add_argument("--quiet", action="store_true")
    pr.add_argument("--json", action="store_true")
    pr.set_defaults(func=cmd_probe)

    pl = sub.add_parser("plan", help="ước tính pack/request, 0 request")
    pl.add_argument("pdf", nargs="?")
    pl.add_argument("--profile")
    pl.add_argument("--book")
    pl.add_argument("--source-id")
    pl.add_argument("--sample", type=int)
    pl.add_argument("--mode", choices=["hybrid", "cloud-all", "local-only"], default="hybrid")
    pl.add_argument("--chapters")
    pl.add_argument("--eager-figures", action="store_true")
    pl.add_argument("--no-summaries", action="store_true")
    pl.add_argument("--dry-run", action="store_true")
    pl.add_argument("--json", action="store_true")
    pl.add_argument("--quiet", action="store_true")
    pl.set_defaults(func=cmd_plan)

    st = sub.add_parser("status", help="tiến độ work.sqlite của một sách")
    st.add_argument("book")
    st.add_argument("--json", action="store_true")
    st.set_defaults(func=cmd_status)

    s1 = sub.add_parser("structure", help="S1: dựng book.v1.json từ profile, 0 request")
    s1.add_argument("book")
    s1.add_argument("--subject")
    s1.add_argument("--title")
    s1.add_argument("--lang")
    s1.add_argument("--json", action="store_true")
    s1.set_defaults(func=cmd_structure)

    s2 = sub.add_parser("pages", help="S2: ghi pages.jsonl từ profile, 0 request")
    s2.add_argument("book")
    s2.add_argument("--no-book", action="store_true", help="không dùng page_map của book.v1.json")
    s2.add_argument("--json", action="store_true")
    s2.set_defaults(func=cmd_pages)

    s3 = sub.add_parser("text", help="S3: văn bản + toán local, 0 request")
    s3.add_argument("book")
    s3.add_argument("--pages", help="ví dụ 458,68 hoặc 1-20; bỏ trống = cả sách")
    s3.add_argument("--progress", action="store_true")
    s3.add_argument("--json", action="store_true")
    s3.set_defaults(func=cmd_text)

    vi = sub.add_parser("vision", help="S6: gửi crop/trang scan lên model free vision")
    vi.add_argument("book")
    vi.add_argument("--mode", choices=["equations", "pages"], default="equations")
    vi.add_argument("--pages", help="ví dụ 458,68 hoặc 1-20; bỏ trống = mọi trang phù hợp")
    vi.add_argument("--max-requests", type=int)
    vi.add_argument("--crops-per-request", type=int, default=4)
    vi.add_argument("--write-blocks", action="store_true", help="với --mode pages: ghi vision_blocks.jsonl cho C1")
    vi.add_argument("--progress", action="store_true")
    vi.add_argument("--json", action="store_true")
    vi.set_defaults(func=cmd_vision)

    ds = sub.add_parser("describe", help="mô tả lazy một hình bằng vision")
    ds.add_argument("book")
    ds.add_argument("--figure", required=True, help="số hình, ví dụ 2.7 hoặc fig-2-7")
    ds.add_argument("--json", action="store_true")
    ds.set_defaults(func=cmd_describe)

    fe = sub.add_parser("formulas", help="S4: phát hiện công thức khó, 0 request")
    fe.add_argument("book")
    fe.add_argument("--pages", help="ví dụ 458,68 hoặc 1-20; bỏ trống = cả sách")
    fe.add_argument("--json", action="store_true")
    fe.set_defaults(func=cmd_formulas)

    fg = sub.add_parser("figures", help="S5: cắt hình + caption, 0 request")
    fg.add_argument("book")
    fg.add_argument("--pages", help="ví dụ 458,68 hoặc 1-20; bỏ trống = cả sách")
    fg.add_argument("--dpi", type=int, default=200)
    fg.add_argument("--no-write", action="store_true")
    fg.add_argument("--json", action="store_true")
    fg.set_defaults(func=cmd_figures)

    mg = sub.add_parser("merge", help="S7: ghép blocks thành Markdown theo chương, 0 request")
    mg.add_argument("book")
    mg.add_argument("--chapters", help="ví dụ 1-2; bỏ trống = mọi chương có blocks")
    mg.add_argument("--json", action="store_true")
    mg.set_defaults(func=cmd_merge)

    fm = sub.add_parser("fontmap", help="font map: suggest từ census hoặc calibrate")
    fm.add_argument("action", choices=["calibrate", "suggest"])
    fm.add_argument("book")
    fm.add_argument("--pairs")
    fm.add_argument("--max-pages", type=int)
    fm.set_defaults(func=cmd_fontmap)

    fc = sub.add_parser("fontcensus", help="S0+: đếm cặp font/ký tự cho sách mới, 0 request")
    fc.add_argument("target", help="book_id hoặc đường dẫn PDF")
    fc.add_argument("--book", help="tên sách khi target là PDF")
    fc.add_argument("--pages")
    fc.add_argument("--max-pages", type=int)
    fc.add_argument("--include-plain", action="store_true")
    fc.add_argument("--suggest", action="store_true", help="ghi configs/fontmaps/<sách>.suggested.yaml")
    fc.add_argument("--json", action="store_true")
    fc.set_defaults(func=cmd_fontcensus)

    oc = sub.add_parser("ocr", help="OCR trang scan bằng Tesseract, 0 request")
    oc.add_argument("book")
    oc.add_argument("--pages")
    oc.add_argument("--max-pages", type=int)
    oc.add_argument("--langs", default="vie+eng")
    oc.add_argument("--dpi", type=int, default=300)
    oc.add_argument("--psm", type=int, default=6)
    oc.add_argument("--quiet", action="store_true")
    oc.add_argument("--json", action="store_true")
    oc.set_defaults(func=cmd_ocr)

    im = sub.add_parser("import", help="M5: nhập DOCX/PPTX/EPUB/MD/TXT")
    im.add_argument("file")
    im.add_argument("--book")
    im.add_argument("--subject", default="unknown")
    im.add_argument("--title")
    im.add_argument("--lang")
    im.add_argument("--chunk", action="store_true", help="chạy luôn C1+C4")
    im.add_argument("--json", action="store_true")
    im.set_defaults(func=cmd_import)

    bt = sub.add_parser("batch", help="M5: xử lý cả thư mục, resume theo sha256")
    bt.add_argument("folder")
    bt.add_argument("--subject", default="unknown")
    bt.add_argument("--limit", type=int)
    bt.add_argument("--dry-run", action="store_true")
    bt.add_argument("--force", action="store_true")
    bt.add_argument("--no-figures", action="store_true")
    bt.add_argument("--ocr", choices=["off", "auto"], default="auto")
    bt.add_argument("--no-recursive", action="store_true")
    bt.add_argument("--book-map", help="JSON {tên_file: book_id}")
    bt.add_argument("--quiet", action="store_true")
    bt.add_argument("--json", action="store_true")
    bt.set_defaults(func=cmd_batch)

    rl = sub.add_parser("release", help="chốt trạng thái verified/flagged/errata từng chương")
    rl.add_argument("book")
    rl.add_argument("--json", action="store_true")
    rl.set_defaults(func=cmd_release)

    ev = sub.add_parser("eval", help="đo recall@k và cấu trúc công thức, 0 request")
    ev.add_argument("book")
    ev.add_argument("--only", choices=["all", "recall", "formulas"], default="all")
    ev.add_argument("--k", type=int, default=8)
    ev.add_argument("--max-queries", type=int, default=30)
    ev.add_argument("--sample", type=int, default=30)
    ev.add_argument("--questions", help="JSON câu hỏi vàng [{q, chunk_id}]")
    ev.add_argument("--json", action="store_true")
    ev.set_defaults(func=cmd_eval)

    sm = sub.add_parser("summarize", help="M6: tóm tắt chương/sách (offline hoặc cloud)")
    sm.add_argument("book")
    sm.add_argument("--level", choices=["chapter", "book"], default="chapter")
    sm.add_argument("--offline", action="store_true", help="trích xuất local, 0 request")
    sm.add_argument("--max-requests", type=int, default=40)
    sm.add_argument("--quiet", action="store_true")
    sm.add_argument("--json", action="store_true")
    sm.set_defaults(func=cmd_summarize)

    cp = sub.add_parser("compose", help="M6: tổng hợp chương mới từ nhiều nguồn có trích dẫn")
    cp.add_argument("book", help="book_id đích")
    cp.add_argument("--query", required=True)
    cp.add_argument("--sources", required=True, help="book_id nguồn, phân cách bằng dấu phẩy")
    cp.add_argument("--subject", default="unknown")
    cp.add_argument("--title")
    cp.add_argument("--k", type=int, default=12)
    cp.add_argument("--offline", action="store_true", help="trích xuất local, 0 request")
    cp.add_argument("--max-requests", type=int, default=2)
    cp.add_argument("--json", action="store_true")
    cp.set_defaults(func=cmd_compose)

    run = sub.add_parser("run", help="chạy S0→S3 + S7; --chunk thêm C1+C4")
    run.add_argument("pdf")
    run.add_argument("--book")
    run.add_argument("--source-id")
    run.add_argument("--subject")
    run.add_argument("--mode", choices=["hybrid", "cloud-all", "local-only"], default="hybrid")
    run.add_argument("--chapters")
    run.add_argument("--max-requests", type=int)
    run.add_argument("--refresh", action="store_true", help="probe lại PDF và ghi đè profile")
    run.add_argument("--no-text", action="store_true", help="bỏ S3, chỉ chạy S0→S2")
    run.add_argument("--chunk", action="store_true", help="sau S7 chạy luôn C1 chunk + C4 index")
    run.add_argument("--ocr", choices=["off", "auto"], default="auto", help="OCR trang scan nếu có Tesseract")
    run.add_argument("--ocr-langs", default="vie+eng")
    run.add_argument("--progress", action="store_true", help="in tiến độ S3 theo trang")
    run.add_argument("--dry-run", action="store_true")
    run.add_argument("--json", action="store_true")
    run.set_defaults(func=cmd_run)

    ck = sub.add_parser("chunk", help="C1: chia chunk.v2 từ blocks, 0 request")
    ck.add_argument("book")
    ck.add_argument("--target-tokens", type=int, default=700)
    ck.add_argument("--max-tokens", type=int, default=1000)
    ck.add_argument("--config-version", default="v2")
    ck.add_argument("--no-validate", action="store_true")
    ck.add_argument("--json", action="store_true")
    ck.set_defaults(func=cmd_chunk)

    ix = sub.add_parser("index", help="C4: dựng SQLite FTS5/BM25, 0 request")
    ix.add_argument("book")
    ix.add_argument("--embed", choices=["off", "auto"], default="off")
    ix.add_argument("--json", action="store_true")
    ix.set_defaults(func=cmd_index)

    se = sub.add_parser("search", help="C4: tìm BM25, in JSON cho Claude Code")
    se.add_argument("query")
    se.add_argument("--book")
    se.add_argument("--subject")
    se.add_argument("--chapter", type=int)
    se.add_argument("--type", help="concept|example|quiz|problem|summary|equations|figure|answer")
    se.add_argument("--k", type=int, default=8)
    se.add_argument("--json", action="store_true")
    se.set_defaults(func=cmd_search)

    sh = sub.add_parser("show", help="C7: in đầy đủ một chunk")
    sh.add_argument("chunk_id")
    sh.add_argument("--json", action="store_true")
    sh.set_defaults(func=cmd_show)

    ol = sub.add_parser("outline", help="C5/C7: in cây chương/mục")
    ol.add_argument("target", help="book_id hoặc đường dẫn library/môn/sách")
    ol.add_argument("--chapter", type=int)
    ol.add_argument("--json", action="store_true")
    ol.set_defaults(func=cmd_outline)

    qa = sub.add_parser("qa", help="S8: QA chunk, 0 request")
    qa.add_argument("book")
    qa.add_argument("--json", action="store_true")
    qa.set_defaults(func=cmd_qa)

    vf = sub.add_parser("verify", help="S8: kiểm hash nguồn/chunk, 0 request")
    vf.add_argument("book")
    vf.add_argument("--no-source", action="store_true", help="bỏ kiểm SHA của PDF gốc")
    vf.add_argument("--json", action="store_true")
    vf.set_defaults(func=cmd_verify)

    st = sub.add_parser("stats", help="C6: quét library, ghi catalog.json")
    st.add_argument("--json", action="store_true")
    st.set_defaults(func=cmd_stats)

    rp = sub.add_parser("report", help="báo cáo artifact + quota")
    rp.add_argument("book")
    rp.add_argument("--json", action="store_true")
    rp.set_defaults(func=cmd_report)

    rv = sub.add_parser("review", help="liệt kê chunk cần duyệt")
    rv.add_argument("book")
    rv.add_argument("--chapter", type=int)
    rv.add_argument("--limit", type=int, default=40)
    rv.add_argument("--json", action="store_true")
    rv.set_defaults(func=cmd_review)

    au = sub.add_parser("audit", help="S8: gộp QA + verify + quota")
    au.add_argument("book")
    au.add_argument("--json", action="store_true")
    au.set_defaults(func=cmd_audit)

    bn = sub.add_parser("bench", help="smoke bench vision có giới hạn request")
    bn.add_argument("book")
    bn.add_argument("--pages", help="ví dụ 68 hoặc 68,458")
    bn.add_argument("--max-requests", type=int, default=3)
    bn.add_argument("--json", action="store_true")
    bn.set_defaults(func=cmd_bench)
    return p
