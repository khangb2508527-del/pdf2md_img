"""C4: chỉ mục BM25/FTS5 cho chunk, mặc định 0 request.

FTS5 là nguồn xếp hạng chính. Nếu bản SQLite không có FTS5, rơi về quét token
đơn giản để `kb search` vẫn dùng được.
"""
from __future__ import annotations

import contextlib
import json
import re
import sqlite3
import os
import tempfile
from pathlib import Path
from typing import Any, Iterable

from ..core.sqlite import open_connection

LATEX_CMD = re.compile(r"\\([A-Za-z]+)")
TOKEN = re.compile(r"[0-9A-Za-zÀ-ỹ]+", re.UNICODE)


def normalize_text(text: str) -> str:
    """Thêm tên lệnh LaTeX dạng chữ để `\\rho` tìm được bằng `rho`."""
    text = text or ""
    extra = " ".join(LATEX_CMD.findall(text))
    text = LATEX_CMD.sub(lambda m: f" {m.group(1)} ", text)
    text = text.replace("$", " ").replace("{", " ").replace("}", " ")
    return (text + " " + extra).strip()


def _connect(db_path: Path):
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return contextlib.closing(open_connection(db_path))


def _has_fts5(conn: sqlite3.Connection) -> bool:
    try:
        conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS __fts_probe USING fts5(x)")
        conn.execute("DROP TABLE IF EXISTS __fts_probe")
        return True
    except sqlite3.OperationalError:
        return False


def build_index(chunks: Iterable[dict[str, Any]], db_path: str | Path) -> dict[str, Any]:
    """Build and validate a sibling database before atomically replacing the live index.

    The old index remains available if schema creation, insertion, validation, or
    the final replace fails. The temporary file lives beside the destination so
    os.replace stays on the same filesystem.
    """
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    chunks = list(chunks)

    fd, temp_name = tempfile.mkstemp(
        prefix=f".{db_path.name}.", suffix=".building", dir=str(db_path.parent)
    )
    os.close(fd)
    temp_path = Path(temp_name)
    # SQLite expects to create/manage the database itself.
    temp_path.unlink(missing_ok=True)
    conn = None
    try:
        conn = open_connection(temp_path)
        fts = _has_fts5(conn)
        conn.executescript(
            """
            CREATE TABLE chunks (
                chunk_id TEXT PRIMARY KEY,
                book_id TEXT,
                subject TEXT,
                chapter INTEGER,
                section TEXT,
                type TEXT,
                lang TEXT,
                pages TEXT,
                citation TEXT,
                confidence REAL,
                needs_review INTEGER,
                text TEXT,
                text_norm TEXT,
                body TEXT
            );
            CREATE INDEX idx_chunks_book ON chunks(book_id);
            CREATE INDEX idx_chunks_subject ON chunks(subject);
            CREATE INDEX idx_chunks_chapter ON chunks(chapter);
            CREATE INDEX idx_chunks_type ON chunks(type);
            """
        )
        if fts:
            conn.execute("CREATE VIRTUAL TABLE chunks_fts USING fts5(chunk_id UNINDEXED, text_norm)")
        rows = []
        for chunk in chunks:
            text = str(chunk.get("text") or "")
            norm = normalize_text(text)
            rows.append(
                (
                    chunk["chunk_id"],
                    chunk.get("book_id"),
                    chunk.get("subject"),
                    chunk.get("chapter"),
                    chunk.get("section"),
                    chunk.get("type"),
                    chunk.get("lang"),
                    json.dumps(chunk.get("pages") or []),
                    chunk.get("citation") or "",
                    float(chunk.get("confidence") or 0),
                    1 if chunk.get("needs_review") else 0,
                    text,
                    norm,
                    json.dumps(chunk, ensure_ascii=False),
                )
            )
        conn.executemany("INSERT INTO chunks VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        if fts:
            conn.executemany(
                "INSERT INTO chunks_fts (chunk_id, text_norm) VALUES (?,?)",
                [(r[0], r[12]) for r in rows],
            )
        conn.commit()

        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        actual_rows = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
        if integrity != "ok" or actual_rows != len(rows):
            raise sqlite3.DatabaseError(
                f"temporary index validation failed: integrity={integrity!r}, "
                f"rows={actual_rows}, expected={len(rows)}"
            )
        if fts:
            fts_rows = conn.execute("SELECT COUNT(*) FROM chunks_fts").fetchone()[0]
            if fts_rows != len(rows):
                raise sqlite3.DatabaseError(
                    f"temporary FTS index row count mismatch: {fts_rows} != {len(rows)}"
                )
        # Flush WAL contents into the main database before closing and replacing.
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.close()
        conn = None
        with temp_path.open("rb+") as handle:
            os.fsync(handle.fileno())
        os.replace(temp_path, db_path)
        return {"db": str(db_path), "chunks": len(chunks), "fts5": fts}
    finally:
        if conn is not None:
            conn.close()
        for suffix in ("", "-wal", "-shm"):
            Path(str(temp_path) + suffix).unlink(missing_ok=True)


def _fts_query(query: str) -> str:
    terms = [t for t in TOKEN.findall(query or "") if t]
    if not terms:
        return ""
    # OR các từ để không bỏ sót; BM25 vẫn xếp hạng theo số khớp.
    return " OR ".join(f'"{t}"' for t in terms)


def search_index(
    query: str,
    db_path: str | Path,
    *,
    k: int = 8,
    subject: str | None = None,
    book: str | None = None,
    chapter: int | None = None,
    type_: str | None = None,
) -> list[dict[str, Any]]:
    db_path = Path(db_path)
    if not db_path.exists():
        return []
    with _connect(db_path) as conn:
        fts = _has_fts5(conn)
        filters: list[str] = []
        params: list[Any] = []
        if subject:
            filters.append("c.subject = ?")
            params.append(subject)
        if book:
            filters.append("c.book_id = ?")
            params.append(book)
        if chapter is not None:
            filters.append("c.chapter = ?")
            params.append(chapter)
        if type_:
            filters.append("c.type = ?")
            params.append(type_)
        where = (" WHERE " + " AND ".join(filters)) if filters else ""
        results: list[dict[str, Any]] = []
        if fts and _fts_query(query):
            sql = (
                "SELECT c.body AS body, bm25(chunks_fts) AS score FROM chunks_fts "
                "JOIN chunks c ON c.chunk_id = chunks_fts.chunk_id "
                f"WHERE chunks_fts MATCH ?{where} ORDER BY score LIMIT ?"
            )
            try:
                cur = conn.execute(sql, [_fts_query(query), *params, k])
                for row in cur.fetchall():
                    item = json.loads(row["body"])
                    item["score"] = round(float(row["score"]), 4)
                    results.append(item)
            except sqlite3.OperationalError:
                results = []
        if not results:
            results = _fallback_search(conn, query, where, params, k)
    return results


def _fallback_search(conn: sqlite3.Connection, query: str, where: str, params: list[Any], k: int) -> list[dict[str, Any]]:
    terms = [t.lower() for t in TOKEN.findall(query or "")]
    if not terms:
        return []
    sql = f"SELECT c.body AS body, c.text_norm AS text_norm FROM chunks c{where}"
    rows = conn.execute(sql, params).fetchall()
    scored = []
    for row in rows:
        norm = (row["text_norm"] or "").lower()
        score = sum(norm.count(t) for t in terms)
        if score:
            item = json.loads(row["body"])
            item["score"] = -float(score)
            scored.append((score, item))
    scored.sort(key=lambda p: p[0], reverse=True)
    return [item for _, item in scored[:k]]


def get_chunk(db_path: str | Path, chunk_id: str) -> dict[str, Any] | None:
    db_path = Path(db_path)
    if not db_path.exists():
        return None
    with _connect(db_path) as conn:
        row = conn.execute("SELECT body FROM chunks WHERE chunk_id = ?", (chunk_id,)).fetchone()
    return json.loads(row["body"]) if row else None
