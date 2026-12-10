(function () {
  "use strict";

  const CFG = window.SITE_CONFIG || {};
  const PER_PAGE = 60;
  const FORMATS = ["svg", "pdf"];

  const state = {
    q: "",
    pack: "",
    cat: "",
    formats: new Set(FORMATS),
    sort: "relevance",
    shown: 0,
    otherCats: new Set(),
  };

  let DATA = null;
  let ITEMS = [];
  let VIEW = [];
  let debounceTimer = null;

  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
  ));
  const norm = (s) => String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

  function tokenize(q) {
    return norm(q).replace(/[^\p{L}\p{N}+]+/gu, " ").split(/\s+/).filter(Boolean).slice(0, 8);
  }

  function fmtBytes(n) {
    n = Number(n) || 0;
    if (n <= 0) return "0 B";
    const units = ["B", "KB", "MB", "GB"];
    let i = 0;
    while (n >= 1024 && i < units.length - 1) { n /= 1024; i++; }
    return (n >= 10 || i === 0 ? n.toFixed(0) : n.toFixed(1)) + " " + units[i];
  }

  function nf(n) {
    try { return Number(n).toLocaleString("es-AR"); } catch (_) { return String(n); }
  }

  function prettyCat(s) {
    const raw = String(s == null ? "" : s);
    const out = raw
      .replace(/_/g, " ")
      .replace(/(?<=\w)-(?=\w)/g, " ")
      .replace(/\b(master|lasercut|laser cut)\b/gi, " ")
      .replace(/\s+/g, " ")
      .trim();
    return out || raw;
  }

  /* ---------------- configuración ---------------- */

  function applyConfig() {
    const d = CFG.donation || {};
    const ok = !!(d.enabled && d.url && !/TU-USUARIO/i.test(d.url));
    window.__donationEnabled = ok;

    const top = $("donateTop");
    const foot = $("donateFooter");
    const detail = $("detailDonate");
    if (ok) {
      if (top) { top.hidden = false; top.href = d.url; top.textContent = d.label || "Invitame un cafecito"; }
      if (foot) { foot.hidden = false; foot.href = d.url; }
      const dd = $("donateDetail");
      if (dd) dd.href = d.url;
      if (detail) detail.hidden = false;
    } else {
      if (top) top.hidden = true;
      if (foot) foot.hidden = true;
      if (detail) detail.hidden = true;
      if (d.enabled) console.warn("Cafecito: reemplazá TU-USUARIO en assets/config.js para activar el botón.");
    }

    if (CFG.footerNote) $("footerNote").textContent = CFG.footerNote;

    if (CFG.previewNotice) {
      $("noticeText").textContent = CFG.noticeText || "Vista previa local.";
      $("notice").hidden = false;
      const meta = document.createElement("meta");
      meta.name = "robots";
      meta.content = "noindex, nofollow";
      document.head.appendChild(meta);
    }
  }

  /* ---------------- datos ---------------- */

  async function init() {
    applyConfig();
    bindStaticUI();

    try {
      const res = await fetch("./data/catalog.json", { cache: "no-cache" });
      if (!res.ok) throw new Error("HTTP " + res.status);
      DATA = await res.json();
    } catch (err) {
      const loader = $("loader");
      if (loader) loader.innerHTML = "<p>No se pudo cargar el catálogo.</p><p class='footer-note'>" + esc(err.message) + "</p>";
      showStatus("Error al cargar data/catalog.json. Verificá que el archivo exista y que estés abriendo la web desde un servidor (no con file://).");
      return;
    }

    ITEMS = (DATA.items || []).map((it, i) => {
      const t = norm(it.t), c = norm(it.c), p = norm(it.p);
      const names = (it.fl || []).map((f) => norm(f.n)).join(" ");
      return {
        ...it,
        _i: i,
        _t: t,
        _c: c,
        _p: p,
        _s: [t, c, p, names, (it.f || []).join(" "), it.m ? "manual catalogo" : ""].join(" "),
        _score: 0,
      };
    });

    renderStats();
    readURL();
    validateURLState();
    renderPacks();
    renderCategories();
    updateSortUI();
    updateFormatUI();
    if ($("search")) $("search").value = state.q;
    if ($("searchClear")) $("searchClear").hidden = !state.q;

    const loader = $("loader");
    if (loader) loader.remove();

    apply();
  }

  function validateURLState() {
    const packs = DATA.packs || [];
    if (state.pack && !packs.some((p) => p.id === state.pack)) state.pack = "";
  }

  function packLabel(pid) {
    const p = (DATA.packs || []).find((x) => x.id === pid);
    return p ? p.label : "";
  }

  function renderStats() {
    const m = DATA.meta || {};
    $("statDesigns").textContent = nf(m.total || ITEMS.length);
    $("statPacks").textContent = nf((DATA.packs || []).length);
    $("statCats").textContent = nf((DATA.categories || []).length);
    $("statSize").textContent = fmtBytes((m.totalBytes || 0) + (m.thumbBytes || 0));
    $("heroTotal").textContent = nf(m.total || ITEMS.length);
  }

  /* ---------------- filtros ---------------- */

  function renderPacks() {
    const wrap = $("packChips");
    if (!wrap) return;
    const packs = DATA.packs || [];
    const all = ITEMS.length;
    const parts = [
      `<button class="chip" type="button" data-pack="" aria-pressed="${state.pack === ""}">Todos <span class="n">${nf(all)}</span></button>`,
    ];
    for (const p of packs) {
      parts.push(`<button class="chip" type="button" data-pack="${esc(p.id)}" aria-pressed="${state.pack === p.id}">${esc(p.label)} <span class="n">${nf(p.count)}</span></button>`);
    }
    wrap.innerHTML = parts.join("");
  }

  function renderCategories() {
    const sel = $("category");
    if (!sel) return;
    const cats = (DATA.categories || []).filter((c) => !state.pack || c.pack === packLabel(state.pack));
    const sorted = cats.slice().sort((a, b) => b.count - a.count || a.name.localeCompare(b.name, "es"));
    const listed = [];
    const others = [];
    for (const c of sorted) {
      if (c.count >= 2) listed.push(c);
      else others.push(c);
    }
    state.otherCats = new Set(others.map((c) => c.name));
    const current = state.cat;
    const opts = ['<option value="">Todas las categorías</option>'];
    for (const c of listed) {
      opts.push(`<option value="${esc(c.name)}">${esc(prettyCat(c.name))} (${nf(c.count)})</option>`);
    }
    if (others.length) {
      const total = others.reduce((a, c) => a + c.count, 0);
      opts.push(`<option value="__otros__">Otras categorías (${nf(total)})</option>`);
    }
    sel.innerHTML = opts.join("");
    const exists = current === "__otros__" ? others.length > 0 : listed.some((c) => c.name === current);
    state.cat = exists ? current : "";
    sel.value = state.cat;
  }

  function updateFormatUI() {
    document.querySelectorAll("[data-format]").forEach((btn) => {
      btn.setAttribute("aria-pressed", String(state.formats.has(btn.dataset.format)));
    });
  }

  function updateSortUI() {
    const sel = $("sort");
    if (sel) sel.value = state.sort;
  }

  function toggleFormat(fmt) {
    if (state.formats.size === FORMATS.length) {
      state.formats = new Set([fmt]);
    } else if (state.formats.size === 1 && state.formats.has(fmt)) {
      state.formats = new Set(FORMATS);
    } else {
      state.formats.add(fmt);
    }
    updateFormatUI();
    apply();
  }

  /* ---------------- búsqueda y render ---------------- */

  function scoreIt(it, tokens) {
    let s = 0;
    for (const tok of tokens) {
      if (it._t === tok) s += 14;
      else if (it._t.startsWith(tok)) s += 8;
      else if (it._t.includes(tok)) s += 5;
      if (it._c.includes(tok)) s += 2;
      if (it._p.includes(tok)) s += 1;
    }
    if (tokens.length > 1 && it._t.includes(tokens.join(" "))) s += 8;
    return s;
  }

  function apply() {
    if (!DATA) return;
    const tokens = tokenize(state.q);
    const oneFmt = state.formats.size === 1 ? Array.from(state.formats)[0] : null;
    const list = [];

    for (const it of ITEMS) {
      if (state.pack && it.pid !== state.pack) continue;
      if (state.cat === "__otros__") {
        if (!state.otherCats || !state.otherCats.has(it.c)) continue;
      } else if (state.cat && it.c !== state.cat) continue;
      if (oneFmt && !(it.f || []).includes(oneFmt)) continue;
      if (tokens.length && !tokens.every((t) => it._s.includes(t))) continue;
      if (tokens.length) it._score = scoreIt(it, tokens);
      list.push(it);
    }

    if (state.sort === "az") {
      list.sort((a, b) => a.t.localeCompare(b.t, "es"));
    } else if (state.sort === "pack") {
      list.sort((a, b) => (a.p + " · " + a.c + " · " + a.t).localeCompare(b.p + " · " + b.c + " · " + b.t, "es"));
    } else if (tokens.length) {
      list.sort((a, b) => (b._score - a._score) || (a._i - b._i));
    } else {
      list.sort((a, b) => a._i - b._i);
    }

    VIEW = list;
    state.shown = 0;
    const grid = $("grid");
    grid.innerHTML = "";
    $("resultCount").textContent = nf(list.length);
    $("resultLabel").textContent = list.length === 1 ? "diseño" : "diseños";
    $("empty").hidden = list.length !== 0;
    $("loadMore").hidden = true;

    renderMore();
    writeURL();
  }

  function renderMore() {
    const grid = $("grid");
    const end = Math.min(state.shown + PER_PAGE, VIEW.length);
    if (end <= state.shown) { $("loadMore").hidden = true; return; }

    const frag = document.createDocumentFragment();
    for (let i = state.shown; i < end; i++) frag.appendChild(cardEl(VIEW[i]));
    grid.appendChild(frag);
    state.shown = end;
    $("loadMore").hidden = state.shown >= VIEW.length;
  }

  function cardEl(it) {
    const el = document.createElement("article");
    el.className = "card";
    el.tabIndex = 0;
    el.dataset.id = it.id;
    el.setAttribute("role", "listitem");
    el.setAttribute("aria-label", it.t + ". Abrir detalle y descargar.");

    const files = it.fl || [];
    const total = files.reduce((a, f) => a + (Number(f.s) || 0), 0);
    const first = files[0];
    const badges = (it.f || []).map((f) => `<span class="badge ${esc(f)}">${esc(f.toUpperCase())}</span>`).join("")
      + (it.m ? '<span class="badge manual">Manual</span>' : "");

    el.innerHTML = `
      <div class="card-media ${it.th ? "" : "noimg"}">
        ${it.th ? `<img src="./${esc(it.th)}" alt="" loading="lazy" decoding="async">` : ""}
        <span class="placeholder">LASER</span>
        <div class="badges">${badges}</div>
      </div>
      <div class="card-body">
        <h3 class="card-title">${esc(it.t)}</h3>
        <p class="card-meta"><span>${esc(prettyCat(it.c))}</span><span class="dot">·</span><span>${esc(it.p)}</span></p>
        <div class="card-foot">
          <span class="card-size">${files.length} archivo${files.length === 1 ? "" : "s"} · ${fmtBytes(total)}</span>
          ${first ? `<a class="card-dl" href="./${esc(first.u)}" download="${esc(first.n)}" aria-label="Descargar ${esc(it.t)}">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3v12m0 0 4-4m-4 4-4-4M4 19h16"/></svg>Descargar</a>` : ""}
        </div>
      </div>`;

    const dl = el.querySelector(".card-dl");
    if (dl) dl.addEventListener("click", (e) => e.stopPropagation());

    const img = el.querySelector("img");
    if (img) img.addEventListener("error", () => {
      img.remove();
      const media = el.querySelector(".card-media");
      if (media) media.classList.add("noimg");
    });

    el.addEventListener("click", () => openDetail(it));
    el.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openDetail(it); }
    });
    return el;
  }

  /* ---------------- detalle ---------------- */

  function openDetail(it) {
    const dlg = $("detail");
    if (!dlg) return;

    $("detailTitle").textContent = it.t;
    $("detailPack").textContent = it.p;
    $("detailCat").textContent = prettyCat(it.c);
    const files = it.fl || [];
    const total = files.reduce((a, f) => a + (Number(f.s) || 0), 0);
    $("detailMeta").textContent = `${files.length} archivo${files.length === 1 ? "" : "s"} · ${fmtBytes(total)} · ${(it.f || []).join(" / ").toUpperCase()}${it.m ? " · Manual/catálogo" : ""}`;
    $("detailFileCount").textContent = `${files.length} archivo${files.length === 1 ? "" : "s"}`;

    const img = $("detailImg");
    const fallback = $("detailFallback");
    if (it.th) {
      img.src = "./" + it.th;
      img.hidden = false;
      fallback.hidden = true;
    } else {
      img.removeAttribute("src");
      img.hidden = true;
      $("detailFallbackExt").textContent = (it.f || []).join(" / ").toUpperCase();
      fallback.hidden = false;
    }

    $("detailFiles").innerHTML = files.map((f) => {
      const ext = esc((f.e || "").toUpperCase());
      const isPdf = (f.e || "").toLowerCase() === "pdf";
      return `<div class="file-row">
        <span class="file-ico ${isPdf ? "pdf" : ""}">${ext}</span>
        <div class="file-main">
          <div class="file-name" title="${esc(f.n)}">${esc(f.n)}</div>
          <div class="file-size">${fmtBytes(f.s)}</div>
        </div>
        <div class="file-actions">
          <a class="btn btn-ghost" href="./${esc(f.u)}" target="_blank" rel="noopener">Abrir</a>
          <a class="btn btn-primary" href="./${esc(f.u)}" download="${esc(f.n)}">Descargar</a>
        </div>
      </div>`;
    }).join("");

    $("detailDonate").hidden = !window.__donationEnabled;
    if (window.__donationEnabled && CFG.donation) $("donateDetail").href = CFG.donation.url;

    if (typeof dlg.showModal === "function") dlg.showModal();
    else dlg.setAttribute("open", "");
    document.documentElement.classList.add("modal-open");
    const close = $("detailClose");
    if (close) close.focus({ preventScroll: true });
  }

  function closeDetail() {
    const dlg = $("detail");
    if (!dlg) return;
    if (typeof dlg.close === "function") dlg.close();
    else dlg.removeAttribute("open");
    document.documentElement.classList.remove("modal-open");
  }

  /* ---------------- URL ---------------- */

  function readURL() {
    const p = new URLSearchParams(location.search);
    state.q = p.get("q") || "";
    state.pack = p.get("pack") || "";
    state.cat = p.get("cat") || "";
    const sort = p.get("sort");
    if (sort === "az" || sort === "pack" || sort === "relevance") state.sort = sort;
    const fmt = p.get("fmt");
    if (fmt) {
      const set = new Set(fmt.split(",").filter((x) => FORMATS.includes(x)));
      if (set.size) state.formats = set;
    }
  }

  function writeURL() {
    const p = new URLSearchParams();
    if (state.q) p.set("q", state.q);
    if (state.pack) p.set("pack", state.pack);
    if (state.cat) p.set("cat", state.cat);
    if (state.formats.size === 1) p.set("fmt", Array.from(state.formats)[0]);
    if (state.sort !== "relevance") p.set("sort", state.sort);
    const qs = p.toString();
    try { history.replaceState(null, "", qs ? "?" + qs : location.pathname); } catch (_) { /* file:// */ }
  }

  /* ---------------- eventos ---------------- */

  function showStatus(msg) {
    const s = $("status");
    if (!s) return;
    s.textContent = msg;
    s.hidden = false;
  }

  function bindStaticUI() {
    const search = $("search");
    if (search) {
      search.addEventListener("input", () => {
        state.q = search.value;
        $("searchClear").hidden = !state.q;
        clearTimeout(debounceTimer);
        debounceTimer = setTimeout(apply, 130);
      });
      search.addEventListener("keydown", (e) => {
        if (e.key === "Escape") { search.value = ""; state.q = ""; $("searchClear").hidden = true; apply(); }
      });
    }

    $("searchClear")?.addEventListener("click", () => {
      if (search) { search.value = ""; search.focus(); }
      state.q = "";
      $("searchClear").hidden = true;
      apply();
    });

    document.addEventListener("keydown", (e) => {
      const tag = (e.target && e.target.tagName) ? e.target.tagName.toLowerCase() : "";
      const typing = tag === "input" || tag === "textarea" || tag === "select" || (e.target && e.target.isContentEditable);
      if ((e.key === "/" && !typing) || ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k")) {
        e.preventDefault();
        search?.focus();
        search?.select();
      }
    });

    $("packChips")?.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-pack]");
      if (!btn) return;
      const pack = btn.dataset.pack || "";
      state.pack = (pack === state.pack) ? "" : pack;
      state.cat = "";
      renderPacks();
      renderCategories();
      apply();
    });

    $("category")?.addEventListener("change", (e) => {
      state.cat = e.target.value;
      apply();
    });

    $("sort")?.addEventListener("change", (e) => {
      state.sort = e.target.value;
      apply();
    });

    document.querySelectorAll("[data-format]").forEach((btn) => {
      btn.addEventListener("click", () => toggleFormat(btn.dataset.format));
    });

    $("loadMore")?.addEventListener("click", renderMore);

    $("randomBtn")?.addEventListener("click", randomDesign);
    $("randomTop")?.addEventListener("click", randomDesign);

    $("clearFilters")?.addEventListener("click", clearFilters);

    $("noticeClose")?.addEventListener("click", () => { $("notice").hidden = true; });

    $("detailClose")?.addEventListener("click", closeDetail);
    $("detail")?.addEventListener("click", (e) => { if (e.target === $("detail")) closeDetail(); });
    $("detail")?.addEventListener("close", () => document.documentElement.classList.remove("modal-open"));
  }

  function randomDesign() {
    const pool = VIEW.length ? VIEW : ITEMS;
    if (!pool.length) return;
    openDetail(pool[Math.floor(Math.random() * pool.length)]);
  }

  function clearFilters() {
    state.q = "";
    state.pack = "";
    state.cat = "";
    state.formats = new Set(FORMATS);
    state.sort = "relevance";
    if ($("search")) $("search").value = "";
    if ($("searchClear")) $("searchClear").hidden = true;
    updateSortUI();
    updateFormatUI();
    renderPacks();
    renderCategories();
    apply();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
