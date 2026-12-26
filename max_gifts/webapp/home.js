let recentRequest = 0;
async function recentGift(show) {
    const current = ++recentRequest;
    const box = document.querySelector("#recent-gift");
    box.hidden = true;
    if (!show || wizardOpen || route().section !== "create") return;
    try {
        const {songs, cards} = await request("songs");
        if (current !== recentRequest) return;
        const latest = cards[0];
        const song = latest && latest.id > (songs[0]?.id ?? 0) ? songs.find(item => item.card === latest.id) : songs[0];
        const useSong = song && (!latest || song.card === latest.id || song.id > latest.id);
        const gift = useSong ? song : latest;
        if (!gift) return;
        const row = box.querySelector(".saved");
        row.querySelector("b").textContent = gift.title;
        row.querySelector("small").textContent = useSong ? (song.card ? "Песня и открытка" : "Песня") : "Открытка";
        row.onclick = () => { catalog = null; navigate("gifts", gift.id); };
        const icon = row.querySelector("i");
        icon.textContent = useSong ? "♫" : "✉";
        box.hidden = false;
        const id = useSong ? song.card : gift.id;
        if (id) {
            const file = await request("cards/" + id + "/file");
            const image = new Image();
            image.alt = "";
            image.onload = () => { if (current === recentRequest) icon.replaceChildren(image); };
            image.src = file.preview;
        }
    } catch { /* The library remains available if the thumbnail or list cannot load. */ }
}

function renderHome(pack, welcome, enabled) {
    const free = enabled && welcome?.available;
    const pending = enabled && welcome?.pending;
    const get = selector => creationChoices.querySelector(selector);
    get(".banner").hidden = !enabled;
    get("#card-entry-actions").hidden = !enabled;
    get("#other-heading").textContent = enabled ? "Создать отдельно" : "Создать песню";
    get("#pair-name").textContent = free ? "Первая песня\nи открытка" : pending ? "Ваш первый комплект" : "Песня\nи открытка";
    get("#pair-price").textContent = free ? "бесплатно" : pending ? "в подарок" :
        "за " + (pack ? giftPrices.song : giftPrices.pair) + " ₽";
    get("#pair-offer").textContent = free ? "Расскажите историю текстом или голосом. Получите два исполнения песни и открытку." :
        pending ? "Вы уже начали бесплатный комплект. Здесь можно проверить, что готово." :
        pack ? "Два исполнения песни за " + giftPrices.song + " ₽. Открытку возьмём из вашего пакета." :
        "По одной истории сделаем открытку и запишем песню в двух исполнениях.";
    get("#start-pair").textContent = free ? "Создать бесплатно" : pending ? "Продолжить комплект" : "Создать комплект";
    get("#start-card").hidden = Boolean(pack);
    get("#start-pack b").textContent = pack ? "Открытка из пакета" : "4 открытки";
    get("#start-pack small").textContent = pack ? "Осталось " + pack.remaining + " из " + packSize : "Создавайте по одной";
    get("#start-pack em").textContent = pack ? "›" : giftPrices.pack + " ₽ ›";
    get("#examples").hidden = !free;
    recentGift(!free);
}

const stopSample = (() => {
const mainPlayer = document.querySelector("#audio");
const modal = document.querySelector("#samples");
const audio = new Audio();
let playing = -1;
const sampleAudioAvailable = false; // Enable only after adding your own licensed example clips.
const songs = [
    {
        title: "Алексей, тебе точно пятьдесят?",
        style: "Юбилей · Поп-рок",
        seconds: 27,
        story: "Алексею полтинник. В пятницу за чаем он учил нас отдыхать, а в субботу в шесть утра поднял всех на сплав. Спойте от друзей бодрый рок. Мы дарим ему выходной с одним условием — пусть проведёт его без нас!"
    },
    {
        title: "Ещё одну остановку",
        style: "Серебряная свадьба · Диско 90-х",
        seconds: 31,
        story: "На первом свидании мы пропустили три автобуса, так не хотелось прощаться. Сегодня у нас серебряная свадьба. Хочу снова уехать с мужем за город и проехать мимо дома. Пусть поёт женщина под музыку девяностых, чтобы мы могли потанцевать."
    },
    {
        title: "Пап, я за рулём",
        style: "Папе от дочки · Акустическая баллада",
        seconds: 35,
        story: "Папа учил меня кататься на велосипеде. Я всё кричала «Только не отпускай!», а он уже стоял у ворот. Теперь я забираю его со смены, и он спокойно засыпает рядом. Хочу спеть ему об этом под гитару."
    }
];
const postcards = [
    ["Путешествие в юбилей", "На юбилей хочу подарить путешествие. Пусть из старого семейного альбома прямо к нам выезжает синий паровоз с вагонами роз и подарков. Сделайте всё из бумаги, как в книжке с объёмными картинками. В небе напишите «С юбилеем!»."],
    ["Маме на дачу", "Мама всё лето на грядках. Покажите ей, как правильно отдыхать. Пусть наш серый кот развалится в гамаке между яблонями, а рядом будет чашка чая. Всё из шерсти, даже кот. Сверху напишите «Мама, отдыхай!»"],
    ["Годовщина у книжного", "Нарисуйте нашу первую встречу как иллюстрацию из французской книги. Вечер, дождь, в витрине книжного горит свет. Мы вдвоём под жёлтым зонтом. Золотыми буквами сверху — «10 лет вместе»."],
    ["Новый год в стиле ретро", "Как на открытках из детства. Белочка в красном шарфе мчится с горки, а за ней целый мешок мандаринов. Пусть снег блестит, а над ёлками красным от руки написано «С Новым годом!»"]
];

function song(index) {
    const {title, style, story, seconds} = songs[index];
    return `<div class="example"><p>«${story}»</p>
        <button class="song" data-song="${index}"><span class="play">▶</span>
        <span><b>${title}</b><small>${style}</small></span><time>0:${seconds}</time><i class="played"></i></button></div>`;
}

function card(index) {
    return `<button class="print" data-card="${index}" aria-label="${postcards[index][0]}">
        <img loading="lazy" alt="" src="/app/story${index}.webp?v=2"></button>`;
}

function gallery() {
    return '<div class="cards">' + postcards.map((_, i) => card(i)).join("") + '</div>';
}

document.querySelector("#examples").innerHTML = `
    ${sampleAudioAvailable ? `<div class="head"><h2>Из истории в песню</h2><button class="more" data-more>Ещё песни ›</button></div>${song(0)}` : ""}
    <div class="head"><h2>Открытки по описанию</h2></div>
    ${gallery()}`;
function sync() {
    creationChoices.querySelectorAll("[data-song]").forEach(button => {
        const index = Number(button.dataset.song);
        const active = index === playing;
        const seconds = songs[index].seconds;
        const elapsed = active ? Math.min(seconds, audio.currentTime) : 0;
        const remaining = seconds - Math.floor(elapsed);
        button.querySelector(".play").textContent = active && !audio.paused ? "Ⅱ" : "▶";
        button.querySelector(".played").style.width = 100 * elapsed / seconds + "%";
        button.querySelector("time").textContent = "0:" + String(remaining).padStart(2, "0");
    });
}
function show(title,contents){
 modal.querySelector('h2').textContent=title;
 modal.querySelector('.contents').innerHTML=contents;
 if(!modal.open)modal.showModal();modal.scrollTop=0;sync();
}
creationChoices.addEventListener('click',async e=>{
 const b=e.target.closest('button');if(!b)return;
 if(b.classList.contains('close'))modal.close();
 if (b.hasAttribute("data-more")) {
     show("Примеры песен", songs.map((_, i) => song(i)).join("") +
         '<h2>Открытки по описанию</h2>' + gallery());
 }
 if (b.hasAttribute("data-card")) {
     const index = Number(b.dataset.card);
     const [title, description] = postcards[index];
     show(title, `<img class="full-card" alt="${title}" src="/app/story${index}.webp?v=2">
         <p>«${description}»</p><div class="head"><button class="more" data-more>Все примеры</button>
         <button class="more" data-card="${(index + 1) % postcards.length}">Следующая ›</button></div>`);
 }
 if(b.hasAttribute('data-song') && sampleAudioAvailable){
 const i=+b.dataset.song;
 if(i!==playing){playing=i;audio.src='/app/example'+i+'.mp3?v=3'}else if(!audio.paused){audio.pause();return}
 try{mainPlayer.pause();await audio.play()}catch{show('Музыка','Не удалось воспроизвести пример. Попробуйте ещё раз.')}
 }
});
audio.addEventListener('ended',()=>{playing=-1;sync()});
['play','pause','timeupdate'].forEach(event=>audio.addEventListener(event,sync));

const stop = () => audio.pause();
mainPlayer.addEventListener("play", stop);
modal.addEventListener("close", stop);
window.addEventListener("spoemsya:route", e => {
    if (e.detail !== "create") { stop(); modal.close(); }
    else if (!wizardOpen && bridge?.initData) refreshCardPack();
});
return stop;
})();
