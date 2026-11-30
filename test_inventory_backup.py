import hashlib
import json
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import app
import inventory
from verify_backup import verify


class ServiceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        old_path = app.DATABASE
        self.addCleanup(setattr, app, "DATABASE", old_path)
        app.DATABASE = self.root/"test.sqlite3"
        app.initialize()

    def save(self, action, serial="A", **fields):
        with app.database() as db:
            inventory.save(db, dict(action=action,serial=serial,**fields), app.timestamp())

    def test_service_and_loan_cycle(self):
        for serial in ("A","B"):
            self.save("Kaydet",serial,model="Terminal",warranty="2099-11-01")
        self.save("Teslim",holder="Depo",revision=0)
        self.save("Servise gönder",holder="Servis",revision=1)
        self.save("Geçici teslim","B",related="A",holder="Depo",revision=0)
        with self.assertRaises(ValueError):
            self.save("Teslim",holder="Başka",revision=2)
        self.save("Servisten al",revision=2)
        self.save("Teslim",holder="Depo",revision=3)
        self.save("İade","B",revision=1)
        with app.database() as db:
            self.assertEqual(db.execute("SELECT state,holder FROM assets ORDER BY serial").fetchall()[0]["holder"],"Depo")
            self.assertEqual(db.execute("SELECT state FROM assets WHERE serial='B'").fetchone()[0],"Stokta")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM asset_events").fetchone()[0],8)
            self.assertIn("Geçerli",inventory.page(db,"A"))

    def test_validation_rollback(self):
        with self.assertRaises(ValueError):
            self.save("Kaydet",model="Test",warranty="2025-15-47")
        self.save("Kaydet",model="<img>",warranty="2000-01-01")
        for action, kw in [("Kaydet",{"model":"X"}),("Teslim",{"holder":"Depo","revision":7}),
                           ("Geçici teslim",{"holder":"Depo","revision":0,"related":"Y"})]:
            with self.assertRaises(ValueError):
                self.save(action,**kw)
        with app.database() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM asset_events").fetchone()[0],1)
            self.assertIn("&lt;img&gt;",inventory.page(db,"A"))
            self.assertIn("Süresi doldu",inventory.page(db,"A"))

    def test_http_ticket_to_backup(self):
        server = app.ThreadingHTTPServer(("127.0.0.1",0),app.Handler)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        root = f"http://127.0.0.1:{server.server_port}"
        def post(path,obj):
            req = Request(root+path,data=json.dumps(obj).encode(),headers={"Content-Type":"application/json"})
            with urlopen(req) as response:
                return json.load(response)
        with urlopen(root+"/") as response:
            self.assertIn(b"/cihazlar",response.read())
        post("/api/assets",dict(action="Kaydet",serial="TEST-01",model="Terminal"))
        with self.assertRaises(HTTPError) as err:
            post("/api/assets",dict(action="Kaydet",serial="test-01",model="Terminal"))
        self.assertEqual(err.exception.code,400)
        with urlopen(root+"/cihazlar?serial=TEST-01") as response:
            self.assertIn("Hareket geçmişi",response.read().decode())
        ticket = post("/api/tickets",dict(computer="TEST-01",category="Donanım",priority="Normal",description="Ekran"))
        post(f"/api/tickets/{ticket['id']}/update",dict(stage="İşlemde",owner="Test",note="Kontrol",revision=0))
        post(f"/api/tickets/{ticket['id']}/close",dict(resolution="Kablo değiştirildi"))
        path = self.root/"restored.sqlite3"
        with urlopen(root+"/backup") as response:
            path.write_bytes(response.read())
        before = hashlib.sha256(path.read_bytes()).digest()
        report = verify(path)
        self.assertTrue(report["valid"], report)
        self.assertEqual(report["counts"]["assets"],1)
        self.assertEqual(report["sample"],dict(id=ticket["id"],has_resolution=True,events=1))
        self.assertEqual(before,hashlib.sha256(path.read_bytes()).digest())

    def test_backup_failures(self):
        path = self.root/"broken.sqlite3"
        self.assertFalse(verify(path)["valid"])
        for content in (b"", b"broken"*80):
            path.write_bytes(content)
            self.assertFalse(verify(path)["valid"])
        path.unlink()
        with closing(sqlite3.connect(path)) as db:
            db.execute("CREATE TABLE example(id)")
        self.assertFalse(verify(path)["valid"])

    def test_legacy_and_orphan(self):
        with app.database() as db:
            db.execute("DROP TABLE asset_events")
            db.execute("DROP TABLE assets")
        self.assertTrue(verify(app.DATABASE)["valid"])
        app.initialize()
        with app.database() as db:
            db.execute("INSERT INTO events(ticket_id,created_at,message) VALUES(999,'now','x')")
        self.assertFalse(verify(app.DATABASE)["valid"])
