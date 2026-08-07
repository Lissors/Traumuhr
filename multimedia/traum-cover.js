/* Traumuhr: Cover IMMER bei Quellen-/Titelwechsel aktualisieren.
 * Hook in myMPD setCurrentCover — kein Polling auf falsche Globals.
 * Laufschrift unter dem großen Cover (Titel / Artist / Album).
 */
(function () {
  var lastSpot = "", lastTs = 0, spotShown = false, btn, wrapped = false, lastKill = 0;
  var lastMarquee = "", marqueeEl;

  function isStream(uri) {
    return /^https?:\/\//i.test(String(uri || ""));
  }

  function mpdPlaying() {
    try {
      if (typeof currentState !== "undefined" && currentState && currentState.state)
        return currentState.state === "play";
    } catch (e) {}
    return false;
  }

  function tagStr(v) {
    if (v == null) return "";
    if (Array.isArray(v)) return v.filter(Boolean).join(", ");
    return String(v).trim();
  }

  function escHtml(s) {
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function buildLine(title, artist, album) {
    var parts = [];
    title = tagStr(title);
    artist = tagStr(artist);
    album = tagStr(album);
    if (artist) parts.push(artist);
    if (title) parts.push(title);
    if (album) parts.push(album);
    return parts.join("  ·  ");
  }

  function coverPx() {
    var side = Math.min(window.innerWidth || 600, window.innerHeight || 800);
    /* privat-Tab: 220 war zu klein — ausgewogen Handy + PC */
    return Math.max(180, Math.min(Math.round(side * 0.42), 340));
  }

  function ensureMarqueeCss() {
    if (!document.getElementById("traumMarqueeCssInline")) {
      var s = document.createElement("style");
      s.id = "traumMarqueeCssInline";
      s.textContent =
        "html,body,body *{cursor:auto!important}" +
        "a,button,.nav-link{cursor:pointer!important}" +
        "#traumMarquee{position:fixed!important;left:8px!important;right:8px!important;" +
        "top:calc(50vh + min(21vmin,170px))!important;bottom:auto!important;" +
        "z-index:2000!important;height:2.35rem!important;" +
        "overflow:hidden!important;pointer-events:none!important;background:rgba(8,10,12,.55);" +
        "-webkit-mask-image:none!important;mask-image:none!important}" +
        "#traumMarquee .traum-marquee-track{display:inline-flex;align-items:center;white-space:nowrap;" +
        "color:#f7f8fa;font:600 1.1rem/2.35rem 'Segoe UI','Helvetica Neue',sans-serif;" +
        "letter-spacing:.03em;text-shadow:0 1px 10px #000;animation:traum-marquee-scroll linear infinite}" +
        "#traumMarquee .traum-marquee-gap{opacity:.45;padding:0 3.5rem}" +
        "@keyframes traum-marquee-scroll{from{transform:translateX(0)}to{transform:translateX(-50%)}}";
      document.head.appendChild(s);
    }
    if (!document.getElementById("traumMarqueeCss")) {
      var l = document.createElement("link");
      l.id = "traumMarqueeCss";
      l.rel = "stylesheet";
      l.href = "/traum/marquee.css?v=6";
      document.head.appendChild(l);
    }
  }

  /* Cover + Laufschrift unter dem Cover; Maus am PC nie verstecken */
  function forceUiLayout() {
    ensureMarqueeCss();
    hideMympdLogo();
    try {
      document.documentElement.style.setProperty("cursor", "auto", "important");
      document.body.style.setProperty("cursor", "auto", "important");
    } catch (e) {}
    var cpx = coverPx();
    document.querySelectorAll("body > .albumartbg, #traumSpotBg").forEach(function (el) {
      el.style.setProperty("background-size", cpx + "px", "important");
      el.style.setProperty("background-position", "center center", "important");
      el.style.setProperty("background-repeat", "no-repeat", "important");
    });
    var wrap = document.getElementById("traumMarquee");
    if (!wrap) return;
    var vh = window.innerHeight || 800;
    var top = Math.round(vh * 0.5 + cpx * 0.5 + 14);
    var floor = vh - 100;
    if (top > floor) top = floor;
    /* nie am oberen Rand hängen */
    if (top < Math.round(vh * 0.45)) top = Math.round(vh * 0.5 + cpx * 0.5 + 14);
    wrap.style.setProperty("top", top + "px", "important");
    wrap.style.setProperty("bottom", "auto", "important");
    wrap.style.setProperty("left", "8px", "important");
    wrap.style.setProperty("right", "8px", "important");
    wrap.style.setProperty("z-index", "2000", "important");
    wrap.style.setProperty("position", "fixed", "important");
  }

  function ensureMarquee() {
    ensureMarqueeCss();
    if (marqueeEl && document.body.contains(marqueeEl)) return marqueeEl;
    marqueeEl = document.createElement("div");
    marqueeEl.id = "traumMarquee";
    marqueeEl.innerHTML = '<div class="traum-marquee-track"></div>';
    document.body.appendChild(marqueeEl);
    forceUiLayout();
    return marqueeEl;
  }

  function setMarquee(text) {
    text = String(text || "").replace(/\s+/g, " ").trim();
    var wrap = ensureMarquee();
    if (!text) {
      wrap.style.display = "none";
      lastMarquee = "";
      return;
    }
    wrap.style.display = "block";
    forceUiLayout();
    if (text === lastMarquee) return;
    lastMarquee = text;
    var track = wrap.querySelector(".traum-marquee-track");
    var item = '<span class="traum-marquee-item">' + escHtml(text) + "</span>";
    var gap = '<span class="traum-marquee-gap" aria-hidden="true"> · · · </span>';
    /* immer Doppelung → Endlosschleife rechts→links, auch bei kurzen Texten */
    track.innerHTML = item + gap + item + gap;
    var sec = Math.max(12, Math.min(40, 10 + text.length * 0.35));
    track.style.animationDuration = sec + "s";
  }

  function lineFromSong(s) {
    if (!s) return "";
    return buildLine(
      s.Title || s.Name || s.name || "",
      s.Artist || s.ArtistSort || "",
      s.Album || ""
    );
  }

  function refreshMarquee(spotTitle, spotArtist, spotAlbum) {
    if (spotTitle || spotArtist) {
      setMarquee(buildLine(spotTitle, spotArtist, spotAlbum));
      return;
    }
    try {
      if (typeof currentSong !== "undefined" && currentSong) {
        var line = lineFromSong(currentSong);
        if (line) { setMarquee(line); return; }
      }
    } catch (e) {}
    var ft = document.querySelector("#footerTitle, #FooterTitle, footer .title");
    var fa = document.querySelector("#footerArtist, #FooterArtist, footer .artist");
    var t = ft ? String(ft.textContent || "").trim() : "";
    var a = fa ? String(fa.textContent || "").trim() : "";
    if (t || a) setMarquee(buildLine(t, a, ""));
    else if (!mpdPlaying() && !spotShown) setMarquee("");
  }

  function applySongJson(s) {
    if (!s) return false;
    if (s.playing || s.title || s.artist) {
      var line = buildLine(s.title || "", s.artist || "", s.album || "");
      if (line) { setMarquee(line); return true; }
    }
    return false;
  }

  /* MPD/USB/Radio gewählt → Spotify Connect sofort trennen */
  function killSpotify() {
    var t = Date.now();
    if (t - lastKill < 1500) return;
    lastKill = t;
    hideSpot();
    fetch("/traum/clear", { cache: "no-store" }).catch(function () {});
  }

  function hardClearMpd() {
    try {
      if (typeof clearCurrentCover === "function") clearCurrentCover();
    } catch (e) {}
    document.querySelectorAll(
      "body > .albumartbg, #PlaybackCover > .albumartbg, #footerCover > .albumartbg, #FooterCover > .albumartbg"
    ).forEach(function (n) {
      if (n.classList.contains("traum-spot")) return;
      if (n.id && String(n.id).indexOf("traumSpot") === 0) return;
      try { n.remove(); } catch (e) {}
    });
  }

  function scrubStreamGhosts() {
    document.querySelectorAll(
      "body > .albumartbg, #PlaybackCover > .albumartbg, #footerCover > .albumartbg, #FooterCover > .albumartbg"
    ).forEach(function (n) {
      if (n.classList.contains("traum-spot")) return;
      var bg = n.style.backgroundImage || "";
      var z = String(n.style.zIndex || "");
      if (z === "-10" || /albumart[^"]*uri=https?%3A/i.test(bg)) {
        try { n.remove(); } catch (e) {}
      }
    });
  }

  function ensure(id, parent) {
    var n = document.getElementById(id);
    if (n) return n;
    n = document.createElement("div");
    n.className = "albumartbg traum-spot";
    n.id = id;
    (parent || document.body).insertBefore(n, (parent || document.body).firstChild);
    return n;
  }

  function ensureBtn() {
    if (btn && document.body.contains(btn)) return btn;
    btn = document.createElement("button");
    btn.id = "traumSpotClear";
    btn.type = "button";
    btn.textContent = "Spotify aus";
    btn.onclick = function (ev) {
      ev.preventDefault();
      ev.stopPropagation();
      hideSpot();
      fetch("/traum/clear", { cache: "no-store" }).catch(function () {});
    };
    document.body.appendChild(btn);
    return btn;
  }

  function showBtn(on) {
    ensureBtn().style.display = on ? "block" : "none";
  }

  function showSpot(url, title, artist, album) {
    document.body.classList.add("traum-spotify");
    var bg = ensure("traumSpotBg", document.body);
    bg.style.backgroundImage = 'url("' + url + '")';
    bg.style.opacity = "1";
    var fc = document.querySelector("#footerCover") || document.querySelector("#FooterCover");
    if (fc) {
      var f = ensure("traumSpotFoot", fc);
      f.style.backgroundImage = 'url("' + url + '")';
      f.style.opacity = "1";
    }
    var pc = document.querySelector("#PlaybackCover");
    if (pc) {
      var p = ensure("traumSpotPlay", pc);
      p.style.backgroundImage = 'url("' + url + '")';
      p.style.opacity = "1";
    }
    var t = document.querySelector("#footerTitle");
    var a = document.querySelector("#footerArtist");
    if (t && title) t.textContent = title;
    if (a && artist) a.textContent = artist;
    spotShown = true;
    showBtn(true);
    refreshMarquee(title || "", artist || "", album || "");
  }

  function hideSpot() {
    document.body.classList.remove("traum-spotify");
    ["traumSpotBg", "traumSpotFoot", "traumSpotPlay"].forEach(function (id) {
      var n = document.getElementById(id);
      if (n) n.remove();
    });
    lastSpot = "";
    lastTs = 0;
    spotShown = false;
    showBtn(false);
  }

  /* Kern: jeder myMPD-Cover-Aufruf = Screen neu */
  function installHook() {
    if (wrapped) return true;
    if (typeof setCurrentCover !== "function") return false;
    var origSet = setCurrentCover;
    setCurrentCover = function (url) {
      if (url) killSpotify();
      else hideSpot();
      hardClearMpd();
      if (!url) {
        scrubStreamGhosts();
        return;
      }
      if (isStream(url)) {
        /* Radio: kein albumart — Screen leer/dunkel, kein altes USB-Bild */
        scrubStreamGhosts();
        return;
      }
      /* USB / lokale Datei */
      try {
        return origSet.call(this, url);
      } finally {
        setTimeout(scrubStreamGhosts, 50);
        setTimeout(forceUiLayout, 80);
      }
    };
    setCurrentCover._traum = true;
    wrapped = true;

    if (typeof parseCurrentSong === "function" && !parseCurrentSong._traum) {
      var origParse = parseCurrentSong;
      parseCurrentSong = function (obj) {
        try {
          if (obj && obj.result && obj.result.uri) killSpotify();
          else hideSpot();
        } catch (e) { hideSpot(); }
        hardClearMpd();
        var ret = origParse.apply(this, arguments);
        try {
          if (obj && obj.result) refreshMarquee(
            obj.result.Title || obj.result.Name || "",
            obj.result.Artist || "",
            obj.result.Album || ""
          );
        } catch (e2) {}
        return ret;
      };
      parseCurrentSong._traum = true;
    }
    return true;
  }

  function onNow(j) {
    if (mpdPlaying()) {
      if (j && j.active) killSpotify();
      else hideSpot();
      return;
    }
    if (!j || !j.active) {
      hideSpot();
      return;
    }
    var url = j.cover_local || "";
    if (!url) {
      document.body.classList.add("traum-spotify");
      showBtn(true);
      refreshMarquee(j.title || "", j.artist || "", j.album || "");
      return;
    }
    if (url !== lastSpot || (j.ts || 0) !== lastTs) {
      lastSpot = url;
      lastTs = j.ts || 0;
      showSpot(url, j.title || "", j.artist || "", j.album || "");
    } else {
      showBtn(true);
      refreshMarquee(j.title || "", j.artist || "", j.album || "");
    }
  }

  function tick() {
    ensureMarqueeCss();
    forceUiLayout();
    if (!installHook()) return;
    if (mpdPlaying()) scrubStreamGhosts();
    /* Songzeile: mpc → /traum/song.json (zuverlässig), sonst Spotify/Footer */
    fetch("/traum/song.json", { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (s) {
        if (applySongJson(s)) return;
        return fetch("/traum/now.json", { cache: "no-store" })
          .then(function (r) { return r.ok ? r.json() : null; })
          .then(function (j) {
            if (j && j.active) refreshMarquee(j.title || "", j.artist || "", j.album || "");
            else refreshMarquee();
          });
      })
      .catch(function () { refreshMarquee(); });
    fetch("/traum/now.json", { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(onNow)
      .catch(function () {});
  }

  function portalOrigin() {
    return location.protocol + "//" + location.hostname;
  }

  function isPiKiosk() {
    var h = location.hostname;
    return h === "127.0.0.1" || h === "localhost" || h === "::1";
  }

  function markPiKiosk() {
    if (!isPiKiosk() || !document.body) return;
    document.body.classList.add("traum-pi-kiosk");
  }

  function ensureChromeCss() {
    markPiKiosk();
    if (document.getElementById("traumChromeCss")) return;
    var s = document.createElement("style");
    s.id = "traumChromeCss";
    /* Logo weg; Nav endet über Footer; Footer volle Viewport-Breite (überdeckt Nav-Fuß) */
    s.textContent =
      (isPiKiosk()
        ? "#footerCover,#FooterCover,#footerInfo,#footerTitle,#footerArtist,#footerAlbum{display:none!important}"
        : "") +
      "#headerLeft,#mainMenu{display:none!important;width:0!important;height:0!important;" +
      "margin:0!important;padding:0!important;overflow:hidden!important;visibility:hidden!important}" +
      "#header.navbar,#header{position:fixed!important;top:0!important;bottom:calc(4.75rem + 25px)!important;height:auto!important;" +
      "max-height:none!important;min-height:0!important;padding:.35rem 0 .4rem!important;z-index:1040!important;" +
      "display:flex!important;flex-direction:column!important;justify-content:flex-start!important}" +
      "#navbar-main{flex-grow:0!important;justify-content:flex-start!important}" +
      "#navbar-main>div,#navbar-main .nav-item{flex:0 0 auto!important;margin:0 0 .12rem!important}" +
      "#traumNavBack{position:static!important;margin:0 0 .12rem!important}" +
      "footer,footer.footer,#footer{position:fixed!important;left:0!important;right:0!important;" +
      "bottom:25px!important;width:100vw!important;max-width:100vw!important;margin:0!important;" +
      "padding-left:0!important;box-sizing:border-box!important;z-index:1100!important;" +
      "background-color:#2b3035!important;background-image:none!important;transform:none!important}" +
      "footer>nav,#footer>nav{padding-left:var(--traum-nav-w,4rem)!important;box-sizing:border-box!important;" +
      "background:transparent!important}" +
      "#footerProgress{position:relative!important;left:0!important;width:100%!important;margin:0!important}";
    (document.head || document.documentElement).appendChild(s);
  }

  function pinFooterFullBleed() {
    var f = document.querySelector("footer") || document.getElementById("footer");
    var w = (window.visualViewport && visualViewport.width) || innerWidth || 600;
    if (f) {
      f.style.setProperty("position", "fixed", "important");
      f.style.setProperty("left", "0px", "important");
      f.style.setProperty("right", "0px", "important");
      f.style.setProperty("bottom", "25px", "important");
      f.style.setProperty("width", Math.round(w) + "px", "important");
      f.style.setProperty("max-width", "none", "important");
      f.style.setProperty("margin", "0", "important");
      f.style.setProperty("padding-left", "0", "important");
      f.style.setProperty("background-color", "#2b3035", "important");
      f.style.setProperty("z-index", "1100", "important");
      f.style.setProperty("transform", "none", "important");
    }
    /* Graue Fläche unter Fav-Leiste — falls Footer weiter eingerückt bleibt */
    var hdr = document.getElementById("header");
    var navW = hdr ? Math.round(hdr.getBoundingClientRect().width) : 64;
    var fh = f ? Math.round(f.getBoundingClientRect().height) : 76;
    if (fh < 48) fh = 76;
    if (navW < 24) navW = 64;
    var strip = document.getElementById("traumFooterBleed");
    if (!strip) {
      strip = document.createElement("div");
      strip.id = "traumFooterBleed";
      strip.setAttribute("aria-hidden", "true");
      document.body.appendChild(strip);
    }
    strip.style.cssText =
      "position:fixed;left:0;bottom:25px;width:" + navW + "px;height:" + fh +
      "px;background:#2b3035;z-index:1095;pointer-events:none;";
  }

  function hideMympdLogo() {
    ensureChromeCss();
    pinFooterFullBleed();
    ["headerLeft", "mainMenu"].forEach(function (id) {
      var el = document.getElementById(id);
      if (!el) return;
      el.style.setProperty("display", "none", "important");
      el.style.setProperty("visibility", "hidden", "important");
      el.style.setProperty("pointer-events", "none", "important");
      try { el.setAttribute("hidden", ""); } catch (e) {}
      try { el.remove(); } catch (e2) {}
    });
  }

  function stopAllPlayback() {
    // myMPD: Radio / USB / Queue
    try {
      if (typeof sendAPI === "function") {
        sendAPI("MYMPD_API_PLAYER_STOP", {}, function () {});
      }
    } catch (e) {}
    try {
      document.querySelectorAll("audio, video").forEach(function (el) {
        try { el.pause(); el.removeAttribute("src"); el.load(); } catch (e2) {}
      });
    } catch (e3) {}
    // Vollstop nur über /traum/stop — /traum/clear bleibt Spotify-only (sonst kein Autostart)
    try {
      if (navigator.sendBeacon) {
        navigator.sendBeacon("/traum/stop", new Blob([], { type: "text/plain" }));
      }
    } catch (e4) {}
    return fetch("/traum/stop", { cache: "no-store", keepalive: true, method: "POST" })
      .catch(function () {
        return fetch("/traum/stop", { cache: "no-store", keepalive: true });
      });
  }

  function goHubMenu(ev) {
    if (ev) ev.preventDefault();
    var host = location.hostname;
    var local = isPiKiosk();
    // Pi: same-origin /traum/exit (CORS-frei) + Hub :8083
    if (local) {
      try {
        if (navigator.sendBeacon) {
          navigator.sendBeacon("/traum/exit", new Blob([], { type: "text/plain" }));
          navigator.sendBeacon(
            "http://127.0.0.1:8083/goto",
            new Blob([JSON.stringify({ app: "menu" })], { type: "application/json" })
          );
        }
      } catch (e) {}
      fetch("/traum/exit", { method: "POST", cache: "no-store", keepalive: true }).catch(function () {
        return fetch("/traum/exit", { cache: "no-store", keepalive: true });
      });
      fetch("http://127.0.0.1:8083/goto", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ app: "menu" }),
        cache: "no-store",
        mode: "cors",
        keepalive: true,
      }).catch(function () {});
      return;
    }
    // Handy: Portal nur HTTP :80
    var portal = "http://" + host;
    var go = function () {
      location.replace(portal + "/?v=" + Date.now());
    };
    var body = JSON.stringify({ app: "menu" });
    var opts = {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: body,
      cache: "no-store",
      mode: "cors",
      keepalive: true,
    };
    var toMenu = function () {
      try {
        if (navigator.sendBeacon) {
          navigator.sendBeacon(portal + "/hub-boot/goto", new Blob([body], { type: "application/json" }));
        }
      } catch (e) {}
      Promise.race([
        fetch(portal + "/hub-boot/goto", opts),
        new Promise(function (r) { setTimeout(r, 500); }),
      ]).then(go, go);
    };
    Promise.race([
      stopAllPlayback(),
      new Promise(function (r) { setTimeout(r, 400); }),
    ]).then(toMenu, toMenu);
  }

  function mountBackBtn() {
    // Altes schwebendes ← Menü entfernen
    var floating = document.getElementById("traumHubBack");
    if (floating) floating.remove();
    var existing = document.getElementById("traumNavBack");
    var header = document.getElementById("header");
    if (!header) return;
    if (existing && header.contains(existing)) return;
    if (existing) existing.remove();
    var wrap = document.createElement("div");
    wrap.id = "traumNavBack";
    wrap.className = "nav-item traum-nav-back";
    var a = document.createElement("a");
    a.className = "nav-link alwaysEnabled";
    a.href = "#";
    a.title = "Zurück zum Menü";
    a.setAttribute("aria-label", "Zurück zum Menü");
    a.innerHTML = '<span class="mi">arrow_back</span>';
    a.onclick = goHubMenu;
    wrap.appendChild(a);
    // direkt unter den Fav-Icons (nach Lupe), gleicher Abstand
    var nav = document.getElementById("navbar-main");
    if (nav && nav.parentNode === header) header.insertBefore(wrap, nav.nextSibling);
    else header.appendChild(wrap);
  }

  var tries = 0;
  ensureMarqueeCss();
  forceUiLayout();
  mountBackBtn();
  addEventListener("resize", function () { forceUiLayout(); });
  addEventListener("orientationchange", function () { setTimeout(forceUiLayout, 200); });
  (function wait() {
    ensureMarqueeCss();
    forceUiLayout();
    mountBackBtn();
    if (installHook() || tries++ > 80) {
      setInterval(tick, 700);
      tick();
      return;
    }
    setTimeout(wait, 100);
  })();

  try {
    new MutationObserver(function () {
      if (!spotShown) scrubStreamGhosts();
      mountBackBtn();
    }).observe(document.body, { childList: true, subtree: true });
  } catch (e) {}
})();
