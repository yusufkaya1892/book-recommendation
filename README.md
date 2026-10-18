# Kitap Öneri Sistemi

Kitap kataloğu, kullanıcı okuma geçmişi ve ileride eklenecek LLM analizleri üzerinden kitap önerileri geliştirmek için hazırlanan proje.

SQLite şeması, örnek veri kurulumu ve `Books.csv` içe aktarma araçları hazırdır. API, LLM analizi ve öneri motoru sonraki aşamalardır.

- [Veritabanı kurulumu ve dataset entegrasyonu](docs/README.md)
- [SQLite şeması](docs/schema.sql)
- [Planlanan API sözleşmesi](docs/api-contract.md)

Veritabanı araçları yalnızca Python 3 standart kütüphanesini kullanır; ek paket kurulumu gerekmez.
