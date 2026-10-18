# API Contract

Backend ile frontend arasındaki ortak sözleşme. Alan adları `schema.sql` ile birebir aynıdır (hepsi İngilizce, `snake_case`).
Bu dosyada bir değişiklik olursa **herkese haber verilir** ve commit mesajına yazılır.

- **Base URL (local):** `http://localhost:5000`
- **Format:** İstek ve yanıtların hepsi JSON. POST isteklerinde `Content-Type: application/json` header'ı gerekir.
- **Auth:** Şimdilik yok. Kullanıcı `user_id` ile belirlenir.

---

## Hata formatı (tüm endpoint'ler için ortak)

```json
{ "error": "Book not found" }
```

| Status | Anlamı |
|---|---|
| 400 | Eksik ya da geçersiz alan (ör. `title` yok, `rating` 1-5 dışında) |
| 404 | Kayıt bulunamadı |
| 409 | Çakışma (ör. aynı kullanıcı aynı kitabı zaten eklemiş) |
| 502 | LLM API'ye ulaşılamadı ya da hata verdi |
| 500 | Beklenmeyen sunucu hatası |

---

## 1. GET /books

Tüm kitapları listeler. İsteğe bağlı filtre: `?genre=Fantasy`

**Response 200**

```json
[
  {
    "id": 1,
    "title": "1984",
    "author": "George Orwell",
    "genre": "Dystopian",
    "description": "Her şeyin gözetlendiği totaliter bir düzende...",
    "cover_url": null
  }
]
```

Kitap yoksa boş liste `[]` döner (404 değil).

---

## 2. POST /books

Yeni kitap ekler.

**Request body**

```json
{
  "title": "Dune",
  "author": "Frank Herbert",
  "genre": "Science Fiction",
  "description": "Çöl gezegeni Arrakis'te...",
  "cover_url": null
}
```

Zorunlu alanlar: `title`, `author`. Diğerleri opsiyonel.

**Response 201** (eklenen kitabın tamamı, `id` ile birlikte)

```json
{
  "id": 21,
  "title": "Dune",
  "author": "Frank Herbert",
  "genre": "Science Fiction",
  "description": "Çöl gezegeni Arrakis'te...",
  "cover_url": null
}
```

**Hata:** `title` ya da `author` yoksa 400 → `{ "error": "title and author are required" }`

---

## 3. GET /books/<id>

Tek kitabın detayı.

**Response 200**: Kitap objesi (yukarıdaki ile aynı şekil).

**Hata:** 404 → `{ "error": "Book not found" }`

---

## 4. POST /reading-history

Kullanıcının okuduğu bir kitabı (ve puanını) kaydeder.

**Request body**

```json
{
  "user_id": 1,
  "book_id": 14,
  "rating": 5
}
```

Zorunlu: `user_id`, `book_id`. `rating` opsiyonel, verilirse 1-5 arası tam sayı.

**Response 201**

```json
{
  "id": 13,
  "user_id": 1,
  "book_id": 14,
  "rating": 5,
  "read_at": "2026-10-05 14:30:00"
}
```

**Hatalar**

- 400: `rating` 1-5 dışında
- 404: `user_id` ya da `book_id` bulunamadı
- 409: Bu kullanıcı bu kitabı zaten eklemiş → `{ "error": "Book already in reading history" }`

---

## 5. GET /books/<id>/analysis

Kitabın LLM analizi. **Davranış kararı:** Analiz veritabanında varsa direkt döner. Yoksa backend LLM'e sorar, sonucu `llm_analysis` tablosuna kaydeder ve döner. (İlk istek birkaç saniye sürebilir, frontend bir "yükleniyor" göstermeli.)

**Response 200**

```json
{
  "book_id": 1,
  "themes": ["gözetim", "özgürlük", "iktidar"],
  "tone": "karanlık",
  "characters": ["Winston Smith", "Julia", "O'Brien"],
  "model": "claude-sonnet-4-6",
  "created_at": "2026-10-05 14:35:00"
}
```

Not: Veritabanında `themes` ve `characters` JSON **string** olarak saklanır, ama API **gerçek liste (array)** döner. Çeviriyi backend yapar.

**Hatalar**

- 404: Kitap yok
- 502: LLM API hata verdi → `{ "error": "LLM service unavailable" }`

---

## 6. GET /recommendations/<user_id>

Kullanıcının okuma geçmişine göre kitap önerileri. Kullanıcının zaten okuduğu kitaplar listede **olmaz**. En yüksek skor en üstte.

İsteğe bağlı: `?limit=5` (varsayılan 5)

**Response 200**

```json
[
  {
    "book": {
      "id": 15,
      "title": "Vakıf",
      "author": "Isaac Asimov",
      "genre": "Science Fiction",
      "description": "Çöken galaktik imparatorluğu...",
      "cover_url": null
    },
    "score": 0.87,
    "reason": "Dune ile benzer bilim kurgu ve siyaset temalarına sahip"
  }
]
```

- `score`: 0.0 ile 1.0 arası ondalık sayı
- `reason`: Önerinin kısa açıklaması (frontend kartta gösterebilir)

**Özel durumlar**

- Kullanıcının hiç okuma geçmişi yoksa: boş liste `[]` döner (frontend "Önce birkaç kitap ekle" mesajı gösterir).
- 404: `user_id` bulunamadı

---

## Açık sorular (ekiple karar verilecek)

- [ ] `books` tablosuna `published_year` ya da `page_count` eklensin mi?
- [ ] Kullanıcı girişi (login) olacak mı, yoksa `user_id` ile devam mı?
- [ ] Önerilerde `reason` metni Türkçe mi İngilizce mi olsun?
