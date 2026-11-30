"""Cihaz zimmeti ve servis hareketleri. İşlem sınırı çağıran bağlantıya aittir."""
from datetime import date
from html import escape
from urllib.parse import urlencode

STATES = {"Stokta": ("Teslim", "Servise gönder", "Geçici teslim"),
          "Zimmette": ("İade", "Servise gönder"), "Serviste": ("Servisten al",),
          "Geçici zimmet": ("İade",)}
RESULT = {"Teslim": "Zimmette", "Geçici teslim": "Geçici zimmet",
          "İade": "Stokta", "Servise gönder": "Serviste", "Servisten al": "Stokta"}


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS assets(
        serial TEXT PRIMARY KEY COLLATE NOCASE, model TEXT NOT NULL, warranty TEXT NOT NULL,
        state TEXT NOT NULL DEFAULT 'Stokta', holder TEXT NOT NULL DEFAULT '',
        related TEXT NOT NULL DEFAULT '', revision INTEGER NOT NULL DEFAULT 0)""")
    db.execute("""CREATE TABLE IF NOT EXISTS asset_events(
        id INTEGER PRIMARY KEY, serial TEXT NOT NULL REFERENCES assets(serial),
        at TEXT NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL)""")


def value(data, key, required=True):
    v = data.get(key, "")
    if not isinstance(v, str) or len(v) > 120 or (required and not v.strip()):
        raise ValueError(f"Geçersiz alan: {key}")
    return v.strip()


def save(db, data, now):
    db.execute("BEGIN IMMEDIATE")
    serial = value(data, "serial")
    action = value(data, "action")
    if action == "Kaydet":
        model = value(data, "model")
        warranty = value(data, "warranty", False)
        if warranty:
            warranty = date.fromisoformat(warranty).isoformat()
        if db.execute("SELECT 1 FROM assets WHERE serial=?", (serial,)).fetchone():
            raise ValueError("Seri numarası zaten kayıtlı.")
        db.execute("INSERT INTO assets(serial,model,warranty) VALUES(?,?,?)", (serial,model,warranty))
        detail = model
    else:
        row = db.execute("SELECT * FROM assets WHERE serial=?", (serial,)).fetchone()
        if not row or str(row["revision"]) != str(data.get("revision")):
            raise ValueError("Cihaz değişti veya bulunamadı. Sayfayı yenileyin.")
        if action not in STATES[row["state"]]:
            raise ValueError("Cihazın durumu bu işleme uygun değil.")
        holder = value(data, "holder") if action in ("Teslim","Geçici teslim","Servise gönder") else ""
        related = value(data, "related") if action == "Geçici teslim" else ""
        if related and not db.execute("SELECT 1 FROM assets WHERE serial=? AND state='Serviste'", (related,)).fetchone():
            raise ValueError("Geçici cihaz için servisteki cihazın seri numarasını girin.")
        detail = " → ".join([row["holder"] or row["state"], holder or RESULT[action]])
        if related:
            detail += " · Asıl cihaz: " + related
        db.execute("UPDATE assets SET state=?,holder=?,related=?,revision=revision+1 WHERE serial=?",
                   (RESULT[action],holder,related,serial))
    db.execute("INSERT INTO asset_events(serial,at,action,detail) VALUES(?,?,?,?)", (serial,now,action,detail))


def page(db, selected):
    def h(v):
        return escape(str(v), quote=True)
    rows = db.execute("SELECT * FROM assets ORDER BY serial").fetchall()
    listing = "".join(f'<tr><td><a href="/cihazlar?{urlencode({"serial":r["serial"]})}">{h(r["serial"])}</a></td>'
                      f'<td>{h(r["model"])}</td><td>{h(r["state"])}</td><td>{h(r["holder"])}</td></tr>' for r in rows)
    card = ""
    row = db.execute("SELECT * FROM assets WHERE serial=?", (selected,)).fetchone()
    if row:
        end = row["warranty"]
        coverage = ("Süresi doldu" if end < date.today().isoformat() else "Geçerli") if end else "Bilinmiyor"
        history = db.execute("SELECT * FROM asset_events WHERE serial=? COLLATE NOCASE ORDER BY id DESC", (selected,))
        events = "".join(f'<li>{h(e["at"])} · {h(e["action"])} · {h(e["detail"])}</li>' for e in history)
        choices = "".join(f'<option>{h(a)}</option>' for a in STATES[row["state"]])
        card = f"""<section class="panel"><h2>{h(row['serial'])} · {h(row['model'])}</h2>
        <p>{h(row['state'])} · Garanti: {coverage} {h(end)}</p><p>{h(row['holder'])} {h(row['related'])}</p>
        <form><input type="hidden" name="serial" value="{h(row['serial'])}"><input type="hidden" name="revision" value="{row['revision']}">
        <label>Hareket<select name="action">{choices}</select></label><label>Teslim alan kişi, konum veya servis<input name="holder" maxlength="120"></label>
        <label>Geçici teslimde asıl cihazın seri numarası<input name="related" maxlength="120"></label><button>Hareketi kaydet</button></form>
        <h3>Hareket geçmişi</h3><ul>{events}</ul></section>"""
    return f"""<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Cihazlar · BT Destek Masası</title><link rel="stylesheet" href="/style.css"><main class="shell inventory">
    <a href="/">← Destek Masası</a><h1>Cihazlar</h1><p role="alert" id="err"></p><div class="layout"><section class="panel">
    <h2>Cihaz kaydı</h2><form><input name="action" type="hidden" value="Kaydet"><label>Seri numarası<input name="serial" maxlength="120" required></label>
    <label>Model<input name="model" required maxlength="120"></label><label>Garanti bitişi<input type="date" name="warranty"></label><button>Kaydet</button></form></section>
    <section class="panel"><h2>Envanter</h2><table><thead><tr><th>Seri</th><th>Model</th><th>Durum</th><th>Teslim alan</th></tr></thead><tbody>{listing}</tbody></table></section></div>{card}</main>
    <script>document.addEventListener('submit',async e=>{{e.preventDefault();const data=Object.fromEntries(new FormData(e.target));
    try{{const r=await fetch('/api/assets',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify(data)}});
    const result=await r.json();if(!r.ok)throw Error(result.error);location.href='/cihazlar?'+new URLSearchParams({{serial:data.serial}});
    }}catch(ex){{document.getElementById('err').textContent=ex.message;}}}});</script></html>"""
