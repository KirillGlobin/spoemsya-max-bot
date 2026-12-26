const bridge = window.WebApp;
const chatUrl = "https://max.ru/se1000013983_bot";
const create = document.querySelector("#create");
const giftPrices = Object.fromEntries(["song", "card", "pair", "pack"].map(kind => {
    const option = document.querySelector("#start-" + kind);
    const price = Number(option.dataset.price);
    if (option.querySelector("em")) option.querySelector("em").textContent = price + " ₽ ›";
    return [kind, price];
}));

const gifts = document.querySelector("#gifts");
const library = document.querySelector("#library");
const collection = document.querySelector("#collection");
const detail = document.querySelector("#detail");
const notice = document.querySelector("#notice");
const player = document.querySelector("#player");
const audio = document.querySelector("#audio");
const seek = document.querySelector("#seek");
const elapsed = document.querySelector("#elapsed");
const duration = document.querySelector("#duration");
const toggle = document.querySelector("#toggle");
const previous = document.querySelector("#previous");
const next = document.querySelector("#next");
const edit = document.querySelector("#edit");
const form = edit.querySelector("form");
let catalog;
let loading = false;
let loadError;
let filter = null;
let track;
let editedSong;
let sequence = 0;

async function request(path, options = {}) {
    const response = await fetch("/app/api/" + path, {
        ...options,
        cache: "no-store",
        headers: {"X-Max-Init-Data": bridge.initData, "Content-Type": "application/json", ...options.headers},
    });
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Попробуйте ещё раз.");
    return data;
}

function element(tag, value = "", className = "") {
    const node = document.createElement(tag);
    if (value) node.textContent = value;
    if (className) node.className = className;
    return node;
}

function message(text = "") {
    notice.textContent = text;
}

function report(error) {
    message(error.message || "Действие не завершилось. Попробуйте ещё раз.");
}

function button(label, operation, variant = "secondary") {
    const control = element("button", label, "button " + variant);
    control.type = "button";
    control.addEventListener("click", async () => {
        control.disabled = true;
        message();
        try { await operation(); }
        catch (error) { report(error); }
        finally { control.disabled = false; }
    });
    return control;
}

function chat() {
    if (typeof bridge?.openMaxLink === "function") bridge.openMaxLink(chatUrl);
    else window.location.assign(chatUrl);
}

function route() {
    const params = new URLSearchParams(location.search);
    const entry = params.get("section") || params.get("WebAppStartParam") || bridge?.initDataUnsafe?.start_param;
    return {
        section: entry === "gifts" ? "gifts" : "create",
        gift: Number(params.get("gift")) || null,
    };
}

function navigate(section, gift) {
    const url = new URL(location.href);
    url.searchParams.set("section", section);
    if (gift) url.searchParams.set("gift", gift);
    else url.searchParams.delete("gift");
    if (url.href !== location.href) history.pushState({}, "", url);
    message();
    render(true);
}

function dateLabel(date) {
    return new Intl.DateTimeFormat("ru-RU", {dateStyle: "medium", timeZone: "UTC"}).format(new Date(date));
}

function clock(seconds) {
    const time = Math.max(0, Math.floor(seconds || 0));
    return Math.floor(time / 60) + ":" + String(time % 60).padStart(2, "0");
}

function updateTimeline() {
    const known = Number.isFinite(audio.duration) && audio.duration > 0;
    seek.disabled = !known;
    seek.max = known ? audio.duration : 0;
    seek.value = known ? audio.currentTime : 0;
    elapsed.textContent = clock(audio.currentTime);
    duration.textContent = known ? clock(audio.duration) : "–:–";
    seek.setAttribute("aria-valuetext", elapsed.textContent + " из " + duration.textContent);
}

function syncPlayer() {
    const playing = !audio.paused && !audio.ended;
    toggle.classList.toggle("is-playing", playing);
    toggle.setAttribute("aria-label", playing ? "Пауза" : "Воспроизвести");
    if (track) {
        previous.disabled = track.number === 1;
        next.disabled = track.number === 2;
    }
    for (const control of document.querySelectorAll("[data-play-song]")) {
        const selected = track && Number(control.dataset.playSong) === track.song.id
            && (!control.dataset.playVersion || Number(control.dataset.playVersion) === track.number);
        control.classList.toggle("is-active", Boolean(selected));
        if (control.dataset.playVersion) control.textContent = selected && playing ? "Пауза" : "Слушать";
        else {
            control.textContent = selected && playing ? "Ⅱ" : "▶";
            const title = control.dataset.songTitle;
            control.setAttribute("aria-label", (selected && playing ? "Пауза: " : "Слушать: ") + title);
        }
    }
}

async function playFromButton() {
    if (!audio.src) return;
    if (audio.ended) audio.currentTime = 0;
    try {
        await audio.play();
    } catch (error) {
        if (error.name === "NotAllowedError") message("Нажмите «Воспроизвести» в плеере.");
        else if (error.name !== "AbortError") throw error;
    }
}

async function selectTrack(song, number, resumeAt = 0, refreshed = false) {
    const attempt = ++sequence;
    audio.pause();
    audio.removeAttribute("src");
    audio.load();
    player.hidden = false;
    document.body.classList.add("has-player");
    track = {song, number, refreshed};
    toggle.disabled = true;
    document.querySelector("#player-title").textContent = song.title;
    document.querySelector("#player-version").textContent = "Исполнение " + number + " из 2";
    message();
    updateTimeline();
    syncPlayer();
    const path = "songs/" + song.id + "/track/" + number;
    let link;
    try { link = await request(path); }
    catch (error) {
        if (attempt === sequence) {
            document.querySelector("#player-version").textContent = "Запись недоступна";
            toggle.disabled = false;
            throw error;
        }
        return;
    }
    if (attempt !== sequence) return;
    const loadPosition = () => {
        if (attempt === sequence && resumeAt > 0 && Number.isFinite(audio.duration)) {
            audio.currentTime = Math.min(resumeAt, audio.duration);
        }
    };
    if (resumeAt) audio.addEventListener("loadedmetadata", loadPosition, {once: true});
    audio.src = link.play;
    toggle.disabled = false;
    await playFromButton();
}

async function play(song, number) {
    number ??= track?.song.id === song.id ? track.number : 1;
    if (track?.song.id === song.id && track.number === number && audio.src) {
        if (audio.paused) await playFromButton();
        else audio.pause();
        return;
    }
    await selectTrack(song, number);
}

function openEditor(song) {
    editedSong = song;
    form.reset();
    edit.querySelector("#song-name").textContent = song.title;
    edit.querySelector("#feedback-status").textContent = "";
    edit.showModal();
}

async function download(song, number) {
    if (typeof bridge.downloadFile !== "function") {
        throw new Error("Скачивание доступно в приложении MAX на телефоне.");
    }
    const link = await request("songs/" + song.id + "/track/" + number);
    await bridge.downloadFile(link.download, link.filename);
}

async function shareOneMessage(path) {
    const item = await request(path, {method: "POST"});
    try {
        if (typeof bridge?.shareMaxContent === "function") {
            await bridge.shareMaxContent(item);
            return;
        }
    } catch { /* The bot has delivered the file, so MAX chat is the fallback. */ }
    chat();
}

function share(song, number) {
    return shareOneMessage("songs/" + song.id + "/share/" + number);
}

function record() {
    const cover = element("span", "", "record");
    cover.setAttribute("aria-hidden", "true");
    return cover;
}

function songRow(song) {
    const row = element("article", "", "gift");
    const title = element("button", "", "gift-title");
    title.type = "button";
    title.append(element("strong", song.title), element("small", song.card ? "Комплект · песня и открытка" : "Два исполнения"));
    title.onclick = () => navigate("gifts", song.id);
    const listen = button("▶", () => play(song));
    listen.className = "gift-play";
    listen.dataset.playSong = song.id;
    listen.dataset.songTitle = song.title;
    listen.setAttribute("aria-label", "Слушать: " + song.title);
    row.append(record(), title, listen);
    return row;
}

function cardRow(card) {
    const row = element("article", "", "gift");
    const cover = element("span", "✉", "creation-icon card-icon");
    cover.setAttribute("aria-hidden", "true");
    const text = element("button", "", "gift-title");
    text.type = "button";
    text.append(element("strong", card.title), element("small", "До " + dateLabel(card.expires)));
    text.onclick = () => navigate("gifts", card.id);
    row.append(cover, text, button("Открыть", () => navigate("gifts", card.id)));
    return row;
}

function songDetail(song) {
    const back = button("‹ Мои подарки", () => {
        filter = song.card ? "bundles" : "songs";
        navigate("gifts");
    });
    back.className = "back";
    const cover = element("div", "", "detail-cover");
    const title = element("div");
    const heading = element("h1", song.title, "detail-heading");
    heading.tabIndex = -1;
    title.append(heading, element("small", "Доступна до " + dateLabel(song.expires), "expiry"));
    cover.append(record(), title);
    detail.replaceChildren(back, cover);
    if (song.card) appendBundleCard(song);
    for (const number of [1, 2]) {
        const version = element("section", "", "version");
        const actions = element("div", "", "actions");
        const listen = button("Слушать", () => play(song, number), "primary");
        listen.dataset.playSong = song.id;
        listen.dataset.playVersion = number;
        actions.append(listen, button("Скачать MP3", () => download(song, number)),
            button("Переслать", () => share(song, number)));
        version.append(element("h2", "Исполнение " + number), actions);
        detail.append(version);
    }
    if (song.can_revise) detail.append(button("Переделать песню", () => openEditor(song)));
    if (!song.card) detail.append(button(cardPack ? "Создать открытку из пакета" :
        "Создать открытку по истории песни", async () => {
        const {brief} = await request("gifts/" + song.id + "/brief");
        navigate("create");
        return openCardWizard(null, brief);
    }));
    return heading;
}

function appendBundleCard(song) {
    const preview = element("img", "", "postcard-preview");
    setPostcardPreview(preview, "Открытка из комплекта");
    const loading = element("p", "Открываем открытку…", "wizard-hint");
    const actions = element("div", "", "actions");
    actions.append(button("Переслать комплект", async () => {
        await request("bundles/" + song.id + "/share", {method:"POST"});
        chat();
    }, "primary"), button("Скачать JPG", () => downloadPostcard(song.card)),
    button("Открыть открытку", () => {
        filter = "cards";
        navigate("gifts", song.card);
    }));
    const card = element("section", "", "version");
    card.append(element("h2", "Открытка из комплекта"), loading, preview, actions,
        element("p", "В чате: удержите файл → «Выбрать» → отметьте все три → ↗.", "wizard-hint"));
    detail.append(card);
    loadPostcardPreview(song.card, preview, loading);
}

function empty(title, text, action) {
    const state = element("div", "", "empty");
    state.append(element("h2", title), element("p", text));
    if (action) state.append(action);
    collection.replaceChildren(state);
}

function giftsForFilter(catalog, kind) {
    if (kind === "cards") return catalog.cards;
    return kind === "bundles" ? catalog.songs.filter(song => song.card) : catalog.songs;
}

function render(focus = false) {
    const {section, gift} = route();
    create.hidden = section !== "create";
    gifts.hidden = section !== "gifts";
    window.dispatchEvent(new CustomEvent("spoemsya:route", {detail: section}));
    for (const tab of document.querySelectorAll(".tabs [data-section]")) {
        if (tab.dataset.section === section) tab.setAttribute("aria-current", "page");
        else tab.removeAttribute("aria-current");
    }
    if (section === "create") {
        if (focus) document.querySelector("#create-heading").focus();
        return;
    }
    if (catalog && !filter) {
        filter = catalog.songs.some(song => song.card) ? "bundles" :
            catalog.songs.length || !catalog.cards.length ? "songs" : "cards";
    }
    const selected = catalog?.songs.find(song => song.id === gift);
    const selectedCard = catalog?.cards.find(card => card.id === gift);
    detail.hidden = !(selected || selectedCard);
    library.hidden = Boolean(selected || selectedCard);
    let heading = document.querySelector("#gifts-heading");
    if (selected) heading = songDetail(selected);
    else if (selectedCard) heading = postcardDetail(selectedCard);
    else {
        for (const tab of document.querySelectorAll("[data-filter]")) {
            tab.setAttribute("aria-pressed", String(tab.dataset.filter === filter));
        }
        if (!bridge?.initData) {
            empty("Откройте подарки в MAX", "В чате со «Споёмся» нажмите «Открыть».", button("Перейти в MAX", chat));
        } else if (loadError) {
            empty("Подарки не загрузились", loadError.message, button("Повторить", loadCatalog));
        } else if (!catalog) {
            empty("Загружаем подарки…", " ");
            loadCatalog();
        } else {
            const items = giftsForFilter(catalog, filter);
            if (items.length) collection.replaceChildren(...items.map(filter === "cards" ? cardRow : songRow));
            else if (filter === "songs") empty("Здесь будут песни", "После записи оба исполнения появятся в этом разделе.",
                button("К созданию", () => navigate("create"), "primary"));
            else if (filter === "bundles") empty("Комплектов пока нет", "Песня и открытка из одной истории появятся здесь, когда будут готовы.",
                button("Создать комплект", () => { navigate("create"); document.querySelector("#start-pair").click(); }, "primary"));
            else empty("Готовых открыток пока нет", "Опишите свою первую открытку текстом или голосом.",
                button("Создать открытку", () => { navigate("create"); return openCardWizard(); }, "primary"));
        }
    }
    syncPlayer();
    if (focus) heading.focus();
}

async function loadCatalog() {
    if (loading) return;
    loading = true;
    loadError = null;
    try { catalog = await request("songs"); }
    catch (error) { loadError = error; }
    finally { loading = false; render(); }
}

document.addEventListener("click", event => {
    const link = event.target.closest("[data-section], [data-chat], [data-filter]");
    if (!link || event.metaKey || event.ctrlKey) return;
    event.preventDefault();
    if (link.dataset.section) navigate(link.dataset.section);
    else if (link.dataset.filter) { filter = link.dataset.filter; render(); }
    else chat();
});
window.addEventListener("popstate", () => render(true));

for (const event of ["loadedmetadata", "durationchange", "timeupdate", "emptied"]) audio.addEventListener(event, updateTimeline);
for (const event of ["play", "pause", "ended"]) audio.addEventListener(event, syncPlayer);
seek.addEventListener("input", () => {
    if (!seek.disabled) audio.currentTime = Number(seek.value);
});
toggle.addEventListener("click", () => {
    if (!track) return;
    if (audio.src && audio.error) selectTrack(track.song, track.number, audio.currentTime, true).catch(report);
    else play(track.song, track.number).catch(report);
});
previous.onclick = () => { if (track) selectTrack(track.song, 1).catch(report); };
next.onclick = () => { if (track) selectTrack(track.song, 2).catch(report); };
audio.addEventListener("error", () => {
    if (!track || !audio.src) return;
    if (!track.refreshed) selectTrack(track.song, track.number, audio.currentTime, true).catch(report);
    else message("Запись не загрузилась. Нажмите «Воспроизвести», чтобы попробовать снова.");
});

edit.querySelector("#cancel").addEventListener("click", () => edit.close());
form.addEventListener("submit", async event => {
    event.preventDefault();
    const submit = form.querySelector('[type="submit"]');
    const note = form.querySelector("#feedback-status");
    submit.disabled = true;
    note.textContent = "";
    try {
        const result = await request("songs/" + editedSong.id + "/revision", {
            method: "POST",
            body: JSON.stringify({feedback: form.querySelector("#feedback").value, revision: catalog.revision}),
        });
        catalog.revision = result.revision;
        edit.close();
        message("Переделка запущена. Два исполнения придут в чат.");
    } catch (error) {
        note.textContent = error.message;
        loadCatalog();
    } finally {
        submit.disabled = false;
    }
});

bridge?.ready?.();
render();
