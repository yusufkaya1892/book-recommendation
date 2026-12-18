# API sözleşmesi

Yerel base URL: `http://127.0.0.1:5000`. Bütün gövdeler JSON'dur. Hatalar
`{"success": false, "error": "..."}` biçimindedir. Başarılı liste yanıtları
`success`, `data` ve `count` alanlarını taşır.

Bu ders demosunda imzalı oturum/token yoktur. Arayüz, giriş yapan kullanıcının
`id` ve `username` değerini sekme oturumunda tutar. Üretim ortamı için bu model
yeterli değildir.

## Kimlik ve kullanıcılar

### `POST /register`

İstek:

```json
{"username": "ada", "password": "en-az-4-karakter"}
```

`201` yanıtı `user: {id, username}` döndürür. Eksik/geçersiz alan `400`, aynı
kullanıcı adı `409` döndürür. Şifre yalnızca hash olarak saklanır.

### `POST /login`

Aynı istek gövdesini alır. Başarıda `200` ve `user`, yanlış bilgilerde `401`
döndürür.

### `GET /users`

`id`, `username`, `created_at` alanlarını döndürür. `password_hash` hiçbir zaman
dönmez.

## Kitaplar

### `GET /books`

Opsiyonel query parametreleri:

| Alan | Anlamı |
|---|---|
| `search` | Başlık veya yazar içinde arama |
| `author` | Yazar filtresi |
| `genre` | Tür filtresi |
| `limit` | Döndürülecek satır sayısı |
| `offset` | Atlanacak satır sayısı |

`count`, bu yanıtta dönen kayıt sayısıdır; tüm katalog toplamı değildir.

### `POST /books`

`title` ve `author` zorunludur. `genre`, `description`, `published_year`
opsiyoneldir. Başarıda `201` ve `book_id` döndürür.

### `GET /books/{book_id}`

Kitap alanlarıyla birlikte `analysis` döndürür. Analiz yoksa `analysis: null`,
kitap yoksa `404` gelir. Analiz nesnesi:

```json
{
  "themes": ["Identity", "Power"],
  "theme_analysis": [
    {"theme": "Identity", "description": "...", "evidence": "..."}
  ],
  "tone": "Gerilimli ve düşünsel",
  "characters": ["Ada"],
  "character_analysis": [
    {
      "name": "Ada",
      "role": "Baş karakter",
      "traits": ["meraklı"],
      "development": "...",
      "relationships": "..."
    }
  ],
  "summary": "...",
  "model": "gemini-3.5-flash-lite",
  "created_at": "..."
}
```

## Okuma geçmişi

### `POST /reading-history`

```json
{"user_id": 1, "book_id": 42, "rating": 5}
```

`rating`, 1–5 arasında tam sayı olmalıdır. Kullanıcı/kitap çifti yoksa `201` ile
eklenir; varsa aynı satır `200` ile güncellenir. Böylece puan değişiminde ikinci
bir geçmiş kaydı oluşmaz.

### `GET /reading-history/{user_id}`

Kullanıcının `rating`, `read_at`, `book_id`, `title`, `author`, `genre`
alanlarını içeren geçmişini döndürür. Olmayan kullanıcı `404` döndürür.

## Öneriler

### `GET /recommendations/{user_id}?limit=10`

`limit` 1–100 aralığındadır. Önce 4–5 puanlı kitaplar profil kaynağı olur; hiç
yoksa 3 puanlılar kullanılır. 5 puanlı kitabın her teması `7.5`, diğer uygun
puanların temaları puan değeri kadar ağırlık taşır. Adayın ortak tema ağırlıkları
toplanır; ortak anlatım tonu varsa `2` eklenir. Okunmuş kitaplar sonuçtan
çıkarılır. Her istek mevcut puanlardan yeniden hesaplandığı için puan güncellemesi
skoru hemen değiştirir.

Öneri öğesi kitap alanlarına ek olarak şunları içerir:

```json
{
  "recommendation_score": 9.5,
  "matching_themes": ["Identity"],
  "reason": "Ortak temalar: Identity | Benzer anlatım tonu",
  "score_breakdown": {
    "themes": {"Identity": 7.5},
    "tone_bonus": 2
  },
  "analysis": {}
}
```

Uygun puan yoksa okunmamış popüler kitaplar `recommendation_score: 0` ile
döndürülür. Profil kaynağı kitaplarda analiz yoksa boş sonuç ve açıklayıcı
`message` döner. Yanıttaki `user_theme_profile`, hesaplamada kullanılan güncel
tema ağırlıklarını gösterir.
