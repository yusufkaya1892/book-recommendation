-- seed.sql : Ornek (sample) veri
-- schema.sql calistirildiktan SONRA yuklenir.
-- INSERT OR IGNORE sayesinde dosya tekrar calistirilsa bile kayitlar cogalmaz.
-- id'ler elle verildi, boylece reading_history hangi kitaba bagli belli olur.

PRAGMA foreign_keys = ON;

-- ============ BOOKS (20 kitap) ============
INSERT OR IGNORE INTO books (id, title, author, genre, description, cover_url) VALUES
(1,  '1984', 'George Orwell', 'Dystopian',
     'Her şeyin gözetlendiği totaliter bir düzende bireyin özgürlük ve gerçek arayışı.', NULL),
(2,  'Hayvan Çiftliği', 'George Orwell', 'Political Satire',
     'Çiftlik hayvanlarının isyanı üzerinden iktidarın nasıl yozlaştığını anlatan alegorik bir hiciv.', NULL),
(3,  'Suç ve Ceza', 'Fyodor Dostoyevski', 'Classic',
     'Bir öğrencinin işlediği cinayet sonrası yaşadığı vicdani ve psikolojik çöküş.', NULL),
(4,  'Yabancı', 'Albert Camus', 'Existentialism',
     'Anne cenazesinde duygusuz görünen Meursault ve absürd üzerine bir roman.', NULL),
(5,  'Dönüşüm', 'Franz Kafka', 'Absurdist Fiction',
     'Bir sabah dev bir böceğe dönüşen Gregor Samsa ve yabancılaşma.', NULL),
(6,  'Küçük Prens', 'Antoine de Saint-Exupéry', 'Fable',
     'Çölde pilotla karşılaşan küçük prensin gezegenler arası yolculuğu ve hayat dersleri.', NULL),
(7,  'Simyacı', 'Paulo Coelho', 'Adventure',
     'Bir çobanın hazine peşinde kişisel menkıbesini bulma yolculuğu.', NULL),
(8,  'Satranç', 'Stefan Zweig', 'Novella',
     'Bir yolcu gemisinde satranç şampiyonuyla karşılaşan gizemli bir adamın hikayesi.', NULL),
(9,  'Fahrenheit 451', 'Ray Bradbury', 'Dystopian',
     'Kitapların yasaklandığı ve yakıldığı bir gelecekte itfaiyeci Montag''in uyanışı.', NULL),
(10, 'Cesur Yeni Dünya', 'Aldous Huxley', 'Dystopian',
     'Mutluluğun ve konforun kontrol aracına dönüştüğü bilimsel bir toplum.', NULL),
(11, 'Yüzüklerin Efendisi: Yüzük Kardeşliği', 'J.R.R. Tolkien', 'Fantasy',
     'Tek Yüzük''ü yok etmek için yola çıkan Frodo ve arkadaşlarının macerası.', NULL),
(12, 'Hobbit', 'J.R.R. Tolkien', 'Fantasy',
     'Bilbo Baggins''in cüceler ve büyücü Gandalf ile ejderha hazinesi peşindeki yolculuğu.', NULL),
(13, 'Harry Potter ve Felsefe Taşı', 'J.K. Rowling', 'Fantasy',
     'Yetim bir çocuğun büyücülük okulunu keşfetmesi ve ilk büyük macerası.', NULL),
(14, 'Dune', 'Frank Herbert', 'Science Fiction',
     'Çöl gezegeni Arrakis''te baharat, siyaset ve bir mesih figürünün yükselişi.', NULL),
(15, 'Vakıf', 'Isaac Asimov', 'Science Fiction',
     'Çöken galaktik imparatorluğu kurtarmak için matematiksel tarih bilimini kullanan bir plan.', NULL),
(16, 'Kızıl Dosya', 'Arthur Conan Doyle', 'Mystery',
     'Sherlock Holmes ile Dr. Watson''ın ilk tanışması ve ilk büyük vakaları.', NULL),
(17, 'Doğu Ekspresinde Cinayet', 'Agatha Christie', 'Mystery',
     'Karda mahsur kalan trende işlenen cinayeti çözmeye çalışan Hercule Poirot.', NULL),
(18, 'Tutunamayanlar', 'Oğuz Atay', 'Turkish Literature',
     'Turgut Özben''in Selim Işık''ın izini sürmesi üzerinden yabancılaşma ve toplumla uyumsuzluk.', NULL),
(19, 'Kürk Mantolu Madonna', 'Sabahattin Ali', 'Turkish Literature',
     'Berlin''de bir resim sergisinde başlayan, derin ve hüzünlü bir aşk hikayesi.', NULL),
(20, 'İnce Memed', 'Yaşar Kemal', 'Turkish Literature',
     'Zulme karşı dağa çıkan Memed''in Çukurova''daki mücadelesi.', NULL);

-- ============ USERS (3 test kullanicisi) ============
INSERT OR IGNORE INTO users (id, username) VALUES
(1, 'ali'),
(2, 'ayse'),
(3, 'mehmet');

-- ============ READING_HISTORY ============
-- ali    : distopya ve bilim kurgu seviyor
-- ayse   : fantastik seviyor
-- mehmet : Turk edebiyati ve klasikleri seviyor
INSERT OR IGNORE INTO reading_history (user_id, book_id, rating) VALUES
(1, 1,  5),
(1, 9,  4),
(1, 10, 4),
(1, 14, 3),
(2, 11, 5),
(2, 12, 5),
(2, 13, 4),
(2, 6,  4),
(3, 18, 5),
(3, 19, 4),
(3, 4,  4),
(3, 3,  5);

-- NOT: llm_analysis tablosu bilerek bos birakildi.
-- O tablo LLM entegrasyonu asamasinda API'den gelen sonuclarla dolacak.
