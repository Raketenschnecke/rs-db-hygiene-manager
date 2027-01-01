"""Prüft, ob jeder sichtbare deutsche Text der Oberfläche einen Eintrag im englischen Wörterbuch hat.

Liest rs_db_hygiene/app/static/index.html, sammelt die Texte aus dem HTML und aus den Zeichenketten der Skripte
(Zerlegung der Skripte mit acorn, über Node: `npx acorn@8.15.0`) und vergleicht sie mit rs_db_hygiene/app/static/i18n/en.json.
Dazu die Zeichenketten der Python-Module der App (Meldungen, Gründe, Hinweise, die über die API in der
Oberfläche erscheinen), zerlegt mit dem Python-eigenen ast. Ausgenommen: Docstrings, Log-Aufrufe (_LOG.info usw.),
SQL, reguläre Ausdrücke, Kopfzeilen-Namen sowie bericht.py und bericht_mail.py (Statusmail, siehe unten).
Fehlt ein Eintrag, endet das Skript mit Code 1 und listet die Texte. Ein Text, der auf Englisch gleich bleibt, steht
im Wörterbuch mit sich selbst als Wert.
Die Statusmail (bericht.py, bericht_mail.py) hat ein eigenes Wörterbuch rs_db_hygiene/app/bericht_en.json. Geprüft wird:
jeder feste Text in tr(…), T(…), t(…), h(…) und t_(…) hat einen Eintrag mit denselben Platzhaltern {n}/{x}, kein Eintrag ist
übrig, und keine Zeichenkette außerhalb dieser Aufrufe sieht nach sichtbarem Text aus (sonst wäre sie nicht übersetzt).

Aufruf:  python3 tools/i18n_pruefen.py            Prüfung (für die GitHub-Aktion)
         python3 tools/i18n_pruefen.py --json X   zusätzlich alle gefundenen Texte als JSON-Liste nach X schreiben
         ACORN="node pfad/zu/acorn/bin/acorn" python3 tools/i18n_pruefen.py   eigener acorn-Aufruf statt npx

Die Regeln für einen Text (Zerlegung an Tags und Zeilenumbrüchen, Leerraum zusammengefasst) müssen zu i18n.js passen
(zeilenweise Übersetzung).
"""
import ast
import glob
import html
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX = os.path.join(WURZEL, "rs_db_hygiene", "app", "static", "index.html")
EN = os.path.join(WURZEL, "rs_db_hygiene", "app", "static", "i18n", "en.json")
PY = os.path.join(WURZEL, "rs_db_hygiene", "app", "*.py")
# Texte der App-Konfiguration in HA (Einstellungen → Apps → … → Konfiguration)
KONFIG = os.path.join(WURZEL, "rs_db_hygiene", "config.yaml")
KONFIG_UE = os.path.join(WURZEL, "rs_db_hygiene", "translations", "{}.yaml")
BERICHT_PY = ("bericht.py", "bericht_mail.py")   # Statusmail: eigenes Wörterbuch
PY_OHNE = BERICHT_PY + ("berichttext.py", "einheiten.py")   # einheiten.py enthält nur Einheiten
BERICHT_EN = os.path.join(WURZEL, "rs_db_hygiene", "app", "bericht_en.json")
BERICHT_TR = {"tr": 1, "T": 0, "t": 0, "h": 0, "t_": 0}   # Aufrufname → Stelle des Textes unter den Argumenten
ACORN = shlex.split(os.environ.get("ACORN", "npx --yes acorn@8.15.0"))

# Zeichenketten, die Code sind und nie als Text erscheinen (Selektoren, Parameter, Attributschnipsel)
PLATZ = "\x01"   # Platzhalter für eingesetzte Werte
CODE = re.compile(r'^[a-z]{2}-[A-Z]{2}$|^[#&\[@]|^\.(?! )|^:(?! )|\[data-|:not\(|^[a-z]+:[a-z_]+$|="|^["\'>]|^[A-Z_]+:'
                  # CSS-Funktionen, Klassenlisten, API-Pfade, Dateinamen in zusammengesetzten Zeichenketten
                  r'|^[a-z-]+\(|^url\(|[?&][a-z_]+=|^[a-z_]+/[a-z_]|\.csv$|^; |^[a-z]+(?:-[a-z]+)* [a-z]+-')


def ist_text(t):
    # Code-Schnipsel aus Skripten (Klammern, Pfeilfunktionen, CSS „eigenschaft: wert;“) gelten nicht als Text;
    # Semikolons in Sätzen schon (anders als im Vorbild, das solche Sätze nie erfasste)
    return (1 < len(t) < 4000 and re.search(r"[a-zA-ZäöüÄÖÜß]", t) and not re.fullmatch(r"[a-z0-9_.:/?*#=\-]+", t)
            and not re.search(r"[{}]|=>|[a-z-]+:\s*[^;\s]+;", t) and not CODE.search(t))


def add(werte, v, html_text=False):
    """Nimmt die Texte aus v (HTML-Schnipsel oder Zeichenkette mit PLATZ für eingesetzte Werte) in werte auf."""
    v = re.sub(r"\{[a-z_]+\}", PLATZ, v)     # Platzhalter wie {pkd}, die das Skript später ersetzt
    # Tags samt Attributwerten in Anführungszeichen (die auch „>“ enthalten können, z. B. value=">=")
    for teil in re.split(r"<(?:[^>\"']|\"[^\"]*\"|'[^']*')*>|\n", v):
        t = re.sub(r"\s+", " ", html.unescape(teil)).strip()
        if PLATZ in t:
            # Text mit eingesetzten Werten → Eintrag mit {x} (nebeneinanderliegende Werte zählen als einer)
            t = re.sub(f"{PLATZ}(?:\\s*{PLATZ})*", PLATZ, t)
            # feste Teile (ohne Werte): mindestens ein Wort aus zwei Buchstaben, kein Code. Ein einzelnes Stück ohne Leerzeichen
            # zählt nur als reines Wort („{x} getroffen“), nicht als Pfad, Klasse oder Feldname („api/{x}“, „dd-row{x}“, „{x}_sort“)
            fest = re.sub(r"\s+", " ", t.replace(PLATZ, " ")).strip()
            mitx = re.sub(r"\s+", " ", t.replace(PLATZ, "Wert")).strip()      # für Regeln zum Textanfang („{x}: Text“ ist Text)
            if not re.search(r"[a-zA-ZäöüÄÖÜß]{2}", fest) or re.search(r"[{}]|=>|;(?!\s)|[a-z-]+:\s*[^;\s]+;", fest) or CODE.search(mitx) \
                    or (" " not in fest and not re.fullmatch(r"[A-Za-zÄÖÜäöüß][a-zäöüß]+[.:]?", fest)) or fest == "px" \
                    or re.search(r"^--|^[a-z-]+:(?:[^ ]|$)|^[a-z_]+:\s*$|^fix fx", fest):   # CSS, Schlüssel:Wert
                continue
            werte.add(t.replace(PLATZ, "{x}"))
        elif ist_text(t) or (html_text and re.fullmatch(r"[a-zäöüß]{2,}", t)):
            werte.add(t)       # im festen HTML zählen auch einzelne kleine Wörter („bis“, „am“)
    for m in re.finditer(r'(?:title|aria-label|placeholder)="([^"]+)"|(?:title|aria-label|placeholder)=\'([^\']+)\'', v):
        add(werte, m.group(1) or m.group(2))


def sammle(quelle):
    werte = set()

    def teile(n):
        """Zeichenkette aus Literal, Template oder „+“-Kette; Ausdrücke werden zu PLATZ. None, wenn kein Text darin ist."""
        t = n.get("type")
        if t == "Literal" and isinstance(n.get("value"), str):
            return n["value"]
        if t == "TemplateLiteral":
            q = [(e.get("value") or {}).get("cooked") or "" for e in n["quasis"]]
            return PLATZ.join(q)
        if t == "BinaryExpression" and n.get("operator") == "+":
            a, b = teile(n["left"]), teile(n["right"])
            if a is None and b is None:
                return None
            return (PLATZ if a is None else a) + (PLATZ if b is None else b)
        return None

    def walk(n, in_kette=False):
        if isinstance(n, dict):
            typ = n.get("type")
            kette = typ in ("TemplateLiteral", "BinaryExpression") or (typ == "Literal" and isinstance(n.get("value"), str))
            if kette and not in_kette:
                v = teile(n)
                if v is not None:
                    # HTML in Skripten (Template mit Tags): einzelne kleine Wörter zwischen Tags sind sichtbarer Text („neu“, „umkehren“)
                    add(werte, v, html_text=bool(re.search(r"<[a-z]", v)))
            # Mzahl(n, "Entität", "Entitäten") ergibt „5 Entitäten“ – dafür braucht es „{n} Entitäten“
            if typ == "CallExpression" and (n.get("callee") or {}).get("name") == "mzahl":
                for a in n["arguments"][1:3]:
                    if a.get("type") == "Literal" and isinstance(a.get("value"), str):
                        werte.add("{n} " + a["value"])
            for k, v in n.items():
                if k in ("left", "right") and typ == "BinaryExpression" and n.get("operator") == "+":
                    walk(v, True)       # Teile der Kette nicht einzeln, ihre Unterausdrücke schon
                elif k == "quasis":
                    continue
                else:
                    walk(v, False)      # nur direkte Teile einer „+“-Kette gelten als Teil der Kette
        elif isinstance(n, list):
            for v in n:
                walk(v, in_kette)

    with tempfile.TemporaryDirectory() as tmp:
        for i, skript in enumerate(re.findall(r"<script(?:\s[^>]*)?>([\s\S]*?)</script[^>]*>", quelle, re.IGNORECASE)):
            if not skript.strip():
                continue
            pfad = os.path.join(tmp, f"s{i}.js")
            with open(pfad, "w", encoding="utf-8") as f:
                f.write(skript)
            aus = subprocess.run(ACORN + ["--ecma2024", pfad], capture_output=True, text=True, check=True).stdout
            walk(json.loads(aus))
    add(werte, re.sub(r"<script[\s\S]*?</script[^>]*>|<style[\s\S]*?</style[^>]*>", "", quelle, flags=re.IGNORECASE), html_text=True)
    return werte


# Python-Teil der App
LOG_AUFRUFE = {"info", "warning", "error", "debug", "exception", "critical"}
PY_CODE = re.compile(r"^\s*(?:SELECT|INSERT|CREATE|PRAGMA|ALTER|DELETE|UPDATE|CASE|COALESCE|WITH|DROP|VACUUM|ANALYZE|ATTACH|WHEN|WHERE|PRIMARY KEY)\b|^--\s|^X-[A-Za-z-]+$"
                     r"|^[A-Z]+\(|^\(?SELECT\b|^\? |\\[bsdw]|^\^|\$$|^%[-(A-Za-z]|^[A-Z][A-Z0-9_]+$|^[A-Z][a-z]+(?:-[A-Z][a-z]+)+$"
                     r"|\b(?:INTEGER|TEXT|REAL)\b(?:.*,\s*$|\);?$)|\bGLOB\b|\bGROUP BY\b|\bLEFT JOIN\b|\(\?:|json_extract\(|^\(tag |^[a-z_]+(?:,[a-z_]+)+$|^[a-z_|]+\|[a-z_|]+$")
PY_KEIN_TEXT = {"Authorization", "attachment; filename={x}", "Bearer {x}", "std, regel:", "oder wert:", "regeln_{x}_{x}", "rs_db_hygiene_regeln_{x}.json", "lovelace.{x}", "today_at(",
                "KiB", "MiB", "GiB", "TiB", "PiB", "kB", "Mbit", "Gbit"}


def sammle_py(quelle, werte):
    """Zeichenketten eines Python-Moduls; f-Strings, „+“-Ketten und %-Formate mit PLATZ für eingesetzte Werte."""
    def teile(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            return n.value
        if isinstance(n, ast.JoinedStr):
            return "".join(v.value if isinstance(v, ast.Constant) else PLATZ for v in n.values)
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
            a, b = teile(n.left), teile(n.right)
            if a is None and b is None:
                return None
            return (PLATZ if a is None else a) + (PLATZ if b is None else b)
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mod):
            a = teile(n.left)
            return None if a is None else re.sub(r"%[-+ #0]*\d*(?:\.\d+)?[sdfirx]", PLATZ, a)
        return None

    baum = ast.parse(quelle)
    weg = set()
    for n in ast.walk(baum):
        if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.body \
                and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant):
            weg.add(id(n.body[0].value))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in LOG_AUFRUFE:
            weg.update(id(a) for a in ast.walk(n))
    roh = set()

    def walk(n, in_kette=False):
        if id(n) in weg:
            return
        kette = isinstance(n, (ast.JoinedStr, ast.BinOp)) or (isinstance(n, ast.Constant) and isinstance(n.value, str))
        if kette and not in_kette:
            v = teile(n)
            if v is not None:
                add(roh, v)
        if isinstance(n, ast.JoinedStr):
            for v in n.values:
                if isinstance(v, ast.FormattedValue):
                    walk(v.value)
            return
        for feld, w in ast.iter_fields(n):
            teil = isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Mod)) and feld in ("left", "right")
            for x in (w if isinstance(w, list) else [w]):
                if isinstance(x, ast.AST):
                    walk(x, teil)

    walk(baum)
    werte.update(t for t in roh if t not in PY_KEIN_TEXT and not PY_CODE.search(t))


def bericht_texte(quelle):
    """(feste Texte aus den Übersetzungsaufrufen, [(Zeile, Zeichenkette)] außerhalb, die wie Text aussehen)."""
    baum = ast.parse(quelle)
    texte, erlaubt = set(), set()
    for n in ast.walk(baum):
        if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.body \
                and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant):
            erlaubt.add(id(n.body[0].value))
        if isinstance(n, ast.Call):
            name = n.func.id if isinstance(n.func, ast.Name) else n.func.attr if isinstance(n.func, ast.Attribute) else None
            if name in LOG_AUFRUFE:
                erlaubt.update(id(a) for a in ast.walk(n))
            stelle = BERICHT_TR.get(name)
            if stelle is not None and len(n.args) > stelle:
                a = n.args[stelle]
                erlaubt.add(id(a))
                if isinstance(a, ast.Constant) and isinstance(a.value, str):
                    texte.add(a.value)
    roh = []
    for n in ast.walk(baum):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in erlaubt:
            v = n.value
            if re.search(r"^\s*(?:SELECT|PRAGMA|INSERT|UPDATE|DELETE)\b|\b(?:FROM|WHERE|AND)\b", v):
                continue
            t = re.sub(r"<[^>]*(?:>|$)|^[^<]*?>|\{[^}]*\}", " ", v)        # Tags, auch angeschnittene, und Platzhalter
            t = re.sub(r"[a-z-]+:[^;\"]*;?", " ", t)                           # CSS
            if re.search(r"[A-Za-zÄÖÜäöüß]{3,}[ ,.:–]+[A-Za-zÄÖÜäöüß]{3,}|[äöüÄÖÜß]", t):
                roh.append((n.lineno, v))
    return texte, roh


def bericht_pruefen():
    """Statusmail gegen bericht_en.json; gibt (Zahl der Texte, Befunde) zurück."""
    texte, befunde = set(), []
    for name in BERICHT_PY:
        with open(os.path.join(os.path.dirname(PY), name), encoding="utf-8") as f:
            t, roh = bericht_texte(f.read())
        texte |= t
        befunde += [f"BERICHT {name}:{z}: Text ohne Übersetzungsaufruf: {v[:100]}" for z, v in roh]
    with open(BERICHT_EN, encoding="utf-8") as f:
        en = {k: v for k, v in json.load(f).items() if not k.startswith("_")}
    befunde += [f"BERICHT FEHLT: {t}" for t in sorted(texte - set(en))]
    befunde += [f"BERICHT ÜBRIG (wird nicht mehr benutzt): {k}" for k in sorted(set(en) - texte)]
    befunde += [f"BERICHT LEER ODER PLATZHALTER FALSCH: {k}" for k, v in sorted(en.items())
                if not isinstance(v, str) or not v.strip() or re.findall(r"\{[nx]\}", k) != re.findall(r"\{[nx]\}", v)]
    return len(texte), befunde


def konfig_texte(pfad):
    """Option → {name, description} aus translations/<sprache>.yaml (ohne PyYAML: feste Einrückung 2/4 Leerzeichen)."""
    werte, option = {}, None
    with open(pfad, encoding="utf-8") as f:
        for zeile in f:
            m = re.match(r"^  ([a-z0-9_]+):\s*$", zeile)
            if m:
                option = m.group(1)
                werte[option] = {}
                continue
            m = re.match(r"^    (name|description):\s*(.+?)\s*$", zeile)
            if m and option:
                werte[option][m.group(1)] = m.group(2).strip('"')
    return werte


def konfig_pruefen():
    """Jede Option aus dem Schema hat in de.yaml und en.yaml Name und Beschreibung; en.yaml ist nicht die deutsche Kopie."""
    with open(KONFIG, encoding="utf-8") as f:
        text = f.read()
    schema = re.findall(r"^  ([a-z0-9_]+):", text.split("\nschema:", 1)[1], re.M)
    de, en = konfig_texte(KONFIG_UE.format("de")), konfig_texte(KONFIG_UE.format("en"))
    meldungen = []
    for opt in schema:
        for sprache, w in (("de", de), ("en", en)):
            if not w.get(opt, {}).get("name") or not w.get(opt, {}).get("description"):
                meldungen.append(f"KONFIG {sprache}.yaml: Name oder Beschreibung fehlt für {opt}")
        if en.get(opt) and en.get(opt) == de.get(opt):
            meldungen.append(f"KONFIG en.yaml: {opt} ist noch deutsch")
    for opt in set(de) | set(en):
        if opt not in schema:
            meldungen.append(f"KONFIG: {opt} steht in den Übersetzungen, aber nicht im Schema")
    return len(schema), meldungen


def main():
    with open(INDEX, encoding="utf-8") as f:
        texte = sammle(f.read())
    n_html = len(texte)
    for pfad in sorted(glob.glob(PY)):
        if os.path.basename(pfad) not in PY_OHNE:
            with open(pfad, encoding="utf-8") as f:
                sammle_py(f.read(), texte)
    with open(EN, encoding="utf-8") as f:
        en = {k: v for k, v in json.load(f).items() if not re.match(r"_[a-z]", k)}   # „_hinweis“ ist Kommentar
    if "--json" in sys.argv:
        with open(sys.argv[sys.argv.index("--json") + 1], "w", encoding="utf-8") as f:
            json.dump(sorted(texte), f, ensure_ascii=False, indent=1)
    # Texte mit festen Zahlen deckt auch ein Eintrag mit {n} ab (wie muster() in i18n.js)
    fehlt = sorted(t for t in texte if t not in en and re.sub(r"\d+(?:[.,:/\u202f\u00a0]\d+)*", "{n}", t) not in en)
    leer = sorted(k for k, v in en.items() if not isinstance(v, str) or not v.strip()
                  or k.count("{x}") != v.count("{x}") or k.count("{n}") != v.count("{n}"))
    print(f"{n_html} Texte in index.html, {len(texte) - n_html} weitere aus den Python-Modulen, {len(en)} Einträge in en.json, {len(fehlt)} ohne Eintrag, {len(leer)} leer")
    for t in fehlt:
        print("FEHLT:", t)
    for t in leer:
        print("LEER ODER PLATZHALTER FALSCH:", t)
    n_konfig, konfig = konfig_pruefen()
    print(f"{n_konfig} Optionen der App-Konfiguration, {len(konfig)} Befunde in translations/de.yaml und en.yaml")
    for t in konfig:
        print(t)
    n_bericht, bericht = bericht_pruefen()
    print(f"{n_bericht} Texte der Statusmail, {len(bericht)} Befunde in bericht_en.json")
    for t in bericht:
        print(t)
    return 1 if fehlt or leer or konfig or bericht else 0


if __name__ == "__main__":
    sys.exit(main())
