// Only aggregate results are returned, and only to the bound MAX account.
const statsButton = document.querySelector("#stats-button");
const statsPanel = document.querySelector("#stats-panel");
const numbers = statsPanel.querySelector(".stats-data");
const period = statsPanel.querySelector("select");
const includeSelf = statsPanel.querySelector("input[type=checkbox]");
const enrollment = statsPanel.querySelector("form");
let statsSequence = 0;

async function showReport() {
    const current = ++statsSequence;
    numbers.replaceChildren(element("p", "Обновляем…"));
    try {
        const data = await request("analytics?days=" + period.value + "&include_admin=" + includeSelf.checked);
        if (current !== statsSequence) return;
        numbers.replaceChildren();
        const row = (label, value) => {
            const item = element("div", "", "stats-row");
            item.append(element("span", label), element("strong", String(value)));
            numbers.append(item);
        };
        const pct = n => data.ready ? Math.round(n * 1000 / data.ready) / 10 + "%" : "—";
        row("Открыли приложение", data.visitors);
        row("Начали бесплатный комплект", data.started);
        row("Получили обе части", data.ready);
        row("Нажали «Переслать» после подарка", data.shared);
        row("Вернулись через 30 минут или позже", data.returned);
        row("Выбрали следующий заказ", data.chosen);
        row("Из них после возвращения", data.returning_choices);
        row("Выбрали заказ среди получивших", pct(data.chosen));
        numbers.append(element("h3", "Что выбрали после подарка"));
        for (const [kind, label] of Object.entries({song:"Песня", card:"Открытка", pair:"Комплект", pack:"4 открытки"})) {
            row(label + " · " + giftPrices[kind] + " ₽", data[kind]);
        }
        numbers.append(element("p", "Считаем людей, запустивших генерацию. Один человек может выбрать несколько тарифов. Оплата отключена."));
        numbers.append(element("h3", "Первый вход"));
        row("Из «Открыть» (раньше «Создать подарок»)", data.create_entry);
        row("Из «Моих подарков»", data.gifts_entry);
        row("Другой или неизвестный", data.other_entry);
        if (data.since) numbers.append(element("p", "Начало наблюдений · " + new Date(data.since).toLocaleDateString("ru-RU")));
    } catch (error) {
        if (current === statsSequence) numbers.replaceChildren(element("p", error.message));
    }
}

function openStats() {
    enrollment.hidden = true;
    statsPanel.querySelector(".stats-body").hidden = false;
    if (!statsPanel.open) statsPanel.showModal();
    showReport();
}

statsButton.onclick = openStats;
statsPanel.querySelector(".stats-close").onclick = () => statsPanel.close();
period.onchange = includeSelf.onchange = statsPanel.querySelector(".stats-refresh").onclick = showReport;
enrollment.onsubmit = async event => {
    event.preventDefault();
    const code = enrollment.elements.code;
    try {
        await request("analytics/claim", {method:"POST", body:JSON.stringify({code:code.value.trim()})});
        code.value = "";
        statsButton.hidden = false;
        openStats();
    } catch (error) {
        enrollment.querySelector("p").textContent = error.message;
    }
};

let taps = 0, lastTap = 0;
document.querySelector(".brand").addEventListener("click", event => {
    if (!statsButton.hidden) return;
    if (Date.now() - lastTap > 1800) taps = 0;
    lastTap = Date.now();
    if (++taps < 5) return;
    taps = 0;
    event.preventDefault();
    event.stopPropagation();
    statsPanel.querySelector(".stats-body").hidden = true;
    enrollment.hidden = false;
    statsPanel.showModal();
});

function trackOpen() {
    if (!bridge?.initData) return;
    request("visit", {method:"POST"}).then(data => {
        if (data.admin) statsButton.hidden = false;
    }).catch(() => {}); // A reporting outage must not block creation.
}
let hiddenAt;
document.addEventListener("visibilitychange", () => {
    if (document.hidden) hiddenAt = Date.now();
    else if (hiddenAt && Date.now() - hiddenAt >= 60000) trackOpen();
});
trackOpen();

const browserValue = document.querySelector("#browser-value");
const browserInfo = document.querySelector("#browser-info");
document.querySelector("#browser-code").onclick = async () => {
    try {
        const {code} = await request("../admin/code",{method:"POST"});
        browserValue.hidden = false;
        browserValue.value = code;
        browserValue.select();
        browserInfo.textContent = "Скопируйте код на 5 минут для " + location.origin + "/app/admin/view";
    } catch (error) { browserInfo.textContent = error.message; }
};
statsPanel.addEventListener("close",()=>{
    browserValue.value = "";
    browserValue.hidden = true;
    browserInfo.textContent = "";
});
