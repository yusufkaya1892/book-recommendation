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


// ---- Kapak görseli: yoksa ya da yüklenemezse baş harfli kutu göster ----
function kapakOlustur(kitap) {
    const kutu = document.createElement("div");
    kutu.className = "kitap-kapak";

    const yedek = document.createElement("span");
    yedek.className = "kapak-yedek";
    yedek.textContent = (kitap.title || "?").charAt(0).toUpperCase();
    kutu.appendChild(yedek);

    const adres = kitap.cover_url_medium || kitap.cover_url;
    if (adres) {
        const img = document.createElement("img");
        img.alt = "";
        img.loading = "lazy";
        img.addEventListener("load", () => {
            // Amazon, kapağı olmayan kitaplara 1 piksellik boş görsel döndürüyor
            if (img.naturalWidth > 1) {
                yedek.remove();
                kutu.appendChild(img);
            }
        });
        img.src = adres;   // hata olursa yedek kutu zaten ekranda kalır
    }
    return kutu;
}


// ---- Tek bir kitap kartı ----
// Veriyi innerHTML ile değil textContent ile yazıyoruz: kitap adlarındaki
// <, >, " gibi karakterler sayfayı bozmasın diye.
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

    const detay = [kitap.genre, kitap.published_year].filter(Boolean).join(" · ");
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
document.addEventListener("DOMContentLoaded", async () => {
    if (!document.querySelector("#kitap-listesi")) return;   // ana sayfa değilse çık

    try {
        const sonuc = await api("/books");
        TUM_KITAPLAR = sonuc.data;
        GORUNEN = TUM_KITAPLAR;
        GOSTERILEN_SAYI = SAYFA_BOYUTU;
        listeyiCiz();
        aramayiBagla();
    } catch (hata) {
        document.querySelector("#kitap-listesi").innerHTML =
            '<p class="yukleniyor">Kitaplar yüklenemedi. Backend çalışıyor mu? (' + API + ')</p>';
        console.error(hata);
    }
});
