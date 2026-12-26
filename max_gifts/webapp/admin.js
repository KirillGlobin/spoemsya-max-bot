const $=id=>document.getElementById(id);
const esc=value=>String(value??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const labels={song:'Песня',card:'Открытка',pack:'4 открытки',pair:'Комплект',share:'Пересылка',create:'Создать',gifts:'Мои подарки',other:'Другой вход',lyrics:'Текст',speech:'Голос'};
const rub=v=>v.toLocaleString('ru-RU',{maximumFractionDigits:2})+' ₽';
const pct=(n,total)=>total?Math.round(n/total*1000)/10+'%':'—';
const sum=(list,fn)=>list.reduce((v,x)=>v+fn(x),0);
const date=t=>t?new Date(t).toLocaleString('ru-RU',{timeZone:'Europe/Moscow',dateStyle:'short',timeStyle:'short'}):'—';
const table=(heads,rows)=>rows.length?'<div class="scroll"><table><thead><tr>'+heads.map(h=>'<th>'+h+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>':'<p class="note">За этот период данных нет.</p>';
let db,page=0,groups=[],subset=null;
async function api(path,body,code){
 const res=await fetch('/app/admin/'+path,{method:body?'POST':'GET',cache:'no-store',headers:{'Content-Type':'application/json','X-Admin':'1',...(code?{'X-Access':code}:{})},body:body?JSON.stringify(body):undefined});
 if(res.status===401){lock();if(code)throw Error('Код истёк или уже использован. Получите новый.');return null}
 if(!res.ok)throw Error('Не удалось обновить данные. Проверьте поля и повторите.');
 return res.json();
}
function lock(){
 db=null;groups=[];subset=null;$('panel').hidden=$('actions').hidden=true;$('login').hidden=false;
 $('detail').close();$('body').replaceChildren();$('profile').replaceChildren();$('source').replaceChildren();$('name').textContent='';
}
function fail(e){$('notice').textContent=e.message}
function source(tag){
 return db.campaigns.find(c=>'ad_'+c.tag===tag)?.title||labels[tag]||tag||'Без метки';
}
async function load(){
 $('notice').textContent='';
 const data=await api('data');
 if(!data)return;
 db=data;
 subset=null;
 const prev=$('source').value;
 const tags=[...new Set(db.people.map(u=>u.source||'unknown'))];
 $('source').innerHTML='<option value="">Все источники</option>'+tags.map(t=>'<option value="'+esc(t)+'">'+esc(t==='unknown'?'Без метки':source(t))+'</option>').join('');
 if(tags.includes(prev))$('source').value=prev;
 for(const u of db.people){
   u.orders=db.orders.filter(o=>o.uid===u.uid);
   u.events=db.choices.filter(o=>o.uid===u.uid);
   u.next=u.events.find(e=>e.kind!=='share'&&u.ready&&e.at_time>u.ready);
   u.activity=new Set([...u.orders.map(o=>o.at_time.slice(0,10)),...u.events.map(e=>e.at_time.slice(0,10))]);
   u.visits=db.days.filter(d=>d.uid===u.uid).map(d=>d.day);
   if(u.returned_at)u.visits.push(u.returned_at.slice(0,10));
 }
 $('login').hidden=true;$('panel').hidden=$('actions').hidden=false;render();
}
function since(days){
 const d=new Date(db.today);d.setUTCDate(d.getUTCDate()-days+1);return d.toISOString().slice(0,10);
}
const period=()=>+$('days').value;
const recent=t=>!!t&&(!period()||t.slice(0,10)>=since(period()));
const mark=u=>u.owner?'Владелец':'MAX '+esc(u.uid);
const link=u=>'<button data-person="'+u.uid+'">'+mark(u)+'</button>';
const pick=(label,list,inside,cls='')=>'<button class="pick '+cls+'" data-group="'+(groups.push({label,list})-1)+'">'+inside+'</button>';
const metric=(label,list,note,cls='')=>pick(label,list,label+'<b>'+list.length+'</b><small>'+note+'</small>','tile '+cls);
const bar=(label,list,total)=>pick(label,list,'<span class="line"><span>'+label+'</span><b>'+list.length+' · '+pct(list.length,total)+'</b></span><div class="track"><div style="background:#7351da;width:'+ (total?100*list.length/total:0)+'%"></div></div>','step');
function overview(all){
 const active=all.filter(u=>[...u.activity].some(recent));
 const fresh=all.filter(u=>recent(u.first)),old=active.filter(u=>!recent(u.first)),idle=all.filter(u=>!active.includes(u));
 const ready=all.filter(u=>recent(u.ready)),next=ready.filter(u=>u.next);
 const ratio=all.length?100*active.length/all.length:0;
 const days=Array.from({length:period()||30},(_,i)=>since((period()||30)-i));
 const counts=days.map(day=>active.filter(u=>u.activity.has(day)));
 const peak=Math.max(1,...counts.map(g=>g.length));
 const chart=counts.map((list,i)=>{
   const n=list.filter(u=>u.first.slice(0,10)===days[i]).length;
   return pick(days[i],list,'<span class="column"><em>'+list.length+'</em><i style="height:'+(list.length-n)*130/peak+'px;background:#159c91"></i><i style="height:'+n*130/peak+'px;background:#7351da"></i></span><small>'+((i%Math.ceil(days.length/7)===0)?days[i].slice(-2):'')+'</small>','day');
 }).join('');
 const mature=ready.filter(u=>u.ready.slice(0,10)<since(7)&&u.ready.slice(0,10)>=db.tracking);
 const returned=mature.filter(u=>u.visits.some(day=>day>u.ready.slice(0,10)&&Date.parse(day)-Date.parse(u.ready.slice(0,10))<=604800000));
 return '<h1>Аудитория</h1><div class="cards">'+metric('Всего пользователей',all,'За всё время')+metric('Активные',active,pct(active.length,all.length)+' всей базы','purple')+metric('Новые',fresh,'Первый вход за период')+metric('Получили комплект',ready,'Бесплатно за период')+'</div>'+
 '<div class="grid wide"><section><h2>Активность · '+days.length+' дней</h2><small><i class="dot"></i>Первый день　<i class="dot teal"></i>Последующие дни</small><div class="trend">'+chart+'</div><small>За день учитываем человека один раз. Нажмите столбец, чтобы открыть список.</small></section>'+
 '<section><h2>Из всей базы</h2><div class="ring" style="background:conic-gradient(#7351da '+ratio+'%,#e6e3f3 '+ratio+'%)"><div><b>'+pct(active.length,all.length)+'</b><small>активны</small></div></div>'+
 bar('Активные',active,all.length)+bar('Без действий',idle,all.length)+'</section></div>'+
 '<p class="note">Активность — запуск генерации или запрос пересылки. Первый вход учитывает и чат, и приложение.</p>'+
 '<div class="grid"><section><h2>После бесплатного комплекта</h2>'+bar('Получили обе части',ready,ready.length)+bar('Вернулись спустя 30 минут',ready.filter(u=>u.returned_at),ready.length)+bar('Выбрали следующий заказ',next,ready.length)+bar('Вернулись на 1–7-й день',returned,mature.length)+'<small>Недельный возврат считаем для '+mature.length+' получателей с полной неделей наблюдений.</small></section><section><h2>Первый выбор после подарка</h2>'+['card','pack','song','pair'].map(k=>bar(labels[k],next.filter(u=>u.next.kind===k),next.length)).join('')+'<small>Включая заказы в тот же визит. Оплата отключена.</small></section></div>';
}
const state=o=>({ready:'Готово',ok:'Готово',cached:'Из архива',failed:'Ошибка',style_retried:'Замена стиля',queued:'В очереди',polling:'В работе',sending:'Отправка'})[o.status]||esc(o.status);
const type=o=>labels[o.kind]+(o.free?' · Подарок':o.bundled?' · Комплект':o.pack?' · Пакет':'')+(o.redo?' · Переделка':'');

function orderDetails(o,orders){
 const parts=orders.filter(p=>p.order_key===o.order_key&&p.uid===o.uid);
 const total=parts.length>1?'<p>Весь заказ · '+charge(parts)+'</p>':'';
 return '<section><b>'+type(o)+'</b><p>'+date(o.at_time)+' · '+state(o)+'</p>'+
   '<div class="tint">'+esc(o.brief||'Текст недоступен')+'</div><small>'+esc(o.style)+' · '+charge([o])+'</small>'+total+'</section>';
}
function profile(uid){
 const u=db.people.find(v=>v.uid===uid);
 $('name').textContent=mark(u);
 $('profile').innerHTML='<p><b>'+charge(u.orders)+'</b></p><p>'+esc(source(u.source))+' · Вход '+date(u.first)+'</p><p>Бесплатный комплект · '+(u.ready?date(u.ready):u.started?'Начат':'Не использован')+'<br>Возврат · '+date(u.returned_at)+'<br>Оплата отключена</p><h2>История запросов</h2>'+u.orders.map(o=>orderDetails(o,u.orders)).join('')+'<h2>Действия</h2>'+u.events.map(e=>'<p>'+date(e.at_time)+' · '+esc(labels[e.kind])+'</p>').join('');
 $('detail').showModal();$('detail').scrollTop=0;
}
function listView(list){
 const needle=$('find').value.trim().toLowerCase();
 const found=list.filter(u=>u.uid.includes(needle)||mark(u).toLowerCase().includes(needle)||u.orders.some(o=>o.brief?.toLowerCase().includes(needle)));
 $('result').innerHTML=page===1?table(['Аккаунт','Первый вход','Последний визит','Источник','Подарок','Следующий заказ','Расход Kie за всё время','Оплата'],found.map(u=>[link(u),date(u.first),date(u.last_seen),esc(source(u.source)),u.ready?'Выдан':u.started?'Начат':'—',u.next?esc(labels[u.next.kind]) :'—',charge(u.orders),'Отключена'])):
 table(['Дата','Аккаунт','Что создавали','Запрос','Результат','Списано Kie'],db.orders.filter(o=>recent(o.at_time)&&found.some(u=>u.uid===o.uid)&&(!needle||o.uid.includes(needle)||o.brief?.toLowerCase().includes(needle))).map(o=>[date(o.at_time),link(found.find(u=>u.uid===o.uid)),type(o),'<div class="wrap">'+esc(o.brief?.slice(0,120)||'Текст недоступен')+'</div>',state(o),charge([o])]));
}
const credits=n=>Number(n).toLocaleString('ru-RU',{maximumFractionDigits:4})+' кр.';
const dollars=n=>n.toLocaleString('ru-RU',{style:'currency',currency:'USD',minimumFractionDigits:2,maximumFractionDigits:5});
function usdCost(order){
 const rate=db.usd_rates.find(r=>r.effective<=order.at_time.slice(0,10));
 return rate?Number(order.credits)*rate.usd/rate.credits:null;
}
function charge(list){
 const known=list.filter(o=>o.credits!=null);
 const total=sum(known,o=>Number(o.credits));
 const pending=list.filter(o=>o.credits==null&&o.submitted).length;
 const unknown=list.filter(o=>!o.submitted&&o.credits==null).length;
 const priced=known.every(o=>!Number(o.credits)||o.rubles!=null);
 const notes=[];
 if(known.length){
   notes.push(credits(total));
   if(known.every(o=>usdCost(o)!=null))notes.push(dollars(sum(known,usdCost)));
   notes.push(priced?rub(sum(known,o=>Number(o.rubles))):'Нужен курс ₽');
 }
 if(pending)notes.push('Ждут сверки · '+pending);
 if(unknown)notes.push('Без ID · '+unknown);
 return notes.join(' · ')||'—';
}
function balanceBanner(){
 const b=db.balance;
 const stale=!b.checked||Date.now()-Date.parse(b.checked)>300000;
 const alert=stale?'Проверьте соединение с Kie':b.alert_level===2?'Срочно пополните Kie':b.alert_level===1?'Пора пополнить Kie':'Запас Kie в норме';
 return '<section style="border-left:6px solid '+(stale||b.alert_level?'#de5635':'#159c91')+'"><b>'+alert+'</b> · '+(b.checked?credits(b.credits)+' · '+date(b.checked):'Нет данных')+'<br><small>Порог '+b.low_limit+' кр. · автоматическая проверка каждую минуту</small></section>';
}
function finance(orders){
 const purchase=db.usd_rates[0];
 const receipt=purchase?'<section><h2>Последняя покупка Kie в долларах</h2>'+esc(purchase.effective)+' · '+credits(purchase.credits)+' за '+dollars(+purchase.usd)+' · '+dollars(purchase.usd/purchase.credits)+' за кредит<p>Для рублей внесите сумму из банковской выписки в форму ниже.</p></section>':'';
 return '<h1>Списания Kie</h1>'+balanceBanner()+receipt+'<section>'+table(['Генерация','Задач','Расход'],[['Все',orders],['Песни',orders.filter(o=>o.kind==='song')],['Открытки',orders.filter(o=>o.kind==='card')],['Из них приветственные',orders.filter(o=>o.free)],['Переделки',orders.filter(o=>o.redo)],['Повторы по стилю · первая попытка',orders.filter(o=>o.status==='style_retried')]].map(([label,list])=>[label,list.length,charge(list)]))+'<p class="note">Каждое задание Kie учитывается один раз. Включены запуски без оплаты. Нажмите на аккаунт в «Людях» для разбивки.</p></section>'+
 '<section><h2>Пополнения и порог уведомлений</h2><p>Введите списание в рублях с комиссией и полученные кредиты. Курс применяется с даты пополнения по Москве до следующей записи. Повторный ввод за ту же дату заменяет запись.</p>'+
 '<form class="row" id="funding"><label>С даты <input name="effective" type="date" required max="'+db.today+'" value="'+db.today+'"></label><label>Списано ₽ <input name="rub" required type="number" step=".01" min=".01"></label><label>Зачислено кр. <input name="credits" required type="number" step=".01" min=".01"></label><label>Порог, кр. <input name="threshold" required type="number" min="16" value="'+db.balance.low_limit+'"></label><button class="primary">Сохранить</button></form>'+
 table(['С даты','Сумма','Кредиты','За кредит'],db.rates.map(r=>[r.effective,rub(+r.rub),credits(r.credits),(r.rub/r.credits).toFixed(5)+' ₽']))+'</section>';
}
function ads(all){
 return '<h1>Размещения</h1><section>'+table(['Название','Расход','Пришли','Получили подарок','Цена получателя','Выбрали тариф','Ссылка'],db.campaigns.map(c=>{
 const a=all.filter(u=>u.source==='ad_'+c.tag),n=a.filter(u=>u.ready).length;
 return [esc(c.title),rub(+c.spend),a.length,n,n?rub(c.spend/n):'—',a.filter(u=>u.next).length,'<button data-copy="'+esc(c.tag)+'">Копировать</button> <button data-edit="'+esc(c.tag)+'">Изменить</button>'];
 }))+'<p class="note">За всё время. Учитывается первая метка входа в приложение. Переходы по ссылке до открытия приложения неизвестны.</p></section><section><h2>Ссылка для рекламы</h2><form id="ad" class="row"><input name="title" placeholder="Название размещения" maxlength="70" required><input name="tag" placeholder="Метка, например family_1" pattern="[a-z0-9_]{2,36}" required><label>Расход, ₽ <input name="spend" type="number" step=".01" min="0" value="0" required></label><button class="primary">Сохранить</button></form></section>';
}
function system(){
 const songs=db.orders.filter(o=>o.kind==='song'&&o.status==='ok'&&o.seconds>0);
 return '<h1>Система DEV</h1><span class="chip">API и база доступны</span><section><h2>Статусы за всё время</h2>'+table(['Этап','Статус','Задач'],[...db.jobs,...['card','song'].flatMap(kind=>Object.entries(db.orders.filter(o=>o.kind===kind).reduce((a,o)=>{a[o.status]=(a[o.status]||0)+1;return a},{})).map(([status,total])=>({kind,status,total})))].map(j=>[esc(labels[j.kind]||j.kind),state(j),j.total]))+'<p>Среднее время готовой песни · '+(songs.length?Math.round(sum(songs,o=>o.seconds)/songs.length)+' сек.':'—')+'</p><button id="balance">Проверить баланс Kie</button><p id="credits"></p><small>Проверка по запросу. По открыткам время завершения пока не хранится.</small></section>';
}
function render(){
 groups=[];
 const global=page>=4;
 $('days').hidden=global;$('source').hidden=global;$('own').hidden=page===5;
 [...$('menu').children].forEach((el,i)=>el.setAttribute('aria-pressed',i===page));
 const all=db.people.filter(u=>($('self').checked||!u.owner)&&(global||!$('source').value||(u.source||'unknown')===$('source').value));
 const list=subset?.list||all.filter(u=>page!==1||recent(u.first));
 $('caption').textContent='На '+db.today+' · МСК · '+(subset?.label||['Все аккаунты','По первому входу','По дате запуска · части комплекта показаны отдельно','По дате запуска','Все источники','Все аккаунты'][page]);
 if(page===1||page===2){
   $('body').innerHTML='<section><input id="find" placeholder="Номер MAX или текст запроса" aria-label="Поиск"><p class="note">Нажмите на аккаунт, чтобы открыть историю.</p><div id="result"></div></section>';
   $('find').oninput=()=>listView(list);listView(list);$('body').insertAdjacentHTML('afterbegin',balanceBanner());return;
 }
 $('body').innerHTML=page===0?overview(all):page===3?finance(all.flatMap(u=>u.orders).filter(o=>recent(o.at_time))):page===4?ads(all):system();
 if(page===3)$('funding').onsubmit=async e=>{
   e.preventDefault();
   const body=Object.fromEntries(new FormData(e.target));
   try{if(await api('funding',body))await load()}catch(error){fail(error)}
 };
 if(page!==3)$('body').insertAdjacentHTML('afterbegin',balanceBanner());
 if(page===5)$('balance').onclick=async()=>{try{const r=await api('balance');if(r)$('credits').textContent=r.checked?r.credits+' кредитов · '+date(r.checked)+' · обновление по запросу':'Запрос отправлен. Проверьте ещё раз через 10 секунд.'}catch{$('credits').textContent='Баланс сейчас недоступен'}};
 if(page===4)$('ad').onsubmit=async e=>{
   e.preventDefault();const body=Object.fromEntries(new FormData(e.target));body.spend=Number(body.spend);
   if(!e.target.elements.tag.readOnly&&db.campaigns.some(c=>c.tag===body.tag)){ $('notice').textContent='Такая метка есть. Нажмите «Изменить».';return }
   try{if(await api('campaign',body))await load()}catch(e){fail(e)}
 };
}
$('body').onclick=async e=>{
 const b=e.target.closest('button');if(!b)return;
 const d=b.dataset;
 if(d.person)profile(d.person);
 if(d.group!==undefined){subset=groups[+d.group];page=1;render();window.scrollTo(0,0)}
 if(d.copy){const url='https://max.ru/se1000013983_bot?startapp=ad_'+d.copy;try{await navigator.clipboard.writeText(url);b.textContent='Скопировано'}catch{$('notice').textContent=url}}
 if(d.edit){const c=db.campaigns.find(x=>x.tag===d.edit);for(const k of ['tag','title','spend'])$('ad').elements[k].value=c[k];$('ad').elements.tag.readOnly=true}
};
[...$('menu').children].forEach((el,i)=>el.onclick=()=>{page=i;subset=null;render()});
$('days').onchange=$('source').onchange=$('self').onchange=()=>{subset=null;render()};
$('close').onclick=()=>$('detail').close();
$('refresh').onclick=()=>{subset=null;load().catch(fail)};
$('logout').onclick=async()=>{lock();await api('logout',{}).catch(fail)};
$('login').onsubmit=async e=>{e.preventDefault();const code=$('pass').value.trim();$('pass').value='';try{if(await api('login',{},code))await load()}catch(e){fail(e)}};
load().catch(fail);
