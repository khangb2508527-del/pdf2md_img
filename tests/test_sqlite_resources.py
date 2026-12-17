"""B4: mở/đóng SQLite 1.000 lần không rò rỉ, không ResourceWarning."""
import warnings

from kb.core.sqlite import connect


def test_open_close_many_times(tmp_path):
    db = tmp_path / "many.sqlite"
    with warnings.catch_warnings():
        warnings.simplefilter("error", ResourceWarning)
        for _ in range(1000):
            with connect(db) as conn:
                conn.execute("SELECT 1").fetchone()
    assert db.exists()


def test_commit_and_rollback(tmp_path):
    db = tmp_path / "tx.sqlite"
    with connect(db) as conn:
        conn.execute("CREATE TABLE t(x INTEGER)")
        conn.execute("INSERT INTO t VALUES(1)")
    with connect(db) as conn:
        assert conn.execute("SELECT COUNT(*) AS n FROM t").fetchone()["n"] == 1
    try:
        with connect(db) as conn:
            conn.execute("INSERT INTO t VALUES(2)")
            raise RuntimeError("boom")
    except RuntimeError:
        pass
    with connect(db) as conn:
        assert conn.execute("SELECT COUNT(*) AS n FROM t").fetchone()["n"] == 1
