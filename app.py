import json
import os
import re
import sqlite3
import sys
import webbrowser
from urllib.parse import urlsplit, parse_qs

import knowledge
import inventory
from contextlib import contextmanager
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATABASE = Path(os.environ.get("BT_DATABASE", ROOT / "talepler.sqlite3"))
CATEGORIES = ("Donanım", "Yazılım", "Ağ / İnternet", "Hesap / Erişim", "Diğer")
PRIORITIES = ("Düşük", "Normal", "Yüksek")


@contextmanager
def database():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize():
    with database() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS tickets (
                id INTEGER PRIMARY KEY,
                computer TEXT NOT NULL,
                category TEXT NOT NULL,
                priority TEXT NOT NULL,
                description TEXT NOT NULL,
                created_at TEXT NOT NULL,
                closed_at TEXT,
                resolution TEXT,
                CHECK ((closed_at IS NULL) = (resolution IS NULL))
            )
        """)


        knowledge.initialize(connection, timestamp())
        inventory.initialize(connection)
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(tickets)")}
        if "stage" not in columns:
            connection.execute("ALTER TABLE tickets ADD COLUMN stage TEXT NOT NULL DEFAULT 'Yeni'")
        if "owner" not in columns:
            connection.execute("ALTER TABLE tickets ADD COLUMN owner TEXT NOT NULL DEFAULT ''")
        if "revision" not in columns:
            connection.execute("ALTER TABLE tickets ADD COLUMN revision INTEGER NOT NULL DEFAULT 0")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL REFERENCES tickets(id),
                created_at TEXT NOT NULL, message TEXT NOT NULL
            )
        """)
        connection.execute("CREATE INDEX IF NOT EXISTS events_ticket ON events(ticket_id, id)")


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def field(data, name, maximum, label):
    value = data.get(name)
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= maximum:
        raise ValueError(f"{label} 1–{maximum} karakter olmalı.")
    return value.strip()


class Handler(BaseHTTPRequestHandler):
    def respond(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def json(self, status, data):
        self.respond(status, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def do_GET(self):
        route = urlsplit(self.path).path
        assets = {
            "/bilgi-bankasi": ("knowledge.html", "text/html"),
            "/knowledge.js": ("knowledge.js", "text/javascript"),
            "/": ("index.html", "text/html"),
            "/style.css": ("style.css", "text/css"),
            "/app.js": ("app.js", "text/javascript"),
        }
        history = re.fullmatch(r"/api/tickets/([1-9][0-9]{0,17})/events", self.path)
        if self.path == "/backup":
            import tempfile
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "backup.sqlite3"
                with database() as source:
                    target = sqlite3.connect(path)
                    try:
                        source.backup(target)
                    finally:
                        target.close()
                self.respond(200, path.read_bytes(), "application/octet-stream")
            return
        if route == "/cihazlar":
            serial = parse_qs(urlsplit(self.path).query).get("serial", [""])[0]
            with database() as connection:
                body = inventory.page(connection, serial)
            self.respond(200, body.encode(), "text/html; charset=utf-8")
            return
        if history:
            with database() as connection:
                rows = connection.execute("SELECT created_at, message FROM events WHERE ticket_id=? ORDER BY id", (int(history[1]),)).fetchall()
            self.json(200, {"events": [dict(row) for row in rows]})
            return
        if route == "/api/articles":
            with database() as connection:
                rows = connection.execute("SELECT * FROM articles ORDER BY updated_at DESC, id DESC").fetchall()
            self.json(200, {"articles": [dict(row) for row in rows], "categories": CATEGORIES})
            return
        if route in assets:
            filename, mime = assets[route]
            self.respond(200, (ROOT / "static" / filename).read_bytes(), mime + "; charset=utf-8")
        elif self.path == "/api/tickets":
            with database() as connection:
                rows = connection.execute("SELECT * FROM tickets ORDER BY id DESC").fetchall()
            self.json(200, {"tickets": [dict(row) for row in rows]})
        else:
            self.json(404, {"error": "Sayfa bulunamadı."})

    def do_POST(self):
        closing = re.fullmatch(r"/api/tickets/([1-9][0-9]{0,17})/(close|update)", self.path)
        article = re.fullmatch(r"/api/articles(?:/([1-9][0-9]{0,17}))?", self.path)
        if self.path not in ("/api/tickets", "/api/assets") and not closing and not article:
            self.json(404, {"error": "İşlem bulunamadı."})
            return
        if self.headers.get_content_type() != "application/json":
            self.json(415, {"error": "İstek JSON biçiminde olmalı."})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= (131072 if article else 32768):
                raise ValueError("İstek boyutu geçersiz.")
            try:
                data = json.loads(self.rfile.read(size).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as error:
                raise ValueError("İstek okunamadı.") from error
            if not isinstance(data, dict):
                raise ValueError("Talep bilgileri geçersiz.")
            if self.path == "/api/assets":
                with database() as connection:
                    inventory.save(connection, data, timestamp())
                self.json(200, {"serial": data["serial"]})
            elif article:
                self.save_article(int(article[1]) if article[1] else None, data)
            elif closing and closing[2] == "update":
                self.update_ticket(int(closing[1]), data)
            elif closing:
                self.close_ticket(int(closing[1]), data)
            else:
                self.create_ticket(data)
        except ValueError as error:
            self.json(400, {"error": str(error)})
        except sqlite3.Error:
            self.json(500, {"error": "Veritabanı işlemi tamamlanamadı. Tekrar deneyin."})

    def save_article(self, article_id, data):
        title = field(data, "title", 140, "Başlık")
        symptom = field(data, "symptom", 2000, "Belirti")
        steps = field(data, "steps", 6000, "Çözüm adımları")
        category = data.get("category")
        if category not in CATEGORIES:
            raise ValueError("Kategori seçin.")
        values = (title, category, symptom, steps, timestamp())
        with database() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if article_id is None:
                source = data.get("ticket_id")
                if source is not None:
                    if type(source) is not int or not 0 < source < 2**63 or not connection.execute(
                        "SELECT 1 FROM tickets WHERE id=? AND closed_at IS NOT NULL", (source,)
                    ).fetchone():
                        raise ValueError("Kapatılmış bir talep seçin.")
                    if connection.execute("SELECT 1 FROM articles WHERE ticket_id=?", (source,)).fetchone():
                        self.json(409, {"error": "Bu talebin rehberi mevcut. Sayfayı yenileyin."})
                        return
                article_id = connection.execute(
                    "INSERT INTO articles(title,category,symptom,steps,updated_at,ticket_id) VALUES(?,?,?,?,?,?)",
                    (*values, source),
                ).lastrowid
                status = 201
            else:
                revision = data.get("revision")
                if type(revision) is not int or not 0 <= revision < 2**63:
                    raise ValueError("Geçersiz rehber sürümü.")
                changed = connection.execute(
                    "UPDATE articles SET title=?,category=?,symptom=?,steps=?,updated_at=?,revision=revision+1 WHERE id=? AND revision=?",
                    (*values, article_id, revision),
                ).rowcount
                if not changed:
                    self.json(409, {"error": "Rehber değişmiş olabilir. Sayfayı yenileyip tekrar açın."})
                    return
                status = 200
        self.json(status, {"id": article_id})

    def create_ticket(self, data):
        computer = field(data, "computer", 40, "Bilgisayar numarası")
        description = field(data, "description", 1500, "Açıklama")
        category, priority = data.get("category"), data.get("priority")
        if category not in CATEGORIES or priority not in PRIORITIES:
            raise ValueError("Geçerli bir sorun türü ve öncelik seçin.")
        with database() as connection:
            cursor = connection.execute(
                "INSERT INTO tickets (computer, category, priority, description, created_at) VALUES (?, ?, ?, ?, ?)",
                (computer, category, priority, description, timestamp()),
            )
            ticket_id = cursor.lastrowid
        self.json(201, {"id": ticket_id})

    def update_ticket(self, ticket_id, data):
        stage = data.get("stage")
        owner = data.get("owner", "")
        note = data.get("note", "")
        if stage not in ("Yeni", "İşlemde", "Beklemede"):
            raise ValueError("Geçerli bir aşama seçin.")
        if not isinstance(owner, str) or len(owner) > 80 or not isinstance(note, str) or len(note) > 1500:
            raise ValueError("Sorumlu veya not alanı geçersiz.")
        owner, note = owner.strip(), note.strip()
        with database() as connection:
            connection.execute("BEGIN IMMEDIATE")
            old = connection.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
            if not old:
                self.json(404, {"error": "Talep bulunamadı."})
                return
            if old["closed_at"] or old["revision"] != data.get("revision"):
                self.json(409, {"error": "Talep değişti. Ayrıntıları kapatıp listeyi yenileyin."})
                return
            changes = []
            if old["stage"] != stage:
                changes.append(f"Aşama · {old['stage']} → {stage}")
            if old["owner"] != owner:
                changes.append("Sorumlu · " + (owner or "Atama kaldırıldı"))
            if note:
                changes.append(note)
            if not changes:
                raise ValueError("Bir değişiklik yapın veya çalışma notu girin.")
            connection.execute("UPDATE tickets SET owner=?, stage=?, revision=revision+1 WHERE id=?", (owner, stage, ticket_id))
            connection.execute("INSERT INTO events(ticket_id, created_at, message) VALUES(?, ?, ?)", (ticket_id, timestamp(), "\n".join(changes)))
        self.json(200, {"id": ticket_id})

    def close_ticket(self, ticket_id, data):
        resolution = field(data, "resolution", 1500, "Çözüm notu")
        with database() as connection:
            changed = connection.execute(
                "UPDATE tickets SET resolution = ?, closed_at = ? WHERE id = ? AND closed_at IS NULL",
                (resolution, timestamp(), ticket_id),
            ).rowcount
            exists = changed or connection.execute("SELECT 1 FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
        if changed:
            self.json(200, {"id": ticket_id})
        elif exists:
            self.json(409, {"error": "Bu talep zaten kapatılmış."})
        else:
            self.json(404, {"error": "Talep bulunamadı."})


if __name__ == "__main__":
    initialize()
    port = int(os.environ.get("BT_PORT", "8000"))
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"BT Destek Masası: http://127.0.0.1:{server.server_port}", flush=True)
        if "--open" in sys.argv:
            webbrowser.open(f"http://127.0.0.1:{server.server_port}/")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
