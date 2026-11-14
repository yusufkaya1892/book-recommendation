// ============================================================
// Backend adresi. Backend 5000 portunda, bu site 5001 portunda çalışır.
// (Backend'de CORS açık olduğu için farklı porttan istek atılabilir.)
// ============================================================
const API = "http://127.0.0.1:5000";
const SAYFA_BOYUTU = 24;   // "Daha fazla göster" her tıklamada kaç kitap ekler

let TUM_KITAPLAR = [];     // backend'den gelen tüm kitaplar
let GORUNEN = [];          // aramaya göre süzülmüş liste
let GOSTERILEN_SAYI = 0;   // ekranda şu an kaç kitap var


// ---- Backend'e istek atan yardımcı fonksiyon ----
// Backend her cevabı { success, data, ... } olarak sarıyor. Hata olursa fırlatır.
async function api(yol, secenekler) {
    const cevap = await fetch(API + yol, secenekler);
    const json = await cevap.json();
    if (!cevap.ok || json.success === false) {
        throw new Error(json.error || "Sunucu hatası (" + cevap.status + ")");
    }
    return json;
}


// ---- Kapak görseli: yoksa baş harfli kutu göster ----
function kapakOlustur(kitap) {
    const kutu = document.createElement("div");
    kutu.className = "kitap-kapak";

    const yedek = document.createElement("span");
    yedek.className = "kapak-yedek";
    yedek.textContent = (kitap.title || "?").charAt(0).toUpperCase();
    kutu.appendChild(yedek);

    const adresler = [...new Set([
        kitap.cover_url_medium,
        kitap.cover_url,
        kitap.cover_url_small
    ].filter(adres =>
        typeof adres === "string"
    ).map(adres => adres.trim()).filter(adres =>
        adres.startsWith("http://") ||
        adres.startsWith("https://")
    ))];

    if (!adresler.length) return kutu;

    const img = document.createElement("img");
    img.alt = (kitap.title || "Kitap") + " kapağı";
    img.loading = "lazy";
    img.decoding = "async";
    img.style.visibility = "hidden";
    kutu.appendChild(img);

    let sira = 0;

    function sonrakiAdresiDene() {
        if (sira >= adresler.length) {
            img.remove();
            return;
        }

        img.src = adresler[sira++];
    }

    img.addEventListener("load", () => {
        if (img.naturalWidth <= 1 || img.naturalHeight <= 1) {
            sonrakiAdresiDene();
            return;
        }

        yedek.remove();
        img.style.visibility = "visible";
    });

    img.addEventListener("error", sonrakiAdresiDene);

    sonrakiAdresiDene();
    return kutu;
}


// ---- Tek bir kitap kartı ----
function kartOlustur(kitap) {
    const kart = document.createElement("a");
    kart.className = "kitap-karti";
    kart.href = "/kitap/" + kitap.id;

    kart.appendChild(kapakOlustur(kitap));

    const baslik = document.createElement("h3");
    baslik.textContent = kitap.title;
    kart.appendChild(baslik);

    const yazar = document.createElement("p");
    yazar.textContent = kitap.author;
    kart.appendChild(yazar);

    const detay = [kitap.genre, kitap.published_year]
        .filter(Boolean)
        .join(" · ");

    if (detay) {
        const d = document.createElement("p");
        d.className = "kitap-detay-satir";
        d.textContent = detay;
        kart.appendChild(d);
    }

    return kart;
}


// ---- Listeyi ekrana basar (SAYFA_BOYUTU kadar, devamı butonla) ----
function listeyiCiz() {
    const kapsayici = document.querySelector("#kitap-listesi");
    kapsayici.innerHTML = "";

    if (GORUNEN.length === 0) {
        kapsayici.innerHTML = '<p class="yukleniyor">Aramana uyan kitap bulunamadı.</p>';
    } else {
        GORUNEN.slice(0, GOSTERILEN_SAYI).forEach(k => kapsayici.appendChild(kartOlustur(k)));
    }

    // "Daha fazla göster" butonu
    let buton = document.querySelector("#daha-fazla-btn");
    if (!buton) {
        buton = document.createElement("button");
        buton.id = "daha-fazla-btn";
        buton.className = "daha-fazla-btn";
        buton.addEventListener("click", () => {
            GOSTERILEN_SAYI += SAYFA_BOYUTU;
            listeyiCiz();
        });
        kapsayici.after(buton);
    }
    const kalan = GORUNEN.length - GOSTERILEN_SAYI;
    buton.hidden = kalan <= 0;
    buton.textContent = "Daha fazla göster (" + kalan + " kitap daha)";
}


// ---- Arama kutusu: başlık veya yazarda arar ----
function aramayiBagla() {
    const input = document.querySelector("#arama-input");
    input.addEventListener("input", () => {
        const sorgu = input.value.trim().toLocaleLowerCase("tr");
        GORUNEN = TUM_KITAPLAR.filter(k =>
            (k.title || "").toLocaleLowerCase("tr").includes(sorgu) ||
            (k.author || "").toLocaleLowerCase("tr").includes(sorgu)
        );
        GOSTERILEN_SAYI = SAYFA_BOYUTU;
        listeyiCiz();
    });
}


// ---- Sayfa açılınca ----
// ---- Detay ve analiz metinlerini güvenli şekilde ekler ----
function detaySatiri(kapsayici, etiket, deger) {
    if (deger === null || deger === undefined || deger === "") return;

    const satir = document.createElement("p");
    const baslik = document.createElement("strong");

    baslik.textContent = etiket + ": ";
    satir.appendChild(baslik);
    satir.appendChild(document.createTextNode(String(deger)));
    kapsayici.appendChild(satir);
}


// ---- Analiz alanı liste veya JSON metni olabilir ----
function analizMetni(deger) {
    if (deger === null || deger === undefined) return "";

    if (typeof deger === "string") {
        try {
            deger = JSON.parse(deger);
        } catch {
            // Normal metinse olduğu gibi kullan.
        }
    }

    return Array.isArray(deger) ? deger.join(", ") : String(deger);
}


// ---- Gerçek backend'den kitap detayını alır ----
async function kitapDetayiniYukle() {
    const kapsayici = document.querySelector("#kitap-detay-kapsayici");
    const analizKutusu = document.querySelector("#llm-analiz-kapsayici");

    // Mevcut backend'de kitaba özel benzer kitap endpoint'i yok.
    const benzerKitaplar = document.querySelector("#benzer-kitaplar");
    if (benzerKitaplar) {
        benzerKitaplar.textContent =
            "Benzer kitap önerileri henüz bu ekrana bağlanmadı.";
    }

    analizKutusu.textContent = "Kayıtlı analiz kontrol ediliyor...";

    const eslesme = window.location.pathname.match(
    new RegExp("^/kitap/([0-9]+)/?$")
);

    if (!eslesme) {
        kapsayici.textContent = "Geçersiz kitap adresi.";
        analizKutusu.textContent = "";
        return;
    }

    try {
        const sonuc = await api("/books/" + eslesme[1]);
        const kitap = sonuc.data;

        kapsayici.replaceChildren();

        const geri = document.createElement("a");
        geri.href = "/";
        geri.textContent = "← Kitap listesine dön";
        kapsayici.appendChild(geri);

        kapsayici.appendChild(kapakOlustur(kitap));

        const baslik = document.createElement("h1");
        baslik.textContent = kitap.title;
        kapsayici.appendChild(baslik);

        document.title = kitap.title + " — BookRec";

        detaySatiri(kapsayici, "Yazar", kitap.author);
        detaySatiri(kapsayici, "Tür", kitap.genre);
        detaySatiri(kapsayici, "Yayın yılı", kitap.published_year);
        detaySatiri(kapsayici, "Yayınevi", kitap.publisher);
        detaySatiri(kapsayici, "ISBN", kitap.isbn);
        detaySatiri(
            kapsayici,
            "Açıklama",
            kitap.description || "Bu kitap için açıklama bulunmuyor."
        );

        analizKutusu.replaceChildren();

        if (!kitap.analysis) {
            analizKutusu.textContent =
                "Bu kitap için henüz kayıtlı analiz bulunmuyor.";
            return;
        }

        const analiz = kitap.analysis;

        detaySatiri(analizKutusu, "Temalar", analizMetni(analiz.themes));
        detaySatiri(analizKutusu, "Ton", analizMetni(analiz.tone));
        detaySatiri(
            analizKutusu,
            "Karakterler",
            analizMetni(analiz.characters)
        );

        if (!analizKutusu.hasChildNodes()) {
            analizKutusu.textContent =
                "Analiz kaydı var ancak tema, ton veya karakter bilgisi bulunmuyor.";
        }
    } catch (hata) {
        kapsayici.textContent = "Kitap yüklenemedi: " + hata.message;
        analizKutusu.textContent =
            "Kitap bilgisi alınamadığı için analiz gösterilemiyor.";
        console.error(hata);
    }
}

// ---- Backend'deki kullanıcıları seçim kutusuna yükler ----
async function kullanicilariYukle() {
    const secim = document.querySelector("#kullanici-sec");
    const durum = document.querySelector("#kullanici-durum");

    if (!secim || !durum) return;

    try {
        const sonuc = await api("/users");
        const kullanicilar = sonuc.data;

        secim.replaceChildren();

        if (!kullanicilar.length) {
            const secenek = document.createElement("option");
            secenek.value = "";
            secenek.textContent = "Kullanıcı bulunamadı";
            secim.appendChild(secenek);
            durum.textContent = "Veritabanında kayıtlı kullanıcı yok.";
            localStorage.removeItem("bookrec_user_id");
            return;
        }

        kullanicilar.forEach(kullanici => {
            const secenek = document.createElement("option");
            secenek.value = kullanici.id;
            secenek.textContent = kullanici.username;
            secim.appendChild(secenek);
        });

        const kayitliId = localStorage.getItem("bookrec_user_id");

        if (kullanicilar.some(k => String(k.id) === kayitliId)) {
            secim.value = kayitliId;
        }

        function secimiKaydet() {
            localStorage.setItem("bookrec_user_id", secim.value);
            durum.textContent =
                "Seçili kullanıcı: " +
                secim.options[secim.selectedIndex].textContent;
        }

        secim.disabled = false;
        secimiKaydet();
        secim.addEventListener("change", secimiKaydet);
    } catch (hata) {
        secim.replaceChildren();

        const secenek = document.createElement("option");
        secenek.value = "";
        secenek.textContent = "Kullanıcılar yüklenemedi";
        secim.appendChild(secenek);

        secim.disabled = true;
        durum.textContent = hata.message;
        console.error(hata);
    }
}

// ---- Yeni kitabı mevcut backend'e kaydeder ----
function kitapEkleFormunuBagla() {
    const form = document.querySelector("#kitap-ekle-form");
    if (!form) return;

    const durum = document.querySelector("#kitap-ekle-durum");
    const buton = form.querySelector('button[type="submit"]');

    form.addEventListener("submit", async olay => {
        olay.preventDefault();

        const title = document.querySelector("#yeni-baslik").value.trim();
        const author = document.querySelector("#yeni-yazar").value.trim();
        const yil = document.querySelector("#yeni-yil").value.trim();

        if (!title || !author) {
            durum.textContent = "Kitap adı ve yazar boş bırakılamaz.";
            return;
        }

        const kitap = {
            title,
            author,
            genre: document.querySelector("#yeni-tur").value.trim(),
            description: document.querySelector("#yeni-aciklama").value.trim(),
            published_year: yil ? Number(yil) : null
        };

        if (
            kitap.published_year !== null &&
            (!Number.isInteger(kitap.published_year) ||
             kitap.published_year < 1 ||
             kitap.published_year > 9999)
        ) {
            durum.textContent = "Yayın yılı 1–9999 arasında tam sayı olmalı.";
            return;
        }

        buton.disabled = true;
        durum.textContent = "Kaydediliyor...";

        try {
            const sonuc = await api("/books", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(kitap)
            });

            form.reset();
            durum.replaceChildren(
                document.createTextNode("Kitap kaydedildi. ")
            );

            const detayLinki = document.createElement("a");
            detayLinki.href = "/kitap/" + sonuc.book_id;
            detayLinki.textContent = "Kitabı görüntüle";
            durum.appendChild(detayLinki);

            // Kaydetme başarılı; şimdi kataloğu yenile.
            try {
                const liste = await api("/books");
                TUM_KITAPLAR = liste.data;

                const arama = document.querySelector("#arama-input");
                const sorgu = arama.value.trim().toLocaleLowerCase("tr");

                GORUNEN = TUM_KITAPLAR.filter(k =>
                    (k.title || "").toLocaleLowerCase("tr").includes(sorgu) ||
                    (k.author || "").toLocaleLowerCase("tr").includes(sorgu)
                );

                GOSTERILEN_SAYI = SAYFA_BOYUTU;
                listeyiCiz();
            } catch (hata) {
                durum.appendChild(document.createTextNode(
                    " Liste yenilenemedi; sayfayı yenileyebilirsin."
                ));
                console.error(hata);
            }
        } catch (hata) {
            durum.textContent = "Kaydetme tamamlanamadı: " + hata.message;
            console.error(hata);
        } finally {
            buton.disabled = false;
        }
    });
}


// ---- Sayfa açılınca ----
document.addEventListener("DOMContentLoaded", async () => {
    kitapEkleFormunuBagla();
    await kullanicilariYukle();

    if (document.querySelector("#kitap-detay-kapsayici")) {
        await kitapDetayiniYukle();
        return;
    }

    if (!document.querySelector("#kitap-listesi")) return;

    try {
        const sonuc = await api("/books");
        TUM_KITAPLAR = sonuc.data;
        GORUNEN = TUM_KITAPLAR;
        GOSTERILEN_SAYI = SAYFA_BOYUTU;
        listeyiCiz();
        aramayiBagla();
    } catch (hata) {
        document.querySelector("#kitap-listesi").textContent =
            "Kitaplar yüklenemedi: " + hata.message;
        console.error(hata);
    }
});
