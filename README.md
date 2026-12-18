# BookRec · Online Book Recommendation

Çukurova Üniversitesi CEN317 Engineering Design projesi. Okurlar katalogda arama yapar, kitapları puanlar ve okuma geçmişlerine göre gerekçeli öneriler alır. Flask API, SQLite içinde saklanan analizleri kullanır. Tarayıcıda bir kitabı açmak Gemini isteği başlatmaz.

## Windows PowerShell ile kurulum

Komutları depo kökünde çalıştırın. Python 3.10 veya üzeri kullanın. Yerel bir `venv` varsa ilk komutu atlayın.

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\venv\Scripts\python.exe backend/init_db.py --no-seed
.\venv\Scripts\python.exe backend/import_books.py backend/books_3k.csv
.\venv\Scripts\python.exe -m unittest discover -s backend/tests -v
```

Depodaki `backend/books.db` dosyasında 3.000 kitap ve 680 analiz hazır gelir. Kullanıcı ve okuma geçmişi tabloları boştur. Yeni bir klonda `init_db.py` ve `import_books.py` adımlarını atlayabilirsiniz. Mevcut kurulumda güncellemeden önce sunucuları durdurup yerel veritabanınızı depo dışında yedekleyin. CSV dosyası analiz içermez.

macOS/Linux karşılıkları `python3 -m venv .venv`, `.venv/bin/python -m pip ...`
ve `.venv/bin/python ...` biçimindedir.

## Siteyi açma

macOS'ta 5000 portu doluysa API için 5050 portunu kullanabilirsiniz. Depo kökünde
ilk satırı bir terminalde, ikinciyi ayrı bir terminalde çalıştırın.

```bash
.venv/bin/python -m flask --app backend.app run --host 127.0.0.1 --port 5050
BOOKREC_API_PORT=5050 .venv/bin/python frontend/preview.py
```

### Windows PowerShell

İki terminalde de depo kökünde olun. İlk terminalde API'yi çalıştırın.

```powershell
.\venv\Scripts\python.exe -m flask --app backend.app run --host 127.0.0.1 --port 5000
```

İkinci terminalde arayüzü çalıştırın.

```powershell
.\venv\Scripts\python.exe frontend/preview.py
```

[BookRec'i açın](http://127.0.0.1:5001). Yeni bir hesap oluşturun. Bir kitabın detayında puan verin. Kitaplığım ve Önerilerim sayfalarını kontrol edin. İşiniz bittiğinde iki terminalde de Ctrl+C kullanın. Uygulama yerel ders gösterimi içindir. API kullanıcı kimliğini imzalı bir oturumla doğrulamaz.

## Kitap analizleri ve kişisel öneriler

Katalog, kayıt ve puanlama için Gemini anahtarı gerekmez. Yeni bir hesapta önce popüler kitaplar gösterilir. Kişisel öneriler için hem puanlanan kitapta hem de okunmamış adaylarda kayıtlı analiz gerekir.

Analiz sayısını depo kökünden kontrol edin.

```powershell
.\venv\Scripts\python.exe -c "import sqlite3; db=sqlite3.connect('file:backend/books.db?mode=ro',uri=True); print(db.execute('SELECT COUNT(*) FROM llm_analysis').fetchone()[0]); db.close()"
```

Analiz üretmek istiyorsanız `backend/.env.example` dosyasını `backend/.env`
olarak kopyalayın. Mevcut `backend/.env` dosyanız varsa onu düzenleyin.
Yalnızca `your_api_key_here` kısmını anahtarınızla değiştirin.
Satırda `GEMINI_API_KEY=` bir kez yer almalı. Terminalde önceden tanımlanmış
`GEMINI_API_KEY` varsa betik o değeri kullanır.
İsterseniz `GEMINI_MODEL` ile modeli değiştirebilirsiniz; varsayılan
`gemini-3.5-flash-lite` modelidir. Anahtarı Git'e göndermeyin. Önce gerçek API
anahtarı ve model erişimini doğrulayın:

```powershell
.\venv\Scripts\python.exe backend/analyze_all.py --verify-connection
```

Bu kontrol yalnızca model listesini okumaz; seçilen modele küçük bir gerçek
üretim isteği de gönderir.

Küçük bir canlı deneme yapmak için tek kitap veya sınırlı sayıda kitap işleyin:

```powershell
.\venv\Scripts\python.exe backend/analyze_all.py --book-id 42
.\venv\Scripts\python.exe backend/analyze_all.py --limit 10
```

**Aşağıdaki komut analiz kaydı olmayan tüm kitapları Gemini'ye gönderir.**
Çalıştırmadan önce API kotasını ve olası maliyeti kontrol edin.

```powershell
.\venv\Scripts\python.exe backend/analyze_all.py
```

Betik yalnızca şema doğrulamasından geçen ayrıntılı özet, tema ve karakter
analizlerini `backend/books.db` içindeki `llm_analysis` tablosuna atomik olarak
kaydeder. Siteyi her açtığınızda çalıştırmanız gerekmez. `--force`, mevcut bir
analizi yeniden üretir. API anahtarı yerel `backend/.env` dosyasında kalır.
Git, `backend/books.db` dosyasını takip eder. Kullanıcı ve puan kayıtları
içeren yerel dosyayı göndermeyin. Paylaşım için boş şemaya yalnızca
`books` ve `llm_analysis` tablolarını kopyalayın.

Geçici sunucu hatalarında (408, 500, 502, 503, 504), ağ hatalarında ve zaman
aşımında betik aynı kitap için sırasıyla 5, 15 ve 30 saniye bekleyerek yeniden
dener. Dördüncü deneme de başarısız olursa o kitabı atlar. Üç kitapta üst üste
bu durum yaşanırsa durur. Anahtar hatasında betik durur.

429 yanıtında Google günlük kota bildirdiğinde betik durur ve varsa önerilen
tekrar zamanını bilgisayarın yerel saatiyle gösterir. Dakikalık sınırda
Google'ın bildirdiği süre kadar (süre yoksa 60 saniye) veya yukarıdaki deneme
aralığı daha uzunsa o kadar bekler. En fazla üç kez yeniden dener. Kota türü
belirsizse ya da bekleme süresi 120 saniyeyi aşıyorsa betik durur.
Kotaları [Google AI Studio](https://aistudio.google.com/rate-limit) üzerinden
kontrol edebilirsiniz. Sorun çözüldüğünde komutu `--force` olmadan tekrar çalıştırın.
Kaydedilmiş analizler atlanır. `--delay` kitaplar arasındaki beklemeyi ayarlar.

Analizleri kullanıcı veya API anahtarı taşımadan ekip üyeleriyle paylaşmak için:

```powershell
.\venv\Scripts\python.exe backend/export_analyses.py build/analyses.jsonl
```

JSONL dosyasında kitap kimliği, başlık/yazar, ayrıntılı analiz, model ve üretim
zamanı bulunur. Alıcı ekip aynı kitap kimliklerini kullanan veritabanıyla
çalışmalıdır.

## Öneri puanı

Sistem önce 4 veya 5 puan verilen kitapları kullanır. Böyle kitap yoksa 3 puan verilenleri de değerlendirir. 5 puanlı kitapların her teması 7,5 ağırlık kazanır. Diğer uygun kitapların ağırlığı kendi puanıdır. Okunmamış kitaplar ortak tema ağırlıklarına göre sıralanır. Benzer anlatım tonu 2 ek puan getirir.

## Kaynaklar

- [Arayüz ve tarayıcı kontrolleri](frontend/README.md)
- [Flask API ve öneri algoritması](backend/app.py)
- [SQLite şeması](docs/schema.sql)
- [Tam API sözleşmesi](docs/api-contract.md)
- [Veritabanı ve aktarım notları](docs/README.md)
- [Otomatik testler](backend/tests/)
