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
CODE = re.compile(r'^[a-z]{2}-[A-Z]{2}$|^[#.&\[:@]|\[data-|:not\(|^[a-z]+:[a-z_]+$|="|^["\'>]|^[A-Z_]+:')


def ist_text(t):
    # Code-Schnipsel aus Skripten (Klammern, Pfeilfunktionen, CSS „eigenschaft: wert;“) gelten nicht als Text;
    # Semikolons in Sätzen schon (anders als im Vorbild, das solche Sätze nie erfasste)
    return (1 < len(t) < 4000 and re.search(r"[a-zA-ZäöüÄÖÜß]", t) and not re.fullmatch(r"[a-z0-9_.:/?*#=\-]+", t)
            and not re.search(r"[{}]|=>|[a-z-]+:\s*[^;\s]+;", t) and not CODE.search(t))


def sammle(quelle):
    werte = set()

    def add(v):
        for teil in re.split(r"<[^>]*>|\n", v):
            t = re.sub(r"\s+", " ", html.unescape(teil)).strip()
            if ist_text(t):
                werte.add(t)
        for m in re.finditer(r'(?:title|aria-label|placeholder)=["\']([^"\']+)["\']', v):
            add(m.group(1))

    def walk(n):
        if isinstance(n, dict):
            if n.get("type") == "Literal" and isinstance(n.get("value"), str):
                add(n["value"])
            elif n.get("type") == "TemplateElement":
                add((n.get("value") or {}).get("cooked") or "")
            for v in n.values():
                walk(v)
        elif isinstance(n, list):
            for v in n:
                walk(v)

    with tempfile.TemporaryDirectory() as tmp:
        for i, skript in enumerate(re.findall(r"<script(?:\s[^>]*)?>([\s\S]*?)</script>", quelle)):
            if not skript.strip():
                continue
            pfad = os.path.join(tmp, f"s{i}.js")
            with open(pfad, "w", encoding="utf-8") as f:
                f.write(skript)
            aus = subprocess.run(ACORN + ["--ecma2024", pfad], capture_output=True, text=True, check=True).stdout
            walk(json.loads(aus))
    add(re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", "", quelle))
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
    leer = sorted(k for k, v in en.items() if not isinstance(v, str) or not v.strip())
    print(f"{len(texte)} Texte in index.html, {len(en)} Einträge in en.json, {len(fehlt)} ohne Eintrag, {len(leer)} leer")
    for t in fehlt:
        print("FEHLT:", t)
    for t in leer:
        print("LEER:", t)
    return 1 if fehlt or leer else 0


if __name__ == "__main__":
    sys.exit(main())
