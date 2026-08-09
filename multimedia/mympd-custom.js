/* Traumuhr: Viewport, Radio-Filter; Cover -> traum-cover.js */
(function () {
  var tagCache = null, tagLoading = false, lastKey = "", countrySel, genreSel, barEl;

  function vp() {
    var v = window.visualViewport;
    return (v && v.width > 0) ? { w: Math.round(v.width), h: Math.round(v.height) }
      : { w: innerWidth, h: innerHeight };
  }

  function adaptBg() {
    var s = vp(), r = document.documentElement;
    r.style.setProperty("--traum-vw", s.w + "px");
    r.style.setProperty("--traum-vh", s.h + "px");
    r.dataset.traumOrient = s.h >= s.w ? "portrait" : "landscape";
    var bg = document.querySelector("body > .albumartbg");
    if (bg) { bg.style.width = s.w + "px"; bg.style.height = s.h + "px"; }
  }

  function onResize() { requestAnimationFrame(adaptBg); }

  function isFav() {
    try {
      return app.current.card === "Browse" && app.current.tab === "Radio" &&
        app.current.view === "Favorites";
    } catch (e) { return false; }
  }

  function esc(v) { return String(v).replace(/\\/g, "\\\\").replace(/'/g, "\\'"); }

  function expr(c, g) {
    var p = [];
    if (c) p.push("(Country contains '" + esc(c) + "')");
    if (g) p.push("(Genres contains '" + esc(g) + "')");
    return p.join(" AND ");
  }

  function apply() {
    if (!isFav() || typeof appGoto !== "function") return;
    try {
      appGoto("Browse", "Radio", "Favorites", 0, app.current.limit, app.current.filter,
        app.current.sort, app.current.tag,
        expr(countrySel && countrySel.value, genreSel && genreSel.value), 0);
    } catch (e) {}
  }

  function fill(sel, values, ph) {
    var keep = sel.value, i, o;
    sel.innerHTML = "";
    o = document.createElement("option"); o.value = ""; o.textContent = ph; sel.appendChild(o);
    for (i = 0; i < values.length; i++) {
      o = document.createElement("option");
      o.value = values[i]; o.textContent = values[i]; sel.appendChild(o);
    }
    if (keep && values.indexOf(keep) !== -1) sel.value = keep;
  }

  function uniq(arr) {
    var seen = Object.create(null), out = [], i, v;
    for (i = 0; i < arr.length; i++) {
      v = String(arr[i] || "").trim();
      if (v && !seen[v]) { seen[v] = 1; out.push(v); }
    }
    out.sort(function (a, b) { return a.localeCompare(b, "de", { sensitivity: "base" }); });
    return out;
  }

  function genresOf(g) {
    var out = [], i, x, parts;
    if (Array.isArray(g)) {
      for (i = 0; i < g.length; i++) {
        x = String(g[i] || "").trim();
        if (x && x[0] !== "#") out.push(x);
      }
    } else if (typeof g === "string" && g.trim()) {
      parts = g.split(",");
      for (i = 0; i < parts.length; i++) {
        x = parts[i].trim();
        if (x && x[0] !== "#") out.push(x);
      }
    }
    return out;
  }

  function loadTags(done) {
    if (tagCache) { done(tagCache); return; }
    if (tagLoading || typeof sendAPI !== "function") return;
    tagLoading = true;
    var countries = [], genres = [], byCountry = Object.create(null),
      byGenre = Object.create(null), offset = 0;
    function addMap(map, key, val) {
      if (!key || !val) return;
      if (!map[key]) map[key] = [];
      map[key].push(val);
    }
    function next() {
      sendAPI("MYMPD_API_WEBRADIO_FAVORITE_SEARCH", {
        offset: offset, limit: 200, expression: "", sort: "Name", sortdesc: false
      }, function (obj) {
        var data = ((obj && obj.result) || {}).data || [], i, k, row, c, gs;
        for (i = 0; i < data.length; i++) {
          row = data[i];
          c = (row.Country || "").trim();
          if (c) countries.push(c);
          gs = genresOf(row.Genres);
          for (k = 0; k < gs.length; k++) {
            genres.push(gs[k]);
            if (c) {
              addMap(byCountry, c, gs[k]);
              addMap(byGenre, gs[k], c);
            }
          }
        }
        if (data.length >= 200) { offset += data.length; next(); return; }
        var ck, gk;
        for (ck in byCountry) if (Object.prototype.hasOwnProperty.call(byCountry, ck))
          byCountry[ck] = uniq(byCountry[ck]);
        for (gk in byGenre) if (Object.prototype.hasOwnProperty.call(byGenre, gk))
          byGenre[gk] = uniq(byGenre[gk]);
        tagCache = { c: uniq(countries), g: uniq(genres), byC: byCountry, byG: byGenre };
        tagLoading = false;
        done(tagCache);
      }, true);
    }
    next();
  }

  /** Genre-Liste abhängig vom Land, Länder-Liste abhängig vom Genre. */
  function refillSelects(preferC, preferG) {
    if (!tagCache || !countrySel || !genreSel) return;
    var c = preferC != null ? preferC : countrySel.value;
    var g = preferG != null ? preferG : genreSel.value;
    var countries = (g && tagCache.byG[g]) ? tagCache.byG[g] : tagCache.c;
    var genres = (c && tagCache.byC[c]) ? tagCache.byC[c] : tagCache.g;
    fill(countrySel, countries, "Alle Laender");
    fill(genreSel, genres, "Alle Genres");
    if (c && countries.indexOf(c) !== -1) countrySel.value = c;
    else countrySel.value = "";
    if (g && genres.indexOf(g) !== -1) genreSel.value = g;
    else genreSel.value = "";
  }

  function onCountryChange() {
    refillSelects(countrySel.value, genreSel.value);
    apply();
  }

  function onGenreChange() {
    refillSelects(countrySel.value, genreSel.value);
    apply();
  }

  function ensureBar() {
    if (barEl && document.body.contains(barEl)) return barEl;
    barEl = document.createElement("div");
    barEl.id = "traumRadioFilters";
    barEl.innerHTML =
      '<label class="traum-filter"><span>Land</span><select id="traumFilterCountry">' +
      '<option value="">Alle Laender</option></select></label>' +
      '<label class="traum-filter"><span>Genre</span><select id="traumFilterGenre">' +
      '<option value="">Alle Genres</option></select></label>' +
      '<button type="button" id="traumFilterReset" class="traum-filter-reset">Reset</button>';
    countrySel = barEl.querySelector("#traumFilterCountry");
    genreSel = barEl.querySelector("#traumFilterGenre");
    countrySel.onchange = onCountryChange;
    genreSel.onchange = onGenreChange;
    barEl.querySelector("#traumFilterReset").onclick = function () {
      countrySel.value = ""; genreSel.value = "";
      refillSelects("", "");
      apply();
    };
    return barEl;
  }

  function mountBar() {
    var bar = ensureBar();
    var host = document.getElementById("BrowseRadioFavoritesContainer") ||
      document.getElementById("BrowseRadioFavoritesList") ||
      document.querySelector("[id*='RadioFavorites']");
    if (!host) return false;
    var parent = host.parentNode;
    if (!parent) return false;
    if (bar.parentNode !== parent || bar.nextSibling !== host) {
      parent.insertBefore(bar, host);
    }
    return true;
  }

  function syncSel() {
    if (!countrySel || !genreSel || !app || !app.current || !tagCache) return;
    var s = app.current.search || "";
    var cm = s.match(/\(Country contains '([^']*)'\)/);
    var gm = s.match(/\(Genres contains '([^']*)'\)/);
    var c = cm ? cm[1] : "", g = gm ? gm[1] : "";
    refillSelects(c, g);
  }

  function tick() {
    var fav = isFav();
    var key = fav
      ? [app.current.search || "", app.current.offset || 0,
          document.getElementById("BrowseRadioFavoritesList") ? "1" : "0"].join("|")
      : "off";
    if (key === lastKey) { if (fav && barEl) barEl.style.display = ""; return; }
    lastKey = key;
    if (!fav) { if (barEl) barEl.style.display = "none"; return; }
    if (!mountBar()) return;
    barEl.style.display = "";
    loadTags(function () { syncSel(); });
  }

  function loadCoverJs() {
    if (document.getElementById("traumCoverJs")) return;
    var s = document.createElement("script");
    s.id = "traumCoverJs";
    s.src = "/traum/traum-cover.js?v=42";
    document.head.appendChild(s);
  }

  function boot() {
    adaptBg();
    loadCoverJs();
    addEventListener("resize", onResize);
    addEventListener("orientationchange", function () { setTimeout(adaptBg, 200); });
    if (visualViewport) visualViewport.addEventListener("resize", onResize);
    addEventListener("hashchange", function () { lastKey = ""; setTimeout(tick, 50); });
    try {
      new MutationObserver(function () { onResize(); tick(); })
        .observe(document.body, { childList: true, subtree: true });
    } catch (e) {}
    setInterval(tick, 700);
    setTimeout(tick, 400);
  }

  if (document.readyState === "loading") addEventListener("DOMContentLoaded", boot);
  else boot();
})();
