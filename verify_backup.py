"""SQLite yedeğini geçici bir kopyada doğrular. Python 3.10+."""
import argparse
import json
import shutil
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

REQUIRED = {"tickets": {"id","computer","category","description","resolution","closed_at"},
            "events": {"id","ticket_id","message"}, "articles": {"id","title","steps","ticket_id"}}


def verify(path):
    report = {"time": datetime.now(timezone.utc).isoformat(), "valid": False, "checks": []}
    try:
        with TemporaryDirectory() as directory:
            target = Path(directory) / "restored.sqlite3"
            shutil.copyfile(path, target)
            if target.stat().st_size < 100:
                raise ValueError("Dosya boş veya eksik.")
            with closing(sqlite3.connect(target.as_uri()+"?mode=ro", uri=True)) as db:
                db.execute("PRAGMA trusted_schema=OFF")
                if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise ValueError("SQLite bütünlük hatası.")
                report["checks"].append("SQLite bütünlüğü")
                tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                required = REQUIRED.copy()
                if tables & {"assets","asset_events"}:
                    required.update(assets={"serial","state"},asset_events={"serial","action","detail"})
                for table, fields in required.items():
                    columns = {r[1] for r in db.execute(f"PRAGMA table_info({table})")}
                    if table not in tables or fields - columns:
                        raise ValueError("Eksik tablo veya alan: " + table)
                if db.execute("PRAGMA foreign_key_check").fetchone():
                    raise ValueError("Geçersiz kayıt ilişkisi.")
                report["checks"].append("Şema ve kayıt ilişkileri")
                report["counts"] = {t: db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in required}
                sample = db.execute("SELECT id,resolution FROM tickets ORDER BY (closed_at IS NOT NULL) DESC,id LIMIT 1").fetchone()
                if sample:
                    report["sample"] = {"id": sample[0], "has_resolution": bool(sample[1]), "events":
                                        db.execute("SELECT COUNT(*) FROM events WHERE ticket_id=?", (sample[0],)).fetchone()[0]}
                report["checks"].append("Geri yüklenen kayıtlara okuma erişimi")
        report["valid"] = True
    except (OSError, sqlite3.Error, ValueError) as error:
        report["error"] = str(error)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    args = parser.parse_args()
    result = verify(args.backup)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["valid"] else 1)
