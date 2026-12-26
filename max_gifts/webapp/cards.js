let cardDraft;
let cardText = "";
let cardArt = newArtChoice();

function newArtChoice() {
    return {selected: 0, custom: ""};
}

const artChoices = [
    ["✨", "На ваш вкус", ""],
    ["💖", "С блёстками", "Праздничная открытка в стиле тёплых поздравлений из мессенджеров: сочные розы, золотые блёстки, сияние и много цвета"],
    ["📷", "Как фото", "Фотореализм, естественные лица, живой свет, мягкое размытие фона и чёткие детали"],
    ["🎨", "Акварель", "Прозрачная акварель на светлой фактурной бумаге, нежные переходы и светлые края"],
    ["🌿", "Минимализм", "Лаконичная композиция, много воздуха, чистый фон, два-три цвета, один яркий акцент"],
    ["✍️", "Свой стиль", null],
    ["📮", "Ретро", "Тёплая винтажная почтовая открытка 1960-х, печатная фактура, выцветшие краски и мягкое зерно"],
    ["😄", "Смешной шарж", "Добрый узнаваемый шарж с забавной мимикой и мягким преувеличением черт, без обидных деталей"],
    ["🧸", "Мультфильм", "Яркая рисованная анимация, округлые формы, выразительные лица, добрый юмор"],
    ["🌙", "Сказка", "Книжная сказочная иллюстрация, волшебный лес, сияние и тонкие живописные детали"],
    ["🗯️", "Комикс", "Комикс с чётким тушевым контуром, контрастными цветами и точечным растром, без дополнительных реплик"],
    ["🌸", "Аниме", "Японская рисованная анимация, выразительные глаза, мягкие блики, проработанный фон"],
    ["🪡", "Вышивка", "Вышивка цветными нитями на льняной ткани, заметная фактура стежков и объёмная гладь"],
    ["🧶", "Вязаная", "Миниатюрный уютный мир из вязаной шерсти, пушистая пряжа и отчётливые петли"],
    ["✂️", "Из бумаги", "Многослойная аппликация из цветной бумаги с вырезанными силуэтами и мягкими тенями"],
    ["🖼️", "Масляные краски", "Картина маслом на холсте с выразительными мазками, богатой палитрой и тёплым светом"],
    ["✏️", "Карандаш", "Рисунок графитным карандашом, тонкие штрихи на бумаге и мягкая светотень"],
    ["🪟", "Витраж", "Витраж из цветного стекла с тонким тёмным контуром и солнечными лучами"],
    ["🎬", "Кино", "Кинематографический кадр, объёмный свет, выразительные тени, плёночная цветокоррекция"],
    ["🧁", "Пластилин", "Ручная пластилиновая миниатюра, мягкие объёмные фигурки со следами лепки"],
    ["🎀", "Пастель", "Бархатистые штрихи мягкой пастели, пудровая гамма и рассеянный свет"],
    ["🪆", "Хохлома", "Красные ягоды, золотые листья, плавные завитки на чёрном фоне в духе хохломской росписи"],
    ["💙", "Гжель", "Белый фарфор и цветочный орнамент синими мазками в духе гжельской росписи"],
    ["🌈", "Объёмная 3D", "Яркая трёхмерная иллюстрация с мягкими формами и студийным освещением"],
];

function artInstruction(choice) {
    return artChoices[choice.selected][2] ?? choice.custom.trim();
}

function artPicker(choice, validate, locked = false) {
    const field = element("fieldset", "", "art-picker");
    field.disabled = locked;
    field.append(element("legend", "Стиль открытки"));
    const grid = element("div", "", "art-grid");
    const more = element("details", "", "art-more");
    const extended = element("div", "", "art-grid");
    more.open = choice.selected >= 6;
    more.append(element("summary", "Ещё " + (artChoices.length - 6) + " стилей"), extended);
    const custom = element("textarea");
    custom.rows = 3;
    custom.maxLength = 280;
    custom.placeholder = "Например: как старая семейная фотография, в тёплых коричневых тонах, с белой рамкой.";
    custom.setAttribute("aria-label", "Опишите свой стиль открытки");
    custom.value = choice.custom;
    const hint = element("p", "", "wizard-hint");
    const options = artChoices.map(([icon, label], index) => {
        const option = element("button", "", "art-option");
        option.type = "button";
        const mark = element("span", icon);
        mark.setAttribute("aria-hidden", "true");
        option.append(mark, element("span", label));
        option.onclick = () => {
            choice.selected = index;
            sync();
            validate();
            if (!custom.hidden) custom.focus();
        };
        (index < 6 ? grid : extended).append(option);
        return option;
    });
    function sync() {
        options.forEach((b, i) => b.setAttribute("aria-pressed", String(choice.selected === i)));
        custom.hidden = artChoices[choice.selected][2] !== null;
        hint.textContent = custom.hidden ? (artInstruction(choice) || "Подберём оформление под вашу историю.") :
            "Опишите цвета, настроение или технику рисунка.";
    }
    custom.oninput = () => { choice.custom = custom.value; validate(); };
    field.append(grid, more, hint, custom);
    sync();
    return field;
}

function artIsValid(choice) {
    return artChoices[choice.selected][2] !== null || Boolean(choice.custom.trim());
}
let cardStatus = "";
let cardBusy = false;
let cardPoll;
let illustratedJob;
let illustratedRequest;
let illustrationPhoto;
let illustrationTimer;
let cardCreation;
let sourceCard;
let seededCardStory = "";
let packCardOpen = false;
const packSize = 4;
let cardPack = null;

function showCardPack(pack, welcome = firstGift) {
    document.querySelector("#offer-status").hidden = true;
    document.querySelector(".creation-list").hidden = false;
    cardPack = pack;
    firstGift = welcome || null;
    renderHome(pack, firstGift, cardsAvailable);
}

let packRefresh;
let cardsAvailable = true;
function refreshCardPack() {
    if (packRefresh) return packRefresh;
    const status = document.querySelector("#offer-status");
    status.hidden = false;
    status.textContent = "Проверяем бесплатный комплект и остаток открыток…";
    document.querySelector(".creation-list").hidden = true;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 12000);
    packRefresh = request("cards/creation", {signal: controller.signal})
        .then(data => {
            if (data.enabled !== false && (data.enabled !== true ||
                !(data.welcome === null || data.welcome?.available === true || data.welcome?.pending))) {
                throw new Error("Не удалось проверить предложение");
            }
            cardsAvailable = data.enabled;
            showCardPack(data.pack, data.welcome ?? null);
            return data;
        })
        .catch(() => {
            status.textContent = "Не удалось проверить подарки. ";
            status.append(button("Проверить ещё раз", refreshCardPack));
            return null;
        })
        .finally(() => { clearTimeout(timeout); packRefresh = null; });
    return packRefresh;
}

function packStep() {
    return "Открытка " + (packSize - (cardPack?.remaining ?? packSize) + 1) + " из " + packSize;
}

function openCardPack() {
    return openCardWizard(null, "", true);
}

const illustrationActive = job => ["queued", "sending", "polling", "unknown"].includes(job?.status);
const inCardWizard = () => wizardOpen && cardMode && route().section === "create";

function acceptIllustratedCard(gift) {
    filter = "cards";
    catalog = null;
    showWizard(false);
    cardText = "";
    illustratedRequest = null;
    illustrationPhoto = null;
    illustratedJob = null;
    sourceCard = null;
    cardArt = newArtChoice();
    navigate("gifts", gift);
}

function showCardLibrary(gift, section = "cards") {
    showWizard(false);
    filter = section;
    catalog = null;
    navigate("gifts", gift);
}

function pollIllustratedCard() {
    clearTimeout(illustrationTimer);
    if (!illustrationActive(illustratedJob)) return;
    illustrationTimer = setTimeout(async () => {
        try {
            const {job, pack} = await request("cards/creation");
            showCardPack(pack);
            if (job?.request === illustratedJob?.request) illustratedJob = job;
        } catch { /* Reopening the app also restores the latest job. */ }
        if (illustratedJob?.status === "ready" && illustratedJob.gift) {
            if (inCardWizard()) { acceptIllustratedCard(illustratedJob.gift); return; }
            catalog = null;
            if (route().section === "gifts") render();
        }
        if (inCardWizard()) renderOrder();
        pollIllustratedCard();
    }, 3500);
}

function readCardPhoto(file) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result).split(",", 2)[1]);
        reader.onerror = reader.onabort = () => reject(new Error("Не удалось прочитать файл. Выберите другое фото."));
        reader.readAsDataURL(file);
    });
}

async function submitIllustratedCard(pack = null) {
    if (cardBusy || illustrationActive(illustratedJob) || cardText.trim().length < 4) return;
    illustratedRequest ||= crypto.randomUUID();
    cardBusy = true;
    cardStatus = "";
    renderOrder();
    try {
        illustratedJob = await request("cards/creation", {method: "POST", body: JSON.stringify({
            request: illustratedRequest,
            description: cardText.trim(), art_style: artInstruction(cardArt),
            photo: illustrationPhoto ? await readCardPhoto(illustrationPhoto) : null,
            source_gift: sourceCard?.id || null,
            pack,
        })});
        illustrationPhoto = null;
        illustratedRequest = null;
        showCardPack(illustratedJob.pack);
        if (illustratedJob?.status === "ready" && illustratedJob.gift) {
            acceptIllustratedCard(illustratedJob.gift);
        } else {
            pollIllustratedCard();
        }
    } catch (error) {
        cardStatus = error.message;
        try {
            const {job, pack} = await request("cards/creation");
            showCardPack(pack);
            if (illustrationActive(job) || job?.request === illustratedRequest) {
                illustratedJob = job;
                cardStatus = "";
                if (job.status === "ready" && job.gift) acceptIllustratedCard(job.gift);
                else pollIllustratedCard();
            }
        } catch { /* The same request can be sent again safely. */ }
    } finally {
        cardBusy = false;
        if (inCardWizard()) renderOrder();
    }
}

function renderCardProgress() {
    const drawing = illustratedJob.status === "polling";
    const editing = Boolean(illustratedJob.source_gift);
    const progress = element("div", "", "card-generation");
    progress.setAttribute("role", "status");
    const art = element("div", "", "card-generation-art");
    art.setAttribute("aria-hidden", "true");
    const bird = element("img");
    bird.src = "/app/bird.png";
    bird.alt = "";
    art.append(element("span", "✦"), bird, element("span", "✧"));
    const steps = element("div", "", "card-generation-steps");
    steps.append(element("span", "Описание принято"),
        element("span", drawing ? "Рисуем картинку" : "Готовим материалы", "card-current-step"),
        element("span", "Открытка в подарках"));
    const bar = element("div", "", "card-generation-bar");
    bar.setAttribute("aria-hidden", "true");
    progress.append(art, element("strong", drawing ? (editing ? "Рисуем новую версию" : "Рисуем вашу открытку") :
        "Готовим всё для рисунка"), steps, bar,
        element("p", "Обычно это занимает 1–3 минуты. Готовая открытка появится в «Моих подарках» и в чате."));
    progress.append(waitingMessage("card", illustratedJob.request));
    songWizard.append(progress, control("Мои подарки", () => showCardLibrary(), "secondary"));
}

function renderCardWizard() {
    heading(null, sourceCard ? "Переделайте открытку" : packCardOpen ? packStep() : "Сделайте открытку");
    if (sourceCard) {
        const back = songWizard.querySelector(".wizard-top button");
        back.textContent = "‹ К открытке";
        back.onclick = () => showCardLibrary(sourceCard.id);
    }
    if (cardStatus || orderError) line(cardStatus || orderError, "wizard-error");
    if (!bridge?.initData) { line("Откройте «Споёмся» внутри MAX."); return; }
    if (!cardDraft || !cardCreation) {
        if (cardStatus) songWizard.append(control("Повторить", () => openCardWizard(sourceCard, seededCardStory, packCardOpen), "primary"));
        else line("Открываем черновик…");
        return;
    }
    if (!cardCreation.enabled) { line("Создание открыток сейчас недоступно."); return; }
    if (illustratedJob?.status === "unknown") {
        line("Проверяем, началось ли создание открытки. Через две минуты можно будет повторить попытку, если подтверждение не придёт.");
        return;
    }
    if (illustrationActive(illustratedJob)) { renderCardProgress(); return; }
    if (packCardOpen) line(cardPack ? "Осталось в пакете: " + cardPack.remaining + ". Их можно создать позже." :
        "Создайте первую открытку. Остальные останутся в пакете.", "wizard-hint");
    if (cardDraft.waiting) { line("Готовим черновик…"); return; }
    if (illustratedJob?.status === "ready" && illustratedJob.gift) {
        songWizard.append(control("Открыть готовую открытку", () => acceptIllustratedCard(illustratedJob.gift), "secondary"));
    }
    if (illustratedJob?.status === "failed") {
        line("Не получилось создать открытку. Можно изменить описание и попробовать снова.", "wizard-error");
    }
    line(sourceCard ?
        "Напишите или надиктуйте, что поменять: фон, цвета, детали или надпись. Исходная открытка останется в «Моих подарках»." :
        "Напишите или надиктуйте, что нарисовать: для кого открытка, какой повод и что изобразить. Надпись для открытки укажите в кавычках.",
        "wizard-hint");
    const label = element("label", sourceCard ? "Что изменить?" : "Что нарисовать?");
    label.htmlFor = "illustration-description";
    const input = element("textarea");
    input.id = "illustration-description";
    input.rows = 4;
    input.maxLength = 1500;
    input.placeholder = sourceCard ? "Например: сделай фон светлее, добавь пионы, оставь надпись как есть." :
        "Например: мама в саду среди пионов. Добавь надпись «Мамочка, с юбилеем!»";
    input.value = cardText;
    const locked = cardBusy || Boolean(capture || voiceDraft || recordingRequested);
    input.disabled = locked;
    const create = control("Проверить заказ", () => {
        const kind = sourceCard ? "revision" : packCardOpen ? (cardPack ? "packCard" : "pack") : "card";
        const upgrade = ["card", "packCard"].includes(kind) ? {
            label: firstGift?.available ? "Получить песню и открытку бесплатно" :
                kind === "packCard" ? "Добавить песню · " + giftPrices.song + " ₽" :
                    "Добавить песню · +" + (giftPrices.pair - giftPrices.card) + " ₽",
            total: firstGift?.available || kind === "packCard" ? null : giftPrices.pair,
            action: async () => {
                const description = cardText.trim();
                return startSongFromBrief(description, {photo: illustrationPhoto, style: {...cardArt}});
            },
        } : null;
        const pack = packCardOpen ? (cardPack?.id || "new") : null;
        const style = "Оформление: " + (artChoices[cardArt.selected][2] === null ?
            cardArt.custom.trim() : artChoices[cardArt.selected][1]);
        openGiftOrder(kind, () => submitIllustratedCard(pack),
            (packCardOpen ? packStep() + ". " : "") + style, upgrade);
    }, "primary");
    function validateCard() {
        create.disabled = locked || cardText.trim().length < 4 || !artIsValid(cardArt);
    }
    validateCard();
    input.oninput = () => {
        cardText = input.value;
        illustratedRequest = null;
        validateCard();
    };
    songWizard.append(label, input);
    if (seededCardStory) line("История песни уже в описании. Добавьте детали для рисунка.", "wizard-hint");
    appendCardVoice(locked);

    const photo = photoPicker(illustrationPhoto, locked, file => {
        illustrationPhoto = file;
        illustratedRequest = null;
        renderOrder();
    });
    songWizard.append(photo, artPicker(cardArt, () => {
        illustratedRequest = null;
        validateCard();
    }, locked), create);
}

function photoPicker(selected, locked, onChange) {
    const photo = element("div", "", "card-photo");
    photo.append(element("strong", "Фото для примера · по желанию"),
        element("p", "Добавьте фото человека, питомца, места, вещи или картинки, на которую хотите ориентироваться.", "wizard-hint"));
    const picker = element("input");
    picker.type = "file";
    picker.accept = "image/*,.heic,.heif,.avif";
    picker.setAttribute("aria-label", "Выбрать фото");
    picker.className = "card-photo-input";
    picker.disabled = locked;
    picker.onchange = () => {
        const file = picker.files[0];
        if (!file) return;
        const error = file.size > 18_000_000 ? "Файл больше 18 МБ. Выберите фото поменьше." :
            file.size === 0 ? "Файл пуст. Выберите другое фото." : "";
        if (error) {
            feedback.textContent = error;
            return;
        }
        onChange(file);
    };
    const feedback = element("p", "", "wizard-error");
    const choose = control(selected ? "Заменить фото" : "📷 Добавить фото", () => picker.click(), "secondary");
    choose.disabled = locked;
    photo.append(picker, choose, feedback);
    if (selected) {
        const remove = control("Убрать фото", () => onChange(null), "secondary");
        remove.disabled = locked;
        photo.append(element("p", selected.name, "wizard-hint"), remove);
    }
    return photo;
}

function appendCardVoice(locked) {
    if (capture) songWizard.append(composerRecording());
    else if (voiceDraft) songWizard.append(composerPreview());
    else if (recordingRequested) line("Открываем микрофон…");
    else if (cardDraft.voice && navigator.mediaDevices?.getUserMedia && window.MediaRecorder) {
        const mic = control("🎙 Записать голосовое", recordStory, "secondary");
        mic.classList.add("card-record-voice");
        mic.disabled = locked;
        songWizard.append(mic);
    } else {
        line("Здесь голосовой ввод недоступен. Можно написать описание в этом поле.", "wizard-hint");
    }
    if (microphoneBlocked && bridge.PermissionsManager?.openMaxSettings) {
        songWizard.append(control("Настройки микрофона в MAX", openMicrophoneSettings, "secondary"));
    }
}

async function openCardWizard(card = null, story = "", pack = false) {
    giftOrder = null;
    const usingPack = !card && (pack || Boolean(cardPack));
    if (packCardOpen !== usingPack || sourceCard?.id !== card?.id || seededCardStory !== story) {
        cardArt = newArtChoice();
        cardText = "";
        illustratedRequest = null;
        illustrationPhoto = null;
        illustratedJob = illustrationActive(illustratedJob) ? illustratedJob : null;
    }
    packCardOpen = usingPack;
    seededCardStory = story;
    if (story && !cardText) cardText = Array.from(story).slice(0, 1500).join("");
    cardMode = true;
    sourceCard = card;
    showWizard(true);
    cardStatus = "";
    orderError = "";
    cardCreation = null;
    renderOrder();
    if (!bridge?.initData) return;
    try {
        [cardDraft, cardCreation] = await Promise.all([request("cards/draft"), request("cards/creation")]);
        showCardPack(cardCreation.pack, cardCreation.welcome ?? null);
        packCardOpen = !card && (pack || Boolean(cardPack));
        const packJob = packCardOpen && cardPack && cardCreation.job?.pack_id === cardPack.id;
        if (illustrationActive(cardCreation.job) || packJob) illustratedJob = cardCreation.job;
        if (illustratedJob && cardCreation.job?.request === illustratedJob.request) illustratedJob = cardCreation.job;
        pollIllustratedCard();
        syncCardVoice();
    } catch (error) { cardStatus = error.message; }
    if (inCardWizard()) renderOrder();
}

function syncCardVoice() {
    clearTimeout(cardPoll);
    if (!cardDraft?.waiting) return;
    cardPoll = setTimeout(async () => {
        try {
            cardDraft = await request("cards/draft");
            if (!cardDraft.waiting && !cardDraft.error) {
                cardText = cardDraft.inscription;
                illustratedRequest = null;
            }
            cardStatus = cardDraft.error || "";
        } catch (error) { cardStatus = error.message; }
        if (inCardWizard()) renderOrder();
        syncCardVoice();
    }, 2200);
}

async function sendCardVoice(draft) {
    cardBusy = true;
    cardStatus = "";
    renderOrder();
    try {
        cardDraft = await request("cards/voice?revision=" + draft.revision, {method: "POST",
            headers: {"Content-Type": draft.blob.type}, body: draft.blob});
        syncCardVoice();
        return true;
    } catch (error) {
        cardStatus = error.message;
        try { cardDraft = await request("cards/draft"); } catch { /* Retry remains available. */ }
        return false;
    } finally { cardBusy = false; renderOrder(); }
}

function setPostcardPreview(preview, title) {
    preview.alt = title;
    preview.width = preview.height = 1080;
}

async function loadPostcardPreview(id, preview, loading) {
    preview.hidden = true;
    try {
        const file = await request("cards/" + id + "/file");
        preview.onload = () => { loading.hidden = true; preview.hidden = false; };
        preview.onerror = () => { loading.textContent = "Не удалось показать открытку. Её можно открыть в чате."; };
        preview.src = file.preview;
    } catch { loading.textContent = "Предпросмотр недоступен. Откройте открытку в чате."; }
}

async function downloadPostcard(id) {
    const file = await request("cards/" + id + "/file");
    if (bridge?.downloadFile) await bridge.downloadFile(file.download, file.filename);
    else window.open(file.download, "_blank", "noopener,noreferrer");
}

function postcardDetail(card) {
    const back = button("‹ Мои подарки", () => { filter = "cards"; navigate("gifts"); });
    back.className = "back";
    const title = element("h1", "Открытка", "detail-heading");
    title.tabIndex = -1;
    const preview = element("img", "", "postcard-preview");
    setPostcardPreview(preview, card.title);
    preview.hidden = true;
    const loading = element("p", "Открываем открытку…", "wizard-hint");
    const actions = element("div", "", "actions postcard-actions");
    actions.append(button("Скачать JPG", () => downloadPostcard(card.id), "primary"),
        button("Переслать", () => shareOneMessage("cards/" + card.id + "/share")));
    if (card.pack_remaining > 0) {
        actions.append(button("Продолжить пакет · Осталось " + card.pack_remaining, () => {
            navigate("create");
            return openCardPack();
        }, "primary"));
    }
    actions.append(button("Создать песню по сюжету открытки", async () => {
        const {brief} = await request("gifts/" + card.id + "/brief");
        return startSongFromBrief(brief);
    }));
    if (card.can_revise) actions.append(button("Переделать открытку", () => {
        navigate("create");
        return openCardWizard(card);
    }));
    detail.replaceChildren(back, title, loading, preview, actions);
    loadPostcardPreview(card.id, preview, loading);
    return title;
}

document.querySelector("#start-card").addEventListener("click", () => openCardWizard());
document.querySelector("#start-pack").addEventListener("click", openCardPack);
if (bridge?.initData) {
    document.querySelector("#card-entry-actions").hidden = true;
    refreshCardPack();
}
