# API Contract

Backend ile frontend arasındaki ortak sözleşme. Alan adları `schema.sql` ile birebir aynıdır (`snake_case`).
Bu dosyada bir değişiklik olursa herkese haber verilir ve commit mesajına yazılır.

- **Base URL (local):** `http://127.0.0.1:5000`
- **Format:** İstek ve yanıtların hepsi JSON. `POST` isteklerinde `Content-Type: application/json` header'ı gerekir.
- **Auth:** `POST /register` ve `POST /login` ile kullanıcı kaydı ve doğrulaması yapılır. Şifreler `werkzeug.security` ile hashlenerek `password_hash` sütununda saklanır.

---

## Ortak Yanıt ve Hata Formatı

Başarılı yanıtlar:
```json
{
  "success": true,
  "data": {}
}