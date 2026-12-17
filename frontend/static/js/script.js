"use strict";

const $ = (selector) => document.querySelector(selector);
const API = "http://127.0.0.1:5000";
const PAGE_SIZE = 24;
const reader = JSON.parse(sessionStorage.getItem("bookrec.reader") || "null");
const params = new URLSearchParams(location.search);

async function api(path, body) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 15000);
    let response, data;
    try {
        response = await fetch(API + path, {
            signal: controller.signal,
            ...(body
                ? {
                      method: "POST",
                      headers: { "Content-Type": "application/json" },
                      body: JSON.stringify(body),
                  }
                : {}),
        });
        data = await response.json();
    } catch {
        throw new Error("API yanıt vermedi. 5000 portundaki backend’i kontrol et ve sayfayı yenile.");
    } finally {
        clearTimeout(timer);
    }
    if (!response.ok || !data.success) {
        throw new Error(
            response.status >= 500
                ? "Sunucu hatası. Backend terminalini kontrol et."
                : data.error || "İstek tamamlanamadı.",
        );
    }
    return data;
}

function element(tag, value, cls) {
    const node = document.createElement(tag);
    if (value != null) node.textContent = value;
    if (cls) node.className = cls;
    return node;
}

function submit(form, status, action) {
    const button = form.querySelector('[type="submit"]');
    form.onsubmit = async (event) => {
        event.preventDefault();
        if (button.disabled) return;
        button.disabled = true;
        status.textContent = "İşleniyor…";
        try {
            await action(Object.fromEntries(new FormData(form)));
        } catch (error) {
            status.textContent = error.message;
        } finally {
            button.disabled = false;
        }
    };
}

// API bir oturum anahtarı vermiyor. Yalnızca aktif okuyucu sekmede tutulur.
function account() {
    const dialog = $("#auth");
    const form = $("#credentials");
    let register = false;
    if (reader) {
        $("#reader").hidden = $("#logout").hidden = false;
        $("#reader").textContent = reader.username;
        $("#access").hidden = true;
    }
    $("#logout").onclick = () => {
        sessionStorage.removeItem("bookrec.reader");
        location.reload();
    };
    $("#access").onclick = async () => {
        dialog.showModal();
        try {
            const { data } = await api("/users");
            $("#users").replaceChildren(...data.map((u) => new Option(u.username, u.username)));
        } catch {
            // Kullanıcı listesine erişilemese de elle giriş yapılabilir.
        }
    };
    $("#switch").onclick = () => {
        if (form.querySelector("button").disabled) return;
        register = !register;
        $("#auth-title").textContent = form.querySelector("button").textContent = register
            ? "Kayıt ol"
            : "Giriş yap";
        $("#switch").textContent = register ? "Mevcut hesapla giriş yap" : "Yeni hesap oluştur";
        form.password.autocomplete = register ? "new-password" : "current-password";
        form.password.minLength = register ? 4 : 1;
        form.password.value = "";
        form.username.setAttribute("list", register ? "" : "users");
        form.querySelector("p").textContent = register ? "Şifren en az 4 karakter olmalı." : "";
    };
    dialog.onclose = () => {
        form.password.value = "";
    };
    submit(form, form.querySelector("p"), async (fields) => {
        fields.username = fields.username.trim();
        if (!fields.username) throw new Error("Kullanıcı adı gerekli.");
        const { user } = await api(register ? "/register" : "/login", fields);
        sessionStorage.setItem("bookrec.reader", JSON.stringify(user));
        location.reload();
    });
    document.querySelectorAll("[data-close]").forEach((button) => {
        button.onclick = () => button.closest("dialog").close();
    });
    window.addEventListener("pageshow", (event) => {
        if (event.persisted) location.reload();
    });
}

function cover(book) {
    const box = element("div", null, "cover c" + (book.id % 6));
    box.setAttribute("aria-hidden", "true");
    box.append(
        element("small", "BOOKREC"),
        element("strong", book.title),
        element("small", book.author),
    );
    const urls = [
        ...new Set(
            [book.cover_url, book.cover_url_medium, book.cover_url_small]
                .filter((url) => /^https?:\/\//i.test(url))
                .map((url) => url.replace(/^http:/i, "https:")),
        ),
    ];
    if (urls.length) {
        const img = new Image();
        img.alt = "";
        img.loading = "lazy";
        img.referrerPolicy = "no-referrer";
        img.onload = () => {
            if (img.naturalWidth < 10) img.onerror();
            else box.replaceChildren(img);
        };
        img.onerror = () => (urls.length ? (img.src = urls.shift()) : img.remove());
        box.append(img);
        img.src = urls.shift();
    }
    return box;
}

function card(book) {
    const link = element("a", null, "card");
    link.href = "/kitap/" + book.id;
    link.append(cover(book), element("h3", book.title), element("p", book.author));
    if (book.rating) {
        const date = new Date(book.read_at.replace(" ", "T")).toLocaleDateString("tr-TR");
        link.append(element("span", "★ " + book.rating + " / 5 · " + date, "tag"));
    }
    if (book.reason) {
        if (book.recommendation_score > 0) {
            link.append(
                element("span", "Eşleşme skoru " + book.recommendation_score, "tag"),
                element("p", book.reason),
            );
        } else link.append(element("span", "Popüler seçim", "tag"));
    }
    return link;
}

async function catalog() {
    const form = $("#search");
    const query = new URLSearchParams();
    for (const key of ["search", "genre", "author"]) {
        const value = params.get(key)?.trim();
        if (value) {
            form.elements[key].value = value;
            query.set(key, value);
        }
    }
    const page = Math.max(1, Math.min(100000, parseInt(params.get("page"), 10) || 1));
    sessionStorage.setItem("bookrec.catalog", location.search);
    form.onsubmit = (event) => {
        event.preventDefault();
        const filters = new URLSearchParams();
        for (const [key, value] of new FormData(form)) if (value.trim()) filters.set(key, value.trim());
        location.search = "?" + filters;
    };
    $("#add").onclick = () => $("#new").showModal();
    submit($("#new-book"), $("#new-book p"), async (fields) => {
        for (const key of Object.keys(fields)) fields[key] = fields[key].trim();
        if (!fields.title || !fields.author) throw new Error("Kitap adı ve yazar gerekli.");
        fields.published_year = Number(fields.published_year) || null;
        const result = await api("/books", fields);
        location.assign("/kitap/" + result.book_id);
    });
    $("#info").textContent = "Katalog yükleniyor…";
    try {
        // count sadece dönen satır sayısı. Bir fazla kayıt, sonraki sayfayı belirler.
        query.set("limit", PAGE_SIZE + 1);
        query.set("offset", (page - 1) * PAGE_SIZE);
        const { data } = await api("/books?" + query);
        const books = data.slice(0, PAGE_SIZE);
        $("#books").replaceChildren(...books.map(card));
        $("#info").textContent = books.length
            ? "Bu sayfada " + books.length + " kitap"
            : "Kitap bulunamadı. Filtreleri temizleyebilir veya yeni kitap ekleyebilirsin.";
        $("#page").textContent = "Sayfa " + page;
        $("#prev").hidden = page === 1;
        $("#next").hidden = data.length <= PAGE_SIZE;
        function go(number) {
            params.set("page", number);
            location.search = params.toString();
        }
        $("#prev").onclick = () => go(page - 1);
        $("#next").onclick = () => go(page + 1);
    } catch (error) {
        $("#info").textContent = error.message;
    }
}

async function historyRows() {
    return (await api("/reading-history/" + reader.id)).data;
}

async function library() {
    const info = $("#history-info");
    if (!reader) {
        $("#sort").disabled = true;
        info.textContent = "Kitaplığını görmek için giriş yap.";
        return;
    }
    info.textContent = "Kitaplığın yükleniyor…";
    try {
        const rows = await historyRows();
        info.textContent = rows.length ? rows.length + " kitap okudun." : "Henüz kitap puanlamadın.";
        function draw() {
            rows.sort((a, b) =>
                $("#sort").value === "score"
                    ? b.rating - a.rating
                    : b.read_at.replace(" ", "T").localeCompare(a.read_at.replace(" ", "T")),
            );
            $("#history").replaceChildren(...rows.map((row) => card({ ...row, id: row.book_id })));
        }
        $("#sort").onchange = draw;
        draw();
    } catch (error) {
        info.textContent = error.message;
    }
}

async function rating(id) {
    $("#rating").hidden = false;
    const info = $("#rating-info");
    const form = $("#rate");
    if (!reader) {
        info.textContent = "Kitabı puanlamak için giriş yap.";
        return;
    }
    info.textContent = "Puanın kontrol ediliyor…";
    try {
        const previous = (await historyRows()).find((row) => row.book_id === id);
        if (previous) {
            form.rating.value = previous.rating;
            form.querySelector("button").textContent = "Puanı güncelle";
        }
        info.textContent = previous
            ? "Kayıtlı puanın " + previous.rating + " / 5"
            : "Henüz puan vermedin.";
        form.hidden = false;
        submit(form, info, async (fields) => {
            const result = await api("/reading-history", {
                user_id: reader.id,
                book_id: id,
                rating: Number(fields.rating),
            });
            info.textContent = result.message + " Puanın " + fields.rating + " / 5";
            form.querySelector("button").textContent = "Puanı güncelle";
        });
    } catch (error) {
        info.textContent = error.message;
    }
}

async function related(book) {
    const queries = ["author", "genre"]
        .filter((key) => book[key])
        .map(async (key) => {
            const query = new URLSearchParams({ [key]: book[key], limit: 8 });
            const { data } = await api("/books?" + query);
            return data.filter((b) => b[key] === book[key] && b.id !== book.id);
        });
    const lists = await Promise.allSettled(queries);
    const books = new Map();
    for (const list of lists) for (const item of list.value || []) books.set(item.id, item);
    if (books.size) {
        $("#related").hidden = false;
        $("#related .grid").append(...[...books.values()].slice(0, 4).map(card));
    }
}

// Eski kayıtlarda isimler dizi halinde. Ayrıntılı alanlar raw_json içinde de gelebilir.
function showAnalysis(container, analysis) {
    if (!analysis) {
        container.append(element("p", "Henüz kayıtlı analiz yok."));
        return;
    }
    let raw = {};
    try {
        raw = JSON.parse(analysis.raw_json || "{}") || {};
    } catch {
        // Ayrı sütunlar ham yanıt geçersizken de gösterilebilir.
    }
    function row(label, value) {
        const line = element("p");
        line.append(element("b", label + " · "), value || "Veri yok");
        container.append(line);
    }
    function list(value) {
        return Array.isArray(value) ? value : value ? [value] : [];
    }
    function format(item) {
        if (typeof item === "string") return item;
        if (!item || typeof item !== "object") return "";
        const name = item.name || item.theme || "";
        const details = [item.role, item.description, item.traits, item.development, item.relationships]
            .flat().filter((part) => typeof part === "string");
        return [name, ...details].filter(Boolean).join(" — ");
    }
    const themes = list(analysis.themes || raw.themes);
    const characters = list(analysis.character_analysis || raw.character_analysis ||
        analysis.characters || raw.characters);
    row("Özet", analysis.summary || raw.summary);
    row("Temalar", themes.map(format).join(", "));
    for (const entry of list(analysis.theme_analysis || raw.theme_analysis)) {
        row("Tema analizi", format(entry));
    }
    if (characters.some((entry) => typeof entry === "object")) {
        for (const entry of characters) row("Karakter", format(entry));
    } else {
        row("Karakterler", characters.map(format).join(", "));
    }
    row("Anlatım tonu", analysis.tone || raw.tone);
    row("Model", analysis.model);
}

async function detail() {
    const area = $("#detail");
    $("#back").href = "/" + (sessionStorage.getItem("bookrec.catalog") || "").replace(/^[^?].*$/, "");
    try {
        const { data: book } = await api("/books/" + area.dataset.id);
        document.title = book.title + " · BookRec";
        const text = element("div");
        text.append(
            element("div", "Kitap no. " + book.id, "eyebrow"),
            element("h1", book.title),
            element("h2", book.author),
        );
        for (const item of [
            book.genre,
            book.publisher,
            book.published_year,
            book.isbn && "ISBN " + book.isbn,
        ]) {
            if (item) text.append(element("span", item, "tag"));
        }
        text.append(element("p", book.description || "Bu kitap için açıklama eklenmemiş."));
        area.replaceChildren(cover(book), text);
        const analysis = $("#analysis");
        analysis.hidden = false;
        showAnalysis(analysis, book.analysis);
        rating(book.id);
        related(book);
    } catch (error) {
        area.textContent = error.message;
    }
}

async function recommendations(preview) {
    const info = $("#rec-info");
    if (!reader) {
        info.textContent = "Önerilerini görmek için giriş yap.";
        return;
    }
    if (preview) $("#preview").hidden = false;
    info.textContent = "Öneriler yükleniyor…";
    try {
        const limit = preview ? 4 : 12;
        const rows = await historyRows();
        const read = new Set(rows.map((row) => row.book_id));
        // Popüler sonuçlar daha önce okunanları da içerebilir.
        const result = await api("/recommendations/" + reader.id + "?limit=" + (limit + read.size));
        const books = result.data.filter((book) => !read.has(book.id)).slice(0, limit);
        const themes = Object.entries(result.user_theme_profile || {}).sort((a, b) => b[1] - a[1]);
        if (!preview && themes.length) {
            $("#profile").append(
                element("h2", "Tema ağırlıkların"),
                ...themes.map(([name, score]) => element("span", name + " · " + score, "tag")),
            );
        }
        if (!books.length) {
            info.textContent =
                result.data.length === 0 && result.message
                    ? "Beğendiğin kitaplarda kayıtlı tema analizi bulunamadı. Analiz eklendiğinde tekrar dene."
                    : "Şu an eşleşen okunmamış kitap yok.";
        } else {
            info.textContent = themes.length
                ? "Puanlarına göre sıralanan okunmamış kitaplar"
                : "Kişisel eşleşme için yeterli puan yok. Popüler kitaplar gösteriliyor.";
        }
        $("#recs").replaceChildren(...books.map(card));
    } catch (error) {
        info.textContent = error.message;
    }
}

account();
if ($("#catalog")) catalog();
if ($("#history")) library();
if ($("#detail")) detail();
if ($("#recs")) recommendations(Boolean($("#preview")));
