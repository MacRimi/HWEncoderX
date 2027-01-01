"use strict";

(() => {
  const picker = document.getElementById("language-select");
  const menu = document.getElementById("language-menu");
  const name = document.getElementById("language-name");
  const options = Array.from(menu.querySelectorAll('[role="menuitemradio"]'));
  const key = "hwencoderx-ui-language";
  const languages = new Set(options.map(option => option.lang));
  const tag = code => code?.split(/[-_]/)[0].toLowerCase();
  const supported = code => languages.has(tag(code)) ? tag(code) : null;
  let saved;
  try { saved = localStorage.getItem(key); } catch { /* Private browsing */ }
  const initial = supported(saved) || navigator.languages?.map(supported).find(Boolean) || "en";
  // The sign-in window covers the header, so it carries its own selector.
  const signIn = document.getElementById("login-language");
  for (const option of options) signIn.add(new Option(option.textContent, option.lang));
  signIn.value = "es";
  const texts = new WeakMap();
  const attributes = new WeakMap();
  const names = ["aria-label", "placeholder", "title"];
  const ignored = "[data-i18n-ignore], script, style, textarea, code";
  let dictionary = {};
  let templates = [];
  let revision = 0;
  let locale = "es";
  const title = document.title;
  const description = document.querySelector('meta[name="description"]');
  const descriptionText = description.content;

  const entities = {amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: "\u00a0"};
  const decode = text => text.replace(/&(?:(amp|lt|gt|quot|apos|nbsp)|#(\d+)|#x([\da-f]+));/gi, (_, name, decimal, hex) =>
    name ? entities[name.toLowerCase()] : String.fromCodePoint(decimal ? Number(decimal) : parseInt(hex, 16)));

  // Templates whose fixed text has no real word ("{v1} de {v2}") also fit inside
  // ordinary sentences, so their values must be figures. The same applies to the
  // start of a template with a single word ("{v1} canales").
  const figure = "((?:[-−+≈<>≤≥] ?)?\\d[\\d.,:–-]*(?: ?(?:%|×|°C|[KMGT]i?B|[KMG]?bps|FPS|MHz|W|s|m))?|—)";
  const filler = /^(?:\p{L}{1,3}|Mbps)$/u;
  function compile(messages) {
    const escape = value => value.replace(/[.*+?^$|[\]\\(){}]/g, "\\$&");
    const result = [];
    for (const [source, translation] of Object.entries(messages)) {
      if (!source.includes("{v")) continue;
      const parts = source.split(/(\{v\d+\})/);
      const fixed = parts.filter((_, index) => index % 2 === 0);
      const words = fixed.join(" ").match(/\p{L}+/gu) || [];
      const figures = words.every(word => filler.test(word));
      const positions = [];
      const expression = parts.map((part, index) => {
        if (index % 2 === 0) return escape(part);
        positions.push(part);
        return figures || words.length === 1 && index === 1 && !parts[0] ? figure : "(.*?)";
      }).join("");
      const specificity = fixed.join("").length;
      if (specificity < 2) continue;
      result.push({ expression: new RegExp("^" + expression + "$", "u"), fixed, positions, translation, specificity });
    }
    return result.sort((a, b) => b.specificity - a.specificity);
  }

  function lookup(source) {
    if (Object.hasOwn(dictionary, source)) return dictionary[source];
    for (const template of templates) {
      if (!template.fixed.every(part => source.includes(part))) continue;
      const match = template.expression.exec(source);
      if (match) return template.translation.replace(/\{v\d+\}/g, token => {
        const index = template.positions.indexOf(token);
        return index < 0 ? "" : translate(match[index + 1]);
      });
    }
    if (source.includes(" · ")) return source.split(" · ").map(translate).join(" · ");
    // Help texts can join several sentences that are translated separately.
    const sentences = source.replace(/([.!?…]) (?=[\p{Lu}¿¡])/gu, "$1\n").split("\n");
    return sentences.length > 1 ? sentences.map(translate).join(" ") : source;
  }

  function translate(value) {
    if (locale === "es" || !value) return value;
    const source = value.trim().replace(/\s+/g, " ");
    if (!source) return value;
    const translated = lookup(source);
    return translated === source ? value : value.replace(/\S[\s\S]*\S|\S/, () => translated);
  }

  function translateNode(node) {
    if (node.parentElement?.closest(ignored)) return;
    if (!texts.has(node)) texts.set(node, node.nodeValue);
    const value = translate(texts.get(node));
    if (value !== node.nodeValue) node.nodeValue = value;
  }

  function translateAttribute(element, name) {
    if (element.closest(ignored) || !element.hasAttribute(name) || element.hasAttribute("data-i18n-ignore-" + name)) return;
    if (!attributes.has(element)) attributes.set(element, {});
    const original = attributes.get(element);
    if (!Object.hasOwn(original, name)) original[name] = element.getAttribute(name);
    const value = translate(original[name]);
    if (value !== element.getAttribute(name)) element.setAttribute(name, value);
  }

  function translateTree(root) {
    if (root.nodeType === Node.TEXT_NODE) return translateNode(root);
    if (root.nodeType !== Node.ELEMENT_NODE || root.closest(ignored)) return;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) translateNode(walker.currentNode);
    const selector = "[title], [placeholder], [aria-label]";
    const elements = root.querySelectorAll(selector);
    for (const element of [root, ...elements]) {
      for (const name of names) translateAttribute(element, name);
    }
  }

  const observer = new MutationObserver(records => update(records));
  function update(records, all = false) {
    observer.disconnect();
    const nodes = new Set();
    const changed = new Set();
    for (const record of records) {
      if (record.type === "characterData") {
        texts.delete(record.target);
        nodes.add(record.target);
      } else if (record.type === "attributes") {
        const original = attributes.get(record.target);
        if (original) delete original[record.attributeName];
        changed.add(record.target);
      } else {
        for (const node of record.addedNodes) nodes.add(node);
      }
    }
    if (all) translateTree(document.body);
    else {
      for (const node of nodes) if (node.isConnected) translateTree(node);
      for (const element of changed) {
        for (const name of names) translateAttribute(element, name);
      }
    }
    observer.observe(document.body, {subtree: true, childList: true, characterData: true,
      attributes: true, attributeFilter: names});
  }

  function showMenu(open) {
    menu.hidden = !open;
    picker.setAttribute("aria-expanded", String(open));
    if (open) options.find(option => option.lang === locale).focus();
  }

  picker.onclick = () => showMenu(menu.hidden);
  picker.onkeydown = event => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      showMenu(true);
    }
  };
  menu.onkeydown = event => {
    if (event.key === "Escape" || event.key === "Tab") {
      if (event.key === "Escape") event.preventDefault();
      showMenu(false);
      picker.focus();
      return;
    }
    const index = options.indexOf(event.target);
    const moves = {
      ArrowDown: (index + 1) % options.length,
      ArrowUp: (index + options.length - 1) % options.length,
      Home: 0,
      End: options.length - 1,
    };
    if (Object.hasOwn(moves, event.key)) {
      event.preventDefault();
      options[moves[event.key]].focus();
    }
  };
  menu.onclick = event => {
    const option = event.target.closest('[role="menuitemradio"]');
    if (!option) return;
    showMenu(false);
    picker.focus();
    setLanguage(option.lang);
  };
  signIn.onchange = () => setLanguage(signIn.value);
  function closeOutside(event) {
    if (!menu.hidden && !picker.parentElement.contains(event.target)) showMenu(false);
  }
  document.addEventListener("pointerdown", closeOutside);
  document.addEventListener("focusin", closeOutside);

  async function setLanguage(code) {
    const request = ++revision;
    if (code === locale) return;
    let messages = {};
    if (code !== "es") {
      try {
        const response = await fetch("/locales/" + code + ".json?v=85");
        if (!response.ok) throw new Error("Missing locale");
        messages = Object.fromEntries(Object.entries(await response.json())
          .map(([source, translation]) => [decode(source), decode(translation)]));
      } catch {
        signIn.value = locale;
        return;
      }
    }
    if (request !== revision) return;
    locale = code;
    dictionary = messages;
    templates = compile(messages);
    document.documentElement.lang = code;
    signIn.value = code;
    for (const option of options) {
      const selected = option.lang === code;
      option.setAttribute("aria-checked", String(selected));
      if (selected) {
        name.lang = code;
        name.textContent = option.textContent;
      }
    }
    document.title = translate(title);
    description.content = translate(descriptionText);
    update(observer.takeRecords(), true);
    try { localStorage.setItem(key, code); } catch { /* Private browsing */ }
    window.dispatchEvent(new Event("hwencoderx-language"));
  }

  window.hxTranslate = translate;
  update([], true);
  if (initial !== "es") setLanguage(initial);
})();
