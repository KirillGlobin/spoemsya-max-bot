async function openSharedGift() {
    const status = document.querySelector("#bundle-status");
    try {
        const token = location.hash.slice(1);
        if (!/^[\da-f-]{36}$/i.test(token)) throw new Error();
        const response = await fetch("/app/api/podarok", {method:"POST", cache:"no-store",
            headers: {"Content-Type":"application/json"}, body: JSON.stringify({token})});
        if (!response.ok) throw new Error();
        const gift = await response.json();
        document.querySelector("#bundle-title").textContent = gift.title;
        document.querySelector("#bundle-image").src = gift.card.view;
        document.querySelector("#bundle-image-download").href = gift.card.download;
        const tracks = document.querySelector("#bundle-tracks");
        gift.tracks.forEach((track, i) => {
            const item = document.createElement("section");
            item.className = "version";
            const title = document.createElement("h2");
            title.textContent = "Исполнение " + (i + 1);
            const player = document.createElement("audio");
            player.controls = true;
            player.preload = "none";
            player.src = track.view;
            const download = document.createElement("a");
            download.className = "button secondary";
            download.textContent = "Скачать MP3";
            download.href = track.download;
            item.append(title, player, download);
            tracks.append(item);
        });
        document.querySelector("#bundle-media").hidden = false;
        status.hidden = true;
    } catch {
        status.textContent = "Не удалось открыть комплект. Проверьте ссылку или попросите отправителя переслать её ещё раз.";
    }
}

openSharedGift();
