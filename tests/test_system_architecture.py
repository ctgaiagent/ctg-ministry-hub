import os
import sqlite3
import tempfile
import unittest

from baptismal.database import DatabaseManager
from core.safe_storage import atomic_write_json, cached_read_json, cached_read_text, clear_storage_caches
from core.system_health import run_full_system_diagnostics


class TestSystemArchitectureAndReliability(unittest.TestCase):
    def test_atomic_json_and_cached_readers(self) -> None:
        clear_storage_caches()
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "state.json")
            payload = {"parish": "LIPAY NORTE PARISH", "count": 42, "items": ["A", "B"]}
            self.assertTrue(atomic_write_json(p, payload))
            read1 = cached_read_json(p, {})
            self.assertEqual(read1, payload)
            # Mutating returned dict must not corrupt cache
            read1["count"] = 999
            read2 = cached_read_json(p, {})
            self.assertEqual(read2["count"], 42)

            css_p = os.path.join(td, "sample.css")
            with open(css_p, "w", encoding="utf-8") as fh:
                fh.write("body { color: #fff; }")
            self.assertEqual(cached_read_text(css_p), "body { color: #fff; }")

    def test_sqlite_wal_mode_enabled(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db_file = os.path.join(td, "wal_test.db")
            db = DatabaseManager(f"sqlite:///{db_file}")
            db.execute("CREATE TABLE IF NOT EXISTS ping (id INTEGER PRIMARY KEY, msg TEXT)")
            db.execute("INSERT INTO ping (msg) VALUES (%s)", ("ok",))
            row = db.fetch_one("SELECT msg FROM ping WHERE id = 1")
            self.assertEqual(row["msg"], "ok")
            conn = sqlite3.connect(db_file)
            jmode = str(conn.execute("PRAGMA journal_mode").fetchone()[0]).lower()
            conn.close()
            self.assertEqual(jmode, "wal")

    def test_system_health_diagnostics_and_requirements(self) -> None:
        diag = run_full_system_diagnostics(".")
        self.assertEqual(diag["missing_modules"], 0)
        self.assertEqual(diag["missing_workbooks"], 0)
        self.assertEqual(diag["healthy_databases"], 2)
        self.assertTrue(diag["census_cache"]["synced"])
        self.assertTrue(os.path.exists("requirements.txt"))
        req_txt = open("requirements.txt", encoding="utf-8").read().lower()
        self.assertIn("streamlit", req_txt)
        self.assertIn("openpyxl", req_txt)
        self.assertNotIn("nicegui", req_txt)


if __name__ == "__main__":
    unittest.main()
