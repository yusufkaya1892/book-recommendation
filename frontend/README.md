# BookRec arayüzü

[İlk kurulum](../README.md) tamamlandıktan sonra depo kökünden iki ayrı PowerShell terminali açın.

## Normal kullanım

İlk terminalde Flask API'yi başlatın.

```powershell
.\venv\Scripts\python.exe -m flask --app backend.app run --host 127.0.0.1 --port 5000
```

İkinci terminalde sitenin sayfalarını sunun.

```powershell
.\venv\Scripts\python.exe frontend/preview.py
```

| Sayfa | Kullanım |
|---|---|
| [Katalog](http://127.0.0.1:5001/) | Arama, filtreler, kitap ekleme, giriş ve kayıt |
| `/kitap/<id>` | Kitap bilgileri, kayıtlı analiz, puan verme ve değiştirme |
| [Kitaplığım](http://127.0.0.1:5001/gecmis) | Tarih veya puana göre sıralanabilen okuma geçmişi |
| [Önerilerim](http://127.0.0.1:5001/oneriler) | Tema profili, öneri skorları ve gerekçeler |

Katalog her seferinde 25 kayıt ister ve en fazla 24 kitap gösterir. Kullanıcı adı ve kimliği tarayıcı sekmesinde saklanır. Çıkış bu bilgiyi temizler. Eski kayıtlar isim listeleriyle, ayrıntılı kayıtlar tema açıklamaları ve karakter özellikleriyle görüntülenir.

## Tarayıcıda doğrulama

1. Yeni bir hesap açın. Katalogda kitap veya yazar arayın.
2. Bir kitabın detayını açın. Kayıtlı analiz varsa temaları, karakterleri, tonu ve özeti kontrol edin. Ayrıntılı açıklamalar yalnızca kayıtta mevcutsa görünür.
3. Kitaba 5 puan verin. Kitaplığım sayfasında tek kayıt oluştuğunu kontrol edin.
4. Önerilerim sayfasında okuduğunuz kitabın tekrar önerilmediğini kontrol edin. Kişisel sonuçlar için ortak temalı, analiz edilmiş bir kitabı okunmamış bırakın.
5. İlk kitabın puanını 4 yapın. Başka puan verilmemiş bir hesapta bu kitabın tema ağırlıkları 7,5'ten 4'e düşmelidir. Kitaplığım sayfasında aynı kitap için ikinci bir kayıt oluşmamalıdır.

Bu adımlar yerel veritabanına yazılır. Deneme için ayrı bir hesap kullanın.

## Sorun giderme

| Belirti | Kontrol |
|---|---|
| Bağlantı hatası | [API yanıtını](http://127.0.0.1:5000/books?limit=1) açın. |
| Analiz yok | Doğru kitap ID'sini ve yerel analiz sayısını kontrol edin. Kitap açmak kendiliğinden analiz üretmez. |
| Tema var, öneri yok | Okunmamış kitapların tema veya ton eşleşmesi bulunmayabilir. |
| Eski arayüz görünüyor | Ctrl+F5 ile yenileyin. |
| Başka veritabanına geçtiniz | Eski sekmeyi kapatıp yeni bir oturum açın. |
