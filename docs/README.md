# SQLite veritabanı ve dataset entegrasyonu

Yol haritasındaki dört tablo korunur: `books`, `users`, `reading_history`, `llm_analysis`. Katalog alanları genişletilmiştir; mevcut sayısal kitap kimlikleri ve bunlara bağlı okuma geçmişi/analiz kayıtları korunur. Şema: [schema.sql](schema.sql).

## Kurulum

Komutları proje kökünde çalıştırın. Python 3 yeterlidir; bu araçlar ek paket gerektirmez.

```bash
python3 backend/init_db.py
python3 backend/import_books.py backend/books_3k.csv
```

Veritabanı `backend/books.db` konumunda oluşur. İlk komut boş veritabanına yol haritasındaki 20 örnek kitap, 3 kullanıcı ve 12 okuma kaydını ekler. Herhangi bir tabloda kayıt varsa örnek veriyi atlar. Her iki komut da tekrar çalıştırılabilir; var olan kayıtları silmez.

Yalnızca dataset ile başlamak için boş bir veritabanında doğrudan `import_books.py` çalıştırın; şema otomatik kurulur, örnek kayıt eklenmez. Boş şema oluşturmak için `python3 backend/init_db.py --no-seed` kullanın.

- Her iki komutta `--db /dosya/yolu/books.db` ile farklı veritabanı seçilebilir; hedef klasör önceden var olmalıdır.
- İçe aktarmada `--encoding` kullanılabilir; varsayılan `utf-8-sig` değeridir.
- Eski proje veritabanındaki eksik katalog sütunları ve indeksler otomatik eklenir.
- Her başarılı aktarım raporu varsayılan olarak `backend/books.import-report.json` dosyasına yazılır. `--db` değişirse rapor aynı klasörde, aynı kök adla oluşur; sonraki çalıştırma raporu yeniler.

## CSV alanlarının karşılığı

| Books.csv | books sütunu | İşleme |
|---|---|---|
| `ISBN` | `isbn` | Metin; baştaki sıfırlar korunur, boşluklar temizlenir, büyük harfe çevrilir. Büyük/küçük harften bağımsız tekildir. |
| `Book-Title` | `title` | Kitap adı; zorunlu. |
| `Book-Author` | `author` | Yazar; zorunlu. |
| `Year-Of-Publication` | `published_year` | 1 ile çalıştırılan yıl + 1 arasında tam sayı. Diğer değerler `NULL`. |
| `Publisher` | `publisher` | Yayınevi; boşsa `NULL`. |
| `Image-URL-S` | `cover_url_small` | Küçük kapak URL'si. |
| `Image-URL-M` | `cover_url_medium` | Orta kapak URL'si. |
| `Image-URL-L` | `cover_url` | Büyük kapak; yoksa sırasıyla orta veya küçük kapak kullanılır. |

Başlık, yazar ve yayınevindeki HTML karakterleri çözülür, kenar boşlukları temizlenir. Kapak adreslerinde `http`/`https` şeması ve sunucu bölümü aranır; bağlantıların erişilebilirliği kontrol edilmez. Dataset içinde tür veya açıklama olmadığı için `genre` ve `description` alanları `NULL` kalır. Bu CSV kullanıcı, okuma geçmişi veya puan içermez; bu veriler uydurulmaz.

ISBN, kitap kimliği yerine geçmez: uygulamadaki ilişkiler `books.id` kullanır. Aynı ISBN için ilk kabul edilen satır kazanır. Sonraki tekrarlar atlanır; önceden bulunan kitabın bilgileri güncellenmez. Böylece yeniden aktarım mevcut kimlikleri ve bağlı kayıtları korur.

Eksik ISBN/başlık/yazar, sütun sayısı uyuşmazlığı ve belirlenen alan kaymaları reddedilir; gerekçe ve kaynak satır raporda yer alır. Sıfır, uzak gelecek veya tam sayı olmayan yayın yılları kitabı reddetmek yerine `NULL` yapılır. Kaynak CSV değiştirilmez. Dosya okuma veya ayrıştırma hatasında o çalıştırmadaki kitap eklemeleri geri alınır; şema kurulumu ayrı işlemdir.

Depodaki `books_3k.csv` boş bir veritabanına **3.000 kitap** ekler. Örnek
veriler önce yüklendiyse toplam **3.020 kitap**, 3 örnek kullanıcı ve 12 okuma
kaydı beklenir. Yeniden aktarımda yeni kitap sayısı sıfırdır.

## Tablolar ve analiz akışı

```mermaid
erDiagram
    users ||--o{ reading_history : okur
    books ||--o{ reading_history : kaydedilir
    books ||--o| llm_analysis : analiz_edilir
```

- `books`: Kitap bilgileri ve CSV katalog alanları.
- `users`: Kullanıcı kimliği ve tekil kullanıcı adı.
- `reading_history`: Kullanıcı/kitap çifti tekildir; isteğe bağlı puan 1–5 aralığındadır.
- `llm_analysis`: Kitap başına en fazla bir analiz önbelleği. `themes` ve `characters` JSON metni, `tone` metin, `raw_json` ham yanıt için ayrılmıştır; `model` analiz kaynağını tutar.

CSV aktarımı `llm_analysis` tablosunu doldurmaz. Canlı Gemini analizi
`backend/analyze_all.py` ile ayrı ve kontrollü biçimde çalıştırılır. Yapılandırılmış
yanıt; sabit tema sözlüğü, ayrıntılı tema açıklamaları, karakter analizi, ton ve
özet alanları doğrulandıktan sonra kaydedilir. Tam ayrıntılar `raw_json`, hızlı
öneri sorguları için tema/karakter adları kendi sütunlarında tutulur.

Öneri endpoint'i okuma geçmişini her istekte yeniden değerlendirir. Okunmuş
kitapları adaylardan çıkarır, güncel puanlarla tema profilini oluşturur ve skor
gerekçesini döndürür. `/books` endpoint'i `limit` ve `offset` ile sayfalanabilir.
İstek ve yanıtların tamamı [API sözleşmesinde](api-contract.md) belgelenmiştir.

## Backend bağlantısı

`connect_db`, her bağlantıda foreign key denetimini açar ve sütun adlarıyla erişilen satırlar döndürür. Parametreleri SQL metnine birleştirmeden sorguya aktarın:

```python
from contextlib import closing
from backend.database import connect_db

with closing(connect_db()) as conn:
    book = conn.execute(
        "SELECT id, isbn, title, author FROM books WHERE isbn = ?",
        ("0195153448",),
    ).fetchone()
    print(dict(book) if book else "Kitap bulunamadı")
```

Yazma işlemlerini `with conn:` içinde yapın; ilişkilerde gerçek `user_id` ve `book_id` kullanın. Başka bir bağlantı yöntemi kullanırsanız her bağlantıda `PRAGMA foreign_keys = ON` çalıştırın.

## Kontrol

SQLite komut satırı aracı kuruluysa:

```bash
sqlite3 backend/books.db '.tables'
sqlite3 backend/books.db 'SELECT COUNT(*) FROM books;'
sqlite3 backend/books.db 'PRAGMA integrity_check;'
sqlite3 backend/books.db 'PRAGMA foreign_key_check;'
```

`integrity_check` sonucu `ok`, `foreign_key_check` sonucu boş olmalıdır. Python testlerini proje kökünde çalıştırın:

```bash
python3 -m unittest discover -s backend/tests -v
```

Depodaki `backend/books.db` yalnızca kitapları ve analizleri içerir. Kullanıcı ve
okuma geçmişi tabloları boştur. Yerel kullanıcı kayıtlarını, puanları ve aktarım
raporunu Git'e göndermeyin.
