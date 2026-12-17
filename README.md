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

Temiz kurulumda 3.000 kitap gelir. Mevcut kurulumda önce sunucuları durdurup `backend/books.db` dosyasını yedekleyin. `--no-seed` kayıt silmez. İçe aktarma aynı ISBN'leri atlar. Örnek veriler zaten varsa toplam kitap sayısı değişir. CSV tür, açıklama veya analiz içermez.

## Siteyi açma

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

Analiz üretmek istiyorsanız `backend/.env` dosyasına `GEMINI_API_KEY` ekleyin. Anahtarı Git'e göndermeyin. **Aşağıdaki komut analiz kaydı olmayan tüm kitapları Gemini'ye gönderir.** Çalıştırmadan önce API kotasını ve olası maliyeti kontrol edin.

```powershell
.\venv\Scripts\python.exe backend/analyze_all.py
```

Betik başarılı analizleri `backend/books.db` içine kaydeder. Siteyi her açtığınızda çalıştırmanız gerekmez. Veritabanı ve anahtar Git ile taşınmaz.

## Öneri puanı

Sistem önce 4 veya 5 puan verilen kitapları kullanır. Böyle kitap yoksa 3 puan verilenleri de değerlendirir. 5 puanlı kitapların her teması 7,5 ağırlık kazanır. Diğer uygun kitapların ağırlığı kendi puanıdır. Okunmamış kitaplar ortak tema ağırlıklarına göre sıralanır. Benzer anlatım tonu 2 ek puan getirir.

## Kaynaklar

- [Arayüz ve tarayıcı kontrolleri](frontend/README.md)
- [Flask API ve öneri algoritması](backend/app.py)
- [SQLite şeması](docs/schema.sql)
- [Otomatik testler](backend/tests/)
