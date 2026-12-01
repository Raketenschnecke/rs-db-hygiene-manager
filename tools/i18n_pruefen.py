"""Punkt 390: Prüft, ob jeder sichtbare deutsche Text der Oberfläche einen Eintrag im englischen Wörterbuch hat.

Liest rs_db_hygiene/app/static/index.html, sammelt die Texte aus dem HTML und aus den Zeichenketten der Skripte
(Zerlegung der Skripte mit acorn, über Node: `npx acorn@8.15.0`) und vergleicht sie mit rs_db_hygiene/app/static/i18n/en.json.
Fehlt ein Eintrag, endet das Skript mit Code 1 und listet die Texte. Ein Text, der auf Englisch gleich bleibt, steht
im Wörterbuch mit sich selbst als Wert.

Aufruf:  python3 tools/i18n_pruefen.py            Prüfung (für die GitHub-Aktion)
         python3 tools/i18n_pruefen.py --json X   zusätzlich alle gefundenen Texte als JSON-Liste nach X schreiben
         ACORN="node pfad/zu/acorn/bin/acorn" python3 tools/i18n_pruefen.py   eigener acorn-Aufruf statt npx

Die Regeln für einen Text (Zerlegung an Tags und Zeilenumbrüchen, Leerraum zusammengefasst) folgen extract-i18n.mjs aus
„UGSo MariaDB Hygiene Manager“ (MIT, Copyright (c) 2026 UGSo / Uwe Grimm); sie müssen zu i18n.js passen (zeilenweise Übersetzung).
"""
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
ACORN = shlex.split(os.environ.get("ACORN", "npx --yes acorn@8.15.0"))

# Zeichenketten, die Code sind und nie als Text erscheinen (Selektoren, Parameter, Attributschnipsel)
PLATZ = "\x01"   # Platzhalter für eingesetzte Werte (Punkt 391)
CODE = re.compile(r'^[a-z]{2}-[A-Z]{2}$|^[#.&\[:@]|\[data-|:not\(|^[a-z]+:[a-z_]+$|="|^["\'>]|^[A-Z_]+:'
                  # Punkt 391: CSS-Funktionen, Klassenlisten, API-Pfade, Dateinamen in zusammengesetzten Zeichenketten
                  r'|^[a-z-]+\(|^url\(|[?&][a-z_]+=|^[a-z_]+/[a-z_]|\.csv$|^; |^[a-z]+(?:-[a-z]+)* [a-z]+-')


def ist_text(t):
    # Code-Schnipsel aus Skripten (Klammern, Pfeilfunktionen, CSS „eigenschaft: wert;“) gelten nicht als Text;
    # Semikolons in Sätzen schon (anders als im Vorbild, das solche Sätze nie erfasste)
    return (1 < len(t) < 4000 and re.search(r"[a-zA-ZäöüÄÖÜß]", t) and not re.fullmatch(r"[a-z0-9_.:/?*#=\-]+", t)
            and not re.search(r"[{}]|=>|[a-z-]+:\s*[^;\s]+;", t) and not CODE.search(t))


def sammle(quelle):
    werte = set()

    def add(v, html_text=False):
        v = re.sub(r"\{[a-z_]+\}", PLATZ, v)     # Platzhalter wie {pkd}, die das Skript später ersetzt (Punkt 391)
        # Tags samt Attributwerten in Anführungszeichen (die auch „>“ enthalten können, z. B. value=">=")
        for teil in re.split(r"<(?:[^>\"']|\"[^\"]*\"|'[^']*')*>|\n", v):
            t = re.sub(r"\s+", " ", html.unescape(teil)).strip()
            if PLATZ in t:
                # Punkt 391: Text mit eingesetzten Werten → Eintrag mit {x} (nebeneinanderliegende Werte zählen als einer)
                t = re.sub(f"{PLATZ}(?:\\s*{PLATZ})*", PLATZ, t)
                # feste Teile (ohne Werte): mindestens ein Wort aus zwei Buchstaben, kein Code. Ein einzelnes Stück ohne Leerzeichen
                # zählt nur als reines Wort („{x} getroffen“), nicht als Pfad, Klasse oder Feldname („api/{x}“, „dd-row{x}“, „{x}_sort“)
                fest = re.sub(r"\s+", " ", t.replace(PLATZ, " ")).strip()
                mitx = re.sub(r"\s+", " ", t.replace(PLATZ, "Wert")).strip()      # für Regeln zum Textanfang („{x}: Text“ ist Text)
                if not re.search(r"[a-zA-ZäöüÄÖÜß]{2}", fest) or re.search(r"[{}]|=>|;", fest) or CODE.search(mitx) \
                        or (" " not in fest and not re.fullmatch(r"[A-Za-zÄÖÜäöüß][a-zäöüß]+[.:]?", fest)) or fest == "px" \
                        or re.search(r"^--|^[a-z-]+:(?:[^ ]|$)|\b[a-z_]+:\s*$|^fix fx", fest):   # CSS, Schlüssel:Wert
                    continue
                werte.add(t.replace(PLATZ, "{x}"))
            elif ist_text(t) or (html_text and re.fullmatch(r"[a-zäöüß]{2,}", t)):
                werte.add(t)       # im festen HTML zählen auch einzelne kleine Wörter („bis“, „am“)
        for m in re.finditer(r'(?:title|aria-label|placeholder)="([^"]+)"|(?:title|aria-label|placeholder)=\'([^\']+)\'', v):
            add(m.group(1) or m.group(2))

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
                    add(v)
            # Punkt 391: mzahl(n, "Entität", "Entitäten") ergibt „5 Entitäten“ – dafür braucht es „{n} Entitäten“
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
        for i, skript in enumerate(re.findall(r"<script(?:\s[^>]*)?>([\s\S]*?)</script>", quelle)):
            if not skript.strip():
                continue
            pfad = os.path.join(tmp, f"s{i}.js")
            with open(pfad, "w", encoding="utf-8") as f:
                f.write(skript)
            aus = subprocess.run(ACORN + ["--ecma2024", pfad], capture_output=True, text=True, check=True).stdout
            walk(json.loads(aus))
    add(re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", "", quelle), html_text=True)
    return werte


def main():
    with open(INDEX, encoding="utf-8") as f:
        texte = sammle(f.read())
    with open(EN, encoding="utf-8") as f:
        en = {k: v for k, v in json.load(f).items() if not k.startswith("_")}
    if "--json" in sys.argv:
        with open(sys.argv[sys.argv.index("--json") + 1], "w", encoding="utf-8") as f:
            json.dump(sorted(texte), f, ensure_ascii=False, indent=1)
    fehlt = sorted(t for t in texte if t not in en)
    leer = sorted(k for k, v in en.items() if not isinstance(v, str) or not v.strip()
                  or k.count("{x}") != v.count("{x}") or k.count("{n}") != v.count("{n}"))
    print(f"{len(texte)} Texte in index.html, {len(en)} Einträge in en.json, {len(fehlt)} ohne Eintrag, {len(leer)} leer")
    for t in fehlt:
        print("FEHLT:", t)
    for t in leer:
        print("LEER ODER PLATZHALTER FALSCH:", t)
    return 1 if fehlt or leer else 0


if __name__ == "__main__":
    sys.exit(main())
