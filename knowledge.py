"""BT Bilgi Bankası veri modeli ve başlangıç rehberleri."""

GUIDES = [
    ("Monitör açık ancak görüntü gelmiyor", "Donanım", "Ekranda sinyal yok uyarısı görülüyor.",
     "Monitör menüsünden seçili girişin bağlı kabloyla eşleştiğini kontrol edin.\nKablonun iki ucunu yeniden takın.\nSorun sürerse çalıştığı bilinen ikinci bir kablo veya ekranla deneyin.\nGörüntünün geldiğini ve yeniden başlatınca korunduğunu doğrulayın."),
    ("Yazdırma işi kuyrukta bekliyor", "Donanım", "Belge gönderiliyor ancak yazıcıdan çıktı alınamıyor.",
     "Doğru yazıcının seçildiğini kontrol edin.\nEkrandaki kağıt, kapak veya toner uyarısını inceleyin.\nYazdırma kuyruğunda duraklatma seçiliyse devam ettirin.\nBir test sayfası gönderip çıktıyı doğrulayın."),
    ("Kablosuz ağa bağlıyken sayfalar açılmıyor", "Ağ / İnternet", "Wi-Fi bağlantısı görünüyor ancak tarayıcı sayfaları yüklemiyor.",
     "Beklenen kablosuz ağa bağlı olduğunuzu doğrulayın.\nAynı ağdaki başka bir cihazda bağlantıyı deneyin.\nSorun tek cihazdaysa kablosuz bağlantıyı kesip yeniden bağlanın.\nSorun birden fazla cihazdaysa etkilenen cihazları ve başlangıç saatini destek talebine ekleyin."),
]


def initialize(connection, now):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS articles (
            id INTEGER PRIMARY KEY, title TEXT NOT NULL, category TEXT NOT NULL,
            symptom TEXT NOT NULL, steps TEXT NOT NULL, updated_at TEXT NOT NULL,
            revision INTEGER NOT NULL DEFAULT 0, ticket_id INTEGER UNIQUE REFERENCES tickets(id)
        )
    """)
    if not connection.execute("SELECT 1 FROM articles LIMIT 1").fetchone():
        connection.executemany(
            "INSERT INTO articles(title,category,symptom,steps,updated_at) VALUES(?,?,?,?,?)",
            [(*guide, now) for guide in GUIDES],
        )
