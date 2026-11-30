# BT Destek Talep Takip Uygulaması

Bilgisayar arızalarını kaydetmek, aramak, filtrelemek ve çözüm notuyla kapatmak için Türkçe bir destek masası uygulaması.

## Çalıştırma

Python 3.10 veya üzeri gerekir. Proje klasöründe şu komutu çalıştırın:

```sh
python app.py
```

Tarayıcıda [127.0.0.1:8000](http://127.0.0.1:8000/) adresini açın. Windows'ta aynı işlemi başlat.bat dosyasına çift tıklayarak da yapabilirsiniz. Sunucuyu durdurmak için terminalde Ctrl+C kullanın.

## Kullanım

1. Bilgisayar numarası, sorun türü, öncelik ve açıklama ile bir talep oluşturun.
2. Bilgisayar numarası, talep numarası veya açıklamayla arayın. Durum ve sorun türü filtrelerini birlikte kullanabilirsiniz.
3. Detay ekranında bir çözüm notu girip talebi kapatın. Kapalı taleplerde çözüm notu ve kapanış tarihi görünür.

## Teknik yapı

Python'un standart kütüphanesi JSON API'yi sunar. Arayüz HTML, CSS ve JavaScript ile hazırlanmıştır. SQLite, talepleri ilk çalıştırmada oluşan talepler.sqlite3 dosyasında saklar. Uygulama varsayılan olarak yalnızca bu bilgisayardan erişilecek şekilde çalışır. BT_PORT ve BT_DATABASE ortam değişkenleri ile portu ve veritabanı yolunu değiştirebilirsiniz.

## CV açıklaması

Python ve SQLite kullanarak destek taleplerinin kaydedilebildiği, aranıp filtrelenebildiği ve çözüm notuyla kapatılabildiği bir web uygulaması geliştirdim.

## Sürüm 2

Detay ekranında sorumlu atayın, aşamayı Yeni, İşlemde veya Beklemede olarak seçin ve çalışma notu ekleyin. İşlem geçmişi değişiklikleri tarih sırasıyla gösterir. Cihazın diğer talepleri bölümünden aynı bilgisayarın kayıtlarına geçebilirsiniz. Açık iş yükü çubuğundaki aşamalara tıklayarak listeyi süzün. Sıralama menüsü öncelikli veya eski kayıtları öne alır.

## Yükseltme ve yedekleme

Eski sürümü kapatın ve önce talepler.sqlite3 dosyasının bir kopyasını saklayın. Yeni sürümü aynı proje klasörüne çıkarın. Uygulama ilk açılışta mevcut veritabanına yeni alanları ekler. Başka klasöre kurarsanız eski talepler.sqlite3 dosyanızı yeni klasöre kopyalayın.

Yedek indir düğmesi tüm talepler ve işlem geçmişiyle birlikte tutarlı bir SQLite kopyası oluşturur. Geri yüklemek için sunucuyu durdurun, mevcut veritabanınızı ayrı yere taşıyın ve yedeği proje klasörüne talepler.sqlite3 adıyla koyun.

## BT Bilgi Bankası

Destek Masası'nın üst menüsünden Bilgi bankası'nı açın. Üç başlangıç rehberini inceleyebilir, belirtilerde ve çözüm adımlarında arama yapabilir, kategori seçebilir ve kendi rehberlerinizi ekleyip düzenleyebilirsiniz. Her çözüm adımını ayrı satıra yazın.

Kapatılmış bir talebin detayındaki bilgi bankası bağlantısı sorun açıklamasını ve çözüm notunu yeni rehber formuna aktarır. Metni genelleştirip kaydedin. Aynı bağlantı sonraki ziyaretlerde kayıtlı rehberi açar. Rehberler destek kayıtlarıyla aynı SQLite dosyasında saklanır ve Yedek indir ile birlikte yedeklenir.

## Cihaz zimmeti, servis ve garanti

Ana sayfadan **Cihazlar** ekranını açın. Seri numarası, model ve isteğe bağlı garanti bitiş tarihiyle kaydedin. Envanterdeki seri numarasını seçerek cihaz kartını açabilirsiniz. Talep ayrıntısındaki **Envanter kartı** bağlantısı, talebin bilgisayar numarasını seri numarası olarak kullanır.

Örnek akış: TERM-01 ve YEDEK-01 cihazlarını oluşturun. TERM-01'i depoya teslim edip servise gönderin. YEDEK-01 için **Geçici teslim** seçin, asıl cihaz olarak TERM-01 yazın. Onarım bitince TERM-01'i servisten alıp yeniden teslim edin ve YEDEK-01'i iade alın. Her cihazın hareketleri, teslim alan bilgisi ve garanti durumu kartında yer alır. Eşzamanlı güncellemede eski revizyon reddedilir.

## SQLite yedeğini doğrulama

Yedek indir ile alınmış dosya için aşağıdaki komutu çalıştırın:

```sh
python verify_backup.py destek-yedek.sqlite3
```

Araç yedeği geçici klasöre kopyalar, salt okunur açar, SQLite bütünlüğünü, tablo alanlarını, kayıt ilişkilerini ve örnek talebin geçmişine erişimi sınar. JSON raporunda UTC zamanı ve kayıt sayıları bulunur. Çıkış kodu başarılı doğrulamada 0, hatada 1 olur. Envanterden önceki sürümün talepler, olaylar ve bilgi bankası tablolarını içeren yedekleri de desteklenir. Açık veritabanı dosyasını elle kopyalamak yerine uygulamanın yedek indirmesini kullanın.

`python -m unittest -v` geçici dosyalarla servis, zimmet, HTTP ve yedekleme testlerini çalıştırır.

![Örnek cihaz kartı ve hareket geçmişi](docs/envanter.png)
