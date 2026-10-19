// ============================================================
// GEÇİCİ SAHTE VERİ
// Backend/LLM API hazır olduğunda:
//  - KITAPLAR  -> fetch('/kitaplar')
//  - ONERILER  -> fetch('/oneri/<kullanici_id>')  (LLM analizinden gelecek)
// ============================================================
let KITAPLAR = [
    { id: 1, baslik: "1984", yazar: "George Orwell", tur: "Distopya", okundu: false },
    { id: 2, baslik: "Suç ve Ceza", yazar: "Fyodor Dostoyevski", tur: "Klasik", okundu: false },
    { id: 3, baslik: "Dune", yazar: "Frank Herbert", tur: "Bilim Kurgu", okundu: false },
    { id: 4, baslik: "Simyacı", yazar: "Paulo Coelho", tur: "Felsefi Roman", okundu: false },
];

// Gerçek sistemde bu dizi, KITAPLAR içindeki "okundu: true" olanların
// LLM analizine göre backend'den dönecek. Şimdilik sabit örnek.
const SAHTE_ONERILER = [
    {
        id: 5, baslik: "Körlük", yazar: "José Saramago",
        neden: "Distopik atmosferi ve toplumsal çöküş temasıyla okuduğun '1984' ile örtüşüyor."
    },
    {
        id: 6, baslik: "Yabancı", yazar: "Albert Camus",
        neden: "Ana karakterin içsel sorgulamaları, '1984'teki bireysel direniş temasına yakın."
    },
];

// ---- Kitaplık kartlarını basar, her karta "Okudum" butonu ekler ----
function kitaplariGoster(kitaplar, kapsayiciId) {
    const kapsayici = document.querySelector("#" + kapsayiciId);
    if (!kapsayici) return;

    if (!kitaplar || kitaplar.length === 0) {
        kapsayici.innerHTML = '<p class="yukleniyor">Gösterilecek kitap bulunamadı.</p>';
        return;
    }

    kapsayici.innerHTML = "";

    kitaplar.forEach(kitap => {
        const kart = document.createElement("div");
        kart.className = "kitap-karti" + (kitap.okundu ? " okundu" : "");
        kart.innerHTML = `
            <h3>${kitap.baslik}</h3>
            <p>${kitap.yazar}</p>
            <p><em>${kitap.tur}</em></p>
            <button class="okudum-btn" data-id="${kitap.id}">
                ${kitap.okundu ? "✓ Kitaplığımda" : "+ Okudum / Beğendim"}
            </button>
        `;
        kapsayici.appendChild(kart);
    });

    // Butonlara tıklama olayını bağla
    kapsayici.querySelectorAll(".okudum-btn").forEach(btn => {
        btn.addEventListener("click", () => {
            const id = Number(btn.dataset.id);
            const kitap = KITAPLAR.find(k => k.id === id);
            kitap.okundu = !kitap.okundu;
            kitaplariGoster(KITAPLAR, "kitap-listesi");
            oneriKartlariniGoster(); // kitaplık değişince önerileri de güncelle
        });
    });
}

// ---- LLM önerilerini, gerekçesiyle birlikte basar ----
function oneriKartlariniGoster() {
    const kapsayici = document.querySelector("#oneri-listesi");
    if (!kapsayici) return;

    const okunanlar = KITAPLAR.filter(k => k.okundu);

    if (okunanlar.length === 0) {
        kapsayici.innerHTML = '<p class="yukleniyor">Kitaplığına kitap işaretledikçe öneriler burada görünecek...</p>';
        return;
    }

    kapsayici.innerHTML = "";
    SAHTE_ONERILER.forEach(oneri => {
        const kart = document.createElement("div");
        kart.className = "kitap-karti oneri-karti";
        kart.innerHTML = `
            <h3>${oneri.baslik}</h3>
            <p>${oneri.yazar}</p>
            <p class="llm-gerekce">🤖 ${oneri.neden}</p>
        `;
        kapsayici.appendChild(kart);
    });
}

// ---- Arama kutusu ----
function aramayiBagla() {
    const input = document.querySelector("#arama-input");
    if (!input) return;

    input.addEventListener("input", () => {
        const sorgu = input.value.toLocaleLowerCase("tr");
        const sonuc = KITAPLAR.filter(k =>
            k.baslik.toLocaleLowerCase("tr").includes(sorgu) ||
            k.yazar.toLocaleLowerCase("tr").includes(sorgu)
        );
        kitaplariGoster(sonuc, "kitap-listesi");
    });
}

document.addEventListener("DOMContentLoaded", () => {
    if (document.querySelector("#kitap-listesi")) {
        kitaplariGoster(KITAPLAR, "kitap-listesi");
        oneriKartlariniGoster();
        aramayiBagla();
    }

    // Backend + LLM API hazır olunca DOMContentLoaded içi şuna dönüşecek:
    //
    // fetch('/kitaplar').then(r => r.json()).then(data => {
    //     KITAPLAR = data;
    //     kitaplariGoster(KITAPLAR, "kitap-listesi");
    // });
    //
    // fetch('/oneri/' + kullaniciId).then(r => r.json()).then(data => {
    //     // data her kitap için { baslik, yazar, neden } içerecek
    //     ...oneriKartlariniGoster() mantığı burada data ile çalışacak
    // });
});