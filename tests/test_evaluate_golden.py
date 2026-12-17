"""C1: câu hỏi vàng khóa theo (page, section), báo riêng tự giám sát và bộ vàng."""
import json

from kb.md2chunk.index import build_index


def _chunk(cid, section, text, page=1):
    return {
        "chunk_id": cid,
        "book_id": "b",
        "subject": "physics",
        "chapter": 1,
        "section": section,
        "type": "concept",
        "lang": "vi",
        "pages": [page],
        "text": text,
        "citation": f"B, tr. {page}",
        "confidence": 0.9,
        "needs_review": False,
        "content_hash": cid,
    }


def test_gold_questions_by_page_and_section(tmp_path, monkeypatch):
    import kb.md2chunk.evaluate as ev

    chunks = [
        _chunk(
            "b:1:1.1:0001",
            "1.1 Gia tốc",
            "Gia tốc là đạo hàm của vận tốc theo thời gian. " * 12 + "zephyrometer",
        ),
        _chunk(
            "b:1:1.2:0002",
            "1.2 Bài tập",
            "Bài tập tính vận tốc trung bình khi biết quãng đường và thời gian. " * 12
            + "quixotism",
        ),
    ]
    work = tmp_path / "work"
    work.mkdir()
    (work / "chunks.v2.jsonl").write_text(
        "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in chunks), encoding="utf-8"
    )
    golden = tmp_path / "questions.json"
    golden.write_text(
        json.dumps(
            {
                "book_id": "b",
                "questions": [
                    {"q": "Gia tốc là đạo hàm của gì?", "page": 1, "section": "1.1"},
                    {"q": "Bài tập yêu cầu tính gì?", "page": 1, "section": "1.2 Bài tập"},
                    {"q": "Câu không có đích", "page": 99, "section": "9.9"},
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    db = tmp_path / "index.sqlite"
    build_index(chunks, db)

    monkeypatch.setattr(ev, "book_work_dir", lambda _book: work)
    monkeypatch.setattr(ev, "BENCH_DIR", tmp_path / "bench")
    monkeypatch.setattr(ev, "golden_questions_path", lambda _book: golden)

    report = ev.evaluate_recall("b", k=2, index_path=db)
    assert report["golden"]["queries"] == 2
    assert report["unresolved_gold_questions"] == 1
    assert report["self_supervised"] is not None
    assert report["mode"] == "golden"
    assert report["rows"][0]["target_page"] == 1


def test_golden_file_loader_accepts_heading_key(tmp_path):
    import kb.md2chunk.evaluate as ev

    path = tmp_path / "q.json"
    path.write_text(
        json.dumps({"questions": [{"query": "Hỏi gì?", "page": [2, 3], "heading": "2.1"}]}),
        encoding="utf-8",
    )
    rows = ev.load_questions(path)
    assert rows == [{"q": "Hỏi gì?", "page": [2, 3], "section": "2.1"}]
