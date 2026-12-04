/* Punkt 390 (0.7.1b2): Sprache der Oberfläche (Deutsch/Englisch).
 *
 * Die Seite bleibt deutsch geschrieben. Bei Englisch übersetzt dieses Skript die sichtbaren Texte nachträglich im Browser
 * (Textknoten sowie title, aria-label, placeholder, label) über das Wörterbuch i18n/en.json: Schlüssel = deutscher Originaltext.
 * Bei Deutsch tut es nichts (kein Wörterbuch, kein Beobachter).
 *
 * Regeln:
 *  - Teile eines Textes werden nur ersetzt, wenn der Wörterbucheintrag mindestens zwei Wörter hat und an Wortgrenzen steht
 *    (einzelne Wörter wie „Zähler“ in Entitätsnamen bleiben unberührt); ein Durchlauf, Übersetztes wird nie erneut ersetzt.
 *  - Zeilen mit Zahlen über Einträge mit Platzhalter {n} (z. B. „{n} Zeilen“).
 *  - Nur geänderte Knoten werden bearbeitet, nicht bei jeder Änderung das ganze Dokument.
 *  - Sprachwechsel lädt die Seite neu (die Inhalte werden ohnehin aus den Daten neu gezeichnet).
 *  - Keine Übersetzung in .mono, code, pre, textarea, script, style und [data-no-i18n] (Entity-IDs, Muster, YAML) und in den
 *    Zeilen der Löschprotokolle (Inhalte bleiben vorerst deutsch).
 * Geschrieben wird nur über Textknoten (node.data) und setAttribute – nie innerHTML.
 *
 * Sprache (Punkt 391, ohne Knopf und ohne App-Option): die Sprache, die der Benutzer im HA-Profil eingestellt hat.
 * Die App-Seite läuft unter Ingress als iframe im selben Ursprung wie das HA-Frontend; dieses setzt <html lang> auf die
 * aktive Sprache (Profil, vom Server abgeglichen). Reihenfolge: lang der HA-Seite > localStorage „selectedLanguage“ des
 * HA-Frontends > Sprache von HA (.storage/core.config, über api/sprache) > Browsersprache > Deutsch.
 * „de…“ ergibt Deutsch, jede andere Sprache Englisch. Wechselt die Sprache im Profil, lädt die Seite neu.
 * Texte mit eingesetzten Werten: Einträge mit {x} (siehe vorlage()).
 */
(() => {
  "use strict";
  try { localStorage.removeItem("dbh_sprache"); } catch { /* Knopf aus 0.7.1b2 entfällt */ }
  const zuSprache = s => typeof s === "string" && s.trim() ? (s.trim().toLowerCase().startsWith("de") ? "de" : "en") : null;
  // HA-Frontend im übergeordneten Fenster (nur unter Ingress; anderer Ursprung oder kein Rahmen → null)
  const haSeite = () => { try { return window.parent !== window ? window.parent.document.documentElement : null; } catch { return null; } };
  const haProfil = () => zuSprache(haSeite()?.lang);
  const haGespeichert = () => { try { return zuSprache(JSON.parse(localStorage.getItem("selectedLanguage") || "null")); } catch { return null; } };

  let sprache = "de";
  let woerter = {}, teile = null, teilMusterRe = null;
  const cache = new Map();
  // Punkt 447 (0.7.1b40): schon übersetzte Texte nicht noch einmal übersetzen. Setzt die Seite einen Text, meldet der
  // MutationObserver danach auch die eigene Änderung; „10,77 Mio“ → „10.77M“ wurde so ein zweites Mal zu „10.77mo“ (Monate).
  const ergebnisse = new Set();
  const norm = s => s.replace(/\s+/g, " ").trim();
  const BUCHSTABE = /[A-Za-zÄÖÜäöüß]/;

  const WORT = /[\p{L}\p{N}_]/u;
  function teilMuster() {
    // Einträge mit mindestens zwei Wörtern, längste zuerst (an einer Stelle gewinnt der längste Treffer).
    // Wortgrenze nur an Enden, die ein Buchstabe oder eine Ziffer sind (Punkt 391: „) – von Hand wählbar“ nach „IDs“)
    const k = Object.keys(woerter).filter(s => s.length >= 8 && /\s/.test(s) && BUCHSTABE.test(s) && woerter[s] !== s && !s.includes("{"))
      .sort((a, b) => b.length - a.length);
    if (!k.length) return null;
    const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const teil = s => (WORT.test(s[0]) ? "(?<![\\p{L}\\p{N}_])" : "") + esc(s) + (WORT.test(s.at(-1)) ? "(?![\\p{L}\\p{N}_])" : "");
    return new RegExp(k.map(teil).join("|"), "gu");
  }

  // Punkt 391: Texte mit eingesetzten Werten, z. B. „Typ automatisch: {x} ({x}) – von Hand wählbar“.
  // Jeder Wert wird für sich übersetzt (Zahlen und IDs bleiben, „genaue IDs“ → „exact IDs“) und in derselben Reihenfolge eingesetzt.
  function vorlagenBauen() {
    const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    // zu allgemein: vorn und hinten ein Wert und weniger als zwei feste Wörter (z. B. „{x} Zeilen{x}“) – würde fremde Sätze treffen
    const allgemein = k => k.startsWith("{x}") && k.endsWith("{x}") && (k.replace(/\{x\}/g, " ").match(/\p{L}{2,}/gu) || []).length < 2;
    return Object.keys(woerter).filter(k => k.includes("{x}") && !allgemein(k)).map(k => {
      const fest = k.split("{x}");
      return { re: new RegExp("^" + fest.map(esc).join("(.*?)") + "$", "u"), ziel: woerter[k],
               laenge: fest.join("").length, stueck: fest.reduce((a, b) => b.length > a.length ? b : a, "") };
    }).sort((a, b) => b.laenge - a.laenge);
  }
  let vorlagen = [];
  const DE_WOERTER = "[äöüßÄÖÜ]|\\b(?:der|die|das|den|dem|des|und|oder|mit|von|bei|für|nicht|ist|sind|wird|werden|ein|eine|einer|auf|aus|nach|im|zu|zur|zum|am|letzten|vollen|noch|nur|alle|keine?|Zeilen|Tage|Tagen|Regel|Regeln|Muster|Lauf|Kurzzeit|Langzeit|Stand|bleibt|wie|als|sich|oder|bzw)\\b";
  const DEUTSCH = new RegExp(DE_WOERTER), DEUTSCH_G = new RegExp(DE_WOERTER, "g");

  // Punkt 391: Satzweise Rückfallstufe. Manche Texte zerlegt die Seite selbst (z. B. Kachel-Tooltips nur mit ihrem Teil
  // „Bestand: …“) oder setzt Sätze neu zusammen; dann gibt es keinen Eintrag für die ganze Zeile, wohl aber für den Absatz,
  // aus dem sie stammt. Aus jedem Eintrag mit gleicher Satzzahl in Deutsch und Englisch entsteht eine Satz-Zuordnung.
  // Satzende: Punkt nach einem Wort aus mindestens drei Buchstaben (nicht „z. B.“, „ca.“, „bzw.“, „inkl.“) oder nach Klammer/Zahl
  const SATZ = /(?<=(?<!\b(?:bzw|inkl|evtl|max|min|akt|Std|ggf|usw|vgl|Nr))\p{L}{3}[.!?…]|[)”“"\d%][.!?])\s+(?=[\p{Lu}„“"(•⚠▲])|(?<=\S)\s+(?=(?:Bestand|Löschmenge sofort|Prognose|Stock|Deletable now|Forecast):\s)/u;
  let saetze = new Map();
  function satzIndexBauen() {
    const m = new Map();
    for (const [k, v] of Object.entries(woerter)) {
      if (k.includes("{") || k.length < 20) continue;
      const a = k.split(SATZ), b = v.split(SATZ);
      if (a.length < 2 || a.length !== b.length) continue;
      a.forEach((s, i) => { if (!m.has(s) && !(s in woerter)) m.set(s, b[i]); });
    }
    return m;
  }
  function satzweise(text, tiefe) {
    const teile = text.split(SATZ);
    let treffer = 0;
    const neu = teile.map(s => {
      const e = woerter[s] ?? saetze.get(s) ?? (teile.length > 1 ? zeile(s, tiefe + 1) : undefined);
      if (e !== undefined && e !== s) { treffer++; return e; }
      return s;
    });
    return treffer ? neu.join(" ") : undefined;
  }

  // von zwei Kandidaten den mit weniger deutschen Resten (bei Gleichstand den ersten)
  const reste = s => (s.match(DEUTSCH_G) || []).length;
  const besser = (a, b) => a === undefined ? b : b === undefined ? a : reste(b) < reste(a) ? b : a;

  // Punkt 391: zusammengesetzte Zeilen („Thema: Text“, „A · B“, „A – B“, „A (B)“) – Teile einzeln übersetzen.
  // Greift erst, wenn es für die ganze Zeile keinen Eintrag gibt; Teile ohne Eintrag bleiben, wie sie sind.
  // 0.7.2b2: auch „A / B“ (z. B. „7 Tage / Attribute 3 Tage / unbegrenzt“) und „A + B“ (zusammengefasste Regeln)
  const TRENNER = [/^([^:]{1,60}?):\s(.+)$/su, /^(.+?)\s·\s(.+)$/su, /^(.+?)\s–\s(.+)$/su, /^(.+?);\s(.+)$/su, /^(.+?),\s(.+)$/su,
                   /^(.+?)\s\/\s(.+)$/su, /^(.+?)\s\+\s(.+)$/su];
  const ZEICHEN = [": ", " · ", " – ", "; ", ", ", " / ", " + "];
  function zerlegen(text, tiefe) {
    if (tiefe > 12) return undefined;
    let best;
    for (let i = 0; i < TRENNER.length; i++) {
      if (i === 4 && text.length > 160) continue;      // Komma nur in kurzen Zeilen (Listen), nicht in langen Sätzen
      const m = TRENNER[i].exec(text);
      if (!m) continue;
      const a = zeile(m[1], tiefe + 1), b = zeile(m[2], tiefe + 1);
      if (a !== m[1] || b !== m[2]) {
        best = besser(best, a + ZEICHEN[i] + b);
        if (!reste(best)) return best;                   // ohne deutsche Reste: nicht weiter suchen
      }
    }
    if (best !== undefined) return best;
    const k = /^(.+?)\s\(([^()]+)\)([.:]?)$/su.exec(text);     // „Text (Zusatz)“
    if (k) {
      const a = zeile(k[1], tiefe + 1), b = zeile(k[2], tiefe + 1);
      if (a !== k[1] || b !== k[2]) return `${a} (${b})${k[3]}`;
    }
    return undefined;
  }
  // 0.7.1b11: gekürzte Listen enden auf „ …“ (z. B. Regelcheck „… nicht mehr: a.b, c.d, … …“) – zählt mit zur Liste
  const DATENLISTE = /^(?=[\w*?:-]*[.*|])[\w.*?|:-]+(?:, (?=[\w*?:-]*[.*|])[\w.*?|:-]+)*(?: …)?$/;       // eine ID oder Liste, jedes Glied mit . * oder |
  const DATENLISTE_G = /(?=[\w*?:-]*[.*|])[\w.*?|:-]+(?:, (?=[\w*?:-]*[.*|])[\w.*?|:-]+){2,}(?: …)?/g;
  function vorlage(text, tiefe) {
    if (tiefe > 12) return undefined;
    // Listen von Entity-IDs/Mustern („a.b_*, c.d, …“) sind Daten: sie zählen weder zur Länge noch als langer Text (Punkt 394)
    const kern = text.replace(DATENLISTE_G, "#").length;
    const lang = kern > 120;
    for (const v of vorlagen) {
      if (lang && v.laenge < kern * 0.3) continue;      // lange Zeilen: nur Vorlagen, die einen guten Teil abdecken
      if (!text.includes(v.stueck)) continue;
      const m = v.re.exec(text);
      if (!m) continue;
      // ein eingesetzter Wert, der deutscher Satzteil (oder ein langer Text) ist und sich nicht übersetzen lässt → falscher
      // Treffer, z. B. „{x} Tage“ auf „Mittel der letzten 7 vollen Tage“
      const werte = m.slice(1).map(w => zeile(w, tiefe + 1));
      if (m.slice(1).some((w, j) => werte[j] === w && (DEUTSCH.test(w) || (w.length > 80 && !DATENLISTE.test(w))))) continue;
      let i = 0;
      return v.ziel.replace(/\{x\}/g, () => zahlenEN(werte[i++] ?? ""));
    }
    return undefined;
  }

  function t(text) {
    if (sprache === "de" || typeof text !== "string") return text;
    if (ergebnisse.has(text)) return text;                     // Punkt 447: eigenes Ergebnis
    // Punkt 396: deutsche Datumsangaben (auch in Beispielen wie „<1.9.2026“ und in Texten ohne Wörterbucheintrag) im Format des HA-Profils
    if (!BUCHSTABE.test(text)) return HAT_DATUM_DE.test(text) ? datumEN(text) : text;
    // mehrzeilige Texte (title mit Zeilenumbrüchen) zeilenweise – die Schlüssel sind einzelne Zeilen
    const neu = text.includes("\n") ? text.split("\n").map(zeile).join("\n") : zeile(text);
    return HAT_DATUM_DE.test(neu) ? datumEN(neu) : neu;
  }
  const HAT_DATUM_DE = /\d\.\d{1,2}\.\d{2}/;

  // Zeilen mit Zahlen: Einträge mit {n} je Zahl, z. B. „{n} Tsd. Zeilen“ → „{n}k rows“ (Zahlen in Reihenfolge eingesetzt)
  const ZAHL = /\d+(?:[.,:/\u202f\u00a0]\d+)*/g;   // auch Datum und Uhrzeit (01.12.26, 01/12/2026, 17:50) als eine Zahl
  // Punkt 394: Zahlen im deutschen Format (Tausenderpunkt „1.016“, Dezimalkomma „2,5“) – kommen aus dem Python-Teil der App –
  // in eingesetzten Werten auf Englisch umstellen („1,016“, „2.5“). Version (0.7.1) und englisch
  // formatierte Zahlen der Seite („1,016“, „0.125“) passen nicht ins Muster und bleiben, wie sie sind.
  const ZAHL_DE = /(?<![\d.,])(?:[1-9]\d{0,2}(?:\.\d{3})+(?:,\d+)?|\d+,\d{1,2})(?![\d]|[.,]\d)/g;
  // Punkt 395: deutsches Datum aus dem Python-Teil („30.11.2026“, „30.11.26“) im Format des HA-Profils
  const DATUM_DE = /(?<![\d.])(\d{1,2})\.(\d{1,2})\.(\d{4}|\d{2})(?![\d]|\.\d)/g;
  const datumEN = s => s.replace(DATUM_DE, (z, t, m, j) => {
    if (+t < 1 || +t > 31 || +m < 1 || +m > 12) return z;
    const d = new Date(j.length === 2 ? 2000 + +j : +j, +m - 1, +t);
    return datumText(d, { day: "numeric", month: "numeric", year: j.length === 2 ? "2-digit" : "numeric" }, "datum");
  });
  const zahlenEN = s => datumEN(s).replace(ZAHL_DE, z => z.replace(/\./g, "\u0000").replace(",", ".").replace(/\u0000/g, ","));
  // 0.7.2b2/b3: Kurzangaben der Vorhaltezeiten auch mitten im Text („7T/2J“, „1J/∞“, „global/7T“, „A 3T“) – T/W/M/J → d/w/mo/y.
  // W und M nur in Gruppen mit „/“ (sonst Watt bzw. Millionen), T und J auch einzeln
  const EINHEIT = { T: "d", W: "w", M: "mo", J: "y" };
  const KURZ_GRUPPE = /(?<![\p{L}\p{N}_.])(?:\d+[TWMJ]|∞|global)(?:\/(?:\d+[TWMJ]|∞|global))+(?![\p{L}\p{N}_])/gu;
  const KURZ_EINZELN = /(?<![\p{L}\p{N}_.,\/])(\d+)([TJ])(?![\p{L}\p{N}_\/])/gu;
  const kurzformen = s => !/\d[TWMJ]/.test(s) ? s : s.replace(KURZ_GRUPPE, g => g.replace(/(\d+)([TWMJ])/g, (z, n, e) => n + EINHEIT[e]))
    .replace(KURZ_EINZELN, (z, n, e) => n + EINHEIT[e]);
  function muster(schluessel) {
    if (!/\d/.test(schluessel)) return undefined;
    const zahlen = schluessel.match(ZAHL), ziel = woerter[schluessel.replace(ZAHL, "{n}")];
    if (ziel === undefined) return undefined;
    let i = 0;
    return ziel.replace(/\{n\}/g, () => zahlenEN(zahlen[i++] ?? ""));
  }

  // „Text.“ oder „Text:“, wenn nur „Text“ im Wörterbuch steht (der Punkt wird beim Zusammensetzen angehängt)
  function ohnePunkt(s) {
    const m = /^(.+?)([.:])$/s.exec(s);
    const e = m && woerter[m[1]];
    return e === undefined || e === null ? undefined : e.endsWith(m[2]) ? e : e + m[2];
  }

  function zeile(text, tiefe = 0) {
    if (!BUCHSTABE.test(text)) return text;
    const schluessel = norm(text);
    let erg = cache.get(schluessel);
    if (erg === undefined) {
      erg = woerter[schluessel] ?? ohnePunkt(schluessel) ?? muster(schluessel) ?? (() => {
        // Vorlage zuerst; bleiben darin deutsche Reste, gewinnt die Zerlegung mit weniger Resten
        const v = vorlage(schluessel, tiefe);
        if (v !== undefined && !reste(v)) return v;
        const z = besser(v, zerlegen(schluessel, tiefe));
        return z !== undefined && !reste(z) ? z : besser(z, satzweise(schluessel, tiefe));
      })();
      if (erg === undefined) erg = teile ? schluessel.replace(teile, m => woerter[m] ?? m) : schluessel;
      if (tiefe === 0) erg = kurzformen(erg);
      if (cache.size > 20000) cache.clear();
      cache.set(schluessel, erg);
    }
    if (erg === schluessel) return text;
    const aus = text.match(/^\s*/)[0] + erg + text.match(/\s*$/)[0];
    if (ergebnisse.size > 20000) ergebnisse.clear();
    ergebnisse.add(aus);                                       // Punkt 447
    return aus;
  }

  // Punkt 390 (Vorgabe Andreas 01.12.): Inhalte der Löschprotokolle bleiben vorerst deutsch, nur Köpfe und Bedienung werden übersetzt
  // Punkt 393 (0.7.1b11): Löschprotokoll-Tabellen werden jetzt übersetzt; Regelnamen und Meldungen darin tragen data-no-i18n.
  // .mono (Entity-IDs, Muster) bleibt ausgenommen, Chips darin (Hinweise, Schutz) aber nicht.
  const AUSNAHME = "script,style,code,pre,textarea,[data-no-i18n]";
  const ausnehmen = el => !el || !!el.closest(AUSNAHME) || (!!el.closest(".mono") && !el.closest(".chip"));
  const ATTRIBUTE = ["title", "aria-label", "placeholder", "label"];   // label: Überschriften von <optgroup>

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
    if (wurzel.nodeType !== Node.ELEMENT_NODE || wurzel.closest(AUSNAHME)) return;   // in .mono weiter: Chips darin werden übersetzt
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

  // Sprache im HA-Profil geändert → neu laden (die Inhalte werden ohnehin aus den Daten neu gezeichnet)
  function profilBeobachten() {
    const html = haSeite();
    if (!html) return;
    try {
      new MutationObserver(() => { if (haProfil() && haProfil() !== sprache) location.reload(); })
        .observe(html, { attributes: true, attributeFilter: ["lang"] });
    } catch { /* ohne Beobachter gilt die Sprache bis zum nächsten Laden */ }
  }

  async function start() {
    let gewaehlt = haProfil() || haGespeichert();
    if (!gewaehlt) {
      try {
        const r = await fetch("api/sprache", { cache: "no-store" });
        if (r.ok) gewaehlt = zuSprache((await r.json()).ha);
      } catch { /* App nicht erreichbar */ }
    }
    sprache = gewaehlt || zuSprache(navigator.language) || "de";
    profilBeobachten();
    document.documentElement.lang = sprache;
    if (sprache === "en") {
      try {
        const r = await fetch("i18n/en.json");
        if (!r.ok) throw new Error(String(r.status));
        const d = await r.json();
        woerter = Object.fromEntries(Object.entries(d).filter(([k, v]) => !/^_[a-z]/.test(k) && typeof v === "string"));   // „_hinweis“ ist Kommentar, „__alle …“ ein Text
        teile = teilMusterRe = teilMuster();
        vorlagen = vorlagenBauen();
        saetze = satzIndexBauen();
      } catch {
        sprache = "de";                 // ohne Wörterbuch bleibt die Seite deutsch
        document.documentElement.lang = "de";
      }
    }
    if (sprache === "en") { baum(document.body); beobachten(); }
  }

  // Punkt 395: Zahlen-, Datums- und Uhrzeitformat wie im HA-Profil (Sprache, Zahlenformat, Datumsformat, Zeitformat).
  // HA hält die Einstellungen in hass.locale (FrontendLocaleData: language, number_format, date_format, time_format);
  // unter Ingress ist die HA-Seite same-origin und lesbar. Ohne sie gilt die Sprache der Oberfläche mit ihren Standards.
  function haLocale() {
    try { const l = window.parent !== window ? window.parent.document.querySelector("home-assistant")?.hass?.locale : null;
          return l && typeof l.language === "string" ? l : null; } catch { return null; }
  }
  const ZAHLFORMAT = { comma_decimal: "en-US", decimal_comma: "de", space_comma: "fr", quote_decimal: "de-CH" };   // wie HA (numberFormatToLocale)
  let fmt = null;
  function formate() {
    if (fmt && fmt.sprache === sprache) return fmt;
    const l = haLocale() || {};
    // Grundsprache für Datum und Zahlen: die HA-Sprache (z. B. en oder en-GB), wenn sie zur Oberfläche passt. Bei anderen
    // HA-Sprachen (z. B. fr, nl – Oberfläche dann englisch) en-GB: Tag vor Monat und 24 h wie in den meisten Ländern,
    // aber englische Monatsnamen passend zur Oberfläche; Zahlen- und Datumsformat des Profils gelten trotzdem
    const lang = typeof l.language === "string" ? l.language : "";
    const basis = lang.toLowerCase().startsWith(sprache) ? lang : (sprache === "en" ? (lang ? "en-GB" : "en") : "de-DE");
    let zahl = l.number_format === "system" ? undefined : ZAHLFORMAT[l.number_format] ?? basis;
    try { new Intl.NumberFormat(zahl); } catch { zahl = basis; }
    let datum = l.date_format === "system" ? undefined : basis;
    try { new Intl.DateTimeFormat(datum); } catch { datum = basis; }
    const h12 = l.time_format === "12" ? true : l.time_format === "24" ? false
      : new Intl.DateTimeFormat(l.time_format === "system" ? undefined : datum, { hour: "numeric" }).resolvedOptions().hour12 ?? false;
    const ordnung = { DMY: ["day", "month", "year"], MDY: ["month", "day", "year"], YMD: ["year", "month", "day"] }[l.date_format] || null;
    // Reihenfolge, in der das Datum tatsächlich erscheint (für die Eingabe in Filtern)
    const reihe = ordnung || new Intl.DateTimeFormat(datum, { day: "numeric", month: "numeric", year: "numeric" })
      .formatToParts(new Date(2026, 8, 1)).map(x => x.type).filter(x => ["day", "month", "year"].includes(x));
    // Zeitzone „Server“: Zeitpunkte in der Zeitzone von HA statt der des Browsers (wie HA resolveTimeZone)
    let zone;
    try { zone = l.time_zone === "server" ? window.parent.document.querySelector("home-assistant")?.hass?.config?.time_zone : undefined;
          if (zone) new Intl.DateTimeFormat("en", { timeZone: zone }); } catch { zone = undefined; }
    const teileZ = new Intl.NumberFormat(zahl).formatToParts(12345.5);
    const dezimal = teileZ.find(x => x.type === "decimal")?.value || ".";
    return fmt = { sprache, zahl, datum, h12, ordnung, reihe, zone, dezimal, ohneGruppen: l.number_format === "none" };
  }
  // Datum/Uhrzeit formatieren; bei DMY/MDY/YMD werden Tag, Monat und Jahr umgestellt, solange der Monat als Zahl erscheint
  // (wie HA formatDateNumeric) – Monatsnamen („1 December 2026“) folgen der Sprache
  function datumText(d, opt, art) {
    const f = formate();
    const o = { ...(opt || {}) };
    if (art === "datum" && !o.dateStyle && !o.day && !o.month && !o.year && !o.weekday) Object.assign(o, { day: "numeric", month: "numeric", year: "numeric" });
    if (art === "uhr" && !o.timeStyle && !o.hour) Object.assign(o, { hour: "numeric", minute: "2-digit", second: "2-digit" });
    if (art === "zeit" && !o.dateStyle && !o.timeStyle && !o.hour && !o.day) Object.assign(o, { dateStyle: "short", timeStyle: "short" });
    if (f.ordnung && o.dateStyle === "short") {      // feste Reihenfolge: Jahr vierstellig, sonst ist z. B. „26/12/1“ mehrdeutig
      delete o.dateStyle; Object.assign(o, { day: "numeric", month: "numeric", year: "numeric" });
      if (o.timeStyle === "short") { delete o.timeStyle; Object.assign(o, { hour: "numeric", minute: "2-digit" }); }
    }
    if (o.hour || o.timeStyle) o.hour12 = f.h12;
    // Zeitzone „Server“ nur für Zeitpunkte; reine Kalendertage (lokal Mitternacht oder Mittag, z. B. aus „2026-11-30“) bleiben, sonst kippt der Tag
    if (f.zone && (art !== "datum" || (d.getMinutes() || d.getSeconds() || (d.getHours() !== 0 && d.getHours() !== 12)))) o.timeZone = f.zone;
    const df = new Intl.DateTimeFormat(f.datum, o);
    if (!f.ordnung) return df.format(d);
    const teile = df.formatToParts(d);
    const monat = teile.find(x => x.type === "month");
    if (!monat || !/^\d+$/.test(monat.value)) return teile.map(x => x.value).join("");
    const plaetze = teile.map((x, i) => ["day", "month", "year"].includes(x.type) ? i : -1).filter(i => i >= 0);
    const werte = Object.fromEntries(plaetze.map(i => [teile[i].type, teile[i].value]));
    const reihe = f.ordnung.filter(t => t in werte);
    plaetze.forEach((i, j) => { teile[i] = { type: reihe[j], value: werte[reihe[j]] }; });
    return teile.map(x => x.value).join("");
  }

  // Punkt 396: Filtereingaben im Format des HA-Profils in die interne Schreibweise der Filter (wie spaltenfilter.py) umsetzen:
  // Datum → T.M.JJJJ, Zahl → Dezimalkomma ohne Tausendertrennzeichen. Ein Datum mit Punkt (1.9.2026) gilt immer als T.M.J,
  // eines mit vierstelliger Zahl vorn als J-M-T (ISO); sonst gilt die Reihenfolge des Profils.
  function filterKanon(typ, a) {
    if (typeof a !== "string" || !a.trim()) return a;
    const f = formate();
    if (typ === "datum") {
      return a.replace(/(?<!\d)(\d{1,4})([./-])(\d{1,2})\2(\d{1,4})(?!\d)/g, (z, x, tr, y, w) => {
        if (tr === "." && x.length <= 2) return z;                       // 1.9.2026: schon die interne Schreibweise
        let t, m, j;
        if (x.length > 2) [j, m, t] = [x, y, w];                         // Jahr vorn (ISO, JMT)
        else {
          const tm = f.reihe.filter(r => r !== "year");                  // Tag und Monat in der Reihenfolge des Profils
          const wert = w.length > 2 || f.reihe[2] === "year" ? { [tm[0]]: x, [tm[1]]: y, year: w }
                                                           : { [f.reihe[0]]: x, [f.reihe[1]]: y, [f.reihe[2]]: w };
          [t, m, j] = [wert.day, wert.month, wert.year];
        }
        return `${+t}.${+m}.${j}`;
      });
    }
    if (typ === "zahl" || typ === "gb" || typ === "min") {
      // je Zahl: Dezimal- und Tausendertrennzeichen erkennen; eindeutig ist das letzte von zwei verschiedenen Zeichen,
      // ein einzelnes Zeichen vor genau drei Ziffern gilt wie im Profil, sonst als Dezimalzeichen
      return a.replace(/\d[\d.,'\u2019\u00a0\u202f]*\d|\d/g, z => {
        const roh = z.replace(/['\u2019\u00a0\u202f]/g, "");
        const zeichen = [...new Set(roh.match(/[.,]/g) || [])];
        let dez = null;
        if (zeichen.length === 2) dez = roh.lastIndexOf(".") > roh.lastIndexOf(",") ? "." : ",";
        else if (zeichen.length === 1) {
          const c = zeichen[0], n = roh.split(c).length - 1, nach = roh.slice(roh.lastIndexOf(c) + 1);
          dez = n > 1 ? null : nach.length !== 3 ? c : f.dezimal === c ? c : null;
        }
        const [ganz, rest] = dez ? [roh.slice(0, roh.lastIndexOf(dez)), roh.slice(roh.lastIndexOf(dez) + 1)] : [roh, null];
        return ganz.replace(/[.,]/g, "") + (rest !== null ? "," + rest : "");
      });
    }
    return a;
  }

  const bereit = start();
  window.I18N = {
    t,
    bereit,
    get sprache() { return sprache; },
    // Zahlenformat (Locale für toLocaleString); folgt dem Zahlenformat im HA-Profil
    get loc() { return formate().zahl; },
    zahl: (n, opt) => Number(n).toLocaleString(formate().zahl, formate().ohneGruppen ? { ...(opt || {}), useGrouping: false } : opt),
    datum: (d, opt) => datumText(d, opt, "datum"),
    zeit: (d, opt) => datumText(d, opt, "zeit"),
    uhr: (d, opt) => datumText(d, opt, "uhr"),
    filter: filterKanon,
  };
})();
