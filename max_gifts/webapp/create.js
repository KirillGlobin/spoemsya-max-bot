const songWizard = document.querySelector("#song-wizard");
const startSong = document.querySelector("#start-song");
const creationChoices = document.querySelector("#creation-choices");
let order;
let wizardOpen = false;
let cardMode = false;
let sendingOrder = false;
let orderTimer;
let capture = null;
let voiceDraft = null;
let recordingRequested = false;
let typedStory = "";
let pairedGift = false;
let firstGift = null;
let freshWizard = false;
let giftOrder;
let bundlePhoto = null;
let pairArtChoice = {selected: 0, custom: ""};
let bundleState = null;
let bundlePoll;
let bundleRequest;
let relatedStory = null;
let orderError = "";
let microphoneBlocked = false;

function showWizard(open) {
    wizardOpen = open;
    creationChoices.hidden = open;
    if (open) stopSample();
    else if (bridge?.initData && route().section === "create") refreshCardPack();
    songWizard.hidden = !open;
    if (!open) { giftOrder = null; cancelRecording(); clearVoiceDraft(); }
}

function cancelRecording() {
    recordingRequested = false;
    if (capture) {
        capture.discard = true;
        stopRecording(capture);
    }
}

function stopRecording(session) {
    clearTimeout(session.timer);
    cancelAnimationFrame(session.frame);
    if (session.recorder.state !== "inactive") session.recorder.stop();
    if (session.discard) session.stream.getTracks().forEach(media => media.stop());
}

function control(label, invoke, variant) {
    const b = button(label, invoke, variant);
    if (sendingOrder) b.disabled = true;
    return b;
}

function heading(step, title) {
    const row = element("div", "", "wizard-top");
    const back = control("‹ Создать", () => showWizard(false), "secondary");
    row.append(back);
    if (step) row.append(element("span", step + " из 4", "step-count"));
    songWizard.append(row, element("h2", title, "wizard-title"));
}

function line(text, className = "wizard-hint") {
    const p = element("p", text, className);
    songWizard.append(p);
    return p;
}

const giftOrderDetails = {
    welcomePair: ["Первый комплект в подарок", "Песня в двух исполнениях и открытка по одной истории.",
        "Если что-то не получится, можно повторить недостающую часть комплекта."],
    song: ["Песня", "Два исполнения одной песни в MP3.", "Одна переделка песни."],
    card: ["Открытка", "Одна открытка в JPG.", "Одна переделка открытки."],
    pair: ["Песня и открытка", "Два исполнения песни и одна открытка из вашей истории.", "Одна переделка песни и одна переделка открытки."],
    pairFromPack: ["Песня и открытка из пакета", "Два исполнения песни и одна открытка из вашего остатка.", "Одна переделка песни и одна переделка открытки."],
    pack: ["Пакет из 4 открыток", "Первая открытка создастся сейчас. Остальные можно сделать позже, на любые поводы.", "По одной переделке каждой открытки."],
    packCard: ["Открытка из пакета", "Используется одна открытка из остатка. Если рисунок не получится, остаток сохранится.", "Одна переделка открытки."],
    revision: ["Переделка открытки", "Новая версия сохранится рядом с исходной.", "В DEV можно попробовать переделку без списания."],
};

function openGiftOrder(kind, action, step = "", upgrade = null) {
    giftOrder = {kind, action, step, upgrade};
    renderOrder();
    songWizard.querySelector(".wizard-title")?.focus();
}

function renderGiftOrder() {
    const {kind, action, step, upgrade} = giftOrder;
    const [title, includes, revisions] = giftOrderDetails[kind];
    heading(null, "Проверьте заказ");
    songWizard.querySelector(".wizard-title").tabIndex = -1;
    const edit = () => { giftOrder = null; renderOrder(); };
    songWizard.querySelector(".wizard-top button").replaceWith(control("‹ Изменить", edit, "secondary"));

    const box = element("div", "", "card-photo");
    box.append(element("strong", title), element("p", includes));
    const price = kind === "welcomePair" ? 0 : giftPrices[kind === "pairFromPack" ? "song" : kind];
    if (price !== undefined) box.append(element("p", "Итого: " + price + " ₽", "wizard-title"));
    box.append(element("strong", "Переделки"), element("p", revisions));
    songWizard.append(box);
    if (step) line(step);
    if (upgrade) {
        songWizard.append(control(upgrade.label, upgrade.action, "secondary"));
        if (upgrade.total) line("Вместе — " + upgrade.total + " ₽", "wizard-hint");
    }
    const launch = control(kind === "welcomePair" ? "Создать бесплатно" : "Запустить генерацию", () => {
        giftOrder = null;
        return action();
    }, "primary");
    if (["pair", "pairFromPack", "welcomePair"].includes(kind)) {
        const validate = () => { launch.disabled = sendingOrder || !artIsValid(pairArtChoice); };
        songWizard.append(photoPicker(bundlePhoto, sendingOrder, file => {
            bundlePhoto = file;
            bundleRequest = null;
            renderOrder();
        }), artPicker(pairArtChoice, validate, sendingOrder));
        validate();
    }
    songWizard.append(launch);
}

function previousStep() {
    songWizard.append(control("‹ Назад", () => sendOrder("back"), "secondary"));
}

function iconButton(icon, label, action, className = "") {
    const b = element("button", icon, "voice-icon " + className);
    b.type = "button";
    b.setAttribute("aria-label", label);
    b.title = label;
    b.disabled = sendingOrder;
    b.onclick = action;
    return b;
}

function voiceTime(seconds) {
    return "0:" + String(Math.min(59, Math.floor(seconds || 0))).padStart(2, "0");
}

function clearVoiceDraft() {
    if (voiceDraft) URL.revokeObjectURL(voiceDraft.url);
    voiceDraft = null;
}

function waveBars() {
    const wave = element("span", "", "voice-wave");
    wave.setAttribute("aria-hidden", "true");
    for (let n = 0; n < 17; n++) wave.append(element("i"));
    return wave;
}

function startVoiceMeter(session) {
    const Context = window.AudioContext || window.webkitAudioContext;
    if (Context) {
        try {
            const context = new Context();
            session.audioContext = context;
            session.analyser = context.createAnalyser();
            session.analyser.fftSize = 512;
            context.createMediaStreamSource(session.stream).connect(session.analyser);
            session.levels = new Uint8Array(session.analyser.fftSize);
            context.resume().catch(() => {});
        } catch { /* The timer remains available when the browser has no audio analyser. */ }
    }
    const tick = () => {
        if (capture !== session || session.recorder.state !== "recording") return;
        const clock = songWizard.querySelector(".live-voice-time");
        if (clock) clock.textContent = voiceTime((Date.now() - session.started) / 1000);
        const bars = songWizard.querySelectorAll(".live-voice .voice-wave i");
        if (session.analyser && bars.length) {
            session.analyser.getByteTimeDomainData(session.levels);
            const width = Math.floor(session.levels.length / bars.length);
            for (let i = 0; i < bars.length; i++) {
                let peak = 0;
                for (let j = i * width; j < (i + 1) * width; j++) {
                    peak = Math.max(peak, Math.abs(session.levels[j] - 128));
                }
                bars[i].style.height = Math.min(24, 4 + peak / 2) + "px";
            }
        }
        session.frame = requestAnimationFrame(tick);
    };
    session.frame = requestAnimationFrame(tick);
}

function composerRecording() {
    const row = element("div", "", "voice-message live-voice");
    const dot = element("span", "", "record-dot");
    dot.setAttribute("aria-hidden", "true");
    const timer = element("time", voiceTime((Date.now() - capture.started) / 1000), "live-voice-time");
    row.append(iconButton("×", "Удалить запись", () => {
        cancelRecording();
        renderOrder();
    }), dot, timer, waveBars(),
    iconButton("■", "Остановить и прослушать", () => { if (capture) stopRecording(capture); }, "voice-stop"));
    return row;
}

function composerPreview() {
    const row = element("div", "", "voice-message voice-preview");
    const draft = voiceDraft;
    const player = element("audio");
    player.preload = "metadata";
    player.src = draft.url;
    const listen = iconButton("▶", "Прослушать запись", async () => {
        if (!player.paused) { player.pause(); return; }
        try { await player.play(); }
        catch { orderError = "Предпросмотр недоступен. Попробуйте записать ещё раз."; renderOrder(); }
    }, "voice-play");
    player.addEventListener("play", () => { listen.textContent = "Ⅱ"; listen.setAttribute("aria-label", "Пауза"); });
    for (const event of ["pause", "ended"]) player.addEventListener(event, () => {
        listen.textContent = "▶";
        listen.setAttribute("aria-label", "Прослушать запись");
    });
    const timer = element("time", voiceTime(draft.seconds), "preview-voice-time");
    player.ontimeupdate = () => {
        timer.textContent = voiceTime(player.currentTime || draft.seconds);
    };
    row.append(iconButton("×", "Удалить запись", () => {
        player.pause();
        clearVoiceDraft();
        renderOrder();
    }), listen, waveBars(), timer,
    iconButton("↑", "Отправить голосовое", async () => {
        player.pause();
        const sent = draft.card ? await sendCardVoice(draft) : await sendOrder("story", "", draft.blob, draft.revision);
        if (sent) {
            clearVoiceDraft();
            renderOrder();
        }
    }, "voice-send"), player);
    return row;
}

function storyStep() {
    heading(1, "Расскажите историю");
    line(pairedGift ? "Напишите или надиктуйте одну историю для песни и открытки. Расскажите, кого поздравляем, по какому поводу и что хочется вспомнить или изобразить." :
        "Для кого песня? Добавьте воспоминание, повод или шутку. Например: «Другу на день рождения. Летом мы встречали рассвет у маяка».");
    const form = element("form", "", "wizard-form");
    const label = element("label", "Ваша история");
    label.htmlFor = "gift-story";
    const input = element("textarea");
    input.id = "gift-story";
    input.rows = 4;
    input.minLength = 3;
    input.maxLength = pairedGift ? 1500 : 1800;
    input.placeholder = "Кого поздравляем и что хочется вспомнить?";
    input.required = true;
    input.value = typedStory || order.history || "";
    input.addEventListener("input", () => { typedStory = input.value; });
    const submit = element("button", "Дальше", "button primary");
    submit.type = "submit";
    submit.disabled = sendingOrder || recordingRequested || Boolean(capture || voiceDraft);
    const toolbar = element("div", "", "story-toolbar");
    toolbar.append(submit);
    const canRecord = order.voice && navigator.mediaDevices?.getUserMedia && window.MediaRecorder;
    if (canRecord && !capture && !voiceDraft) {
        const mic = iconButton("🎙", "Записать голосовое", recordStory, "voice-mic");
        mic.append(element("span", "Записать голосовое", "voice-mic-label"));
        mic.disabled ||= recordingRequested;
        toolbar.append(mic);
    }
    form.append(label, input, toolbar);
    form.onsubmit = event => {
        event.preventDefault();
        typedStory = input.value;
        sendOrder("story", input.value);
    };
    songWizard.append(form);
    if (capture) songWizard.append(composerRecording());
    else if (voiceDraft) songWizard.append(composerPreview());
    else if (recordingRequested) line("Открываем микрофон…");
    else if (!canRecord) line("В этом клиенте доступен текстовый ввод.");
    if (microphoneBlocked && bridge.PermissionsManager?.openMaxSettings) {
        songWizard.append(control("Настройки микрофона в MAX", openMicrophoneSettings, "secondary"));
    }
}

function moodStep() {
    heading(2, "Выберите настроение");
    const controls = element("div", "", "mood-grid");
    for (const [value, label] of Object.entries(order.moods)) {
        const b = control(label, () => sendOrder("mood", value), order.mood === value ? "primary" : "secondary");
        controls.append(b);
    }
    songWizard.append(controls);
    previousStep();
}

function genreStep() {
    heading(3, "Выберите жанр");
    line("Настроение: " + order.moodLabel);
    const form = element("form", "", "wizard-form");
    const label = element("label", "Жанр песни");
    label.htmlFor = "gift-genre";
    const select = element("select");
    select.id = "gift-genre";
    const initial = element("option", "Выберите жанр");
    initial.value = "";
    initial.disabled = true;
    initial.selected = true;
    select.required = true;
    select.append(initial);
    for (const [title, options] of [["Основные жанры", order.genres], ["Другие жанры", order.moreGenres]]) {
        const group = element("optgroup");
        group.label = title;
        for (const [value, text] of Object.entries(options)) {
            const option = element("option", text);
            option.value = value;
            if (value === order.genre) option.selected = true;
            group.append(option);
        }
        select.append(group);
    }
    const submit = element("button", "Продолжить", "button primary");
    submit.type = "submit";
    submit.disabled = sendingOrder;
    form.append(label, select, submit);
    form.onsubmit = event => { event.preventDefault(); sendOrder("genre", select.value); };
    songWizard.append(form);
    previousStep();
}

function reviewStep() {
    heading(4, "Готовы записать песню?");
    line([order.moodLabel, order.genreLabel].filter(Boolean).join(" · "));
    line(order.history, "wizard-story");
    line("Оба исполнения сохранятся в «Моих подарках». Обычно запись занимает 2–4 минуты.");
    songWizard.append(control("К заказу", reviewSongOrder, "primary"));
    if (!order.hasLyrics) previousStep();
}

function reviewSongOrder() {
    const pack = cardPack;
    if (!cardsAvailable && !pairedGift) {
        openGiftOrder("song", () => sendOrder("generate"));
    } else if (pairedGift && firstGift?.available) {
        openGiftOrder("welcomePair", () => startBundle(null, true),
            "Один раз на аккаунт MAX." + (pack ? " Остаток открыток в пакете сохранится." : ""));
    } else if (pairedGift) {
        openGiftOrder(pack ? "pairFromPack" : "pair", () => startBundle(pack?.id ?? null),
            pack ? "Одна открытка спишется из пакета, когда будет готова." :
                "Песню и открытку подготовим одновременно.");
    } else {
        openGiftOrder("song", () => sendOrder("generate"), "", {
            label: firstGift?.available ? "Получить песню и открытку бесплатно" :
                pack ? "Использовать открытку из пакета" :
                    "Добавить открытку · +" + (giftPrices.pair - giftPrices.song) + " ₽",
            total: firstGift?.available || pack ? null : giftPrices.pair,
            action: () => { pairedGift = true; reviewSongOrder(); },
        });
    }
}

function receiveBundle(state) {
    bundleState = state;
    if (state.welcome) firstGift = state.song && state.card ? null : {pending: state.id};
    showCardPack(state.pack);
}

async function startBundle(pack, welcome = false) {
    if (sendingOrder) return;
    bundleRequest ||= crypto.randomUUID();
    sendingOrder = true;
    orderError = "";
    renderOrder();
    try {
        receiveBundle(await request("bundles", {method: "POST", body: JSON.stringify({
            request: bundleRequest, revision: order.revision,
            description: order.history.trim().slice(0, 1500),
            photo: bundlePhoto ? await readCardPhoto(bundlePhoto) : null, pack,
            art_style: artInstruction(pairArtChoice), welcome,
        })}));
        bundlePhoto = null;
        pollBundle();
    } catch (error) {
        orderError = error.message;
        try {
            [order] = await Promise.all([request("create"), refreshCardPack()]);
            if (order.bundle) {
                receiveBundle(await request("bundles/" + order.bundle));
                pollBundle();
            }
        } catch { /* The same confirmation can be retried with the same request ID. */ }
    } finally { sendingOrder = false; renderOrder(); }
}

function pollBundle() {
    clearTimeout(bundlePoll);
    if (!bundleState || (bundleState.song && bundleState.card)) return;
    if (bundleState.song_status !== "working" && ["ready", "failed"].includes(bundleState.card_status)) return;
    const id = bundleState.id;
    bundlePoll = setTimeout(async () => {
        try {
            const updated = await request("bundles/" + id);
            if (bundleState?.id !== id) return;
            receiveBundle(updated);
        } catch { /* Resume on the next poll. */ }
        if (wizardOpen && !cardMode && route().section === "create") {
            if (bundleState?.song && bundleState.card) {
                showCardLibrary(bundleState.song, "bundles");
                return;
            }
            renderOrder();
        } else if (bundleState?.song && bundleState.card && route().section === "gifts") loadCatalog();
        pollBundle();
    }, 4200);
}

function bundleProgressRow(icon, title, caption, status, step) {
    const row = element("div", "", "bundle-progress-row");
    const symbol = element("span", status === "ready" ? "✓" : icon, "bundle-progress-icon");
    symbol.setAttribute("aria-hidden", "true");
    const text = element("div", "", "bundle-progress-copy");
    const bar = element("div", "", "bundle-progress-track");
    bar.dataset.status = status;
    bar.dataset.step = step;
    bar.setAttribute("aria-hidden", "true");
    bar.append(element("span"));
    text.append(element("strong", title), element("small", caption), bar);
    row.append(symbol, text);
    return row;
}

// Use the existing status refreshes for the copy, without extra timers or network calls.
let waitMoment;
const waitPhrases = {
    song: [
        "🎼 Ищу ритм для вашей истории",
        "🎙️ У одной песни будет два разных исполнения. Какое вам понравится больше?",
        "🪶 Больше всего в песнях я люблю мелочи, которые понятны только своим.",
        "🎧 Попробуйте послушать обе версии в наушниках. У каждой своё настроение.",
        "💌 Можно отправить песню с короткой фразой: «Угадаешь, какой момент я вспомнил?»",
        "🎵 А можно включить её за праздничным столом и посмотреть, кто первым узнает историю.",
    ],
    card: [
        "🎨 Подбираю краски для вашей истории",
        "🪶 Штрих за штрихом ваша задумка обретает форму.",
        "✨ Добавляю настроения. А блёстки оставлю для тех, кто их любит.",
        "💌 К открытке можно приписать в чате пару слов от себя.",
        "🌷 Люблю, когда в открытке есть деталь, которую узнает только один человек.",
        "🖼️ Если захочется что-то поменять, первая версия останется у вас.",
    ],
    pair: [
        "🎁 Одна история, два сюрприза. Интересно, что будет готово первым?",
        "💌 Можно сначала показать открытку, а потом включить песню.",
        "🎶 Или начните с песни. Пусть близкий человек угадает, кому она посвящена.",
        "🪶 Самые личные подарки часто начинаются со слов «А помнишь…».",
        "🎧 Будет два исполнения. Можно выбрать любимое или подарить оба.",
        "🎨 Открытку и музыку можно переслать вместе из чата.",
    ],
};

function waitingMessage(kind, id) {
    const key = kind + ":" + id;
    if (waitMoment?.key !== key) waitMoment = {key, since: Date.now()};
    const lines = waitPhrases[kind];
    const index = Math.floor((Date.now() - waitMoment.since) / 15000) % lines.length;
    return element("p", lines[index], "waiting-message");
}

function showBundleProgress() {
    const complete = Boolean(bundleState.song && bundleState.card);
    heading(null, complete ? "Комплект готов" : "Готовим ваш комплект");
    const box = element("div", "", "bundle-progress");
    box.setAttribute("role", "status");
    const song = {
        lyrics: ["Добавляем ваши тёплые детали в текст", 1],
        record: ["Записываем два исполнения", 2],
        files: ["Проверяем и готовим записи", 3],
    };
    const [songCopy, songStep] = song[bundleState.song_step] || song.lyrics;
    const cardCopy = {
        ready: ["Рисунок готов", 4],
        queued: ["Собираем детали из вашей истории", 1],
        sending: ["Готовим материалы для рисунка", 1],
        polling: ["Рисуем открытку", 2],
        failed: ["Картинку можно попробовать ещё раз", 0],
        unknown: ["Проверяем, началось ли рисование. Если за две минуты подтверждение не придёт, можно будет повторить попытку.", 0],
    };
    const [cardText, cardStep] = cardCopy[bundleState.card_status] || cardCopy.queued;
    box.append(
        bundleProgressRow("♫", "Песня", bundleState.song ? "Готовы два исполнения" :
            bundleState.song_status === "failed" ? "Запись можно попробовать ещё раз" : songCopy,
            bundleState.song_status, bundleState.song ? 4 : songStep),
        bundleProgressRow("🎨", "Открытка", cardText,
            ["queued", "sending", "polling"].includes(bundleState.card_status) ? "working" : bundleState.card_status,
            cardStep),
    );
    songWizard.append(box);
    if (!complete && (bundleState.song_status === "working" || ["queued", "sending", "polling"].includes(bundleState.card_status))) {
        songWizard.append(waitingMessage(bundleState.song ? "card" : bundleState.card ? "song" : "pair", bundleState.id));
        line("Обычно весь комплект готов за 2–4 минуты. Результат появится в «Моих подарках».");
    }
    if (orderError) line(orderError, "wizard-error");
    if (bundleState.song && bundleState.card) {
        songWizard.append(control("Открыть комплект", () => showCardLibrary(bundleState.song, "bundles"), "primary"));
        songWizard.append(control("Создать новый подарок", () => {
            bundleState = null; bundleRequest = null; pairedGift = false;
            return sendOrder("start");
        }, "secondary"));
        return;
    }
    if (bundleState.song_status === "failed") {
        songWizard.append(control("Повторить запись песни", async () => {
            order = await request("create");
            if (order.bundle !== bundleState.id || !["approved", "review"].includes(order.stage)) {
                line("Черновик этой песни недоступен. Готовые файлы сохранены.", "wizard-error");
                return;
            }
            if (await sendOrder("generate")) {
                receiveBundle(await request("bundles/" + bundleState.id));
                pollBundle();
                renderOrder();
            }
        }, "secondary"));
    }
    if (bundleState.card_status === "failed") {
        const picker = bundleState.had_photo ? element("input") : null;
        if (picker) {
            picker.type = "file";
            picker.accept = "image/*,.heic,.heif,.avif";
            picker.setAttribute("aria-label", "Добавить фото заново");
            line("Прикрепите фото заново, чтобы повторить открытку.");
            songWizard.append(picker);
        }
        songWizard.append(control("Повторить открытку", async () => {
            const file = picker?.files[0];
            if (picker && !file) { line("Сначала выберите фото.", "wizard-error"); return; }
            if (file?.size > 18_000_000) { line("Выберите фото до 18 МБ.", "wizard-error"); return; }
            receiveBundle(await request("bundles/" + bundleState.id + "/retry-card", {
                method: "POST", body: JSON.stringify({photo: file ? await readCardPhoto(file) : null}),
            }));
            pollBundle();
            renderOrder();
        }, "secondary"));
    }
    if (bundleState.song || bundleState.card) {
        songWizard.append(control("Открыть готовую часть", () =>
            showCardLibrary(bundleState.song || bundleState.card, bundleState.song ? "songs" : "cards"), "secondary"));
    }
}

async function startSongFromBrief(brief, art = null) {
    navigate("create");
    pairedGift = Boolean(art);
    bundlePhoto = art?.photo ?? null;
    pairArtChoice = art?.style || newArtChoice();
    relatedStory = brief.trim().slice(0, 1500);
    if (!await openWizard(true)) return;
    if (order.stage === "story" && !order.history) {
        typedStory = relatedStory;
        relatedStory = null;
        renderOrder();
    } else if (order.stage !== "waiting") {
        songWizard.replaceChildren();
        heading(null, "Начать новую песню?");
        line("Текущий черновик будет заменён. Готовые подарки сохранятся.");
        songWizard.append(control("Начать с этой истории", async () => {
            const seed = relatedStory;
            if (await sendOrder("reset")) {
                typedStory = seed;
                relatedStory = null;
                renderOrder();
            }
        }, "primary"), control("Отмена", () => {
            relatedStory = null; pairedGift = false; bundlePhoto = null; renderOrder();
        }, "secondary"));
    }
}

function waitingStep() {
    const steps = {
        voice: ["Принимаем вашу историю", "После голосового сразу предложим выбрать настроение.", "🎤"],
        1: ["Пишем слова", "Собираем тепло из вашей истории в куплеты и припев.", "✍️"],
        2: ["Записываем песню", "Подбираем звучание и готовим два исполнения.", "🎙️"],
        3: ["Готовим файлы", "Подготавливаем обе записи для прослушивания.", "🎧"],
    };
    const step = typeof order.progress === "number" ? order.progress : 0;
    const [title, copy, icon] = steps[order.progress] || steps[1];
    heading(null, title);
    const sticker = element("span", icon, "stage-sticker stage-" + step);
    sticker.setAttribute("aria-hidden", "true");
    songWizard.insertBefore(sticker, songWizard.querySelector(".wizard-title"));
    if (step) {
        const progress = element("div", "", "stage-progress");
        progress.setAttribute("role", "progressbar");
        progress.setAttribute("aria-label", "Этап записи песни");
        progress.setAttribute("aria-valuemin", "0");
        progress.setAttribute("aria-valuemax", "3");
        progress.setAttribute("aria-valuenow", step);
        progress.setAttribute("aria-valuetext", step + " из 3. " + title);
        for (const n of [1, 2, 3]) {
            progress.append(element("span", "", "phase phase-" + n + (n <= step ? " filled" : "")));
        }
        songWizard.append(progress);
    }
    line(copy);
    if (order.progress !== "voice") {
        songWizard.append(waitingMessage("song", order.revision));
        line("Обычно весь процесс занимает 2–4 минуты.");
    }
}

function renderOrder() {
    if (!wizardOpen) return;
    songWizard.replaceChildren();
    if (giftOrder) return renderGiftOrder();
    if (cardMode) return renderCardWizard();
    if (bundleState) return showBundleProgress();
    if (!bridge?.initData) {
        heading(null, "Откройте создание в MAX");
        line("В чате со «Споёмся» нажмите «Открыть».");
        songWizard.append(control("Перейти в MAX", chat, "primary"));
        return;
    }
    if (!order) {
        heading(null, orderError ? "Создание не загрузилось" : "Открываем черновик…");
        if (orderError) {
            line(orderError, "wizard-error");
            songWizard.append(control("Повторить", () => openWizard(freshWizard), "primary"));
        }
        return;
    }
    if (order.note) line(order.note, "wizard-error");
    if (orderError) line(orderError, "wizard-error");
    const steps = {story: storyStep, mood: moodStep, style: genreStep, review: reviewStep, approved: reviewStep,
        waiting: waitingStep};
    if (steps[order.stage]) {
        steps[order.stage]();
    } else if (order.stage === "checkout") {
        heading(null, "🎉 Песня готова");
        line("Оба исполнения уже в «Моих подарках».");
        songWizard.append(control("Послушать", () => { catalog = null; navigate("gifts", order.gift); }, "primary"),
            control("Создать ещё песню", () => { typedStory = ""; return sendOrder("start"); }, "secondary"));
        if (order.history) songWizard.append(control(cardPack ? "Создать открытку из пакета" :
            "Создать открытку по истории песни",
            () => openCardWizard(null, order.history), "secondary"));
    } else if (order.stage === "other") {
        heading(null, "Есть старый черновик");
        line("Начните новый черновик здесь. Готовые подарки останутся в «Моих подарках».");
        songWizard.append(control("Начать заново…", confirmReset, "primary"));
    } else {
        heading(null, "Персональная песня");
        songWizard.append(control("Начать", () => sendOrder("start"), "primary"));
    }

}

function confirmReset() {
    songWizard.replaceChildren();
    heading(null, "Заменить черновик?");
    line("Сохранённые в подарках песни останутся доступны.");
    songWizard.append(control("Заменить черновик", () => { typedStory = ""; return sendOrder("reset"); }, "primary"),
        control("Отмена", renderOrder, "secondary"));
}

function syncOrderPoll() {
    clearTimeout(orderTimer);
    if (order?.stage === "waiting" && !document.hidden) {
        orderTimer = setTimeout(async () => {
            try {
                const before = order.stage;
                order = await request("create");
                orderError = "";
                if (before === "waiting" && order.stage === "checkout") {
                    catalog = null;
                    if (route().section === "gifts") render();
                }
            } catch (error) {
                orderError = error.message || "Не получается проверить статус.";
            }
            renderOrder();
            syncOrderPoll();
        }, order.progress === "voice" ? 2200 : 5500);
    }
}

async function openWizard(fresh = false) {
    freshWizard = fresh;
    giftOrder = null;
    if (fresh) { bundleState = null; bundleRequest = null; order = null; }
    cardMode = false;
    showWizard(true);
    orderError = "";
    renderOrder();
    if (!bridge?.initData) return;
    try {
        const [draft, offers] = await Promise.all([request("create"), refreshCardPack()]);
        if (pairedGift && offers?.enabled === false) {
            order = null;
            orderError = "Сейчас создание комплектов недоступно. Попробуйте позже.";
            return false;
        }
        if (!offers) {
            order = null;
            orderError = "Не удалось проверить бесплатный комплект и остаток открыток.";
            return false;
        }
        order = draft;
        if (pairedGift && firstGift?.pending) {
            receiveBundle(await request("bundles/" + firstGift.pending));
            pollBundle();
            return true;
        }
        if (order.bundle) {
            const previous = await request("bundles/" + order.bundle).catch(error => {
                if (fresh && order.stage === "checkout") return null;
                throw error;
            });
            if (previous && (!fresh || !previous.song || !previous.card)) {
                receiveBundle(previous);
                pollBundle();
                return true;
            }
        }
        if (order.stage === "home" || (fresh && order.stage === "checkout")) await sendOrder("start");
    } catch (error) {
        orderError = error.message;
        return false;
    } finally {
        renderOrder();
        syncOrderPoll();
    }
    return true;
}

async function sendOrder(action, value = "", blob = null, recordingRevision = null) {
    if (sendingOrder || !order) return;
    sendingOrder = true;
    orderError = "";
    renderOrder();
    try {
        if (blob) {
            order = await request("create/voice?revision=" + recordingRevision, {
                method: "POST", headers: {"Content-Type": blob.type}, body: blob,
            });
        } else {
            order = await request("create", {
                method: "POST", body: JSON.stringify({revision: order.revision, action, value}),
            });
        }
        if (order.stage !== "story") typedStory = "";
        if (action === "genre" && order.stage === "review") reviewSongOrder();
        if (action === "start" || action === "reset") { bundleRequest = null; bundleState = null; }
        return true;
    } catch (error) {
        orderError = error.message;
        try { order = await request("create"); } catch { /* Keep the retry visible. */ }
        return false;
    } finally {
        sendingOrder = false;
        renderOrder();
        syncOrderPoll();
    }
}

function rememberWizard() {
    try { sessionStorage.setItem("resume-song-wizard", "1"); }
    catch { /* Microphone permission must work without third-party storage. */ }
}

function takeWizardResume() {
    try {
        const resume = sessionStorage.getItem("resume-song-wizard");
        sessionStorage.removeItem("resume-song-wizard");
        return resume;
    } catch { return false; }
}

function micAllowedByFrame() {
    const policy = document.permissionsPolicy || document.featurePolicy;
    return policy?.allowsFeature?.("microphone") !== false;
}

async function openMicrophoneSettings() {
    const permissions = bridge.PermissionsManager;
    try {
        if (!permissions.isInited) await permissions.init();
        rememberWizard();
        await permissions.openMaxSettings();
    } catch {
        orderError = "Откройте меню мини-приложения ⋯ и проверьте доступ к микрофону.";
    }
    renderOrder();
}

async function microphoneStream() {
    const permissions = bridge.PermissionsManager;
    // The host can block the iframe even when the browser trusts web.max.ru.
    if (micAllowedByFrame()) {
        try {
            return await navigator.mediaDevices.getUserMedia({audio: true, video: false});
        } catch (error) {
            if (error.name !== "NotAllowedError" || !permissions?.requestAccess) throw error;
        }
    }
    if (permissions?.init && permissions.requestAccess) {
        if (!permissions.isInited) await permissions.init();
        rememberWizard();
        await permissions.requestAccess({
            permissions: [{mic: true}],
            reason: "Записать историю для персональной песни",
        });
    }
    if (!micAllowedByFrame()) throw new DOMException("MAX blocked the iframe microphone", "NotAllowedError");
    return navigator.mediaDevices.getUserMedia({audio: true, video: false});
}

async function recordStory() {
    if (recordingRequested || capture || voiceDraft) return;
    recordingRequested = true;
    const isCard = cardMode;
    const revision = isCard ? cardDraft.revision : order.revision;
    renderOrder();
    let stream;
    try {
        orderError = "";
        microphoneBlocked = false;
        stream = await microphoneStream();
        if (!recordingRequested || !wizardOpen || route().section !== "create") {
            stream.getTracks().forEach(media => media.stop());
            return;
        }
        const formats = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"];
        const type = formats.find(mime => MediaRecorder.isTypeSupported?.(mime));
        const recorder = new MediaRecorder(stream, type ? {mimeType: type} : {});
        const session = {recorder, stream, discard: false, started: Date.now()};
        capture = session;
        const chunks = [];
        let size = 0;
        recorder.ondataavailable = event => {
            size += event.data.size;
            if (size > 4_000_000) {
                session.discard = true;
                stopRecording(session);
                orderError = "Запись получилась слишком большой. Попробуйте короче.";
                return;
            }
            if (event.data.size) chunks.push(event.data);
        };
        recorder.onerror = () => {
            session.discard = true;
            stopRecording(session);
            orderError = "Микрофон прервал запись. Попробуйте ещё раз или напишите историю.";
        };
        recorder.onstop = () => {
            clearTimeout(session.timer);
            cancelAnimationFrame(session.frame);
            session.audioContext?.close().catch(() => {});
            stream.getTracks().forEach(media => media.stop());
            if (capture === session) capture = null;
            recordingRequested = false;
            if (session.discard) { renderOrder(); return; }
            const audioBlob = new Blob(chunks, {type: recorder.mimeType || chunks[0]?.type || type});
            if (audioBlob.size) {
                clearVoiceDraft();
                voiceDraft = {blob: audioBlob, url: URL.createObjectURL(audioBlob), revision, card: isCard,
                    seconds: (Date.now() - session.started) / 1000};
            } else {
                orderError = "Запись пустая. Попробуйте ещё раз.";
            }
            renderOrder();
        };
        recorder.start(500);
        startVoiceMeter(session);
        session.timer = setTimeout(() => stopRecording(session), 29_000);
    } catch (error) {
        stream?.getTracks().forEach(media => media.stop());
        capture = null;
        microphoneBlocked = true;
        if (error.name === "NotFoundError") {
            orderError = "Устройство не нашло микрофон. Подключите микрофон или напишите историю.";
        } else if (error.name === "NotReadableError") {
            orderError = "Микрофон не отвечает. Проверьте, не занят ли он другим приложением.";
        } else if (!micAllowedByFrame()) {
            orderError = "MAX Web ещё не разрешил микрофон для «Споёмся». Откройте настройки мини-приложения и дайте доступ.";
        } else {
            orderError = "Запись не началась. Проверьте доступ к микрофону для MAX или напишите историю.";
        }
    } finally {
        recordingRequested = false;
        renderOrder();
    }
}

startSong.addEventListener("click", () => { pairedGift = false; bundlePhoto = null; pairArtChoice = newArtChoice(); openWizard(true); });
document.querySelector("#start-pair").addEventListener("click", () => { pairedGift = true; bundlePhoto = null; pairArtChoice = newArtChoice(); openWizard(true); });
if (route().section === "create" && takeWizardResume()) {
    openWizard();
}
document.addEventListener("visibilitychange", syncOrderPoll);
window.addEventListener("pagehide", () => { cancelRecording(); clearVoiceDraft(); });
window.addEventListener("spoemsya:route", event => {
    if (event.detail !== "create") { giftOrder = null; cancelRecording(); }
    if (wizardOpen && event.detail === "create") renderOrder();
});
