/* Projectkluis web-app: een kleine single-page app zonder build-stap.
   Gebruikt dezelfde REST API als een agent (/api/v1). */
"use strict";

// ---------- Labels ----------
const CATEGORIES = { car: "Auto", house: "Huis", sustainable: "Duurzaam", other: "Overig" };
const CATEGORY_ICON = { car: "🚗", house: "🏠", sustainable: "🌱", other: "📦" };
const STATUSES = {
  idea: "Idee", research: "Uitzoeken", quote: "Offertes", planned: "Gepland",
  in_progress: "Bezig", done: "Klaar", dropped: "Afgevallen",
};
const URGENCIES = { must: "Moet", soon: "Binnenkort", wish: "Wens" };
const SORTS = { priority: "Prioriteit", date: "Datum", status: "Status", cost: "Kosten", updated: "Laatst gewijzigd" };
const COST_SOURCE = { chosen_quote: "gekozen offerte", estimate: "raming", quotes: "offertes", unknown: "onbekend" };
const INVEST_SOURCE = { manual: "zelf ingevuld", chosen_quote: "gekozen offerte", estimate: "midden van raming", quotes: "midden van offertes", unknown: "onbekend" };

// ---------- Helpers ----------
const $app = document.getElementById("app");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const eur0 = new Intl.NumberFormat("nl-NL", { style: "currency", currency: "EUR", maximumFractionDigits: 0 });
const eur2 = new Intl.NumberFormat("nl-NL", { style: "currency", currency: "EUR" });
function money(cents, exact = false) {
  if (cents === null || cents === undefined) return "–";
  return (exact || cents % 100 !== 0 ? eur2 : eur0).format(cents / 100);
}
function moneyRange(min, max) {
  if (min == null && max == null) return "Kosten onbekend";
  if (min === max || max == null) return money(min);
  return `${money(min)} – ${money(max)}`;
}
/** "6.500", "6500,50", "€ 1.234,5" -> centen. Leeg -> null. */
function parseMoney(v) {
  v = String(v ?? "").replace(/[€\s]/g, "");
  if (!v) return null;
  if (v.includes(",")) v = v.replace(/\./g, "").replace(",", ".");
  else if (/^\d{1,3}(\.\d{3})+$/.test(v)) v = v.replace(/\./g, "");
  const n = Number(v);
  if (!Number.isFinite(n) || n < 0) throw new Error(`"${v}" is geen geldig bedrag`);
  return Math.round(n * 100);
}
const centsToInput = (c) => (c == null ? "" : (c / 100).toLocaleString("nl-NL", { maximumFractionDigits: 2, useGrouping: false }));
function fmtDate(d) {
  if (!d) return "";
  return new Date(d + (d.length === 10 ? "T00:00:00" : "")).toLocaleDateString("nl-NL", { day: "numeric", month: "short", year: "numeric" });
}
const stars = (n) => "★".repeat(n) + "☆".repeat(5 - n);
const options = (map, sel) => Object.entries(map).map(([k, v]) => `<option value="${k}"${k === sel ? " selected" : ""}>${esc(v)}</option>`).join("");

function toast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => (t.hidden = true), 2500);
}

// ---------- API ----------
const auth = {
  get token() { return localStorage.getItem("pk_token"); },
  set token(v) { v ? localStorage.setItem("pk_token", v) : localStorage.removeItem("pk_token"); },
};

async function api(method, path, body, { raw = false } = {}) {
  const headers = {};
  if (auth.token) headers.Authorization = `Bearer ${auth.token}`;
  let payload;
  if (body instanceof FormData) payload = body;
  else if (body !== undefined) { headers["Content-Type"] = "application/json"; payload = JSON.stringify(body); }
  const res = await fetch(`/api/v1${path}`, { method, headers, body: payload });
  if (res.status === 401 && !path.startsWith("/auth/login")) {
    auth.token = null;
    location.hash = "#/login";
    throw new Error("Log opnieuw in");
  }
  if (!res.ok) {
    let msg = `Fout ${res.status}`;
    try {
      const j = await res.json();
      if (typeof j.detail === "string") msg = j.detail;
      else if (Array.isArray(j.detail)) msg = j.detail.map((d) => `${d.loc?.slice(-1)[0]}: ${d.msg}`).join("; ");
    } catch { /* geen json */ }
    throw new Error(msg);
  }
  if (raw) return res;
  return res.status === 204 ? null : res.json();
}

// ---------- Router ----------
const routes = [
  [/^#\/login$/, viewLogin, false],
  [/^#\/setup$/, viewSetup, false],
  [/^#\/?$/, viewList, true],
  [/^#\/nieuw$/, () => viewEdit(null), true],
  [/^#\/p\/(\d+)$/, (id) => viewProject(+id), true],
  [/^#\/p\/(\d+)\/bewerken$/, (id) => viewEdit(+id), true],
  [/^#\/overzicht$/, viewSummary, true],
  [/^#\/instellingen$/, viewSettings, true],
];

async function render() {
  const hash = location.hash || "#/";
  document.getElementById("topbar-action").innerHTML = "";
  document.querySelector(".fab")?.remove();
  for (const [re, fn, needsAuth] of routes) {
    const m = hash.match(re);
    if (!m) continue;
    if (needsAuth && !auth.token) {
      const { needs_setup } = await api("GET", "/auth/setup");
      location.hash = needs_setup ? "#/setup" : "#/login";
      return;
    }
    document.getElementById("tabbar").hidden = !needsAuth;
    const tab = hash.startsWith("#/overzicht") ? "summary" : hash.startsWith("#/instellingen") ? "settings" : "list";
    document.querySelectorAll(".tabbar a").forEach((a) => a.classList.toggle("active", a.dataset.tab === tab));
    try {
      await fn(...m.slice(1));
    } catch (e) {
      $app.innerHTML = `<div class="card error">${esc(e.message)}</div>`;
    }
    return;
  }
  location.hash = "#/";
}
window.addEventListener("hashchange", () => { render(); window.scrollTo(0, 0); });

// Formulier-helper: verzamelt velden en toont fouten onder het formulier.
function onSubmit(form, handler) {
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const err = form.querySelector(".error") || form.appendChild(Object.assign(document.createElement("div"), { className: "error" }));
    err.textContent = "";
    const btn = form.querySelector("button[type=submit]");
    if (btn) btn.disabled = true;
    try {
      await handler(Object.fromEntries(new FormData(form)));
    } catch (e) {
      err.textContent = e.message;
    } finally {
      if (btn) btn.disabled = false;
    }
  });
}

// ---------- Login & setup ----------
function viewLogin() {
  $app.innerHTML = `
    <h1>Inloggen</h1>
    <form class="card" id="f">
      <label for="email">E-mail</label><input id="email" name="email" type="email" autocomplete="username" required>
      <label for="pw">Wachtwoord</label><input id="pw" name="password" type="password" autocomplete="current-password" required>
      <div class="actions"><button class="btn primary block" type="submit">Inloggen</button></div>
    </form>`;
  onSubmit(document.getElementById("f"), async (d) => {
    const r = await api("POST", "/auth/login", d);
    auth.token = r.token;
    location.hash = "#/";
  });
}

async function viewSetup() {
  const { needs_setup } = await api("GET", "/auth/setup");
  if (!needs_setup) { location.hash = "#/login"; return; }
  $app.innerHTML = `
    <h1>Welkom bij Projectkluis</h1>
    <p class="muted">Maak het eerste account aan. Daarna kun je onder Instellingen een tweede account toevoegen.</p>
    <form class="card" id="f">
      <label for="name">Naam</label><input id="name" name="name" required autocomplete="name">
      <label for="email">E-mail</label><input id="email" name="email" type="email" required autocomplete="username">
      <label for="pw">Wachtwoord</label><input id="pw" name="password" type="password" minlength="8" required autocomplete="new-password">
      <div class="hint">Minimaal 8 tekens.</div>
      <div class="actions"><button class="btn primary block" type="submit">Account aanmaken</button></div>
    </form>`;
  onSubmit(document.getElementById("f"), async (d) => {
    const r = await api("POST", "/auth/setup", d);
    auth.token = r.token;
    location.hash = "#/";
  });
}

// ---------- Projectenlijst ----------
const listState = JSON.parse(localStorage.getItem("pk_list") || '{"sort":"priority","category":"","showClosed":false}');
const saveListState = () => localStorage.setItem("pk_list", JSON.stringify(listState));

function projectCard(p) {
  const closed = p.status === "done" || p.status === "dropped";
  const date = p.target_date ? fmtDate(p.target_date) : p.target_note;
  return `
    <a class="card project-card${closed ? " closed" : ""}" href="#/p/${p.id}">
      <div class="row1">
        <div class="title">${closed ? "" : `<span class="rank" title="Prioriteit">${p.priority_rank}</span>`}${CATEGORY_ICON[p.category]} ${esc(p.title)}</div>
        <div class="cost">${esc(moneyRange(p.expected_cost.min_cents, p.expected_cost.max_cents))}</div>
      </div>
      <div class="meta">
        <span class="badge ${p.urgency}">${URGENCIES[p.urgency]}</span>
        <span class="badge">${STATUSES[p.status]}</span>
        <span class="stars" title="Waarde ${p.value_score} van 5">${stars(p.value_score)}</span>
        ${date ? `<span class="small muted">📅 ${esc(date)}</span>` : ""}
        ${p.payback_years != null ? `<span class="badge" title="Terugverdientijd">↺ ${p.payback_years.toLocaleString("nl-NL")} jr</span>` : ""}
        ${p.pro_count || p.con_count ? `<span class="small muted">+${p.pro_count} / −${p.con_count}</span>` : ""}
        ${p.quote_count ? `<span class="small muted">${p.quote_count} offerte${p.quote_count > 1 ? "s" : ""}</span>` : ""}
      </div>
    </a>`;
}

async function viewList() {
  const params = new URLSearchParams({ sort: listState.sort });
  if (listState.category) params.set("category", listState.category);
  if (!listState.showClosed) params.set("open_only", "true");
  const projects = await api("GET", `/projects?${params}`);
  const chips = [["", "Alles"], ...Object.entries(CATEGORIES)]
    .map(([k, v]) => `<button class="chip${listState.category === k ? " on" : ""}" data-cat="${k}">${k ? CATEGORY_ICON[k] + " " : ""}${v}</button>`).join("");
  $app.innerHTML = `
    <div class="chips">${chips}</div>
    <div class="toolbar">
      <select id="sort" aria-label="Sorteren" style="width:auto;flex:1">${Object.entries(SORTS).map(([k, v]) => `<option value="${k}"${k === listState.sort ? " selected" : ""}>Sorteer: ${v}</option>`).join("")}</select>
      <button class="chip${listState.showClosed ? " on" : ""}" id="closed">Ook afgerond</button>
    </div>
    ${projects.length ? projects.map(projectCard).join("") : `<div class="empty">Nog geen projecten hier.<br><br><a class="btn primary" href="#/nieuw">Eerste project toevoegen</a></div>`}`;
  document.body.insertAdjacentHTML("beforeend", `<a class="fab" href="#/nieuw" aria-label="Nieuw project">+</a>`);
  $app.querySelectorAll("[data-cat]").forEach((b) => b.addEventListener("click", () => { listState.category = b.dataset.cat; saveListState(); render(); }));
  document.getElementById("sort").addEventListener("change", (e) => { listState.sort = e.target.value; saveListState(); render(); });
  document.getElementById("closed").addEventListener("click", () => { listState.showClosed = !listState.showClosed; saveListState(); render(); });
}

// ---------- Project bewerken / nieuw ----------
async function viewEdit(id) {
  const p = id ? await api("GET", `/projects/${id}`) : {
    title: "", category: "other", description: "", status: "idea", urgency: "wish", value_score: 3,
    target_date: null, target_note: "", cost_min_cents: null, cost_max_cents: null, link: "",
  };
  $app.innerHTML = `
    <h1>${id ? "Project bewerken" : "Nieuw project"}</h1>
    <form class="card" id="f">
      <label for="title">Titel</label><input id="title" name="title" required maxlength="200" value="${esc(p.title)}" placeholder="Bijv. Thuisbatterij">
      <div class="grid2">
        <div><label for="category">Categorie</label><select id="category" name="category">${options(CATEGORIES, p.category)}</select></div>
        <div><label for="status">Status</label><select id="status" name="status">${options(STATUSES, p.status)}</select></div>
      </div>
      <div class="grid2">
        <div><label for="urgency">Urgentie</label><select id="urgency" name="urgency">${options(URGENCIES, p.urgency)}</select></div>
        <div><label for="value_score">Waarde (1-5)</label><select id="value_score" name="value_score">${[1, 2, 3, 4, 5].map((n) => `<option value="${n}"${n === p.value_score ? " selected" : ""}>${stars(n)} ${n}</option>`).join("")}</select></div>
      </div>
      <div class="hint">Moet = noodzakelijk (kapotte cv-ketel), Wens = leuk om te hebben (nieuwe keuken).</div>
      <div class="grid2">
        <div><label for="cmin">Kosten vanaf (€)</label><input id="cmin" name="cost_min" inputmode="decimal" value="${centsToInput(p.cost_min_cents)}" placeholder="4.000"></div>
        <div><label for="cmax">Kosten tot (€)</label><input id="cmax" name="cost_max" inputmode="decimal" value="${centsToInput(p.cost_max_cents)}" placeholder="6.000"></div>
      </div>
      <div class="grid2">
        <div><label for="target_date">Gewenste datum</label><input id="target_date" name="target_date" type="date" value="${esc(p.target_date || "")}"></div>
        <div><label for="target_note">Of omschrijving</label><input id="target_note" name="target_note" maxlength="200" value="${esc(p.target_note)}" placeholder="voor de zomer"></div>
      </div>
      <label for="description">Omschrijving</label><textarea id="description" name="description">${esc(p.description)}</textarea>
      <label for="link">Link</label><input id="link" name="link" type="url" value="${esc(p.link)}" placeholder="https://">
      <div class="actions">
        <button class="btn primary" type="submit">Opslaan</button>
        <a class="btn" href="${id ? `#/p/${id}` : "#/"}">Annuleren</a>
      </div>
    </form>`;
  onSubmit(document.getElementById("f"), async (d) => {
    const body = {
      title: d.title.trim(), category: d.category, status: d.status, urgency: d.urgency,
      value_score: +d.value_score, description: d.description, link: d.link.trim(),
      target_date: d.target_date || null, target_note: d.target_note.trim(),
      cost_min_cents: parseMoney(d.cost_min), cost_max_cents: parseMoney(d.cost_max),
    };
    const saved = id ? await api("PATCH", `/projects/${id}`, body) : await api("POST", "/projects", body);
    toast("Opgeslagen");
    location.hash = `#/p/${saved.id}`;
  });
}

// ---------- Projectpagina ----------
async function viewProject(id) {
  const p = await api("GET", `/projects/${id}`);
  const base = `/projects/${id}`;
  document.getElementById("topbar-action").innerHTML = `<a class="btn small" href="#/p/${id}/bewerken">Bewerken</a>`;
  const date = [p.target_date ? fmtDate(p.target_date) : "", p.target_note].filter(Boolean).join(" · ");
  const pros = p.pros_cons.filter((x) => x.kind === "pro");
  const cons = p.pros_cons.filter((x) => x.kind === "con");
  const s = p.sustainability || {};
  const pb = p.payback;
  const showSustain = p.category === "sustainable" || p.sustainability;

  const pcList = (items, kind) => items.length ? `<ul class="list">${items.map((x) => `
      <li><span class="grow procon-${kind}">${esc(x.text)} <span class="weight">${"●".repeat(x.weight)}</span></span>
      <button class="btn small icon" data-del-pc="${x.id}" aria-label="Verwijderen">✕</button></li>`).join("")}</ul>`
    : `<p class="muted small">Nog geen ${kind === "pro" ? "pluspunten" : "minpunten"}.</p>`;

  $app.innerHTML = `
    <h1>${CATEGORY_ICON[p.category]} ${esc(p.title)}</h1>
    <div class="card">
      <div class="meta" style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px">
        <span class="badge ${p.urgency}">${URGENCIES[p.urgency]}</span>
        <span class="badge">${STATUSES[p.status]}</span>
        <span class="badge">${CATEGORIES[p.category]}</span>
        <span class="stars">${stars(p.value_score)}</span>
      </div>
      <dl class="kv">
        <dt>Prioriteit</dt><dd>#${p.priority_rank}</dd>
        <dt>Verwachte kosten</dt><dd>${esc(moneyRange(p.expected_cost.min_cents, p.expected_cost.max_cents))}<div class="small muted">${COST_SOURCE[p.expected_cost.source]}</div></dd>
        ${p.cost_min_cents != null || p.cost_max_cents != null ? `<dt>Eigen raming</dt><dd>${esc(moneyRange(p.cost_min_cents, p.cost_max_cents))}</dd>` : ""}
        ${date ? `<dt>Gewenst</dt><dd>${esc(date)}</dd>` : ""}
        <dt>Plus/min</dt><dd>${p.pro_con_balance > 0 ? "+" : ""}${p.pro_con_balance}</dd>
      </dl>
      ${p.description ? `<p style="white-space:pre-wrap">${esc(p.description)}</p>` : ""}
      ${p.link ? `<p><a href="${esc(p.link)}" target="_blank" rel="noopener noreferrer">${esc(p.link)}</a></p>` : ""}
      <label for="quick-status">Status snel wijzigen</label>
      <select id="quick-status">${options(STATUSES, p.status)}</select>
      <p class="small muted">Aangemaakt door ${esc(p.created_by || "?")} · laatst gewijzigd door ${esc(p.updated_by || "?")} op ${fmtDate(p.updated_at.slice(0, 10))}</p>
    </div>

    <div class="two-col">
      <div class="card">
        <h2>Pluspunten</h2>${pcList(pros, "pro")}
      </div>
      <div class="card">
        <h2>Minpunten</h2>${pcList(cons, "con")}
      </div>
    </div>
    <form class="card inline-form" id="pc-form">
      <div class="seg" role="group" aria-label="Soort punt">
        <button type="button" data-kind="pro" class="on">+ Pluspunt</button><button type="button" data-kind="con">− Minpunt</button>
      </div>
      <input name="text" required maxlength="500" placeholder="Bijv. bespaart op energierekening" aria-label="Punt">
      <select name="weight" aria-label="Gewicht"><option value="1">Gewicht: klein</option><option value="2" selected>Gewicht: normaal</option><option value="3">Gewicht: zwaar</option></select>
      <button class="btn" type="submit">Punt toevoegen</button>
    </form>

    <div class="card">
      <h2>Offertes</h2>
      ${p.quotes.length ? `<ul class="list">${p.quotes.map((q) => `
        <li class="quote${q.chosen ? " chosen" : ""}">
          <div class="grow">
            <div><strong>${esc(q.supplier)}</strong> · ${money(q.amount_cents, true)} ${q.chosen ? '<span class="badge good">gekozen</span>' : ""} ${q.expired ? '<span class="badge bad">verlopen</span>' : ""}</div>
            <div class="small muted">${[q.quote_date ? fmtDate(q.quote_date) : "", q.valid_until ? `geldig tot ${fmtDate(q.valid_until)}` : ""].filter(Boolean).join(" · ")}</div>
            ${q.note ? `<div class="small">${esc(q.note)}</div>` : ""}
            <div class="actions" style="margin-top:6px">
              ${q.chosen ? `<button class="btn small" data-unchoose="${q.id}">Niet meer gekozen</button>` : `<button class="btn small" data-choose="${q.id}">Kies deze</button>`}
              ${q.attachment_url ? `<button class="btn small" data-open="${q.id}">📎 ${esc(q.attachment_name)}</button>` : `<label class="btn small" style="margin:0">📎 Bijlage<input type="file" accept="application/pdf,image/*" data-upload="${q.id}" hidden></label>`}
              <button class="btn small danger" data-del-quote="${q.id}">Verwijderen</button>
            </div>
          </div>
        </li>`).join("")}</ul>` : `<p class="muted small">Nog geen offertes.</p>`}
      <details>
        <summary>Offerte toevoegen</summary>
        <form class="inline-form" id="quote-form">
          <input name="supplier" required placeholder="Leverancier" aria-label="Leverancier">
          <input name="amount" required inputmode="decimal" placeholder="Bedrag incl. btw (€)" aria-label="Bedrag">
          <div class="grid2">
            <div><label>Datum</label><input name="quote_date" type="date"></div>
            <div><label>Geldig tot</label><input name="valid_until" type="date"></div>
          </div>
          <input name="note" placeholder="Notitie (optioneel)" aria-label="Notitie">
          <button class="btn" type="submit">Offerte opslaan</button>
        </form>
      </details>
    </div>

    <div class="card" id="sustain">
      <h2>🌱 Duurzaamheid en terugverdientijd</h2>
      ${pb ? `
        <div class="big-number ${pb.pays_back_within_lifetime === false ? "payback-bad" : "payback-ok"}">${pb.payback_years != null ? `${pb.payback_years.toLocaleString("nl-NL")} jaar` : "–"}</div>
        <dl class="kv" style="margin:8px 0 12px">
          <dt>Investering</dt><dd>${money(pb.investment_cents)}<div class="small muted">${INVEST_SOURCE[pb.investment_source]}</div></dd>
          <dt>Subsidie</dt><dd>${money(s.subsidy_cents)}</dd>
          <dt>Netto investering</dt><dd>${money(pb.net_investment_cents)}</dd>
          <dt>Besparing per jaar</dt><dd>${money(s.annual_savings_cents)}</dd>
          ${s.lifetime_years ? `<dt>Levensduur</dt><dd>${s.lifetime_years} jaar</dd>` : ""}
          ${pb.lifetime_net_savings_cents != null ? `<dt>Netto over levensduur</dt><dd class="${pb.lifetime_net_savings_cents >= 0 ? "payback-ok" : "payback-bad"}">${money(pb.lifetime_net_savings_cents)}</dd>` : ""}
        </dl>` : `<p class="muted small">Vul de besparing per jaar in om de terugverdientijd te berekenen.</p>`}
      <details ${showSustain && !pb ? "open" : ""}>
        <summary>${pb ? "Gegevens aanpassen" : "Gegevens invullen"}</summary>
        <form class="inline-form" id="sustain-form">
          <div class="grid2">
            <div><label>Investering (€)</label><input name="investment" inputmode="decimal" value="${centsToInput(s.investment_cents)}" placeholder="auto"></div>
            <div><label>Subsidie (€)</label><input name="subsidy" inputmode="decimal" value="${centsToInput(s.subsidy_cents)}" placeholder="0"></div>
          </div>
          <div class="hint">Investering leeg laten = gekozen offerte, of anders het midden van de raming.</div>
          <div class="grid2">
            <div><label>Besparing per jaar (€)</label><input name="savings" inputmode="decimal" value="${centsToInput(s.annual_savings_cents)}"></div>
            <div><label>Levensduur (jaar)</label><input name="lifetime" type="number" min="1" max="100" value="${s.lifetime_years ?? ""}"></div>
          </div>
          <input name="note" placeholder="Aannames, bijv. 30 ct/kWh" value="${esc(s.note || "")}" aria-label="Aannames">
          <div class="actions" style="margin-top:4px">
            <button class="btn" type="submit">Berekenen</button>
            ${p.sustainability ? `<button class="btn danger" type="button" id="del-sustain">Verwijderen</button>` : ""}
          </div>
        </form>
      </details>
    </div>

    <div class="actions"><button class="btn danger" id="del-project">Project verwijderen</button></div>`;

  const reload = () => viewProject(id);
  const guard = (fn) => async (...a) => { try { await fn(...a); } catch (e) { toast(e.message); } };

  document.getElementById("quick-status").addEventListener("change", guard(async (e) => {
    await api("PATCH", base, { status: e.target.value }); toast("Status bijgewerkt"); reload();
  }));

  // Plus/min
  let kind = "pro";
  const pcForm = document.getElementById("pc-form");
  pcForm.querySelectorAll("[data-kind]").forEach((b) => b.addEventListener("click", () => {
    kind = b.dataset.kind;
    pcForm.querySelectorAll("[data-kind]").forEach((x) => x.classList.toggle("on", x === b));
  }));
  onSubmit(pcForm, async (d) => { await api("POST", `${base}/pros-cons`, { kind, text: d.text.trim(), weight: +d.weight }); reload(); });
  $app.querySelectorAll("[data-del-pc]").forEach((b) => b.addEventListener("click", guard(async () => {
    await api("DELETE", `${base}/pros-cons/${b.dataset.delPc}`); reload();
  })));

  // Offertes
  onSubmit(document.getElementById("quote-form"), async (d) => {
    await api("POST", `${base}/quotes`, {
      supplier: d.supplier.trim(), amount_cents: parseMoney(d.amount), note: d.note,
      quote_date: d.quote_date || null, valid_until: d.valid_until || null,
    });
    toast("Offerte toegevoegd"); reload();
  });
  $app.querySelectorAll("[data-choose]").forEach((b) => b.addEventListener("click", guard(async () => { await api("PATCH", `${base}/quotes/${b.dataset.choose}`, { chosen: true }); reload(); })));
  $app.querySelectorAll("[data-unchoose]").forEach((b) => b.addEventListener("click", guard(async () => { await api("PATCH", `${base}/quotes/${b.dataset.unchoose}`, { chosen: false }); reload(); })));
  $app.querySelectorAll("[data-del-quote]").forEach((b) => b.addEventListener("click", guard(async () => {
    if (!confirm("Offerte verwijderen?")) return;
    await api("DELETE", `${base}/quotes/${b.dataset.delQuote}`); reload();
  })));
  $app.querySelectorAll("[data-upload]").forEach((inp) => inp.addEventListener("change", guard(async () => {
    if (!inp.files[0]) return;
    const fd = new FormData(); fd.append("file", inp.files[0]);
    await api("PUT", `${base}/quotes/${inp.dataset.upload}/attachment`, fd); toast("Bijlage opgeslagen"); reload();
  })));
  $app.querySelectorAll("[data-open]").forEach((b) => b.addEventListener("click", guard(async () => {
    // Bijlage ophalen met token en openen als blob (een gewone link stuurt geen token mee).
    const win = window.open("", "_blank");
    const res = await api("GET", `${base}/quotes/${b.dataset.open}/attachment`, undefined, { raw: true });
    const url = URL.createObjectURL(await res.blob());
    if (win) win.location = url; else location.href = url;
  })));

  // Duurzaamheid
  onSubmit(document.getElementById("sustain-form"), async (d) => {
    await api("PUT", `${base}/sustainability`, {
      investment_cents: parseMoney(d.investment), subsidy_cents: parseMoney(d.subsidy) ?? 0,
      annual_savings_cents: parseMoney(d.savings), lifetime_years: d.lifetime ? +d.lifetime : null, note: d.note,
    });
    reload();
  });
  document.getElementById("del-sustain")?.addEventListener("click", guard(async () => { await api("DELETE", `${base}/sustainability`); reload(); }));

  document.getElementById("del-project").addEventListener("click", guard(async () => {
    if (!confirm(`"${p.title}" definitief verwijderen?`)) return;
    await api("DELETE", base); toast("Verwijderd"); location.hash = "#/";
  }));
}

// ---------- Overzicht ----------
async function viewSummary() {
  const s = await api("GET", "/summary");
  const yearLabel = (y) => (y == null ? "Zonder datum" : String(y));
  const range = (t) => (t.count ? moneyRange(t.min_cents, t.max_cents) : "–");
  $app.innerHTML = `
    <h1>Overzicht</h1>
    <p class="muted">${s.open_project_count} open project${s.open_project_count === 1 ? "" : "en"}. Kosten op basis van gekozen offerte, anders de raming.</p>
    ${s.by_year.map((b) => {
      const tot = b.total.max_cents || 1;
      return `
      <div class="card">
        <h2>${yearLabel(b.year)} <span class="muted small">· ${b.total.count} project${b.total.count === 1 ? "" : "en"}</span></h2>
        <div class="big-number">${esc(range(b.total))}</div>
        <div class="bar" aria-hidden="true">${["must", "soon", "wish"].map((k) => `<span class="${k}" style="width:${(b[k].max_cents / tot) * 100}%"></span>`).join("")}</div>
        <table class="totals">
          <thead><tr><th>Urgentie</th><th>Aantal</th><th>Kosten</th></tr></thead>
          <tbody>${["must", "soon", "wish"].map((k) => `<tr><td><span class="badge ${k}">${URGENCIES[k]}</span></td><td>${b[k].count}</td><td>${esc(range(b[k]))}</td></tr>`).join("")}</tbody>
        </table>
        ${b.unknown_cost_count ? `<p class="small muted">${b.unknown_cost_count} project(en) zonder bekende kosten.</p>` : ""}
      </div>`;
    }).join("") || `<div class="empty">Nog geen open projecten.</div>`}
    <div class="card">
      <h2>Per status</h2>
      <dl class="kv">${Object.entries(s.by_status).map(([k, v]) => `<dt>${STATUSES[k]}</dt><dd>${v}</dd>`).join("")}</dl>
    </div>
    ${s.top_priorities.length ? `<h2>Top-prioriteiten</h2>${s.top_priorities.slice(0, 5).map(projectCard).join("")}` : ""}`;
}

// ---------- Instellingen ----------
async function viewSettings() {
  const [me, users, tokens] = await Promise.all([api("GET", "/auth/me"), api("GET", "/users"), api("GET", "/tokens")]);
  $app.innerHTML = `
    <h1>Instellingen</h1>
    <div class="card">
      <h2>Ingelogd als ${esc(me.name)}</h2>
      <p class="muted small">${esc(me.email)}</p>
      <details><summary>Wachtwoord wijzigen</summary>
        <form class="inline-form" id="pw-form">
          <input name="current_password" type="password" required placeholder="Huidig wachtwoord" autocomplete="current-password" aria-label="Huidig wachtwoord">
          <input name="new_password" type="password" minlength="8" required placeholder="Nieuw wachtwoord (min. 8)" autocomplete="new-password" aria-label="Nieuw wachtwoord">
          <button class="btn" type="submit">Wijzigen</button>
        </form>
      </details>
      <div class="actions"><button class="btn" id="logout">Uitloggen</button></div>
    </div>

    <div class="card">
      <h2>Gebruikers</h2>
      <ul class="list">${users.map((u) => `<li><span class="grow">${esc(u.name)} <span class="muted small">${esc(u.email)}</span></span>
        ${u.id !== me.id ? `<button class="btn small danger" data-del-user="${u.id}">Verwijderen</button>` : ""}</li>`).join("")}</ul>
      <details><summary>Gebruiker toevoegen</summary>
        <form class="inline-form" id="user-form">
          <input name="name" required placeholder="Naam" aria-label="Naam">
          <input name="email" type="email" required placeholder="E-mail" aria-label="E-mail">
          <input name="password" type="password" minlength="8" required placeholder="Wachtwoord (min. 8)" autocomplete="new-password" aria-label="Wachtwoord">
          <button class="btn" type="submit">Toevoegen</button>
        </form>
      </details>
    </div>

    <div class="card">
      <h2>API-tokens</h2>
      <p class="small muted">Voor een AI-agent of script. Stuur mee als <code>Authorization: Bearer &lt;token&gt;</code>.
        Documentatie: <a href="/api/docs" target="_blank">/api/docs</a> · <a href="/api/openapi.json" target="_blank">openapi.json</a></p>
      <div id="new-token"></div>
      ${tokens.length ? `<ul class="list">${tokens.map((t) => `<li><span class="grow">${esc(t.name)}<div class="small muted">${esc(t.prefix)}… · ${t.last_used_at ? "laatst gebruikt " + fmtDate(t.last_used_at.slice(0, 10)) : "nog niet gebruikt"}</div></span>
        <button class="btn small danger" data-revoke="${t.id}">Intrekken</button></li>`).join("")}</ul>` : `<p class="muted small">Nog geen tokens.</p>`}
      <form class="inline-form" id="token-form">
        <input name="name" required maxlength="100" placeholder="Naam, bijv. Claude agent" aria-label="Tokennaam">
        <button class="btn" type="submit">Token aanmaken</button>
      </form>
    </div>

    <div class="card">
      <h2>Back-up</h2>
      <p class="small muted">Download alle projecten, offertes en punten als JSON. Bijlagen staan in de map <code>uploads</code> op het Docker-volume.</p>
      <button class="btn" id="export">Exporteer JSON</button>
    </div>`;

  const guard = (fn) => async (...a) => { try { await fn(...a); } catch (e) { toast(e.message); } };
  onSubmit(document.getElementById("pw-form"), async (d) => { await api("POST", "/auth/password", d); toast("Wachtwoord gewijzigd"); viewSettings(); });
  onSubmit(document.getElementById("user-form"), async (d) => { await api("POST", "/users", d); toast("Gebruiker toegevoegd"); viewSettings(); });
  onSubmit(document.getElementById("token-form"), async (d) => {
    const t = await api("POST", "/tokens", { name: d.name });
    await viewSettings();
    document.getElementById("new-token").innerHTML = `
      <p><strong>Kopieer dit token nu.</strong> Het wordt maar één keer getoond.</p>
      <div class="token-box" id="tok">${esc(t.token)}</div>
      <div class="actions"><button class="btn small" id="copy">Kopiëren</button></div>`;
    document.getElementById("copy").addEventListener("click", () => navigator.clipboard?.writeText(t.token).then(() => toast("Gekopieerd")));
  });
  $app.querySelectorAll("[data-revoke]").forEach((b) => b.addEventListener("click", guard(async () => {
    if (!confirm("Token intrekken? Een agent die dit token gebruikt verliest toegang.")) return;
    await api("DELETE", `/tokens/${b.dataset.revoke}`); viewSettings();
  })));
  $app.querySelectorAll("[data-del-user]").forEach((b) => b.addEventListener("click", guard(async () => {
    if (!confirm("Gebruiker verwijderen?")) return;
    await api("DELETE", `/users/${b.dataset.delUser}`); viewSettings();
  })));
  document.getElementById("logout").addEventListener("click", guard(async () => {
    try { await api("POST", "/auth/logout"); } finally { auth.token = null; location.hash = "#/login"; }
  }));
  document.getElementById("export").addEventListener("click", guard(async () => {
    const data = await api("GET", "/export");
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: `projectkluis-${new Date().toISOString().slice(0, 10)}.json` });
    a.click();
  }));
}

render();
