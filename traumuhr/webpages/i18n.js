/** Traumuhr UI i18n — strings from /api/i18n (same source as Python). */
(function (global) {
  const api = {
    lang: 'de',
    strings: {},
    toggleLabel: 'English',
    ready: null,

    t(key) {
      const s = this.strings[key];
      return (s != null && s !== '') ? s : key;
    },

    apply(root) {
      const scope = root || document;
      scope.querySelectorAll('[data-i18n]').forEach((el) => {
        const key = el.getAttribute('data-i18n');
        if (!key) return;
        el.textContent = this.t(key);
      });
      scope.querySelectorAll('[data-i18n-html]').forEach((el) => {
        const key = el.getAttribute('data-i18n-html');
        if (!key) return;
        el.innerHTML = this.t(key);
      });
      scope.querySelectorAll('[data-i18n-placeholder]').forEach((el) => {
        const key = el.getAttribute('data-i18n-placeholder');
        if (!key) return;
        el.setAttribute('placeholder', this.t(key));
      });
      scope.querySelectorAll('[data-i18n-aria]').forEach((el) => {
        const key = el.getAttribute('data-i18n-aria');
        if (!key) return;
        el.setAttribute('aria-label', this.t(key));
      });
      scope.querySelectorAll('[data-i18n-alt]').forEach((el) => {
        const key = el.getAttribute('data-i18n-alt');
        if (!key) return;
        el.setAttribute('alt', this.t(key));
      });
      document.documentElement.lang = this.lang;
      const btn = document.getElementById('btnLang');
      if (btn) btn.textContent = this.toggleLabel;
    },

    async init() {
      if (this.ready) return this.ready;
      this.ready = (async () => {
        try {
          const r = await fetch('/api/i18n', { cache: 'no-store' });
          const j = await r.json();
          this.lang = j.lang || 'de';
          this.strings = j.strings || {};
          this.toggleLabel = j.toggle_label || (this.lang === 'de' ? 'English' : 'Deutsch');
        } catch (e) {
          this.lang = 'de';
          this.strings = {};
        }
        this.apply();
        return this;
      })();
      return this.ready;
    },

    async setLang(lang) {
      const next = (String(lang || '').toLowerCase().startsWith('en')) ? 'en' : 'de';
      try {
        await fetch('/api/lang', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ lang: next }),
          cache: 'no-store',
        });
      } catch (e) {}
      location.reload();
    },

    async toggle() {
      await this.setLang(this.lang === 'de' ? 'en' : 'de');
    },
  };

  global.TraumI18n = api;
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => { api.init(); });
  } else {
    api.init();
  }
})(window);
