const $ = s => document.querySelector(s), f = $('#f');
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids.filter(k => k != null && k !== false)); return n; };
const eur = n => new Intl.NumberFormat('sr-Latn', { maximumFractionDigits: 0 }).format(n) + ' €';
const day = s => s.slice(8, 10) + '.' + s.slice(5, 7) + '.';
const RIDE = { bus: 'Bus', avio: 'Avion', own: 'Sopstveni prevoz' };
const VAN = { rentPerDay: 'Najam na dan, €', days: 'Broj dana', vanLiters: 'Kombi, l na 100 km', carLiters: 'Auto, l na 100 km', fuel: 'Gorivo, € po litru', parking: 'Parking po vozilu, €', chains: 'Lanci po vozilu, €' };
const link = u => /^https:\/\//.test(u) ? u : '#';

function change(c) {
  if (!c || Math.abs(c.by) < 1) return null;
  return el('b', { className: c.by < 0 ? 'down' : 'up' }, `${c.by < 0 ? '↓' : '↑'} ${eur(Math.abs(c.by))} od ${day(c.at)}`);
}
const WITH = { bus: 'busom', avion: 'avionom', kombi: 'kombijem', auto: 'autom', 'kombi i auto': 'kombijem i autom' };
function seat(r, x) {
  if (r.transport === 'own') return `${eur(x.price)} po osobi, bez prevoza`;
  if (x.transportExtra == null) return `${eur(x.price)} po osobi, bez prevoza`;
  return x.transportExtra ? `${eur(x.price + x.transportExtra)} po osobi, ${WITH[r.rideName]} (${eur(x.price)} + ${eur(x.transportExtra)} ${r.rideName})` : `${eur(x.price)} po osobi, ${WITH[r.rideName]}`;
}
function rooms(r) {
  return el('ul', { className: 'rooms' }, ...r.rooms.map(x => el('li', {},
    el('span', {}, `${x.hotel === x.unit ? x.hotel : `${x.hotel}, ${x.unit}`}, za ${x.capacity}`), el('br'), el('b', {}, seat(r, x)), ' ', change(x.change),
    x.onSite && el('small', {}, `Na licu mesta još ${eur(x.onSite)} po apartmanu. Pitajte agenciju koliko je od toga depozit.`),
    x.note && !r.missing.includes(x.note) && !x.note.startsWith('Uračunat bus') && el('small', {}, x.note))));
}
function photo(r) {
  const x = r.rooms.find(q => q.image), fig = el('figure', { className: 'photo' }, el('span', { className: 'flag ' + r.transport }, RIDE[r.transport]));
  if (!x) return fig;
  const text = x.imageOf === 'mesto' ? `${r.resort}, slika mesta` : x.hotel;
  const img = el('img', { src: '/slike/' + x.image, alt: text, loading: 'lazy' }), cap = el('figcaption', {}, `${text}. Foto: ${r.agency}`);
  img.addEventListener('error', () => { img.remove(); cap.remove(); });
  fig.append(img, cap);
  return fig;
}
function card(r, persons) {
  return el('article', { className: 'card' }, photo(r), el('div', { className: 'body' },
    el('div', { className: 'top' },
      el('div', {}, el('h2', {}, r.resort), el('p', {}, r.country), el('p', {}, `${day(r.start)} do ${day(r.end)}, ${r.nights} noći`), el('p', {}, r.agency)),
      el('div', { className: 'price' }, el('strong', { className: 'sum' }, eur(r.perPerson)), el('span', { className: r.withTransport ? 'ride' : 'ride no' }, `po osobi, ${r.withTransport ? WITH[r.rideName] : 'bez prevoza'}`),
        r.stayPerPerson && r.withTransport && el('small', {}, `${eur(r.stayPerPerson)} bez prevoza`), el('small', {}, `${eur(r.total)} za ${persons} osoba`))),
    el('p', { className: 'inc' }, `U ceni: ${r.includes.join(', ')}`),
    r.missing.length > 0 && el('p', { className: 'warn' }, r.missing.join(' ') + ' Stvarna cena je viša.'),
    new Set(r.rooms.map(x => x.hotel + x.unit)).size < r.rooms.length && el('p', { className: 'warn' }, 'Računata su dva ista apartmana. Proverite da li ih ima dovoljno.'),
    r.empty > 0 && el('p', { className: 'warn' }, `Praznih kreveta: ${r.empty}. Računati su kao plaćeni.`),
    rooms(r),
    r.ride && el('details', {}, el('summary', {}, `Procena prevoza: ${eur(r.ride.perPerson)} po osobi`),
      el('table', {}, el('tbody', {}, ...r.ride.lines.map(([a, b]) => el('tr', {}, el('td', {}, a), el('td', {}, eur(b))))))),
    el('a', { href: link(r.url), target: '_blank', rel: 'noopener noreferrer' }, `Otvori kod agencije ${r.agency}`)));
}
function asked(r) {
  return el('article', { className: 'card more' }, el('div', { className: 'top' },
    el('div', {}, el('h2', {}, r.resort), el('p', {}, r.country), el('p', {}, `${day(r.start)} do ${day(r.end)}, ${r.nights} noći`), el('p', {}, r.agency)),
    el('div', { className: 'price' }, el('span', { className: 'ride no' }, 'Cena na upit'))),
    el('p', {}, r.note), el('a', { href: link(r.url), target: '_blank', rel: 'noopener noreferrer' }, `Otvori sajt ${r.agency}`));
}
function foot(status) {
  $('#foot').replaceChildren(el('h3', {}, 'Stanje podataka'), ...status.map(s => el('p', { className: s.ok ? '' : 'warn' },
    `${s.agency}: ${s.count} ponuda, pročitano ${new Date(s.at).toLocaleString('sr-Latn')}${s.ok ? '' : '. Čitanje nije bilo potpuno, pa neke ponude mogu da nedostaju ili budu stare.'}`)),
    el('p', {}, 'Pre uplate proverite cenu i slobodna mesta na sajtu agencije. Osiguranje, boravišna taksa, posteljina i čišćenje plaćaju se posebno.'));
}
async function run() {
  const d = new FormData(f), p = new URLSearchParams({ date: d.get('date'), flex: d.get('flex'), persons: d.get('persons'), transport: d.getAll('t').join(',') });
  const [k, v] = d.get('place').split(':'); if (v) p.set(k, v);
  for (const n of Object.keys(VAN)) if (d.get(n)) p.set(n, d.get(n));
  $('#state').textContent = 'Tražim…';
  try {
    const res = await fetch('/api/search?' + p); if (res.status === 401) return location.reload();
    if (!res.ok) throw new Error();
    const j = await res.json();
    $('#state').textContent = j.results.length ? `Broj ponuda: ${j.results.length}. Prvo najjeftinije.` : 'Nema ponuda koje mogu da prime celu grupu. Probaj veće odstupanje ili drugi prevoz.';
    $('#list').replaceChildren(...j.results.map(r => card(r, +d.get('persons'))),
      ...(j.onRequest.length ? [el('h2', { className: 'part' }, 'Bez objavljene cene'), ...j.onRequest.map(asked)] : []),
      ...(j.skipped.length ? [el('details', { className: 'card more' }, el('summary', {}, `Još ${j.skipped.length} ponuda sa premalo mesta ili nepoznatim brojem kreveta`),
        el('ul', {}, ...j.skipped.map(s => el('li', {}, el('a', { href: link(s.url), target: '_blank', rel: 'noopener noreferrer' }, `${s.resort}, ${day(s.start)}, ${RIDE[s.transport]}, ${s.agency}`)))))] : []));
    foot(j.status);
  } catch { $('#state').textContent = 'Pretraga nije uspela. Probaj ponovo.'; }
}
f.addEventListener('submit', e => { e.preventDefault(); run(); });
fetch('/api/meta').then(r => r.json()).then(m => {
  for (const [k, t] of Object.entries(VAN)) $('#van').append(el('label', {}, t, el('input', { type: 'number', name: k, value: m.van[k], min: 0, step: 'any' })));
  const s = f.elements.place;
  for (const c of [...new Set(m.places.map(p => p.country))]) s.append(el('option', { value: 'country:' + c }, c));
  for (const p of m.places) s.append(el('option', { value: 'resort:' + p.resort }, `${p.resort}, ${p.country}`));
  if (m.drops.length) { $('#drops').hidden = false; $('#drops').replaceChildren(el('h2', {}, 'Cena je pala'), el('ul', {}, ...m.drops.map(d => el('li', {}, el('a', { href: link(d.url), target: '_blank', rel: 'noopener noreferrer' }, `${d.resort}, ${day(d.start)}, ${d.hotel}`), ` ${RIDE[d.transport]}, ${d.agency}: ${eur(d.price)} `, change(d.change))))); }
}).catch(() => {});
run();
