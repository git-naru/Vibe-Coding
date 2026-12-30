"use strict";
const $ = id => document.getElementById(id);
const SLOT_KO = { head: "머리", neck: "목", shoulders: "어깨", back: "등", chest: "가슴", wrists: "손목", hands: "손", waist: "허리",
  legs: "다리", feet: "발", finger1: "반지 1", finger2: "반지 2", trinket1: "장신구 1", trinket2: "장신구 2",
  main_hand: "주장비", off_hand: "보조장비" };
const LAYOUT = { "col-left": ["head", "neck", "shoulders", "back", "chest", "wrists"],
  "col-right": ["hands", "waist", "legs", "feet", "finger1", "finger2", "trinket1", "trinket2"], "col-weapon": ["main_hand", "off_hand"] };
const STAT_KO = { crit: "치명타", haste: "가속", mastery: "특화", vers: "유연성" };
const STAT_ID = { crit: 32, haste: 36, mastery: 49, vers: 40 };
const CLASS_COLOR = { 1: "#c69b6d", 2: "#f48cba", 3: "#aad372", 4: "#fff468", 5: "#f0ebe0", 6: "#e8455c", 7: "#4a93ec", 8: "#3fc7eb",
  9: "#9c9dee", 10: "#00ff98", 11: "#ff7c0a", 12: "#c15be0", 13: "#33a08a" };
const SOURCE_KO = { blizzard: "블리자드 전투정보실", raiderio: "Raider.IO", simc: "SimC 문자열", sample: "예시" };
const TARGETS = [1, 5];

let status = {}, orig = null, cur = null;      // orig: 조회한 그대로, cur: 바꿔 낀 상태
let base = { orig: null, cur: null };          // 두 상태의 데미지
let slot = null, list = [], results = {}, selected = null;
let job = null, loadSeq = 0;
const names = { item: {}, spell: {} };         // 현지 이름과 아이콘
let namesFailed = false;

const esc = s => String(s ?? "").replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const num = n => Math.round(n).toLocaleString("ko-KR");
const clone = o => JSON.parse(JSON.stringify(o));

async function api(path, body) {
  const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : undefined);
  const d = await r.json();
  if (!r.ok) throw new Error(d.error || `오류 ${r.status}`);
  return d;
}
function notice(text, error) {
  $("notice").hidden = !text;
  $("notice").textContent = text || "";
  $("notice").classList.toggle("error", !!error);
}

// ---------- 이름과 아이콘 ----------
const nameOf = it => names.item[it.id]?.name || it.name || `아이템 ${it.id}`;
function iconUrl(it) {
  const u = names.item[it.id]?.icon || (it.icon && `https://render.worldofwarcraft.com/us/icons/56/${it.icon}.jpg`) || "";
  return /^https:\/\/[\w./-]+$/.test(u) ? u : "";
}
/** 블리자드 서버에 아직 없는 새 아이콘은 뒤에 깐 와우헤드 그림이 대신 보인다 */
const iconCss = url => `background-image:url('${url}'),url('https://wow.zamimg.com/images/wow/icons/large/${url.split("/").pop()}')`;
function iconHtml(it, label) {
  const url = it && iconUrl(it);
  return `<span class="icon" ${url ? `style="${iconCss(url)}"` : ""}>${url ? "" : esc(label)}</span>`;
}
async function fetchNames(items, spells, redraw) {
  const want = { items: items.filter(i => !names.item[i]), spells: spells.filter(i => i && !names.spell[i]) };
  if (namesFailed || (!want.items.length && !want.spells.length)) return;
  try {
    const d = await api("/api/names", { ...want, region: cur.region });
    Object.assign(names.item, d.item);
    Object.assign(names.spell, d.spell);
    if (d.failed && !namesFailed) {
      namesFailed = true;
      notice("아이콘과 한국어 이름을 가져오지 못해 영어 이름으로 표시합니다. 데미지 계산에는 영향이 없습니다.");
    }
    redraw();
  } catch (e) { console.warn(e); }
}

// ---------- 캐릭터 ----------
async function load(getChar) {
  const seq = ++loadSeq;
  notice("캐릭터를 불러오는 중…");
  try {
    const c = await getChar();
    if (seq !== loadSeq) return;
    await stopJob();
    notice("");
    orig = c; cur = clone(c); base = { orig: null, cur: null }; namesFailed = false;
    closeDrawer();
    $("welcome").hidden = true; $("sheet").hidden = false;
    document.documentElement.style.setProperty("--class", CLASS_COLOR[c.class_id]);
    drawAll();
    const t = c.talent_view;
    fetchNames(Object.values(c.items).map(i => i.id), t ? [...t.class, ...t.hero, ...t.spec].map(n => n.spell) : [],
      () => { drawSlots(); drawTalents(); drawChanges(); });
    runBase();
  } catch (e) { if (seq === loadSeq) notice(e.message, true); }
}
function drawAll() { drawWho(); drawDps(); drawSlots(); drawLook(); drawTalents(); drawChanges(); }
function drawWho() {
  const lv = Object.values(cur.items).map(i => i.ilvl).filter(Boolean);
  // 양손 무기는 두 칸으로 센다(게임의 평균 아이템 레벨 계산과 같음)
  if (cur.items.main_hand?.ilvl && !cur.items.off_hand) lv.push(cur.items.main_hand.ilvl);
  $("who-name").textContent = cur.name;
  $("who-sub").textContent = [cur.realm, `${cur.spec_name} ${cur.class_name}`, `레벨 ${cur.level}`,
    lv.length >= 16 ? `아이템 레벨 ${(lv.reduce((a, b) => a + b, 0) / 16).toFixed(1)}` : ""].filter(Boolean).join(" · ");
  $("who-src").textContent = `출처: ${SOURCE_KO[cur.source]}` + (cur.updated ? ` (${new Date(cur.updated * 1000).toLocaleString("ko-KR", { dateStyle: "medium", timeStyle: "short" })} 기준)` : "")
    + (["blizzard", "raiderio"].includes(cur.source) ? " · Omnium 룬은 조회되지 않아 계산에서 빠집니다(SimC 문자열에는 포함)" : "")
    + (cur.role === "healer" ? " · 치유 전문화는 SimulationCraft가 제대로 지원하지 않아 데미지를 믿기 어렵습니다" : "");
}
function deltaHtml(now, was) {
  const d = now.dps - was.dps, err = Math.hypot(now.error, was.error), pct = d / was.dps * 100;
  const cls = Math.abs(d) <= err ? "even" : d > 0 ? "up" : "down";
  return { d, err, pct, cls, text: `${d >= 0 ? "+" : "−"}${num(Math.abs(d))} (${d >= 0 ? "+" : "−"}${Math.abs(pct).toFixed(2)}%)` };
}
function drawDps() {
  $("dps").innerHTML = TARGETS.map(t => {
    const now = base.cur?.base[t], was = base.orig?.base[t];
    let sub = now ? `오차 ±${num(now.error)}` : "계산 전";
    if (now && was && base.cur !== base.orig) {
      const d = deltaHtml(now, was);
      sub = `<span class="${d.cls}">${d.text}</span> 원래 ${num(was.dps)}`;
    }
    return `<div class="tile"><span>${t}인 데미지 (대상 ${t}명)</span><b>${now ? num(now.dps) : "–"}</b><span>${sub}</span></div>`;
  }).join("");
}
function drawSlots() {
  for (const [col, slots] of Object.entries(LAYOUT)) {
    $(col).innerHTML = slots.map(s => {
      const it = cur.items[s], changed = it?.id !== orig.items[s]?.id || it?.ilvl !== orig.items[s]?.ilvl;
      const extra = it ? [it.ilvl || "", (it.secondary || []).map(k => STAT_KO[k]).join("·"), it.gems?.length ? `보석 ${it.gems.length}` : "",
        it.enchant ? "마법부여" : ""].filter(Boolean).join(" · ") : "비어 있음";
      return `<button type="button" class="slot q${it?.quality ?? ""} ${changed ? "changed" : ""} ${s === slot ? "active" : ""}" data-slot="${s}">
        ${iconHtml(it, SLOT_KO[s])}<span><span class="nm">${it ? esc(nameOf(it)) : SLOT_KO[s]}</span><small>${it ? SLOT_KO[s] + " · " : ""}${extra}</small></span></button>`;
    }).join("");
  }
}
function drawLook() {
  const fig = $("look");
  fig.textContent = "외형 그림을 가져올 수 없는 캐릭터입니다";
  if (!/^https:\/\//.test(cur.render)) return;
  const img = new Image();
  img.alt = `${cur.name}의 외형`;
  img.onload = () => fig.replaceChildren(img);
  img.src = cur.render;
}
function drawTalents() {
  const v = cur.talent_view;
  $("hero-name").textContent = v?.hero_name || "";
  $("copy-talents").hidden = !cur.talents;
  if (!v) { $("trees").textContent = cur.talent_error; return; }
  $("trees").innerHTML = [["class", cur.class_name], ["hero", "영웅 특성"], ["spec", cur.spec_name]].map(([key, title]) => {
    const nodes = v[key];
    if (!nodes.length) return "";
    const r0 = Math.min(...nodes.map(n => n.row)), c0 = Math.min(...nodes.map(n => n.col)), c1 = Math.max(...nodes.map(n => n.col));
    const spent = nodes.reduce((a, n) => a + (n.granted ? 0 : n.rank), 0);
    return `<div class="tree"><h3>${esc(title)} · ${spent}점</h3><div class="grid" style="grid-template-columns:repeat(${c1 - c0 + 1},34px)">${nodes.map(n => {
      const s = names.spell[n.spell], icon = /^https:\/\/[\w./-]+$/.test(s?.icon || "") ? s.icon : "", name = s?.name || n.name;
      const tip = `${name} (${n.rank}/${n.max})` + (n.others.length ? `\n다른 선택: ${n.others.join(", ")}` : "");
      return `<div class="node ${n.rank ? "on" : ""} ${n.choice ? "choice" : ""}" title="${esc(tip)}" style="grid-row:${n.row - r0 + 1};grid-column:${n.col - c0 + 1};${icon ? iconCss(icon) : ""}">${
        icon ? "" : esc(name.replace(/[^\p{L}]/gu, "").slice(0, 3))}${n.rank && n.max > 1 ? `<i>${n.rank}</i>` : ""}</div>`;
    }).join("")}</div></div>`;
  }).join("");
}
function changedSlots() {
  return Object.keys(SLOT_KO).filter(s => JSON.stringify(cur.items[s]) !== JSON.stringify(orig.items[s]));
}
function drawChanges() {
  const ch = changedSlots();
  $("changes").hidden = !ch.length;
  $("changes").innerHTML = `<b>바꿔 낀 아이템</b>` + ch.map(s =>
    `<button type="button" data-undo="${s}" title="원래 아이템으로">${SLOT_KO[s]}: ${cur.items[s] ? `${esc(nameOf(cur.items[s]))} ${cur.items[s].ilvl || ""}` : "비움"} ✕</button>`).join("")
    + `<button type="button" data-undo="all">모두 되돌리기</button>`;
}

// ---------- 시뮬레이션 ----------
const options = () => ({ precision: $("precision").value, fight: +$("fight").value, buffs: $("buffs").checked });
async function stopJob() {
  if (!job) return;
  const id = job.id;
  job = null;
  simUi("");
  if (id) await api(`/api/job/${id}/cancel`, {}).catch(() => {});
}
function simUi(text, progress) {
  $("sim-state").textContent = text;
  $("sim-progress").hidden = $("sim-cancel").hidden = progress === undefined;
  $("sim-progress").value = progress || 0;
  if (slot) $("compare-all").disabled = progress !== undefined;
}
/** 작업 하나를 끝까지 돌리고 결과를 돌려준다. 중지되거나 다른 작업으로 바뀌면 null. */
async function simulate(label, req) {
  await stopJob();
  const mine = job = { id: null };
  simUi(`${label}…`, 0);
  try {
    const char = clone(req.char);
    delete char.talent_view; delete char.bags;
    const started = await api("/api/sim", { ...req, char, options: options() });
    if (job !== mine) { api(`/api/job/${started.id}/cancel`, {}).catch(() => {}); return null; }
    mine.id = started.id;
    for (;;) {
      await new Promise(r => setTimeout(r, 400));
      if (job !== mine) return null;
      const j = await api(`/api/job/${mine.id}`);
      if (job !== mine) return null;
      if (j.state === "done") { job = null; simUi(""); return j.result; }
      if (j.state === "error") throw new Error(j.error);
      if (j.state === "cancelled") { job = null; simUi("중지했습니다"); return null; }
      simUi(`${label}… ${Math.round(j.progress * 100)}%`, j.progress);
    }
  } catch (e) {
    if (job === mine) { job = null; simUi(""); notice(e.message, true); }
    return null;
  }
}
async function runBase() {
  if (!status.simc) { notice("SimulationCraft를 찾지 못해 데미지를 계산할 수 없습니다. 설정에서 실행 파일 위치를 지정하세요.", true); return; }
  const changed = changedSlots().length > 0, target = cur;
  if (!base.orig) {
    const r = await simulate(changed ? "원래 장비 데미지 계산" : "데미지 계산", { char: orig });
    if (!r || target !== cur) return;
    base.orig = r;
    for (const c of [orig, cur]) for (const [s, lv] of Object.entries(r.ilvl)) if (c.items[s] && !c.items[s].ilvl) c.items[s].ilvl = lv;
  }
  if (changed) {
    base.cur = null;
    drawDps();
    const r = await simulate("바꾼 장비 데미지 계산", { char: cur });
    if (!r) return;
    base.cur = r;
  } else base.cur = base.orig;
  drawWho(); drawDps(); drawSlots();
  if (slot) { fillIlvl(); drawItems(); }
}

// ---------- 아이템 목록 ----------
async function openDrawer(s) {
  slot = s; list = []; results = {}; selected = null;
  document.body.classList.add("open");
  $("drawer").hidden = false;
  $("drawer-title").textContent = `${SLOT_KO[s]} 아이템`;
  $("f-text").value = "";
  drawSlots(); fillIlvl();
  $("items").innerHTML = ""; $("drawer-note").textContent = "목록을 불러오는 중…"; $("compare-all").disabled = true;
  try {
    const d = await api("/api/candidates", { char: { spec_id: cur.spec_id, region: cur.region, items: cur.items }, slot: s });
    if (slot !== s) return;
    const pair = s.replace(/[12]$/, ""), own = [];
    const seen = new Set([itemKey(cur.items[s])]);
    if (cur.items[s]) own.push({ ...cur.items[s], own: true, upgrade: true, group: "지금 장착한 아이템" });
    if (orig.items[s] && orig.items[s].id !== cur.items[s]?.id) own.push({ ...orig.items[s], own: true, group: "원래 장착한 아이템" });
    for (const b of cur.bags || []) if (b.slot.replace(/[12]$/, "") === pair && !seen.has(itemKey(b))) { seen.add(itemKey(b)); own.push({ ...b, own: true, group: "내 가방" }); }
    list = [...own, ...d.items];
    const groups = [...new Set(list.map(i => i.group))];
    $("f-group").innerHTML = `<option value="">전체</option>` + groups.map(g => `<option>${esc(g)}</option>`).join("");
    $("f-craft-label").hidden = !list.some(i => i.crafted);
    $("drawer-note").textContent = d.note || (s === "off_hand" && !d.items.length ? "지금 무기로는 보조장비를 낄 수 없습니다"
      : d.journal ? "" : "내장된 시즌 2 목록입니다. 획득처를 확인하지 못한 예전 던전 아이템은 빠져 있습니다.");
    drawItems();
    fetchNames(list.map(i => i.id), [], () => { if (slot === s) drawItems(); });
  } catch (e) { $("drawer-note").textContent = e.message; }
}
function closeDrawer() {
  slot = null;
  document.body.classList.remove("open");
  $("drawer").hidden = true;
  if (cur) drawSlots();
}
function fillIlvl() {
  const now = cur.items[slot]?.ilvl, sel = $("f-ilvl"), keep = sel.value;
  sel.innerHTML = (now ? `<option value="${now}">지금 아이템과 같게 (${now})</option>` : "") + status.tracks.map(t =>
    `<optgroup label="${esc(t.name)}">${t.levels.map((l, i) => `<option value="${l}">${l}${t.levels.length > 1 ? ` (${i + 1}/${t.levels.length})` : ""}</option>`).join("")}</optgroup>`).join("");
  if (keep && [...sel.options].some(o => o.value === keep) && fillIlvl.slot === slot) sel.value = keep;
  else if (!now) sel.value = "334";
  fillIlvl.slot = slot;
}
const itemKey = i => i && [i.id, i.ilvl, (i.bonus || []).join("/"), (i.crafted_stats || []).join("/")].join("|");
/** 고른 아이템 레벨·제작 능력치를 적용한 후보 */
function toPick(it) {
  if (it.own && !it.upgrade) return it;
  const lv = +$("f-ilvl").value;
  if (it.upgrade) return { ...it, ilvl: lv, force_ilvl: true };
  const p = { ...it, ilvl: it.crafted ? Math.min(lv, status.crafted_max) : lv, force_ilvl: true };
  if (it.crafted) p.crafted_stats = $("f-craft").value.split("/").map(Number);
  return p;
}
function visible() {
  const g = $("f-group").value, q = $("f-text").value.trim().toLowerCase();
  return list.map(toPick).filter(i => (!g || i.group === g) && !(i.upgrade && i.ilvl === cur.items[slot]?.ilvl)
    && (!q || `${nameOf(i)} ${i.name} ${i.boss || ""} ${i.group}`.toLowerCase().includes(q)));
}
function gain(p, key) {
  const r = results[itemKey(p)];
  if (!r) return null;
  const pct = t => (r.now[t].dps / r.base[t].dps - 1) * 100;
  return key === "sum" ? pct(1) + pct(5) : pct(key);
}
function drawItems() {
  const key = $("f-sort").value, rows = visible();
  rows.sort((a, b) => (gain(b, key) ?? -1e9) - (gain(a, key) ?? -1e9) || !!b.own - !!a.own || !!b.bis - !!a.bis);
  const todo = rows.filter(p => !results[itemKey(p)]).length;
  $("compare-all").textContent = todo ? `보이는 ${todo}개 모두 비교` : "모두 비교했습니다";
  $("compare-all").disabled = !todo || !!job || !status.simc;
  $("items").innerHTML = rows.map(p => {
    const k = itemKey(p), r = results[k], stats = p.crafted ? p.crafted_stats.map(i => STAT_KO[Object.keys(STAT_ID).find(n => STAT_ID[n] === i)]) : (p.secondary || []).map(s => STAT_KO[s]);
    const meta = [p.ilvl, p.type, stats.join("·")].filter(Boolean).join(" · ");
    const delta = r ? TARGETS.map(t => { const d = deltaHtml(r.now[t], r.base[t]); return `<span class="${d.cls}">${t}인 ${d.pct >= 0 ? "+" : "−"}${Math.abs(d.pct).toFixed(2)}%</span>`; }).join("") : "";
    return `<li class="item q${p.quality} ${k === selected ? "sel" : ""}"><button type="button" class="pick" data-key="${esc(k)}" aria-expanded="${k === selected}">${iconHtml(p, p.type || SLOT_KO[slot])}
      <span><span class="nm">${esc(nameOf(p))}</span><small>${esc(meta)}</small><small>${p.bis ? `<span class="tag" title="SimulationCraft 시즌 추천 프로필에 쓰인 아이템">추천 세팅</span> ` : ""}${esc([p.group, p.boss].filter(Boolean).join(" · "))}</small></span>
      <span class="delta">${delta}</span></button>${k === selected ? detail(p, r) : ""}</li>`;
  }).join("") || `<li class="detail">조건에 맞는 아이템이 없습니다</li>`;
}
function detail(p, r) {
  const drop = p.clears_off_hand && cur.items.off_hand ? "<p>양손 무기라 보조장비를 뺀 상태로 계산합니다.</p>" : "";
  if (!r) return `<div class="detail">${drop}<p>${job ? "계산하는 중입니다…" : status.simc ? "다시 누르면 계산합니다." : "SimulationCraft가 없어 계산할 수 없습니다."}</p></div>`;
  return `<div class="detail"><table>${TARGETS.map(t => {
    const d = deltaHtml(r.now[t], r.base[t]);
    return `<tr><td>${t}인</td><td>${num(r.base[t].dps)} → ${num(r.now[t].dps)}</td><td class="${d.cls}">${d.text}</td></tr>`;
  }).join("")}</table>${drop}${TARGETS.some(t => deltaHtml(r.now[t], r.base[t]).cls === "even") ? "<p>회색은 오차 범위 안이라 차이가 없다고 볼 수 있습니다. 정밀도를 높이면 더 자세히 구분됩니다.</p>" : ""}
    <button type="button" class="primary" data-equip="${esc(itemKey(p))}">이 아이템으로 바꿔 끼기</button></div>`;
}
async function compare(picks) {
  if (!picks.length || !status.simc) return;
  const s = slot, char = cur;
  const label = picks.length === 1 ? `${nameOf(picks[0])} 비교` : `${SLOT_KO[s]} ${picks.length}개 비교`;
  const run = simulate(label, { char: cur, slot: s, picks: picks.map(({ id, bonus, gems, enchant, crafted_stats, redirect, drop_level, ilvl, force_ilvl, own }) =>
    ({ id, bonus, gems, enchant, crafted_stats, redirect, drop_level, ilvl, force_ilvl, own })) });
  drawItems();
  const r = await run;
  if (r && slot === s && cur === char) picks.forEach((p, i) => { results[itemKey(p)] = { now: r.items[i], base: r.base }; });
  if (slot === s) drawItems();
  // 비교하느라 멈춘 기본 데미지 계산을 이어서 한다
  if (r && cur === char && !job && (!base.orig || !base.cur)) runBase();
}
function pick(key) {
  const p = visible().find(i => itemKey(i) === key);
  if (!p) return;
  const again = selected === key;
  selected = again && results[key] ? null : key;
  drawItems();
  if (selected && !results[key]) compare([p]);
}
function equip(key) {
  const p = visible().find(i => itemKey(i) === key);
  if (!p) return;
  const was = cur.items[slot], next = { ...p };
  for (const k of ["own", "upgrade", "group", "boss", "bis", "slot", "stats"]) delete next[k];
  // 보석·마법부여는 서버의 비교 계산과 같은 규칙으로 옮긴다
  if (!next.gems?.length && was?.gems?.length) next.gems = was.gems;
  const weapon = i => /도끼|둔기|장창|도검|전투검|지팡이|무기|단검|활|총|석궁|마법봉/.test(i?.type || "");
  if (!next.enchant && was?.enchant && weapon(next) === weapon(was)) next.enchant = was.enchant;
  cur = { ...cur, items: { ...cur.items, [slot]: next } };
  if (p.clears_off_hand) delete cur.items.off_hand;
  delete next.clears_off_hand;
  afterChange();
}
function undo(s) {
  cur = { ...cur, items: { ...cur.items } };
  for (const k of s === "all" ? Object.keys(SLOT_KO) : [s]) {
    if (orig.items[k]) cur.items[k] = clone(orig.items[k]); else delete cur.items[k];
  }
  // 보조장비를 되돌렸는데 양손 무기를 들고 있으면 주장비도 되돌린다
  if (s === "off_hand" && orig.items.off_hand) cur.items.main_hand = clone(orig.items.main_hand);
  if (s === "main_hand" && orig.items.off_hand && !cur.items.off_hand) cur.items.off_hand = clone(orig.items.off_hand);
  if (s === "main_hand" && !orig.items.off_hand) delete cur.items.off_hand;
  afterChange();
}
function afterChange() {
  drawWho(); drawSlots(); drawChanges();
  if (slot) openDrawer(slot);
  runBase();
}

// ---------- 이벤트 ----------
$("search").onsubmit = e => {
  e.preventDefault();
  const q = { region: $("region").value, realm: $("realm").value.trim(), name: $("name").value.trim() };
  localStorage.setItem("last", JSON.stringify(q));
  load(() => api(`/api/character?${new URLSearchParams(q)}`));
};
$("sample").onclick = () => load(() => api("/api/sample"));
document.querySelector(".doll").onclick = e => { const b = e.target.closest("[data-slot]"); if (b) openDrawer(b.dataset.slot); };
$("changes").onclick = e => { const b = e.target.closest("[data-undo]"); if (b) undo(b.dataset.undo); };
$("items").onclick = e => {
  const eq = e.target.closest("[data-equip]"), p = e.target.closest("[data-key]");
  if (eq) equip(eq.dataset.equip); else if (p) pick(p.dataset.key);
};
$("drawer-close").onclick = closeDrawer;
document.addEventListener("keydown", e => { if (e.key === "Escape" && slot && !document.querySelector("dialog[open]")) closeDrawer(); });
$("compare-all").onclick = () => compare(visible().filter(p => !results[itemKey(p)]).slice(0, 60));
$("sim-cancel").onclick = async () => { await stopJob(); simUi("중지했습니다"); if (slot) drawItems(); };
for (const id of ["f-ilvl", "f-craft", "f-group", "f-sort"]) $(id).onchange = () => { if (id !== "f-sort") selected = null; drawItems(); };
$("f-text").oninput = drawItems;
for (const id of ["precision", "fight", "buffs"]) $(id).onchange = () => {
  // 조건이 바뀌면 앞 결과와 비교할 수 없으므로 다시 계산한다
  results = {}; base = { orig: null, cur: null };
  drawDps(); if (slot) drawItems();
  runBase();
};
$("copy-talents").onclick = async () => {
  await navigator.clipboard.writeText(cur.talents);
  $("copy-talents").textContent = "복사했습니다";
  setTimeout(() => { $("copy-talents").textContent = "특성 코드 복사"; }, 1500);
};
$("open-import").onclick = () => { $("dlg-import").returnValue = ""; $("dlg-import").showModal(); };
$("dlg-import").onclose = () => { if ($("dlg-import").returnValue === "ok") load(() => api("/api/import", { text: $("import-text").value })); };
$("open-settings").onclick = () => {
  $("set-simc").textContent = status.simc ? `SimulationCraft ${status.simc} 사용 중` : "SimulationCraft를 찾지 못했습니다.";
  $("set-bliz").textContent = status.blizzard ? "블리자드 API 키가 저장되어 있습니다." : "블리자드 API 키가 없어 Raider.IO에서 캐릭터를 조회합니다.";
  $("set-path").value = status.simc_path; $("set-id").value = $("set-secret").value = "";
  $("dlg-settings").returnValue = ""; $("dlg-settings").showModal();
};
$("dlg-settings").onclose = async () => {
  if ($("dlg-settings").returnValue !== "ok") return;
  try {
    status = await api("/api/settings", { simc_path: $("set-path").value, blizzard_client_id: $("set-id").value, blizzard_client_secret: $("set-secret").value });
    notice(status.simc ? "설정을 저장했습니다." : "저장했지만 SimulationCraft를 찾지 못했습니다. 위치를 확인하세요.", !status.simc);
    if (cur && status.simc && !base.cur) runBase();
  } catch (e) { notice(e.message, true); }
};

(async () => {
  try {
    status = await api("/api/status");
    $("realms").innerHTML = status.realms.map(r => `<option value="${esc(r)}">`).join("");
    const keys = Object.keys(STAT_ID);
    $("f-craft").innerHTML = keys.flatMap((a, i) => keys.slice(i + 1).map(b => `<option value="${STAT_ID[a]}/${STAT_ID[b]}">${STAT_KO[a]}·${STAT_KO[b]}</option>`)).join("");
    if (!status.simc) notice("SimulationCraft를 찾지 못했습니다. 설정에서 실행 파일 위치를 지정하면 데미지를 계산합니다.", true);
  } catch (e) { notice(e.message, true); }
  const last = JSON.parse(localStorage.getItem("last") || "null");
  if (last) { $("region").value = last.region; $("realm").value = last.realm; $("name").value = last.name; }
})();
