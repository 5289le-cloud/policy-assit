'use strict';

// Localize presentation only. Form values, questions, source snapshots and IDs
// remain untouched. Updating text in place preserves focus, drafts and dialogs.
window.I18n = (() => {
  const key = 'policy-assist-language';
  let language = 'zh-CN';
  try { if (localStorage.getItem(key) === 'en') language = 'en'; } catch (_) { /* Storage may be unavailable. */ }
  let catalog = { messages: {}, zh: {}, patterns: [] };
  let messageKeys = [];
  const originals = new WeakMap();
  const attributeOriginals = new WeakMap();
  const missing = new Set();
  const skipped = '[data-no-translate], script, style, textarea, time';
  let observer;

  function translate(value, depth = 0) {
    const text = String(value);
    if (language !== 'en') return catalog.zh[text] || text;
    if (Object.hasOwn(catalog.messages, text)) return catalog.messages[text];
    if (depth > 8 || !/[\u3400-\u9fff]/.test(text)) return text;
    for (const [expression, template] of catalog.patterns) {
      const match = text.match(new RegExp(expression));
      if (match) return template.replace(/\{(\d+)\}/g, (_, index) => translate(match[Number(index)], depth + 1));
    }
    for (const source of messageKeys) {
      if (text.startsWith(source + ' · ')) return catalog.messages[source] + ' · ' + translate(text.slice(source.length + 3), depth + 1);
    }
    for (const separator of [' · ', '：', '、', ' / ']) {
      const index = text.indexOf(separator);
      if (index >= 0) return translate(text.slice(0, index), depth + 1) + (({ '：': ': ', '、': ', ' })[separator] || separator) + translate(text.slice(index + separator.length), depth + 1);
    }
    missing.add(text);
    return text;
  }

  function translatedWhitespace(value) {
    return value.replace(/^(\s*)([\s\S]*?)(\s*)$/, (_, before, text, after) => before + translate(text) + after);
  }

  function updateNode(node) {
    if (node.parentElement?.closest(skipped)) return;
    const old = originals.get(node);
    const original = old && node.nodeValue === old.rendered ? old.original : node.nodeValue;
    const rendered = translatedWhitespace(original);
    originals.set(node, { original, rendered });
    if (node.nodeValue !== rendered) node.nodeValue = rendered;
  }

  function apply() {
    observer?.disconnect();
    document.documentElement.lang = language;
    const walker = document.createTreeWalker(document.documentElement, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode())) updateNode(node);
    document.querySelectorAll('[aria-label], [placeholder], [title]').forEach(element => {
      if (element.closest('[data-no-translate]')) return;
      const records = attributeOriginals.get(element) || {};
      for (const attribute of ['aria-label', 'placeholder', 'title']) {
        if (!element.hasAttribute(attribute)) continue;
        const value = element.getAttribute(attribute);
        const old = records[attribute];
        const original = old && value === old.rendered ? old.original : value;
        const rendered = translatedWhitespace(original);
        records[attribute] = { original, rendered };
        if (rendered !== value) element.setAttribute(attribute, rendered);
      }
      attributeOriginals.set(element, records);
    });
    document.querySelectorAll('time[datetime]').forEach(element => {
      const date = new Date(element.dateTime);
      if (!Number.isNaN(date.valueOf())) element.textContent = new Intl.DateTimeFormat(language, { dateStyle: 'medium', timeStyle: 'short' }).format(date);
    });
    document.querySelectorAll('[data-language]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.language === language)));
    document.querySelectorAll('a[href*="/export"]').forEach(link => {
      const url = new URL(link.getAttribute('href'), location.origin);
      url.searchParams.set('lang', language);
      link.setAttribute('href', url.pathname + url.search);
    });
    document.querySelectorAll('[data-english-only]').forEach(element => { element.hidden = language !== 'en'; });
    observer?.observe(document.documentElement, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['aria-label', 'placeholder', 'title'] });
  }

  function setLanguage(next) {
    if (!['zh-CN', 'en'].includes(next)) return;
    language = next;
    try { localStorage.setItem(key, language); } catch (_) { /* Keep the in-memory choice. */ }
    apply();
    document.dispatchEvent(new CustomEvent('languagechange', { detail: language }));
  }

  const ready = fetch('/translations.json').then(response => {
    if (!response.ok) throw new Error('Unable to load language resources. Please reload.');
    return response.json();
  }).then(data => {
    catalog = data;
    messageKeys = Object.keys(catalog.messages).sort((a, b) => b.length - a.length);
    observer = new MutationObserver(apply);
    apply();
    document.addEventListener('click', event => {
      const button = event.target.closest('[data-language]');
      if (button) setLanguage(button.dataset.language);
    });
    window.addEventListener('storage', event => {
      if (event.key === key) { language = event.newValue === 'en' ? 'en' : 'zh-CN'; apply(); }
    });
  });

  return { ready, apply, translate, setLanguage, missing, get language() { return language; } };
})();
