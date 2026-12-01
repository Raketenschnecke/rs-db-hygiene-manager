/* Punkt 390 (0.7.1b2): Sprache der Oberfläche (Deutsch/Englisch).
 *
 * Die Seite bleibt deutsch geschrieben. Bei Englisch übersetzt dieses Skript die sichtbaren Texte nachträglich im Browser
 * (Textknoten sowie title, aria-label, placeholder) über das Wörterbuch i18n/en.json: Schlüssel = deutscher Originaltext.
 * Bei Deutsch tut es nichts (kein Wörterbuch, kein Beobachter).
 *
 * Ansatz nach ugso.js aus „UGSo MariaDB Hygiene Manager“ (Fork dieser App), MIT-Lizenz,
 * Copyright (c) 2026 UGSo / Uwe Grimm. Gegenüber dem Vorbild:
 *  - Teile eines Textes werden nur ersetzt, wenn der Wörterbucheintrag mindestens zwei Wörter hat und an Wortgrenzen steht
 *    (einzelne Wörter wie „Zähler“ in Entitätsnamen bleiben unberührt); ein Durchlauf, Übersetztes wird nie erneut ersetzt.
 *  - Zeilen mit Zahlen über Einträge mit Platzhalter {n} (z. B. „{n} Zeilen“).
 *  - Nur geänderte Knoten werden bearbeitet, nicht bei jeder Änderung das ganze Dokument.
 *  - Sprachwechsel lädt die Seite neu (die Inhalte werden ohnehin aus den Daten neu gezeichnet).
 *  - Keine Übersetzung in .mono, code, pre, textarea, script, style und [data-no-i18n] (Entity-IDs, Muster, YAML) und in den
 *    Zeilen der Löschprotokolle (Inhalte bleiben vorerst deutsch).
 * Geschrieben wird nur über Textknoten (node.data) und setAttribute – nie innerHTML.
 *
 * Sprache: Knopf DE/EN oben (im Browser gemerkt) > App-Option „sprache“ (de/en) > bei „auto“ die Sprache von Home Assistant.
 */
(() => {
  "use strict";
  const SPEICHER = "dbh_sprache";
  const gemerkt = () => { try { const s = localStorage.getItem(SPEICHER); return s === "de" || s === "en" ? s : null; } catch { return null; } };
  const merke = s => { try { if (s) localStorage.setItem(SPEICHER, s); else localStorage.removeItem(SPEICHER); } catch { /* optional */ } };

  let sprache = gemerkt() || "de";
  let woerter = {}, teile = null;
  const cache = new Map();
  const norm = s => s.replace(/\s+/g, " ").trim();
  const BUCHSTABE = /[A-Za-zÄÖÜäöüß]/;

  function teilMuster() {
    // Einträge mit mindestens zwei Wörtern, längste zuerst (an einer Stelle gewinnt der längste Treffer)
    const k = Object.keys(woerter).filter(s => s.length >= 8 && /\s/.test(s) && BUCHSTABE.test(s) && woerter[s] !== s)
      .sort((a, b) => b.length - a.length);
    if (!k.length) return null;
    const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    return new RegExp(`(?<![\\p{L}\\p{N}_])(?:${k.map(esc).join("|")})(?![\\p{L}\\p{N}_])`, "gu");
  }

  function t(text) {
    if (sprache === "de" || typeof text !== "string" || !BUCHSTABE.test(text)) return text;
    // mehrzeilige Texte (title mit Zeilenumbrüchen) zeilenweise – die Schlüssel sind einzelne Zeilen
    if (text.includes("\n")) return text.split("\n").map(zeile).join("\n");
    return zeile(text);
  }

  // Zeilen mit Zahlen: Einträge mit {n} je Zahl, z. B. „{n} Tsd. Zeilen“ → „{n}k rows“ (Zahlen in Reihenfolge eingesetzt)
  const ZAHL = /\d+(?:[.,:/\u202f\u00a0]\d+)*/g;   // auch Datum und Uhrzeit (01.12.26, 01/12/2026, 17:50) als eine Zahl
  function muster(schluessel) {
    if (!/\d/.test(schluessel)) return undefined;
    const zahlen = schluessel.match(ZAHL), ziel = woerter[schluessel.replace(ZAHL, "{n}")];
    if (ziel === undefined) return undefined;
    let i = 0;
    return ziel.replace(/\{n\}/g, () => zahlen[i++] ?? "");
  }

  function zeile(text) {
    if (!BUCHSTABE.test(text)) return text;
    const schluessel = norm(text);
    let erg = cache.get(schluessel);
    if (erg === undefined) {
      erg = woerter[schluessel] ?? muster(schluessel);
      if (erg === undefined) erg = teile ? schluessel.replace(teile, m => woerter[m] ?? m) : schluessel;
      if (cache.size > 20000) cache.clear();
      cache.set(schluessel, erg);
    }
    if (erg === schluessel) return text;
    return text.match(/^\s*/)[0] + erg + text.match(/\s*$/)[0];
  }

  // Punkt 390 (Vorgabe Andreas 01.12.): Inhalte der Löschprotokolle bleiben vorerst deutsch, nur Köpfe und Bedienung werden übersetzt
  const AUSNAHME = "script,style,code,pre,textarea,.mono,[data-no-i18n],#tLaeufe tbody,#tSumme tbody";
  const ausnehmen = el => !el || !!el.closest(AUSNAHME);
  const ATTRIBUTE = ["title", "aria-label", "placeholder"];

  function textKnoten(n) {
    if (ausnehmen(n.parentElement)) return;
    const fest = n.parentElement.closest("[data-en]");
    if (fest) return festerText(fest);
    const neu = t(n.data);
    if (neu !== n.data) n.data = neu;
  }
  function attribute(el) {
    if (ausnehmen(el)) return;
    for (const a of ATTRIBUTE) {
      if (!el.hasAttribute(a)) continue;
      const alt = el.getAttribute(a), neu = t(alt);
      if (neu !== alt) el.setAttribute(a, neu);
    }
  }
  // Elemente mit data-en: fester englischer Text statt Übersetzung je Textknoten (z. B. „Analyse<br>starten“ → „Start analysis“)
  function festerText(el) {
    if (el.dataset.en && el.textContent !== el.dataset.en) el.textContent = el.dataset.en;
  }

  function baum(wurzel) {
    if (wurzel.nodeType === Node.TEXT_NODE) return textKnoten(wurzel);
    if (wurzel.nodeType !== Node.ELEMENT_NODE || ausnehmen(wurzel)) return;
    if (wurzel.dataset.en) { attribute(wurzel); return festerText(wurzel); }
    attribute(wurzel);
    const w = document.createTreeWalker(wurzel, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT, {
      acceptNode: n => n.nodeType === Node.ELEMENT_NODE && n.matches(AUSNAHME) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT });
    for (let n = w.nextNode(); n; n = w.nextNode()) {
      if (n.nodeType === Node.TEXT_NODE) textKnoten(n);
      else { attribute(n); if (n.dataset.en) festerText(n); }
    }
  }

  let offen = new Set(), geplant = false;
  function abarbeiten() {
    geplant = false;
    const liste = offen; offen = new Set();
    for (const n of liste) if (n.isConnected) baum(n);
  }
  function beobachten() {
    new MutationObserver(ms => {
      for (const m of ms) {
        if (m.type === "childList") m.addedNodes.forEach(n => offen.add(n));
        else offen.add(m.target);    // characterData (Textknoten) oder attributes (Element)
      }
      if (!geplant && offen.size) { geplant = true; queueMicrotask(abarbeiten); }
    }).observe(document.documentElement, { childList: true, subtree: true, characterData: true,
                                           attributes: true, attributeFilter: ATTRIBUTE });
    // Meldungen über die Browser-Dialoge
    for (const name of ["alert", "confirm", "prompt"]) {
      const orig = window[name].bind(window);
      window[name] = (meldung, ...rest) => orig(t(String(meldung ?? "")), ...rest);
    }
  }

  function knoepfe() {
    document.querySelectorAll("[data-sprache]").forEach(b => {
      b.setAttribute("aria-pressed", String(b.dataset.sprache === sprache));
      b.addEventListener("click", () => {
        if (b.dataset.sprache === sprache) return;
        merke(b.dataset.sprache);
        location.reload();
      });
    });
  }

  async function start() {
    let option = null;
    try {
      const r = await fetch("api/sprache", { cache: "no-store" });
      if (r.ok) option = (await r.json()).sprache;
    } catch { /* App nicht erreichbar: Deutsch bzw. gemerkte Sprache */ }
    sprache = gemerkt() || (option === "en" ? "en" : "de");
    document.documentElement.lang = sprache;
    if (sprache === "en") {
      try {
        const r = await fetch("i18n/en.json");
        if (!r.ok) throw new Error(String(r.status));
        const d = await r.json();
        woerter = Object.fromEntries(Object.entries(d).filter(([k, v]) => !k.startsWith("_") && typeof v === "string"));
        teile = teilMuster();
      } catch {
        sprache = "de";                 // ohne Wörterbuch bleibt die Seite deutsch
        document.documentElement.lang = "de";
      }
    }
    if (sprache === "en") { baum(document.body); beobachten(); }
  }

  const bereit = start();
  window.I18N = {
    t,
    bereit,
    get sprache() { return sprache; },
    // Zahlen- und Datumsformat; en-GB: Tag.Monat-Reihenfolge, Dezimalpunkt
    get loc() { return sprache === "en" ? "en-GB" : "de-DE"; },
  };
  document.addEventListener("DOMContentLoaded", () => bereit.finally(knoepfe));
})();
