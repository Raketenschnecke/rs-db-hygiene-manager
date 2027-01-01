# Changelog

Kurzfassung je Version.
Alle 0.1.x-Versionen: nur Analyse und Probelauf – es wird nichts gelöscht.
Ab 0.2.0: Löschen der Kurzzeit-States per recorder.purge_entities, nur auf Knopfdruck und mit Hauptschalter.

## 0.7.6 – App und Integration 0.7.6
Release mit den Betas 0.7.6b1 bis 0.7.6b13; Einzelheiten in deren Abschnitten unten. App und Integration zusammen aktualisieren, danach Home Assistant neu starten.
- **Neu: Datenbank auf Schäden prüfen.** Vor jedem Löschlauf, vor Übernahmen und nachts. Bei einem Schaden sind Löschläufe und Übernahmen gesperrt, die App zeigt ein rotes Banner, Home Assistant eine Meldung unter Reparaturen. Die App repariert nichts.
- **Wiederherstellung kann viel mehr:** Zähler für Strom, Gas und Wasser, Winkel wie die Windrichtung, gelöschte Entitäten und externe Statistiken. Verschiedene Einheiten rechnet die App um.
- **Neu: Langzeitdaten aus beschädigten Datenbanken retten.** Die App holt heraus, was noch lesbar ist, auch aus einer Datenbank, die Home Assistant selbst umbenannt hat.
- **Neu: Eigene Langzeitdaten per CSV importieren,** in einem festen Format mit Vorlage, auch aus der Zeit vor Home Assistant.
- **Regelwerk-Check:** warnt, wenn Karten, Helfer oder Automationen mehr Verlauf brauchen, als eine Regel oder HA-Standard hält, und bietet bei Überschneidungen Lösungen zum Übernehmen an. HA-Standard steht jetzt in der Regeltabelle.
- **Achtung, Löschläufe aus Home Assistant können länger dauern:** Sie machen vorher eine Vollprüfung der Datenbank. Auf schwachen Systemen lässt sie sich mit der App-Option „Vollprüfung der Datenbank“ abschalten; manche Schäden an einem Index bleiben dann unentdeckt.
- **Achtung bei eigenen Repack-Automationen:** Die neue Bedingung aus `docs/example_automation_repack.yaml` selbst ergänzen, sonst läuft der Repack auch bei einem Schaden.
- **Achtung bei Übernahmen:** Die App übernimmt jetzt auch Stunden, die älter sind, als die Regel der Entität erlaubt. Der nächste Löschlauf entfernt sie wieder; wer sie behalten will, ändert vorher die Regel.
- Nicht wiederherstellbar: Kurzzeitdaten und was auf zerstörten Seiten stand. Übersicht in `DOCS.md`.
- Recorder-Schema 53, geprüft bis HA 2026.12.4.

## 0.7.6b13 (Beta) – nur App, Integration bleibt 0.7.6b7
- **Hilfsskript `nachtrag.py` entfernt (Punkt 578):** Das Skript trug alte Tage aus einer Datenbankkopie in die Zuwachs-Statistik nach und ließ sich nur von Hand im Container starten. Bereits nachgetragene Werte bleiben erhalten, und Lücken erscheinen in den Charts weiterhin als Lücke, nicht als 0.

## 0.7.6b12 (Beta) – nur App, Integration bleibt 0.7.6b7
- **Verständlichere Fehlermeldungen beim CSV-Import (Punkt 576):** Jede Meldung beginnt mit „Fehler in Zeile …“ und nennt die betroffene Spalte. Mehrere Texte sind klarer formuliert, zum Beispiel bei Zeitpunkten, die nicht auf der vollen Stunde liegen.

## 0.7.6b11 (Beta) – nur App, Integration bleibt 0.7.6b7
- **Eigene Langzeitdaten per CSV importieren (Punkt 576):** Die Wiederherstellung liest jetzt auch CSV-Dateien aus dem Ordner „share“, zum Beispiel mit alten Zählerdaten aus der Zeit vor Home Assistant. Es gibt genau ein Format mit den Spaltennamen der Langzeitstatistik. Möglich ist alles, was auch aus einem Backup geht: Messwerte, Zähler, Winkel, gelöschte Entitäten und externe Statistiken.
- **Vorlage und Hilfe:** Eine Vorlage mit Beispielen lässt sich in der App herunterladen. Die Hilfe erklärt jede Spalte und welcher Zeitpunkt in „start“ gehört: immer der Beginn der Stunde.
- **Klarer, was geprüft wird:** Vor einer Übernahme steht jetzt „Zielsystem wird geprüft“ mit der laufenden Zeit da. Gemeint ist die Datenbank von Home Assistant, nicht die Importquelle.
- **Fehler mit Zeilennummer:** Passt eine Zeile nicht, liest die App nichts ein und nennt die Stellen.

## 0.7.6b10 (Beta) – nur App, Integration bleibt 0.7.6b7
- **HA-Standard steht jetzt in der Regeltabelle (Punkt 582):** Die Zeile bleibt immer ganz oben, unabhängig von Sortierung, Filter und Scrollen, und zählt in den Summen nicht mit. Bisher zählte der Regelwerk-Check Hinweise zu HA-Standard zwar mit, zeigte sie aber nirgends an.
- **Neuer Hinweis „Verlauf zu kurz“ bei HA-Standard:** Ein Klick öffnet alle Entitäten ohne eigene Regel, für die eine Karte, ein Helfer oder eine Automation mehr Verlauf braucht, mit Gerät, Integration, Bedarf und Link zur Quelle. Aus einer Auswahl legst du eine neue Regel an oder erweiterst eine bestehende. Danach geht es mit den übrigen Entitäten weiter. „Bewusst so“ blendet einzelne Entitäten aus.
- **Regel erweitern zeigt, was passiert:** Die Auswahl der Regel ist jetzt überall gleich, ob aus „Verlauf zu kurz“ oder aus der Entitätentabelle. Sie nennt aktive und passive Regeln mit Status und Vorhaltezeiten und warnt, wenn eine Regel Kurzzeit, Attribute oder Langzeit der ausgewählten Entitäten verkürzt. „Weiter“ öffnet die Regel mit den ergänzten Einträgen zum Ansehen, gespeichert wird erst dort. Auch „In … aufnehmen“ im Reiter Empfehlungen öffnet jetzt die Regel statt einer Rückfrage. „Aus Regel entfernen“ zeigt dieselben Spalten.

## 0.7.6b9 (Beta) – nur App, Integration bleibt 0.7.6b7
- **Überschneidung von Regeln direkt auflösen (Punkt 581):** Treffen zwei Regeln desselben Typs dieselbe Entität mit verschiedenen Werten, bietet der Regelwerk-Check jetzt fertige Lösungen zum Übernehmen an: die Reihenfolge ändern, einen Eintrag aus einer Regel entfernen, eine Ausnahme-Regel anlegen oder die Werte angleichen. Es erscheinen nur die Wege, die im konkreten Fall passen. Vor dem Übernehmen siehst du, welche Entitäten sich ändern. Soll es bleiben, wie es ist, wählst du „Bewusst so“.
- **Werte angleichen vollständig:** Unterscheiden sich zwei Regeln in mehreren Werten, gleicht der Vorschlag jetzt alle an, nicht nur einen. Die Tabelle zeigt je Entität den Wert, der kürzer gehalten wird.
- **Löschwarnung und Tabelle passen zusammen (Punkt 580):** Der Knopf „Betroffene Entitäten“ zeigt jetzt genau die Entitäten, die das Banner zählt. Bisher standen dort auch ältere Entitäten, deren Daten schon regelmäßig gelöscht werden. Der Text im Banner nennt klarer, wie viele Entitäten als Nächstes und wie viele in den nächsten 14 Tagen betroffen sind und für wie viele die Regel gilt.
- **Englische Oberfläche:** Bei Ausnahme-Regeln steht jetzt „before R82“ statt „R82 ago“.

## 0.7.6b8 (Beta) – nur App, Integration bleibt 0.7.6b7
- **Regelwerk-Check warnt, wenn Home Assistant mehr Verlauf braucht (Punkt 517):** Der Check vergleicht die Vorhaltezeiten jetzt mit dem, was Home Assistant tatsächlich nutzt. Hält eine Regel zu kurz, steht an ihr ein grauer Hinweis:
  - „Karte zeigt mehr“ bei Verlaufs-, Statistik- und Logbuch-Karten und bei Trendlinien in Kacheln. Karten von Drittanbietern meldet er als „evtl.“, wenn Entität und Zeitraum in ihrer Konfiguration stehen.
  - „Helfer braucht mehr“ bei Helfern mit festem Zeitfenster: Statistik, Verlaufsstatistik und Filter.
  - „Automation liest mehr“ bei Automationen und Skripten, die mit `recorder.get_statistics` oder `recorder.get_history` alte Werte lesen.
- **Direkt nach Home Assistant:** Jede Fundstelle hat einen Link, der das Dashboard, den Helfer oder die Automation in einem neuen Tab öffnet. Mit „Regel bearbeiten“ geht es im selben Fenster zur Regel.
- **Trend-Helfer:** Für Quellen von Trend-Helfern warnt die App nicht mehr. Sie rechnen mit laufenden Änderungen und brauchen keinen Verlauf aus der Datenbank.
- **Besser lesbar (Punkt 573):** Schriften auf Knöpfen, Chips, Reitern und Gruppenüberschriften haben in beiden Designs mehr Kontrast, hell und dunkel. In rs-aura unterscheiden sich die Graustufen der Diagramme und Legenden deutlicher.

## 0.7.6b7 (Beta) – App und Integration
Nach dem Update der Integration Home Assistant neu starten. Ohne neue Integration fehlt nur die Übernahme von Winkeln.
- **Winkel wiederherstellen:** Langzeitdaten der Windrichtung lassen sich jetzt übernehmen, mit ihrer Gewichtung, damit Tages- und Monatsmittel stimmen. Dafür hat die Integration die neue Aktion `rs_db_hygiene.winkel_importieren`.
- **Einheiten umrechnen:** Haben Importquelle und Ziel verschiedene Einheiten, rechnet die App um, zum Beispiel von Wh in kWh oder von °F in °C. Es gelten dieselben Faktoren wie in Home Assistant.
- **Externe Statistiken und gelöschte Entitäten:** „Ohne Entität in HA …“ zeigt alle Statistiken der Importquelle, zu denen es in Home Assistant keine Entität gibt. Du kannst sie auswählen und wieder anlegen lassen. Ausgewählte Entitäten, die es nicht mehr gibt, sind in der Liste nicht vorgewählt. Nach der Übernahme sagt ein rotes Pop-up, wo die Daten stehen: im Reiter „Statistik ohne Entität“.
- **Stunden ohne passenden Wert:** War eine Entität früher ein Messwert und ist heute ein Zähler, nennt die Liste jetzt, wie viele Stunden deshalb nicht übernommen werden.
- **Zähler für Strom, Gas und Wasser wiederherstellen (Punkt 575):** Die App ergänzt fehlende Stunden jetzt auch bei Zählern. Der Verbrauch je Stunde bleibt dabei erhalten. Hat die Statistik neu begonnen, etwa nach einem Gerätetausch, hebt Home Assistant die späteren Summen um einen festen Betrag an, damit im Energie-Dashboard kein negativer Balken entsteht. Vorhandene Stunden lassen sich wie bei Messwerten ersetzen und das Ersetzen rückgängig machen, zum Beispiel nach dem Import von einer falschen Entität. Kosten rechnet Home Assistant nicht nach, die Kosten-Entität muss mit übernommen werden.
- **Langzeitdaten aus beschädigten Datenbanken (Punkt 544):** Sind die Langzeittabellen, ihre Indizes oder der Dateianfang beschädigt, lehnt die App die Importquelle nicht mehr ab. Sie liest die Datei Seite für Seite und holt heraus, was noch lesbar ist. Danach geht es weiter wie bei einem Backup: Auswahl, Vorschau, Übernahme. Was auf zerstörten Seiten stand, ist verloren.
- **Kürzere Wartezeit bei mehreren Übernahmen:** Ist die Datenbank von Home Assistant vor einer Übernahme geprüft und in Ordnung, gilt das eine Stunde lang auch für weitere Übernahmen und fürs Rückgängigmachen. Nach einem Neustart von Home Assistant oder der App, nach einem Austausch der Datenbankdatei und nach einem Löschlauf prüft die App neu. Vor Löschläufen prüft sie weiterhin immer.
- **Prüfung vor dem Löschen sichtbar:** Solange ein Löschlauf noch die Datenbank prüft, steht oben „Datenbank wird vor dem Löschen geprüft“ statt „0 von … Zeilen gelöscht“.
- **Import ohne Regelsperre:** Übernommen werden jetzt auch Stunden, die älter sind, als die Regel der Entität erlaubt. Die Liste weist darauf hin, dass der nächste Löschlauf sie wieder entfernt.
- **Vorschau zeigt, was bleibt:** Reicht der gewählte Zeitraum über vorhandene Werte, ist dieser Bereich jetzt grau als „schon vorhanden, wird nicht importiert“ markiert. Mit dem Häkchen „Vorhandene Werte in diesem Zeitraum ersetzen“ erscheint er in der Warnfarbe als „wird ersetzt“. Fehlt das Häkchen, wird es rot hervorgehoben, sobald du den Zeitraum über vorhandene Werte ziehst.
- **„Daten von“ ohne Widerspruch:** Hat die Importquelle nichts von einer Entität, steht ihr Name nicht mehr im Feld „Daten von“. Es bleibt leer, damit du dort die alte Entität auswählen kannst. Der Filter „Ergebnis“ hat dafür den eigenen Eintrag „keine Daten in der Importquelle“.
- **Bearbeitete Zeilen bleiben sichtbar:** Passt eine Zeile durch deine Änderung nicht mehr zum gesetzten Filter, verschwindet sie nicht mehr. Sie bleibt mit einem Hinweis stehen, bis du den Filter änderst.
- **Bisherige Übernahmen:** Die Überschrift ist jetzt deutlich hervorgehoben. Statt „nicht fertig“ steht dort der Grund, zum Beispiel „vom Benutzer abgebrochen“. Ein Tooltip am Knopf „Rückgängig …“ erklärt, was er zurückschreibt.

## 0.7.6b6 (Beta) – nur App, Integration bleibt 0.7.6b4
- **Neu begonnene Datenbank:** Bei manchen Schäden benennt Home Assistant die Datenbank selbst um und beginnt mit einer leeren. Die App weist jetzt darauf hin und bietet die alte Datei in der Wiederherstellung als Importquelle an. War schon ein Schaden gemeldet, prüft sie die neue Datenbank gleich und hebt die Sperre auf, wenn diese in Ordnung ist.
- **Hilfe:** Eine „-wal“-Datei neben der Datenbank immer mitkopieren, sie kann auch bei gestopptem Home Assistant noch Änderungen enthalten.

## 0.7.6b5 (Beta) – nur App, Integration bleibt 0.7.6b4
- **Wiederherstellung auch bei wenig Speicherplatz:** Reicht der Platz nicht für eine Kopie, liest die App eine einzelne Datenbankdatei jetzt direkt aus ihrem Ordner, statt abzubrechen. Je nach Netzwerk dauert das länger; die Prüfung zeigt die Laufzeit und lässt sich abbrechen.
- **Backup zu groß zum Entpacken:** Die App erklärt jetzt, wie du trotzdem an die Daten kommst.

## 0.7.6b4 (Beta) – App und Integration
Nach dem Update der Integration Home Assistant neu starten.
- **Klarere Schritte bei einem Schaden (Punkt 574):** Die Meldung unter Reparaturen nennt jetzt die Datei, die du vor dem Einspielen des Backups am besten kopierst, und den Knopf „Datenbank erneut prüfen“ im roten Banner. Banner und Hilfe der App empfehlen die Kopie ebenfalls.
- **Info zur Vollprüfung in der Hilfe:** Ein ⓘ erklärt, was sie macht und wo du sie an- und abschaltest.
- **Übersicht der getesteten Schadensfälle** in Hilfe und README. Diese Fälle sind getestet. Die Schäden sind absichtlich erzeugt, bis auf den aus dem Produktivsystem:

| Schadensfall | Teilprüfung | Vollprüfung | Als Importquelle |
|---|---|---|---|
| Index zeigt auf falsche Zeilen | **nicht erkannt** | erkannt | abgelehnt |
| Indexseiten zerstört | erkannt | erkannt | abgelehnt |
| Datenseiten zerstört | erkannt | erkannt | abgelehnt |
| Dateianfang zerstört | erkannt | erkannt | abgelehnt |
| Datei abgeschnitten | erkannt | erkannt | abgelehnt |
| Datei im laufenden Betrieb kopiert, dadurch in sich widersprüchlich | erkannt | erkannt | abgelehnt |
| Beschädigte Datenbank aus einem Produktivsystem | erkannt | erkannt | angenommen |
| Intakte SQLite-Datenbank | kein Schaden | kein Schaden | angenommen |

Datenbank aus dem Produktivsystem: Eine 33 GB große Datenbank aus einem Home Assistant im täglichen Betrieb. Der Schaden ist dort von selbst entstanden. Beschädigt sind der Verlauf (States), die 5-Minuten-Statistik und einige Indizes. Die Langzeitdaten sind heil, deshalb kann die Datei noch als Importquelle dienen.

Als Importquelle prüft die App nur die Langzeitdaten, denn nur die liest sie daraus. Deshalb nimmt sie eine Datei an, deren Schäden woanders liegen. Andere Schäden als die getesteten sind möglich, eine Garantie ist die Prüfung nicht.

## 0.7.6b3 (Beta) – nur App, Integration bleibt 0.7.6b1
- **Knopf „Datenbank prüfen“ entfällt in der Kopfzeile (Punkt 574):** Die App prüft vor jedem Löschlauf und nachts von selbst. Nur wenn sie einen Schaden gefunden hat, steht im roten Banner der Knopf „Datenbank erneut prüfen“. Er macht immer eine Vollprüfung, auch wenn die Vollprüfung in den App-Optionen abgeschaltet ist.
- **Banner bei einem Schaden:** Es sagt jetzt, wie es nach der Reparatur weitergeht. Besteht der Schaden nach einer weiteren Prüfung noch, steht das mit Uhrzeit dabei.
- **Nach der Freigabe neue Analyse:** Findet die Prüfung keinen Schaden mehr, liest die App die Zahlen gleich neu ein. Bisher blieben die Zahlen aus der beschädigten Datenbank bis zur nächsten Analyse stehen.
- **Integration:** Ihre Versionsnummer steht wieder auf 0.7.6b1. Die 0.7.6b2 war ein Versehen, geändert hatte sich nichts.

## 0.7.6b2 (Beta) – App; Integration nur neue Versionsnummer
- **Vollprüfung abschaltbar (Punkt 574):** Die neue App-Option „Vollprüfung der Datenbank“ (`vollpruefung`, Vorgabe an) ist für schwache Systeme und große Datenbanken gedacht. Ausgeschaltet machen Löschläufe aus Home Assistant nur die Teilprüfung, und die Prüfung in der Nacht entfällt. Schäden, die nur einen Index betreffen, bleiben dann unentdeckt. Der Knopf „Datenbank prüfen“ macht weiter eine Vollprüfung.
- **Repack-Beispiel berichtigt:** Die Bedingung aus 0.7.6b1 ließ den Repack zu, wenn die App nicht erreichbar war. Jetzt läuft er nur, wenn sie ausdrücklich keinen Schaden meldet. Wer die Bedingung schon übernommen hat, bitte ersetzen: `{{ state_attr('sensor.rs_db_hygiene_status', 'datenbank_beschaedigt') is false }}`
- **Hinweise zu den App-Optionen berichtigt:** Geänderte Optionen wirken erst nach einem Neustart der App, auch das Ausschalten von „Löschen freigegeben“. Die Oberfläche sagte bisher „sofort, ohne Neustart“.

## 0.7.6b1 (Beta) – App und Integration
Nach dem Update der Integration Home Assistant neu starten.
- **Datenbank gründlicher auf Schäden prüfen (Punkt 574):** Jeder Löschlauf prüft die Datenbank vorher selbst, ein früheres Ergebnis gilt nicht mehr. Startet Home Assistant den Lauf, ist es eine Vollprüfung, in der App eine schnellere Teilprüfung. Übernahmen aus der Wiederherstellung und ihr „Rückgängig“ machen ebenfalls jedes Mal die Teilprüfung.
- **Neuer Knopf „Datenbank prüfen“** oben neben „Analyse starten“: Vollprüfung auf Wunsch, nur lesend.
- **Prüfung in der Nacht:** Nach der Analyse um 23:55 folgt eine Vollprüfung, außer ein Löschlauf hat die Datenbank in den letzten 24 Stunden schon voll geprüft.
- **Bei einem Schaden sind Löschläufe und Übernahmen gesperrt,** auch nach einem Neustart der App, bis eine Vollprüfung ohne Befund endet. Die App zeigt ein rotes Banner und meldet den Schaden im Statusbericht. Sie repariert nichts: Spiel ein Backup von vor dem Schaden ein und prüf danach erneut.
- **Meldung in Home Assistant (Integration):** Ein Schaden steht unter Einstellungen → System → Reparaturen. Der Statussensor hat das neue Attribut `datenbank_beschaedigt`.
- **Achtung bei eigenen Repack-Automationen:** Das Beispiel `docs/example_automation_repack.yaml` läuft bei einem Schaden nicht mehr. Wer es schon übernommen hat, muss die neue Bedingung selbst ergänzen.

## 0.7.5 – App und Integration 0.7.5
Release mit den Betas 0.7.5b1 bis 0.7.5b13; Einzelheiten in deren Abschnitten unten. Die Neuerungen stecken alle in der App. Die Integration bekommt nur die gemeinsame Versionsnummer; nach ihrem Update Home Assistant neu starten.
- **Neu: Langzeitdaten wiederherstellen.** Im Reiter Entitäten anhaken, „Wiederherstellung …“ wählen: Die App ergänzt fehlende Stundenwerte aus einem Backup (auch verschlüsselt) oder aus einer einzelnen Datenbankdatei. Eine Vorschau zeigt vorher, was dazukommt. Vorhandene Werte bleiben, außer sie sollen ersetzt werden; das lässt sich rückgängig machen.
- **Neu: Daten des alten Geräts übernehmen.** Der neue Sensor bekommt die Langzeitdaten des alten, ohne Backup, solange sie noch in Home Assistant sind.
- **Neu: Prüfung auf Schäden** vor jedem Löschlauf und jeder Übernahme. Bei einem Schaden ändert die App nichts und meldet ihn.
- **Neue Berechtigung: Zugriff auf Backups** (`hassio_role: backup`, dazu `/share` nur lesend). Die Rolle erlaubt technisch auch Anlegen, Löschen und Wiederherstellen von Backups; eine reine Leserolle bietet Home Assistant nicht an. Die App listet Backups nur auf und liest das ausgewählte.
- **Neu: Kennzeichen „RecEx“** für Entitäten, die Home Assistant wegen eines Filters nicht aufzeichnet, mit Filter in der Spalte Entitäts-Status.
- **Behoben: Rang von Geräteregeln** wurde falsch angezeigt. Welche Regel gewinnt, war immer richtig.
- **Hilfe und README:** neue Abschnitte zur Wiederherstellung und zu den Rechten der App, Warnung vor der Deinstallation, fehlende englische Texte ergänzt.
- Nicht unterstützt: Zähler, Winkel wie die Windrichtung und Kurzzeitdaten.
- Recorder-Schema 53, geprüft bis HA 2026.12.3.

## 0.7.5b13 (Beta) – nur App, Integration bleibt 0.7.4
- **Rang von Geräteregeln richtig angezeigt (Punkt 569):** Regeln vom Typ „gerät“ standen mit Rang 50 ohne Namen in der Tabelle, obwohl sie zwischen „entity“ und „glob“ wirken. Sie haben jetzt Stufe 3, die Stufen danach rücken um eins weiter. Hilfe und Tooltips nennen den Typ in der Rangfolge. Welche Regel gewinnt, hat sich nicht geändert.
- **Warnung vor der Deinstallation in README und DOCS (Punkt 516):** Ohne die Zeilen `purge_keep_days` und `auto_purge: false` löscht Home Assistant wieder alles, was älter als 10 Tage ist.
- **Englische Oberfläche (Punkt 570):** rund 15 Texte, die ganz oder teilweise deutsch blieben, sind übersetzt.
- Kleinigkeiten (Punkt 571): „0,0“ statt „-0,0“, „1 Entität“ statt „1 Entitäten“ in den Diagrammen, zwei Ungenauigkeiten in der Hilfe zu den Vorhaltezeiten.

## 0.7.5b12 (Beta) – nur App, Integration bleibt 0.7.4
- **Eigener Hilfe-Abschnitt „Wiederherstellung“ (Punkt 568):** was geht und was nicht, Voraussetzung, Ablauf und Einzelheiten.
- **Rückgängig ist leichter zu finden (Punkt 567):** Nach einer Übernahme mit ersetzten Werten steht „Rückgängig …“ gleich in der Fertig-Meldung. Die Liste im Fenster heißt jetzt „Bisherige Übernahmen und Rückgängig“.
- **Unterbrochene Übernahmen sind erkennbar (Punkt 566):** Wird die App mittendrin beendet, steht der Lauf danach als „unterbrochen“ in der Liste, mit allen Entitäten und dem Hinweis, ihn zu wiederholen.
- **Unbrauchbare Datenbankdateien stehen mit Grund in der Auswahl (Punkt 564),** zum Beispiel beschädigt, leer oder nicht von Home Assistant. Wählen lassen sie sich nicht. Bisher fehlten sie ohne Hinweis.
- **Speicherplatz (Punkt 561):** Reicht der freie Platz für die Kopie der Datenbank erkennbar nicht, steht das schon in der Auswahl. Hilfe und README nennen den Bedarf.
- **Vorschau (Punkt 562):** Größere Lücken der Importquelle sind mit „keine Daten in der Importquelle“ beschriftet.
- Ist eine Entität kein Sensor mit Messwerten und zusätzlich von der Aufzeichnung ausgeschlossen, nennt „Ergebnis“ beide Gründe (Punkt 565).
- Der Hinweis auf der Hauptseite sagt, dass die gelesene Datenbank eine Kopie ist und wann sie gelöscht wird (Punkt 563).

## 0.7.5b11 (Beta) – nur App, Integration bleibt 0.7.4
- **Filter in der Liste der Wiederherstellung (Punkt 558):** Jede Spalte hat ein Filterfeld wie in der Tabelle der Entitäten, bei „Ergebnis“ zusätzlich eine Auswahl mit Häkchen und „alle außer“. Das Häkchen im Tabellenkopf wirkt nur auf die angezeigten Zeilen. Angehakte, aber ausgefilterte Entitäten werden mit übernommen; ihre Zahl steht neben dem Knopf.
- **Entitäten, die nicht infrage kommen, sind bei großer Auswahl ausgeblendet (Punkt 557):** Über der Liste steht ihre Zahl, „anzeigen“ blendet sie mit dem Grund ein.
- **Vorschau:** Beim Ziehen in der Leiste unter dem Diagramm verschwindet das Diagramm nicht mehr (Punkt 560), und beim ersten Zoomen springt das Fenster nicht mehr (Punkt 556). „kommt dazu“ und „wird ersetzt“ stehen jetzt in einem Streifen über dem Diagramm (Punkt 554).
- Die Spalte „Importquelle“ heißt „Importzeitraum“ (Punkt 559). Bei einer Datenbankdatei spricht die Anzeige auf der Hauptseite nicht mehr von einem Backup (Punkt 555).

## 0.7.5b10 (Beta) – nur App, Integration bleibt 0.7.4
- **Einzelne Datenbankdatei als Importquelle (Punkt 550):** Eine home-assistant_v2.db im Ordner „share“ steht neben den Backups zur Wahl, ohne Schlüssel. Die App liest sie nur, prüft sie auf Schäden und arbeitet mit einer Kopie. Liegt die Datei mit der Endung „-wal“ daneben, übernimmt sie auch die Änderungen daraus.
- **Übernahme ohne vorhandene Langzeitdaten (Punkt 551):** Bei Sensoren mit Messwerten legt Home Assistant die Statistik bei der Übernahme selbst an, auch wenn der Sensor gerade „unknown“ oder „unavailable“ meldet. Die Einheit muss weiterhin zur Importquelle passen.
- **Vorschau mit Zoom und ruhigeren Farben (Punkt 552):** Mausrad, „+“ und „−“ vergrößern einen Ausschnitt mit feineren Werten, Ziehen verschiebt ihn, „Zoom zurücksetzen“ zeigt wieder alles. Eine schmale Leiste darunter zeigt, wo der Ausschnitt liegt. Der gewählte Zeitraum bleibt dabei unverändert. Der Import ist petrol, die Griffe sind grau; die Warnfarbe steht nur noch für Werte, die ersetzt werden.
- **Keine Grenze von 500 Entitäten mehr (Punkt 553):** Die Prüfung zeigt bei großer Auswahl ihren Fortschritt, und die Übernahme vieler Entitäten mit wenigen Stunden läuft deutlich schneller. Übernahmen mit mehr als 20 Entitäten stehen unter „Bisherige Übernahmen“ in einer Zeile.

## 0.7.5b9 (Beta) – nur App, Integration bleibt 0.7.4
- **Genaue Gründe in der Spalte „Ergebnis“ (Punkt 549):** Führt Home Assistant zu einer Entität keine Langzeitdaten, steht jetzt da, woran es liegt: deaktiviert, kein Sensor mit Messwerten, von der Aufzeichnung ausgeschlossen, gerade ohne Messwert (mit Zustand, z. B. „unknown“) oder ganz neu. Die eingestellte Einheit steht dabei, weil sie zur Importquelle passen muss. Bei der Importquelle unterscheidet die App, ob die Entität dort fehlt oder nur keine Stundenwerte hat.
- **„Es fehlt nichts“ und „Winkel“ nur noch, wenn es stimmt:** Hat die Importquelle keine passenden Werte oder eine Statistik keine Mittelwerte, sagt die App das.
- **Analyse nach einer Übernahme sichtbar (Punkt 547):** Die Seite rollt vor dem Start nach oben zum Fortschrittsbalken, und das Fenster „Wiederherstellung“ zeigt die laufende Analyse ebenfalls. Danach geht es an die alte Stelle der Liste zurück, sobald das Fenster zu ist.
- **Vorschau:** Legende in der Reihenfolge des Diagramms (Punkt 545). Der Schalter „Vorhandene Werte in diesem Zeitraum ersetzen“ ist eingeschaltet farbig hervorgehoben (Punkt 546).
- Mehr Abstand zwischen Knopf und Fortschrittsbalken (Punkt 548).

## 0.7.5b8 (Beta) – nur App, Integration bleibt 0.7.4
- **Fehlerhafte Werte ersetzen (Punkt 541):** In der Vorschau lässt sich der Zeitraum mit zwei Griffen im Diagramm ziehen. Der Schalter „Vorhandene Werte in diesem Zeitraum ersetzen“ überschreibt dort auch, was schon da ist, immer nur für eine einzelne Entität. Die App sichert die alten Werte vorher; „Rückgängig …“ unter „Bisherige Übernahmen“ schreibt sie zurück.
- **Prüfung auf Schäden vor jedem Lauf (Punkt 518):** Vor einem Löschlauf und vor einer Übernahme prüft die App die Datenbankdatei von Home Assistant, nur lesend. Bei einem Schaden ändert sie nichts und meldet ihn. Ein gutes Ergebnis gilt 7 Tage.
- **Auch die Datenbank aus einem Backup wird geprüft (Punkt 539),** bevor die Liste erscheint.
- **Vorschau als eigenes Fenster (Punkt 542):** Sie liegt über der Liste, mit dem Namen der Entität als Titel. „Schließen“ führt an dieselbe Stelle der Liste zurück.
- **Auswahl und Liste getrennt (Punkt 543):** Nach der Wahl der Importquelle steht nur noch die Liste da. „Importquelle ändern“ führt zur Auswahl zurück; bei demselben Backup bleiben Häkchen und Zeiträume erhalten.
- **Kein Hinweis mehr auf gelöschte Entitäten (Punkt 540).** Nur wenn alle ausgewählten gelöscht sind, erscheint eine kurze Meldung.

## 0.7.5b7 (Beta) – nur App, Integration bleibt 0.7.4
- **Fenster „Wiederherstellung“ für viele Entitäten (Punkt 535):** Die Tabelle lässt sich nach jeder Spalte sortieren (mit Umschalt+Klick nach mehreren), die Zeilen sind abwechselnd hinterlegt, und das Häkchen im Tabellenkopf wählt alle Entitäten mit fehlenden Stunden an oder ab. Die Überschriften sehen aus wie in der Entitätentabelle. Der Knopf zum Übernehmen nennt auch die Zahl der Entitäten.
- **Gelöschte Entitäten stehen nicht mehr in der Tabelle:** Eine Zeile darüber nennt ihre Zahl und klappt die Namen auf. Ihre Daten lassen sich erst übernehmen, wenn es die Entität in Home Assistant wieder gibt.
- **Spalte „Ergebnis“ aufgeräumt (Punkt 534):** Angaben immer in derselben Reihenfolge, Knöpfe in einer Reihe darunter.
- **Regel ansehen, ohne die Wiederherstellung zu verlassen (Punkt 538):** Die Regel öffnet sich als reine Anzeige über dem Fenster. Auswahl und Eingaben bleiben stehen.
- **„Importquelle“ statt „Quelle“ (Punkt 536):** Damit ist klar, dass nicht die laufende Datenbank gemeint ist.
- Veralteten aiohttp-Aufruf ersetzt, der beim Lesen eines Backups eine Warnung ins Protokoll schrieb (Punkt 537).

## 0.7.5b6 (Beta) – nur App, Integration bleibt 0.7.4
- **Fenster „Wiederherstellung“ ohne waagerechten Rollbalken (Punkt 531):** „Daten von“ steht jetzt unter dem Namen der Entität, der Knopf „Vorschau“ unter dem Ergebnis. Lange Namen brechen um, auf dem Handy stehen die Angaben untereinander.
- **Von Hand kopierte Backups erscheinen sofort:** Beim Öffnen der Backup-Auswahl lässt die App den Supervisor seine Liste neu einlesen. Er selbst sucht nur beim Start und alle 20 Stunden. An den Backups ändert das nichts.
- **Voriges Backup bleibt, bis das neue geprüft ist:** Bei falschem Schlüssel oder Abbruch vor dem Entpacken geht es ohne neues Lesen mit dem vorigen Backup weiter.
- **Hilfe:** eigener Punkt zum Schlüssel des Backups. Er steht nur im Arbeitsspeicher, die App schreibt ihn nie auf die Platte.
- „Es fehlt nichts“ erscheint nicht mehr in der Farbe einer Warnung.

## 0.7.5b5 (Beta) – nur App, Integration bleibt 0.7.4
- **Backups direkt von Home Assistant (Punkt 530):** Die App zeigt jetzt alle Backups mit Datenbank, die Home Assistant kennt, auch auf dem NAS. Das zweite Einbinden als „Freigabe“ entfällt. Backup-Dateien unter `/share` findet sie weiterhin.
- **Neue Berechtigung `hassio_role: backup`.** Die App braucht sie, um Backups aufzulisten und zu lesen. Die Rolle würde auch Löschen und Wiederherstellen erlauben, eine reine Leserolle bietet Home Assistant nicht an. Die App ruft nur Liste, Angaben und Download ab, ein automatischer Test wacht darüber. Der direkte Zugriff auf den Backup-Ordner entfällt dafür. Die Hilfe erklärt alle Rechte der App unter „Welche Rechte hat die App, und wofür?“.
- **Dasselbe Backup ohne neues Lesen öffnen (Punkt 527):** Die gelesene Datenbank bleibt bis zu 2 Stunden nach der letzten Benutzung liegen. Das zuletzt gelesene Backup ist vorausgewählt und als „schon gelesen“ markiert. Den Schlüssel merkt sich nur der offene Browser-Tab, bis „Fertig“ oder zum Neuladen.
- **„Daten von“ bietet nur Passendes an (Punkte 525 und 529):** gleiche Einheit, normaler Mittelwert, kein Zähler; gleiche Geräteklasse und ähnliche Namen zuerst, schon beim Anklicken. Entitäten, für die keine Übernahme möglich ist, sind sofort mit Grund gekennzeichnet. Hieß eine Entität im Backup anders, schlägt die App ähnliche Namen vor.
- **Vorschlagsliste im Design der App (Punkt 524)** statt der Liste des Browsers, mit Pfeiltasten, Enter und Esc bedienbar.
- **Vorschau:** Die Linie überbrückt keine Lücken mehr (Punkt 528), „kommt dazu“ steht vor „in Home Assistant vorhanden“ (Punkt 526).

## 0.7.5b4 (Beta) – nur App, Integration bleibt 0.7.4
- **Wiederherstellung und Datenumzug ohne neue Integration (Punkt 520):** Die App übergibt die fehlenden Stunden jetzt direkt an Home Assistant (WebSocket-Befehl `recorder/import_statistics`), geschrieben wird weiterhin vom Recorder. Ein Update der Integration und ein Neustart von Home Assistant sind dafür nicht nötig.
- **Aktion `rs_db_hygiene.import_statistics` wieder entfernt.** Es gab sie nur in der Integration 0.7.5b3. Wer diese Fassung installiert hat, kann sie behalten oder auf 0.7.4 zurückgehen.
- **Winkel wie die Windrichtung** werden nicht mehr übernommen, weil Home Assistant ihre Gewichtung auf diesem Weg nicht annimmt.

## 0.7.5b3 (Beta) – App und Integration
- **Neu: Wiederherstellung und Datenumzug (Punkt 520).** Im Reiter Entitäten anhaken, dann „Wiederherstellung …“. Die App ergänzt fehlende Stundenwerte der Langzeitstatistik, entweder aus einem HA-Backup (auch verschlüsselt) oder von einer anderen Entität, z. B. nach dem Tausch eines Sensors. Vorhandene Werte bleiben unverändert. Eine Vorschau zeigt vorher, was dazukommt, danach zählt die App in der Datenbank nach.
- **Prüfungen vor der Übernahme:** Einheit und Art des Mittelwerts müssen passen, eine andere Geräteklasse muss eigens bestätigt werden. Stunden, die die Regel der Entität gleich wieder löschen würde, bleiben weg. Zähler und Kurzzeitdaten werden nicht unterstützt.
- **Neue Leserechte der App:** Backup-Ordner und `/share`, beide nur lesend. Backups auf einem NAS müssen dafür zusätzlich als „Freigabe“ eingebunden sein. Die Datenbank aus dem Backup liegt nur vorübergehend im Datenordner der App, der Schlüssel wird nicht gespeichert.
- **Neue Pakete im App-Image:** `cryptography`, `pynacl` und `securetar` (die Bibliothek, mit der HA seine Backups schreibt).
- **Integration:** neue Aktion `rs_db_hygiene.import_statistics`, die die App dafür aufruft. App und Integration zusammen aktualisieren, danach Home Assistant neu starten.

## 0.7.5b2 (Beta) – nur App, Integration bleibt 0.7.4
- **RecEx im Statusfilter (Punkt 521):** Der Filter für vom Recorder ausgeschlossene Entitäten steht jetzt über der Spalte Entitäts-Status, direkt beim Chip, statt in „alle Hinweise“. Mit der Trefferzahl ist er auch in der Mehrfachauswahl wählbar.
- **Tooltip des Chips genauer:** Er nennt `exclude` als Ursache und die fehlende Nennung in einer `include`-Liste als zweite Möglichkeit.
- **Klick auf den Chip filtert:** wie bei den anderen Chips der Tabelle; Umschalt+Klick öffnet die Hilfe.

## 0.7.5b1 (Beta) – nur App, Integration bleibt 0.7.4
- **Neu: Kennzeichen „RecEx“ (Recorder Exclusion, Punkt 521).** Entitäten, die ein Eintrag in der `configuration.yaml` (`recorder:` mit include/exclude) von der Aufzeichnung ausschließt, tragen im Reiter Entitäten einen grauen Chip neben dem Status. Der Tooltip nennt die Ursache, ein Klick öffnet die Hilfe. Über die Auswahl „alle Hinweise“ lassen sie sich filtern, der CSV-Export hat dafür eine eigene Spalte am Ende. Die App fragt HA bei jeder Analyse danach; nach dem Update also einmal die Analyse starten. Es ist nur eine Anzeige: Aufzeichnung, Regeln und Löschläufe bleiben unverändert.

## 0.7.4 – App und Integration 0.7.4
Release mit den Betas 0.7.4b1 bis 0.7.4b9; Einzelheiten in deren Abschnitten unten. Die Neuerungen stecken alle in der App. Die Integration bekommt nur die gemeinsame Versionsnummer und die Angabe der geprüften HA-Version; nach ihrem Update Home Assistant neu starten.
- **Neu: Design „rs-aura“.** Wählbar über die App-Option `design` (`rs-classic` oder `rs-aura`, Vorgabe `rs-classic`): ruhiges Soft-UI in Graustufen mit einem Akzent in Kupfer, hell oder dunkel nach dem System. Die Änderung wirkt beim nächsten Neuladen der Seite. Angelehnt an [Aura domu](https://github.com/krystianokris/aura-domu) von krystianokris (MIT-Lizenz).
- **Neu: Zeitphasen in den Charts der Kacheln.** Vor der App, mit App und Prognose sind hinterlegt, der Einsatzbeginn ist markiert. In der Zuwachs-Prognose hat jede Linie eine eigene Strichart.
- **Neu: Regelcheck „ohne Treffer“.** Aktive Regeln, die nichts treffen, bekommen einen grauen Chip mit Begründung.
- **Löschvorwarnung verständlicher:** Banner und Statusbericht nennen Anzahl und Herkunftsdatum der Entitäten, die als Nächstes erstmals gelöscht werden.
- **Behoben: abgeschnittener Donut** im Cockpit bei niedrigem Fenster (Fixes #6). Danke an tom1h für Analyse und Lösungsvorschlag.
- **Behoben: unnötige Rechenzeit im Browser.** Nach dem Öffnen des Reiters Analyse maß die Seite bei jedem Bildaufbau die Höhe der Filterleiste neu, auch in den anderen Reitern.
- **Bedienung:** „Alle auswählen“ steht in der Summenzeile, mehr Abstand unter den Unterreitern im Cockpit, Schließen-Knopf der Dialoge bleibt quadratisch, fehlende englische Texte im Reiter Löschen ergänzt.
- **Aufgeräumt:** Veraltete App-Optionen entfernt die App beim Start selbst, doppelter Code ist zusammengeführt. Die README beschreibt alle Aktionen der Integration.
- Recorder-Schema 53, geprüft bis HA 2026.12.3.

## 0.7.4b9 (Beta) – nur App, Integration bleibt 0.7.3
- **Unnötige Rechenzeit im Browser behoben (Punkt 515):** Nach dem Öffnen des Reiters Analyse maß die Seite die Höhe der Filterleiste bei jedem Bildaufbau neu, auch in den anderen Reitern. Jetzt misst sie nur noch, wenn sich die Höhe ändert.

## 0.7.4b8 (Beta) – nur App, Integration bleibt 0.7.3
- **Doppelter Code entfernt (Punkt 514):** Die Diagramme im Cockpit und in der Prognose nutzen gemeinsame Hilfsfunktionen, ebenso Statusbericht, Zeitverlauf, Empfehlungen und Warnungen. Darstellung und Berechnung bleiben gleich.
- **Englische Oberfläche:** Im Reiter Löschen sind die Angaben „n Aufrufe“ und „n Aufträge“ jetzt übersetzt.

## 0.7.4b7 (Beta) – nur App, Integration bleibt 0.7.3
- **rs-aura: Status in der Regeltabelle (Punkt 513):** „aktiv“ und „passiv“ sehen aus wie die Chips in der Entitätentabelle, mit Schrift in Kupfer für aktiv und in Grau für passiv. Ein Klick schaltet weiter um.

## 0.7.4b6 (Beta) – nur App, Integration bleibt 0.7.3
- **rs-aura dunkel heller (Punkt 512):** Das dunkle Design ist heller und neutral grau, im Ton der dunklen HA-Oberfläche. Abwechselnde Tabellenzeilen und Chips heben sich deutlich ab, die Graustufen der Diagramme sind angepasst. Das helle Design bleibt unverändert.

## 0.7.4b5 (Beta) – nur App, Integration bleibt 0.7.3
- **rs-aura: Laufanzeige und übrige Kupferflächen (Punkt 510):** „Analyse läuft“ und „Löschlauf läuft“ sowie die Leiste der Mehrfachauswahl sind erhaben und grau statt kupferfarben; nur ein fehlgeschlagener Lauf trägt Rot. Beim Überfahren werden Tabellenzeilen und Listen grau, gewählte Umschalter sind vertieft mit Schrift in Kupfer.
- **rs-aura: Chips in Tabellen (Punkt 511):** Chips sind auch in Tabellen erhaben und haben normale Schriftfarbe. Labels, die nur am Gerät hängen, haben wieder einen gestrichelten Rand. Status-Chips tragen ihre Signalfarbe in der Schrift (gelb, grün, magenta); bisher war dort nur Rot farbig.

## 0.7.4b4 (Beta) – nur App, Integration bleibt 0.7.3
- **rs-aura: Knöpfe und Häkchen ruhiger (Punkt 505):** Hauptknöpfe in Dialogen („Schließen“, „Speichern“, „Übernehmen“) sind keine Kupferfläche mehr, sondern erhaben wie die übrigen Knöpfe mit Schrift in Kupfer. Häkchen und Auswahlpunkte sind passend zum Design gestaltet (leer vertieft, gewählt erhaben) und grau. Löschknöpfe haben rote Schrift; vorher stand dort weiße Schrift auf hellem Grund. Der Knopf „NOTAM“ ist erhaben wie „Analyse starten“, und anklickbare Chips werden beim Überfahren nur noch leicht getönt.
- **Dialoge (Punkt 505):** Der Schließen-Knopf oben rechts bleibt quadratisch, auch wenn der Titel umbricht, in beiden Designs.
- **Design „klassisch“ heißt jetzt „rs-classic“ (Punkt 508):** Das gilt auch für das Auswahlfeld der App-Option `design`. Wer in 0.7.4b3 „klassisch“ gespeichert hat, wählt nach dem Update in der App-Konfiguration `rs-classic` oder `rs-aura`; vorher startet die App nicht.
- **rs-aura: Donuts besser erkennbar (Punkt 506):** Helle Segmente wie „weitere …“ haben in Cockpit und Prognose ein kräftigeres Grau und eine feine Kante, im hellen Design liegt der Ring auf einem weichen Schatten.
- **rs-aura: Banner und Hinweise (Punkt 509):** Warnbanner sind erhaben wie die Kacheln; Streifen links und Titel stehen in der Signalfarbe (rot oder gelb). Hinweisboxen sind vertieft und ohne Farbe. „Keine Verbindung zur App“ bleibt zusätzlich leicht rot getönt.
- **Zuwachs-Prognose der DB (Punkt 507):** Jede Linie hat eine eigene Strichart, auch in Legende und Tooltip. Der Text nennt die Linien beim Namen statt nach ihrer Farbe. Das gilt für beide Designs.

## 0.7.4b3 (Beta) – nur App, Integration bleibt 0.7.3
- **Neues Design „rs-aura“ (Punkt 503):** Wählbar über die neue App-Option `design` (`klassisch` oder `rs-aura`, Vorgabe klassisch). rs-aura ist ein ruhiges Soft-UI in Graustufen: Kacheln und Knöpfe erhaben, Eingaben und Auswahllisten vertieft, ein Akzent in Kupfer nur für „gewählt“. Farbmarkierungen an Kacheln, Reitern und Tabellen sind grau, Diagramme in Graustufen; Ampelfarben und die gelben Warn-Chips (verwaist, nicht gefunden) bleiben. Hell oder dunkel folgt wie bisher dem System. Keine Schriften oder anderen Dateien aus dem Internet. Die Änderung der Option wirkt beim nächsten Neuladen der Seite. Das Design ist angelehnt an [Aura domu](https://github.com/krystianokris/aura-domu) von krystianokris (MIT-Lizenz).
- **Cockpit (Punkt 502):** Mehr Abstand zwischen der Leiste der Unterreiter und dem Inhalt darunter, in beiden Designs.
- **„Alle auswählen“ (Punkt 504):** Das Kästchen steht in allen Tabellen in der Summenzeile statt in der Kopfzeile, direkt über den Kästchen der Zeilen.
- **Regelwerk-Check: neuer Hinweis „ohne Treffer“ (Punkt 500):** Aktive Regeln, die keine Entität bzw. keinen Event-Typ treffen, bekommen in der Regeltabelle einen grauen Chip mit Begründung und dem Vorschlag, die Regel zu entfernen. Ausgenommen sind HA:standard, Regeln mit toten oder umbenannten Entity-IDs (eigene Befunde) und die Typen vielschreiber, unbenutzt und verwaist, deren Treffer mit jeder Analyse wechseln. Auch der Statusbericht zählt diese drei Typen nicht mehr unter „Regeln ohne Treffer“.
- **Intern:** Die Größenanpassung der beiden Donuts (Cockpit und Prognose) läuft über eine gemeinsame Funktion, die nur im eigenen Abschnitt sucht. Ein Fehler wie in #6 kann so nicht mehr entstehen.

## 0.7.4b2 (Beta) – nur App, Integration bleibt 0.7.3
- **Donut im Cockpit > Datenmenge bei niedrigem Fenster abgeschnitten (#6):** Die Größenanpassung setzte die Breite am Donut der Prognose statt am Donut des Cockpits. Der Kreis passt sich jetzt wieder der Fensterhöhe an. Danke an tom1h für Analyse und Lösungsvorschlag.

## 0.7.4b1 (Beta) – nur App, Integration bleibt 0.7.3
- **Löschvorwarnung verständlicher (Punkt 497):** Banner und Statusbericht nennen jetzt, wie viele neue Entitäten als Nächstes erstmals gelöscht werden und seit wann sie in HA sind, z. B. „Morgen erste Löschung für 3 neue Entität(en) (seit 15.11.2026 in HA), insgesamt 6 in den nächsten 14 Tagen“. Bisher stand dort täglich „In 1 Tag(en) löscht die App erstmals Daten nach der Regel HA:standard“ mit wanderndem Datum; das wirkte wie ein Fehler, obwohl jeden Tag andere neue Entitäten an der Reihe sind. Gilt für Kurzzeit und Langzeit von HA:standard; die Warnung zu purge_keep_days bleibt unverändert.
- **Veraltete App-Optionen (Punkt 499):** Beim Start entfernt die App außer `analyse_uhrzeit` jetzt auch `purge_keep_days`, `sprache`, `bericht_regelcheck_rot` und `bericht_abdeckung_gelb_pct` aus der gespeicherten Konfiguration. Der Supervisor meldete sie sonst bei jeder Abfrage als unbekannte Option. Eine gestoppte App räumt erst beim nächsten Start auf.
- **Zeitphasen in den Charts der Kacheln (Punkt 498):** „Zuwachs-Prognose der DB“, „Daten gesamt – Zuwachs pro Tag“ und „Events – Zuwachs pro Tag“ zeigen hinterlegte Phasen: vor der App (grau), mit App (blau), Prognose (schraffiert, nur im Prognose-Chart), dazu eine Zeitleiste über dem Diagramm und am Einsatzbeginn eine Linie mit Schild „App seit …“. Einsatzbeginn ist der erste beendete Löschlauf; ohne Löschlauf gibt es keine Phase „mit App“. Der Zuwachs-Chart einer einzelnen Entität bleibt ohne Phasen.

## 0.7.3 – App und Integration 0.7.3
Release mit den Betas 0.7.3b1 bis 0.7.3b19; Einzelheiten in deren Abschnitten unten. **Beide aktualisieren und Home Assistant danach neu starten** (die Integration ändert die Aktion `bericht_erstellen` und bringt einen neuen Sensor). Der Sensor Repack-Potenzial braucht App und Integration 0.7.3.
- **Neu: Regeltyp „Gerät“.** Eine Regel erfasst alle Entitäten eines Geräts, auch solche, die später hinzukommen. Der Regelcheck schlägt die Umwandlung passender Entity-Listen vor.
- **Neu: Repack-Potenzial.** Die Analyse misst, wie viel Platz ein Repack (VACUUM) freigäbe: freie Seiten plus Lücken in teilweise belegten Seiten. Kopfzeile im Cockpit und neuer Sensor `sensor.rs_db_hygiene_repack_potenzial`.
- **Neu: Spalte „Regel“ im Löschprotokoll.** Jede gelöschte Entität bzw. jeder Event-Typ zeigt die Regel, nach der gelöscht wurde, mit Link zur Regelmaske; filterbar und im CSV-Export.
- **Neu: Filter mit Mehrfachauswahl und „alle außer“** in der Entitätentabelle, Trendpfeil der Schreibrate (7 gegen 7 Tage) mit Chartkarte, Knopf „Gerät/Entität in HA öffnen“.
- **Neu: Sprünge aus der Statusmail.** Alle Gründe der Ampel sind verlinkt und öffnen die betroffenen Entitäten im aktuellen Stand.
- **Regelcheck:** Rot nur noch bei möglichem ungewolltem Datenverlust (bewusste Einzelregeln sind gelb). Neue Befunde: Überschneidung zweier Muster, Entity-Regeln mit derselben Entität, Liste unvollständig, Langzeit kürzer als Kurzzeit, Regel gleich HA:standard, kürzer aber kaum Volumen (neue Option `regelcheck_kaum_volumen_mb`, Vorgabe 20 MB). Umbenennungen haben dieselbe Stufe wie in der Statusmail.
- **Warnung vor Löschgrenzen, vereinfacht:** Gelb ab 14, rot ab 7 Tagen vor der ersten Löschung, bewertet je Entität bzw. Event-Typ; nur solange deren erste Löschung bevorsteht. Kürzen von HA:standard zeigt vorher eine Vorschau. Der Knopf heißt jetzt NOTAM.
- **Recorder-Konfiguration aus Packages** wird erkannt (`recorder:` in `homeassistant: packages:`, auch per `!include`; Fixes #4).
- **Regeln speichern:** Gleichzeitige Änderungen in zwei Fenstern werden auf Regelebene zusammengeführt.
- **Integration:** Bronze-Stufe der Integration Quality Scale (Einschätzung auf Basis der HA-Prüfkriterien), Tests im Repo und in GitHub Actions, Aktionen werden beim Start von HA registriert.
- **Achtung – deaktivierte Entitäten:** Musterregeln (Gerät, glob, klasse, Integration, unbenutzt, Vielschreiber) gelten für sie nicht mehr, wie schon bei verwaisten. Es greifen nur Schutz- und Entity-Regeln, Regeln vom Typ „verwaist“ mit der Art deaktiviert und HA-Standard. Deaktivierte, die bisher über eine längere Musterregel gehalten wurden, fallen damit zurück.
- **Achtung – Aktion `bericht_erstellen`:** Das Feld `stichtag_setzen` ist aus dem Formular entfernt (seit 0.7.0 ohne Wirkung); Automationen, die es noch setzen, laufen weiter, das Log meldet es einmal je Start. `zeitraum_tage` geht nur noch bis 30, für längere Vergleiche `vergleich_monate` verwenden; sind beide gesetzt, haben die Monate Vorrang.
- **Neue Event-Typen:** Läuft die Löschung einer Grenze schon, meldet die App neue Event-Typen nicht mehr als neu (HA führt für sie keinen Erstellzeitpunkt).
- Recorder-Schema 53, geprüft bis HA 2026.12.2.

## 0.7.3b19 (Beta) – App und Integration
- **Repack-Potenzial (Punkt 496):** Die Analyse misst jetzt auch, wie viel Platz ein Repack (VACUUM) freigäbe: die ganz freien Seiten der Datenbank plus die Lücken in teilweise belegten Seiten (dbstat, Spalte `unused`). Solche Lücken entstehen beim Löschen; der Recorder füllt sie kaum wieder auf, erst ein Repack gibt sie frei. „Davon frei“ im Cockpit zählt nur die ganz freien Seiten und zeigt daher meist fast nichts, obwohl ein Repack deutlich spart.
- **Integration, neuer Sensor `sensor.rs_db_hygiene_repack_potenzial`** (Diagnose, GB, mit Verlauf): Wert der letzten Analyse; Attribute `freie_seiten_gb`, `luecken_in_seiten_gb` und `gemessen`. Er bleibt unbekannt, bis die erste Analyse mit dieser Version gelaufen ist, und mit einer älteren App.
- **Cockpit:** Die Kopfzeile zeigt zusätzlich „Repack-Potenzial“.

## 0.7.3b18 (Beta) – nur App, Integration bleibt 0.7.3b12
- **Dialoge „Tote Muster“ und „Umbenannte Entitäten“:** Die Auswahlkästchen der Einträge stehen eingerückt unter der Regelüberschrift, damit bei mehreren Regeln klar ist, zu welcher Regel ein Eintrag gehört.

## 0.7.3b17 (Beta) – nur App, Integration bleibt 0.7.3b12
- **Löschprotokoll, Spalte „Regel“ (Punkt 495):** Die Einzelheiten eines Löschlaufs zeigen in der Gruppe Stammdaten die Regel, nach der gelöscht wurde (z. B. „R27“, „HA:standard“). Gelten je Datenart verschiedene Regeln, steht sie mit Kürzel da: „K R27 / L R30“ (K Kurzzeit, A Attribute, L Langzeit). Ein Klick auf die Regel öffnet die Regelmaske im heutigen Stand; eine inzwischen gelöschte Regel erscheint blass, ohne Link und mit Hinweis. Die Spalte lässt sich wie die übrigen Textspalten filtern (auch mit `*`) und steht im CSV-Export. Der Löschlauf schreibt die Regel je Entität bzw. Event-Typ dafür neu ins Protokoll (Feld `regeln`). Läufe früherer Versionen zeigen „–“ mit dem Hinweis „Regel bei diesem Lauf nicht protokolliert“; die heutige Regel wird dort bewusst nicht eingesetzt, weil sie sich seit dem Lauf geändert haben kann.

## 0.7.3b16 (Beta) – nur App, Integration bleibt 0.7.3b12
- **Löschwarnung nur vor der ersten Löschung (Punkt 494):** Das Banner zum Vorlauf der Löschgrenzen (purge_keep_days, HA:standard Kurz- und Langzeit) bewertet jetzt jede Entität bzw. jeden Event-Typ einzeln. Es warnt nur, solange deren erste Löschung 1 bis 14 Tage entfernt ist (rot ab 7 Tagen). Wird für eine Entität schon gelöscht, warnt es für sie nicht mehr. Laufen keine neuen Daten in die 14 Tage, gibt es weder Banner noch NOTAM, ganz ohne „Verstanden“. Bisher schaute die Warnung nur auf den ältesten Datensatz; lief die Löschung schon, blieb sie dauerhaft rot und ein „Verstanden“ verfiel nach etwa 8 Tagen.
- **Neue Entitäten erkennen:** Läuft die Löschung einer Grenze schon, gilt eine Entität nur dann als neu, wenn sie laut Entity-Registry (Erstellzeitpunkt) nach dem ältesten Datensatz entstanden ist. Selten schreibende Entitäten, deren ältester Datensatz nach jeder Löschung vorrückt, erscheinen so nicht immer wieder als neu, auch nicht im Dialog „Neue Entitäten“. Neue Event-Typen meldet die App dann nicht mehr (HA führt für sie keinen Erstellzeitpunkt).
- **„Verstanden“:** Die Quittung gilt, solange jede betroffene Entität am Tag der Quittung schon in ihrer heutigen Stufe war. Das Banner kommt wieder, wenn eine weitere Entität ins Warnfenster kommt, eine von gelb auf rot springt oder sich die Grenze ändert.
- **Texte:** Banner, Statusbericht und Hilfe nennen den ersten betroffenen Datensatz und die Zahl der Entitäten bzw. Event-Typen im Warnfenster; die Texte „löscht laufend“ entfallen. Der Knopf „Betroffene Entitäten“ filtert auf das Warnfenster (erste Löschung in 1 bis 14 Tagen).

## 0.7.3b15 (Beta) – nur App, Integration bleibt 0.7.3b12
- **Englische Oberfläche, fehlende Übersetzungen:** Im Filter der Entitäten heißt der Knopf jetzt „invert“ statt „umkehren“. Ebenso übersetzt: „automatisch“ bei der Zeilenzahl, „neu“, „gestern“, „danach“, „unbekannt“, „trifft“ und „bisher“, die Option „ohne Trend“ im Trendfilter, „(nur Typ verwaist)“ in der Regelmaske, der Hinweis „passive Regeln stehen nie im Plan“ im Spaltenkopf Status, „Ersparnis/Mehrbedarf im Prognosezeitraum“, im Reiter Cockpit (Zuwachs) die Kopfzeile der Liste mit „Klick auf einen Eintrag filtert die Balken“, die Tooltips der Balken („Stand …, gemessen“) und der Hinweis zu den blassen Balken, im Ringdiagramm „Außenring (… je Tabelle)“ und die Tooltips der Segmente („1.825 Tage ⚠“), in der Tabellenübersicht der Satz zum fortlaufenden Zähler der state_id.
- **Knopf NOTAM (Punkt 493):** Der Knopf für ausgeblendete Vorlauf-Warnungen heißt jetzt „NOTAM“ statt „NOTAD“; Tooltip und Hilfe erklären die Abkürzung (Notice to Ad-Min).
- **Ringdiagramm:** Die zweite Zeile im Tooltip der Außenring-Segmente beginnt mit „Anteil:“ wie bei den übrigen Segmenten.
- **Prüfung der Übersetzungen (tools/i18n_pruefen.py):** Einzelne kleine Wörter zwischen Tags in den Skripten der Seite gelten jetzt als sichtbarer Text; bisher rutschten sie durch (so blieb „umkehren“ unbemerkt).

## 0.7.3b14 (Beta) – nur App, Integration bleibt 0.7.3b12
- **Entitäten, Filter mit Mehrfachauswahl und „alle außer“:** Die Auswahlfelder im Spaltenkopf (Status, Integration, Klasse, Label, Hinweis, Trend, Art der Herkunft, Kurzzeit, Attribute, Langzeit) öffnen eine Liste mit Häkchen, Suchfeld und der Zahl der Entitäten je Wert. Oben wählt ein Umschalter „nur diese“ (Vorgabe) oder „alle außer“. Mehrere Häkchen gelten als oder, zwischen den Spalten gilt wie bisher und. Ein Ausschluss ist violett umrandet und mit ≠ markiert. In den Textfeldern trennt `|` Alternativen und `!` am Anfang schließt aus, z. B. `!*battery*|*rssi*`. In Links und im CSV-Export steht derselbe Wert (`f_plattform=mqtt|zha`, `f_plattform=!mqtt|zha`); Links mit einem einzelnen Wert und die Sprung-Links der Statusmail wirken unverändert.
- **Eigene Vorhaltezeiten, Gerät bzw. Entität in HA öffnen:** Links in der Fußzeile der Entitätenkarte öffnet ein Knopf die Geräteseite in Home Assistant („Gerät in HA öffnen ↗“) oder, ohne Gerät, die Einstellungen der Entität („Entität in HA öffnen ↗“), jeweils in einem neuen Tab. Bei verwaisten Entitäten fehlt der Knopf.

## 0.7.3b13 (Beta) – nur App, Integration bleibt 0.7.3b12
- **Recorder-Konfiguration aus Packages (Fixes #4):** Die App findet den Abschnitt `recorder:` jetzt auch in Packages (`homeassistant: packages:` inline, `name: !include datei.yaml`, `!include datei.yaml`, `!include_dir_named`, `!include_dir_merge_named`), auch wenn er dort selbst per `!include` eingebunden ist. Bisher nahm sie dann den HA-Standard an (purge_keep_days 10, auto_purge an) und meldete „Abschnitt recorder: nicht gefunden“. Die Einrichtungswarnung nennt die Datei, aus der gelesen wurde, wenn es nicht die configuration.yaml ist; Änderungen an eingebundenen Dateien und Paketverzeichnissen werden erkannt.
- **Statusbericht, Vergleich:** Die Zeile „Datenbank“ wird wie die Prognose gewertet (kleiner ist besser: Pfeil, Farbe, fett). „Zuwachs je Woche gemessen“ hat auch bei einem anderen Vergleichszeitraum als 7 Tagen einen Vergleichswert, gemessen über gleich viele Tage bis zum Vergleichsstand. „Zuwachs je Woche erwartet“ und „Verdacht auf Umbenennung“ werden im Tagesstand gespeichert und verglichen; ältere Stände ohne diese Werte zeigen „–“.
- **Tests:** Tests der Integration liegen jetzt im Repo (tests/) und laufen bei jedem Push in GitHub Actions (Workflow Test integration).
- **Integration, Bronze-Stufe:** Die Integration erfüllt die Anforderungen an die Bronze-Stufe der Integration Quality Scale von Home Assistant (Einschätzung auf Basis der HA-Prüfkriterien; Nachweis je Regel in custom_components/rs_db_hygiene/quality_scale.yaml). Dazu gehören: Aktionen werden beim Start von HA registriert, Laufzeitdaten am Eintrag, Prüfung der Verbindung zur App bei der Einrichtung, erneuter Setup-Versuch bei nicht erreichbarer App, Anleitung zum Entfernen und automatische Tests der Einrichtung (vollständige Abdeckung) bei jedem Push.
- **App, Dokumentation:** Reiter „Dokumentation“ in HA mit Kurzanleitung und allen Optionen (DOCS.md).

## 0.7.3b12 (Beta) – App und Integration
- **Integration, Aktionen:** Alle Aktionen (purge, purge_states, loeschlauf_starten, analyse_starten, attribut_analyse_starten, bericht_erstellen) sind registriert, sobald die Integration geladen ist, und bleiben beim Entladen, Neuladen oder Löschen des Eintrags bis zum nächsten HA-Neustart bestehen. Die Löschaktionen purge und purge_states arbeiten unabhängig vom Eintrag (auch während HA die Verbindung zur App neu versucht) und lesen die Schema-Freigabe bei jedem Aufruf neu – eine eigene Freigabe-Datei wirkt damit sofort. Die Aktionen der App-Brücke melden einen Fehler, wenn kein Eintrag geladen ist oder noch keine Verbindung zur App besteht.
- **Integration, Entladen:** Schlägt das Entladen der Plattformen fehl, bleibt die Verbindung zur App bestehen und HA bekommt „fehlgeschlagen“ gemeldet; der Eintrag ist nicht mehr halb entladen.
- **Integration, Einrichtung über die Discovery:** Vor dem Anlegen prüft die Bestätigung, ob die App mit den gemeldeten Verbindungsdaten antwortet; sonst erscheint „Verbindung fehlgeschlagen“ und die Bestätigung kann wiederholt werden.
- **Integration, intern:** Laufzeitdaten nur noch im Eintrag (kein hass.data), Basis-Entität in entity.py. Am Verhalten der Entitäten ändert sich nichts.
- **Doku:** README mit Abschnitt „Removal“ (Integration und App entfernen).
- **Integration, Einrichtung:** Unvollständige oder ungültige Verbindungsdaten aus der Discovery der App brechen die Einrichtung mit einer Meldung ab statt mit einem unbehandelten Fehler. Die Einrichtung über die UI setzt dieselbe eindeutige Kennung wie die Discovery; zwei gleichzeitige Einrichtungen sind nicht mehr möglich. „single_config_entry“ wird bewusst nicht gesetzt – HA würde damit jede weitere Discovery abbrechen, und neue Verbindungsdaten der App kämen nicht mehr an.
- **Code:** Kommentare in Python, Oberfläche (index.html, i18n.js) und Workflows ohne Verweise auf interne Punktnummern und Versionsstände (Historie steht in diesem Changelog), ohne Trennkommentare; ebenso Hilfetexte und Tooltips der Oberfläche, Kommentare in config.yaml, Dockerfile und run.sh sowie die Hinweisfelder der JSON-Dateien; Logmeldungen beginnen groß. Keine Änderung am Verhalten der App.

## 0.7.3b11 (Beta) – nur App, Integration bleibt 0.7.3b7
- **Trendpfeil anklickbar (Entitäten, Spalte States):** Ein Klick auf den Pfeil öffnet eine schmale Karte nur mit dem Chartblock der Entität, vorgewählt „Zuwachs“ und 30 Tage (umschaltbar). „Regel bearbeiten“ öffnet die volle Entitätenkarte; ein Klick auf den Rest der Zeile öffnet sie wie bisher.

## 0.7.3b10 (Beta) – nur App, Integration bleibt 0.7.3b7
- **Knopf NOTAD:** Statt der Zahl in Klammern zeigt eine Markierung oben rechts (wie bei „Analyse starten“) die ausgeblendeten Warnungen an. Markierung und Oberkante sind gelb oder rot wie die schwerste ausgeblendete Warnung; die Zahl steht weiter im Tooltip.
- **Trend der Schreibrate (Entitäten, Spalte States):** Ein grauer Pfeil links in der Zelle zeigt, wie sich die Schreibrate entwickelt: Ø Zeilen je Tag (States, Kurzzeitstatistik, Attribute) der letzten 7 Tage gegen die 7 Tage davor, gerechnet wie der Schreibratensprung im Statusbericht (nur gemessene Tage, laufender Tag zählt nicht). Jede dort gemeldete Entität steht hier auf ↑. ↑ ab +100 %, ↗ über +20 %, → ±20 %, ↘ bis −50 %, ↓ ab −50 %; · ohne Trend (unter 100 Zeilen je Tag oder ohne Vorwoche). Tooltip mit Prozent und beiden Mittelwerten. Im Spaltenkopf lässt sich nach Trend filtern.

## 0.7.3b9 (Beta) – nur App, Integration bleibt 0.7.3b7
- **„Neu seit …“ (Filter und Statusbericht):** Neu ist nur eine Entität ohne Kurzzeitdaten vor dem Stichtag (erster KZe an diesem Tag oder später). Entitäten, die zwischendurch in HA fehlten und mit ihren alten Daten zurückkamen, zählen nicht mehr als neu. Langzeitdaten spielen keine Rolle.

## 0.7.3b8 (Beta) – nur App, Integration bleibt 0.7.3b7
- **„Neu“ heißt jetzt wirklich hinzugekommen (Filter „neu seit …“ und Statusbericht):** Als neu gilt nur eine Entität, die in keinem Tagesstand bis zum gewählten Datum bzw. bis zum Vergleichsstand vorkommt. Bisher zählte nur der eine Stand dieses Tages; fehlten darin Entitäten (z. B. weil eine Integration während der Analyse nicht geladen war), erschienen sie als neu. „Weggefallen“ im Vergleich bleibt gegen den Vergleichsstand selbst.

## 0.7.3b7 (Beta) – App und Integration 0.7.3b7
- **Filter „neu seit …“ (Entitäten):** Zeigt nur noch Entitäten, die heute aktiv sind und im gewählten Tagesstand fehlten, wie der Statusbericht. Bisher erschienen alle deaktivierten und verwaisten Entitäten als neu, weil Tagesstände nur aktive Entitäten enthalten.
- **Deaktivierte Entitäten:** Musterregeln (Gerät, glob, klasse, Integration, unbenutzt, Vielschreiber) gelten für sie nicht mehr, wie schon bei verwaisten. Es greifen nur Schutz- und Entity-Regeln, Regeln vom Typ „verwaist“ mit der Art deaktiviert und HA-Standard. Achtung: Deaktivierte, die bisher über eine längere Musterregel gehalten wurden, fallen damit auf die verwaist-Regel bzw. HA-Standard zurück.
- **Dashboard, Karte „states“:** Der Text erklärt jetzt, was die höchste `state_id` ist (fortlaufender Zähler aller je geschriebenen Zustände).
- **Langzeit „keine“ samt Statistik-Eintrag (Integration):** Der Eintrag in `statistics_meta` wird erst entfernt, wenn es für die Statistik auch keine 5-Min-Werte mehr gibt. Bisher löschte HA dabei die 5-Min-Zeilen ungezählt und ohne Protokoll mit. Bleibt der Eintrag stehen, nennt das Löschprotokoll das; ein späterer Lauf räumt ihn ab, sobald die Kurzzeit-Regel die 5-Min-Werte entfernt hat. Beim Löschen im Reiter „Statistik ohne Entität“ löscht die App die 5-Min-Werte jetzt vorher als eigenen, gezählten Auftrag.

## 0.7.3b6 (Beta) – nur App, Integration bleibt 0.7.3b3
- **Warnbanner nach Änderung von HA-Standard:** Der Dialog HA-Standard zeigt beim Kürzen weiter die Vorschau, blendet die Warnung aber nicht mehr aus. Nach jeder Änderung erscheint das Banner (wenn die erste Löschung höchstens 14 Tage entfernt ist), „Verstanden“ blendet es aus.

## 0.7.3b5 (Beta) – nur App, Integration bleibt 0.7.3b3
- **Warnbanner vor beginnender Löschung, vereinfacht:** Gelb, wenn die erste Löschung höchstens 14 Tage entfernt ist, rot ab 7 Tagen (bisher 60 und 14), für purge_keep_days und HA-Standard gleich. „Verstanden“ blendet die Warnung aus, bis sich die Grenze ändert (auch bei einer Verlängerung, auch per Import oder Wiederherstellen) oder sie von gelb auf rot springt. „Kürzen bestätigen“ im Dialog HA-Standard wirkt wie „Verstanden“. Der graue Hinweis zu bestätigten Grenzen aus 0.7.3b4 entfällt.
- **Neue Entitäten auf HA-Standard:** Gemeldet werden sie erst, wenn ihre erste Löschung höchstens 14 Tage entfernt ist, rot ab 7 Tagen.
- **Banner nach Import:** Nach Regelimport, Wiederherstellen und Zurücksetzen erscheint das Banner sofort zum neuen Regelwerk.

## 0.7.3b4 (Beta) – nur App, Integration bleibt 0.7.3b3
- **Warnbanner vor beginnender Löschung (HA-Standard):** Auch eine bestätigte Grenze zeigt jetzt bis zur ersten Löschung einen grauen Hinweis mit dem Datum, auch nach jeder späteren Änderung (bisher verschwand das Banner nach der Bestätigung ganz). Der Hinweis zählt nicht für die Ampel, lässt sich mit „Ausblenden“ für diese Grenze ausblenden und erscheint bei jeder Änderung wieder. Gelb oder rot bleibt einer unbestätigten Grenze vorbehalten.
- **Regelcheck, umbenannte Entitäten:** Der Befund „umbenannt“ hat jetzt dieselbe Stufe wie im Statusbericht: rot, wenn das Regelwerk die Entität unter der neuen ID kürzer hält (oder nicht mehr schützt) als unter dem alten Namen, sonst gelb; bei passiven Regeln grau. Bisher war er immer grau.
- **Regelcheck, Langzeit kürzer als Kurzzeit:** Neuer gelber Befund für Regeln, deren Langzeit kürzer ist als die Kurzzeit (z. B. 3 Monate / 1 Monat), mit Vorschlag, die Langzeit auf die Kurzzeit zu setzen. „Langzeit keine“ bleibt ohne Befund.
- **Regelcheck, Überschneidung:** Treffen zwei Regeln desselben Typs mit verschiedenen Mustern (z. B. zwei Globs) teilweise dieselben Entitäten und setzen dort verschiedene Werte, meldet der Check das jetzt als „Überschneidung“ – rot, wenn die vordere (geltende) Regel kürzer hält, sonst gelb. Gleich lange Werte bleiben ohne Befund.

## 0.7.3b3 (Beta) – Integration ebenfalls 0.7.3b3 (nur Texte)
- **Statusmail:** Die Karten „Regelcheck“ und „Empfehlungen“ stehen jetzt direkt unter dem Ampelstatus (vorher am Ende), in der Textfassung ebenso direkt nach dem Abschnitt „Hinweis“.
- **Aktion `bericht_erstellen`, Feld „Details“:** Die Beschreibung sagt jetzt, was `ids` bewirkt: Entitäts- und Regel-IDs in den Antwortdaten der Aktion (für eigene Auswertungen) und die eigenen Titel der Empfehlungen in der Mail. Entitätslisten zeigt die Mail in keinem Fall, dafür gibt es die Links in die App. README und Beispiel-YAML entsprechend.
- **Warnbanner vor beginnender Löschung (HA-Standard):** Es gilt nur noch die zuletzt bestätigte Grenze je Kurz- bzw. Langzeit; ältere Bestätigungen verfallen. Sie deckt auch jede längere Grenze ab – eine Verlängerung löst keine Warnung mehr aus (bisher ein Fehlalarm). Das Banner erscheint nach dem Speichern von Regeln und nach „Verstanden“ sofort statt erst nach bis zu 30 Sekunden. Die Hilfe (FAQ „NOTAD“) beschreibt, wann das Banner bei HA-Standard erscheint: nur für eine unbestätigte Grenze und für neue Entitäten.
- **Statusmail, Gründe der Ampel:** Auch die Vorlauf-Warnungen (erste Löschung nach HA:standard Kurz- bzw. Langzeit oder nach purge_keep_days) sind jetzt verlinkt. Der Link öffnet die betroffenen Entitäten nach dem aktuellen Stand, wie der Knopf „Betroffene Entitäten“ im Banner.

## 0.7.3b2 (Beta) – nur App, Integration bleibt 0.7.3b1
Korrekturen nach dem ersten Test von 0.7.3b1.
- **Links in der Statusmail:** In der Adresse steht statt des internen Zielnamens ein neutraler Kurzcode (`?sprung=j15&stand=…`). Links aus Mails von 0.7.3b1 wirken weiter. Der Hinweis „Link aus einem älteren Statusbericht“ kommt jetzt bei jedem Link, nicht nur bei Zielen mit Daten aus dem Bericht.
- **Statusmail, Gründe der Ampel:** Auch Umbenennungen, tote Muster, neue Entitäten ohne Regel unter den stärksten Schreibern, Löschläufe mit Fehler, Zuwachs über der Prognose und die Regelcheck-Gründe sind jetzt verlinkt.
- **Regelcheck, „in Geräteregel umwandeln“:** Der Vorschlag kommt nur noch, wenn die Umwandlung heute an keinem Wert etwas ändert. Bisher konnte danach eine andere Entity-Regel Vorrang bekommen (Entity vor Gerät) und z. B. die Langzeit verkürzen. Der Knopf heißt jetzt „… in Geräteregel umwandeln“ statt „Platzhalter … setzen“.
- **Regelcheck, Entity-Regeln mit derselben Entität:** Nennen zwei Entity-Regeln dieselbe Entität, meldet der Regelcheck das jetzt als „Muster doppelt“, mit Vorschlag, die Entität aus einer der beiden Regeln zu entfernen. Bisher gab es dafür nur den Hinweis in der Regelzeile. Hält die vordere (geltende) Regel kürzer als die hintere, ist das **rot** (möglicher ungewollter Datenverlust), sonst gelb. Ebenso ist eine Regel, die nur wegen einer gleichartigen Regel (z. B. zwei Entity-Regeln) unwirksam ist, rot, wenn die geltende kürzer hält; die Ausnahme „bewusste Einzelregel“ (Punkt 456) gilt nur noch gegenüber allgemeineren Regeltypen. Eine unwirksame Liste bekommt keinen Vorschlag „in Geräteregel umwandeln“ mehr.
- **Neue Entitäten auf HA:standard:** Maßgeblich ist jetzt der Zeitpunkt der Bestätigung, nicht der Tag. Entitäten, die am selben Tag nach der Bestätigung hinzukommen, fehlten bisher.

## 0.7.3b1 (Beta) – Integration ebenfalls 0.7.3b1
**App und Integration aktualisieren, HA danach neu starten** (die Integration ändert Felder der Aktion `bericht_erstellen`).
- **Neu: Regeltyp „Gerät“ (Punkt 460):** Eine Regel kann jetzt alle Entitäten eines Geräts erfassen, auch solche, die später hinzukommen (Muster = Geräte-ID aus der Registry, Auswahl im Regeldialog nach Gerätename). Rang zwischen Entity und Glob; Zähler (`state_class: total/total_increasing`) bleiben wie bei Mustern geschützt. Ein Gerät ohne aktive Entität erscheint bei den toten Mustern.
- **Neu: Sprünge aus der Statusmail (Punkte 462/463):** Links in der Mail tragen nur noch ein Ziel und das Berichtsdatum (`?sprung=…&stand=…`); welche Ansicht und welcher Filter dazu gehören, entscheidet die App zentral. Ein Link zeigt immer den aktuellen Stand, bei älteren Mails mit Hinweis. Neu verlinkt: Schreibratensprünge (öffnen die Entitätentabelle gefiltert auf genau die gemeldeten Entitäten) und die Gründe der Ampel. Unbekannte Ziele öffnen die Startseite. Keine Archivierung alter Berichte.
- **Neu: Kürzen von HA:standard bestätigen (Punkt 461):** Wer im Dialog HA-Standard die Kurz- oder Langzeit kürzt, sieht vorher, was der nächste Löschlauf entfernt (Entitäten, Zeilen, MB), und bestätigt mit „Kürzen bestätigen“. Die Bestätigung gehört zur neuen Grenze; „Verstanden“ an der Warnung wirkt gleich, eine schon vorhandene Quittung zählt als Bestätigung. Danach steht die Warnung nicht mehr dauerhaft rot: bis zum ersten Löschlauf nur ein grauer Hinweis, danach nichts. Unbestätigte Kürzungen und `purge_keep_days` warnen wie bisher. Bei Grenzen bis 60 Tage entfällt die Zählung „davon n in den nächsten 60 Tagen“ (es wären immer alle).
- **Neu: Neue Entitäten auf HA:standard (Punkt 461):** Entitäten, die nach der Bestätigung neu hinzukommen und auf HA:standard fallen, meldet die App gelb (nie rot), gebündelt nach Gerät (ohne Gerät nach Integration), mit Datum der ersten Löschung. Der Knopf „Neue Entitäten …“ bietet je Bündel „Geräteregel anlegen“ oder „Standard passt“; beides gilt, bis sich die Kurzzeit von HA:standard ändert. Auch in der Statusmail (gelb, mit Link auf den Dialog).
- **Neu: Regelcheck „kürzer, aber kaum Volumen“ (Punkt 458):** Hält eine Regel kürzer, als ohne sie gälte, spart aber im Dauerzustand weniger als die neue App-Option `regelcheck_kaum_volumen_mb` (Vorgabe 20 MB, 0 = aus), meldet der Regelcheck das grau mit der Mehrmenge bei Wegfall. Ohne die Regel bleiben die Daten nur länger, es geht nichts verloren.
- **Regeln speichern (Punkt 454):** Wurden die Regeln inzwischen in einem anderen Fenster oder auf einem anderen Gerät gespeichert, führt die App beide Stände jetzt auf Regelebene zusammen, solange nicht dieselbe Regel an beiden Stellen geändert wurde. Nur dann kommt noch eine Meldung, die die betroffenen Regeln nennt. Ohne eigene ungespeicherte Änderung lädt die Oberfläche einen fremden Stand still neu. Jedes Speichern steht mit den geänderten Regeln im Log.
- **Statusbericht, Zeiträume (Punkte 453/464):** `zeitraum_tage` und `vergleich_monate` zusammen sind kein Fehler mehr: Die Monate haben Vorrang, der Bericht nennt das als Hinweis (bisher kam nur ein Ersatztext ohne Ursache). `zeitraum_tage` geht nur noch bis 30 (so weit reichen die Tagesstände); größere Werte werden auf 30 gekürzt, mit Hinweis im Bericht. Für längere Vergleiche `vergleich_monate` (1–24) verwenden.
- **Achtung – `stichtag_setzen` (Punkt 455):** Das Feld ist aus der Aktion `bericht_erstellen` und den Texten entfernt (seit 0.7.0 ohne Wirkung). Automationen, die es noch setzen, laufen weiter; das Log meldet es einmal nach jedem Start der Integration. Das Feld fällt in einer späteren Version ganz weg.
- **Regelcheck (Punkte 456, 457, 459):** Rot nur noch, wenn eine Regel möglicherweise ungewollt Daten verliert: Hält kürzer nur eine bewusste Einzelregel oder ist die überstimmte Regel dynamisch (Treffer wechseln je Analyse), ist das gelb mit eigenem Text. Neu grau: Regel setzt genau die Werte von HA:standard. Neu gelb „Liste unvollständig“: eine Entity-Liste deckt ein Gerät (bzw. eine Domain) fast ganz ab, eine heute vorhandene Entität fehlt und fällt auf HA:standard. Neu grau „in Geräteregel umwandeln“, wenn eine Liste genau alle Entitäten von Geräten nennt. Zusammenlegen wird nur noch für Regeln desselben Geräts vorgeschlagen, Platzhalter-Vorschläge für Entity- und Schutzregeln entfallen.
- **Statusmail, Karte „Regelcheck“ (Punkt 452):** Die Legende nennt die Stufen jetzt wie die App und der Abschnitt „Hinweis“ (seit Punkt 439): rot „Datenverlust möglich“ (die geltende Regel hält Daten kürzer als die überstimmte), gelb „Pflege“ (Regel ganz oder teilweise unwirksam ohne Datenverlust, oder Verdichtung möglich). Bisher stand dort noch „Fehler oder Konflikt“ bzw. nur „Verdichtung möglich“. Nur Text, keine Änderung an der Bewertung.

## 0.7.2 – App und Integration 0.7.2
Release mit den Betas 0.7.2b1 bis 0.7.2b3; Einzelheiten in deren Abschnitten unten. **Beide aktualisieren und Home Assistant danach neu starten.** Die Integration selbst ändert sich nicht.
- **Englische Oberfläche überarbeitet:** Wortwahl an vielen Stellen überarbeitet, Begriffe in Beschriftungen und Hilfetexten vereinheitlicht; die letzten deutschen Reste (Tooltips, Kurzangaben wie „7d/2y“, Hilfesätze) sind übersetzt.
- **Regeltypen auf Englisch:** class, protection, unused, heavy writer, orphaned. Gespeichert, im Export und in YAML bleiben die Schlüssel unverändert.
- Keine Änderung an Funktionen, Optionen oder Entitäten; die deutsche Oberfläche bleibt unverändert.

## 0.7.2b3 (Beta) – Integration ebenfalls 0.7.2b3 (unverändert)
- **Englisch, Nachtrag (Punkt 451):** Kurzangaben der Vorhaltezeiten werden jetzt auch mitten in Regelanzeigen umgestellt („Orphaned: all – 7T/1W“ → „7d/1w“, „A 3T“ → „A 3d“); W und M nur in Angaben mit „/“, damit Watt- oder Millionenangaben unberührt bleiben. Die Kachel „Current“ zeigt „As of last analysis“ statt „Analysis as of“.

## 0.7.2b2 (Beta) – Integration ebenfalls 0.7.2b2 (unverändert)
- **Regeltypen auf Englisch (Punkt 450):** In der englischen Oberfläche heißen die Regeltypen jetzt class, protection, unused, heavy writer und orphaned (wie schon integration statt herkunft). Gespeichert, im Export und in YAML bleiben die Schlüssel `klasse`, `schutz`, `unbenutzt`, `vielschreiber`, `verwaist`; Fehlermeldungen zur YAML-Prüfung nennen weiter die Schlüssel.
- **Letzte deutsche Reste der englischen Oberfläche (Punkt 450):** Tooltips der Labels („… – click to filter“), „Platform:“ im Tooltip der Herkunft, Kurzangaben der Vorhaltezeiten in Regelanzeigen („7T/2J“ → „7d/2y“, auch bei zusammengefassten Regeln mit „+“), Wartungshinweise mit „7 Tage / Attribute 3 Tage“ und einige Hilfesätze direkt nach Code-Begriffen.
- Begriffe vereinheitlicht: Hilfetexte zitieren Knöpfe und Auswahlen jetzt genau so, wie sie heißen (u. a. „Abort after this batch“, „same as short-term“, „HA default“).
- Technisch: Das Prüfskript `tools/i18n_pruefen.py` erfasst jetzt auch Texte, die mit „. “ direkt nach einem Code-Begriff beginnen (vorher als Code übersprungen).

## 0.7.2b1 (Beta) – Integration ebenfalls 0.7.2b1 (unverändert)
- Englische Oberfläche: Wortwahl an vielen Stellen überarbeitet.

## 0.7.1 – App und Integration 0.7.1
Release mit den Betas 0.7.1b1 bis 0.7.1b41; Einzelheiten in deren Abschnitten unten. App und Integration tragen ab jetzt dieselbe Versionsnummer. **Beide aktualisieren und Home Assistant danach neu starten.** Die Integration 0.7.1 läuft auch mit der App 0.7.0, die App 0.7.1 auch mit der Integration 0.6.2; die neuen Felder des Statusberichts (`vergleich_monate`, `sprache`) brauchen aber beide.
- **Neu: Deutsch und Englisch.** Die App-Oberfläche folgt der Sprache im HA-Profil (Deutsch bleibt Deutsch, jede andere Sprache wird Englisch), Datum und Zahlen dem Format im Profil. Statusbericht und Mail folgen der Systemsprache von HA oder dem neuen Feld `sprache`. Die Integration (Aktionen, Einrichtung, Fehler- und Reparaturmeldungen) und die App-Konfiguration sind übersetzt. Deutsch bleiben das Log der App, die Einträge der Löschprotokolle und die Namen von Regeln und Vorschlägen.
- **Neu: Statusmail** im Karten-Layout mit Links in die App (Standard: interne URL von HA, externe nur über die Option `bericht_link_adresse`), Vergleich über Monate (`vergleich_monate` 1–24; die App hält 31 Tages- und 25 Monatsstände). Die Ampel ist nur noch rot, wenn das Regelwerk möglicherweise ungewollt Daten löschen lässt; alles andere ist gelb.
- **Neu: Warnung vor Löschgrenzen.** Ein Banner (gelb ab 60, rot ab 14 Tagen) meldet, bevor eine Regel oder HA:standard erstmals vorhandene Daten erreicht, mit Knopf „Betroffene Entitäten“; quittierbar. Auch im Statusbericht.
- **Neu:** Sparklines in der Kachelzeile Bestand; umbenannte Entitäten werden erkannt und lassen sich in Regeln ersetzen; tote Muster und Umbenennungen getrennt; Reiter „Statistik ohne Entität“ zeigt nur noch, was es in HA nicht mehr gibt, mit Löschknopf; leere Statistik-Einträge werden aufgeräumt; Filter „ohne Regel“ und „neu seit …“ in den Entitäten; Knopf NOTAD (n) holt quittierte Warnungen zum Vorlauf zurück.
- **Geändert:** Die tägliche Analyse läuft fest um 23:55. Ein Löschlauf aus HA (Knopf, Aktion, Automation) analysiert immer unmittelbar vorher neu. Regeln lassen sich während eines Löschlaufs nicht speichern.
- **Achtung – entfallene App-Optionen:** `analyse_uhrzeit` (jetzt fest 23:55, ein gespeicherter Wert wird beim Start entfernt), `sprache`, `purge_keep_days` (die App liest den Wert nur noch aus der `configuration.yaml`), `bericht_regelcheck_rot` und `bericht_abdeckung_gelb_pct`. Gespeicherte Werte stören nicht; der Supervisor überspringt sie mit einer Warnung im Log.
- **Achtung – Entity-IDs:** Neu angelegte Entitäten der Integration heißen fest `<domain>.rs_db_hygiene_<schlüssel>` (z. B. `sensor.rs_db_hygiene_status`). Bestehende Installationen behalten ihre IDs (z. B. `…_rs_db_hygiene_manager_…`); die Beispiele müssen dort angepasst werden.
- **Achtung – Beispiel-Automationen:** `docs/automation_statusmail.yaml` ist ersetzt durch drei Beispiel-YAMLs in `docs/` (Löschlauf 00:30, Repack sonntags 04:00, Statusbericht sonntags 05:30). Eigene Automationen auf Basis der alten Vorlage laufen weiter, sollten aber geprüft werden. `stichtag_setzen` bleibt ohne Wirkung.
- **Sicherheit:** zwei CodeQL-Befunde behoben (ReDoS in `i18n.js`, Tag-Filter im Prüfskript); Recorder-Schema 53 auch für HA 2026.12 freigegeben.

## 0.7.1b41 (Beta) – Integration ebenfalls 0.7.1b41 (unverändert)
- **Englische Oberfläche nachgebessert (Punkt 448):** Begriffe vereinheitlicht: „Zeilen“ (Datenbankzeilen) heißt jetzt „rows“ statt „lines“ (Linien in Diagrammen bleiben „line“), „Speicher“ „Size“/„Space freed“ statt „Memory“, „Platz“ „Space“ statt „Place“, „Art“ „Type“, „Treffer“ „Hits“, „Top“ statt „Great“, „nach Integration/DB-Tabelle“ „by integration/DB table“, „davon frei“ „of which free“. Zuwachs-Prognose: Monate der Zeitachse und „heute“ englisch, „Grau“ und „(ist sie)“ richtig übersetzt. Deutsch unverändert.

## 0.7.1b40 (Beta) – Integration ebenfalls 0.7.1b40 (übersetzt, neuer Parameter `sprache`)
- **Integration vollständig deutsch und englisch (Punkt 445):** Die Aktionen `purge` und `purge_states`, die Einrichtung und die Meldung „bereits eingerichtet“ waren in der englischen Fassung noch deutsch; „add-on“ heißt jetzt „app“. Fehlermeldungen der Aktionen erscheinen in der Sprache von Home Assistant (Übersetzungsschlüssel unter `exceptions`); Eingabefehler wie `vor_ts` in der Zukunft melden sich als Eingabefehler statt als allgemeiner Fehler. Die Reparaturmeldung „Löschen pausiert“ nennt den Grund jetzt in der Sprache von HA (drei Varianten: Datenbank geändert, HA zu alt, Freigabe-Datei ungültig) und verweist auf den Marketplace statt auf HACS.
- **Aktion `bericht_erstellen`, neuer Parameter `sprache` (Punkt 445):** z. B. `de`, `en` oder `en-GB`; ohne Angabe wie bisher die Systemsprache von HA. Die Auswahl für `details` und `sprache` ist übersetzt. `zeitraum_tage` hat im Aktionseditor keinen vorbelegten Wert mehr (Vorgabe 7 Tage gilt weiter); `zeitraum_tage` zusammen mit `vergleich_monate` meldet einen übersetzten Eingabefehler. `stichtag_setzen` ist als „ohne Wirkung seit 0.7.0“ beschriftet.
- **Hilfe aktualisiert (Punkt 446):** Integration über den Marketplace, Beispielzeit Löschlauf 00:30 wie in `docs/`, Repack-Beispiel ohne `keep_days` (wie die Vorlage), Verweis auf die Beispiel-Automationen; neue FAQ „Wie bekomme ich den Statusbericht per Mail?“ (Ampel, `zeitraum_tage`/`vergleich_monate`, 31 Tages- und 25 Monatsstände, Sprache, Links) und „Was bedeuten die Warnung zum Vorlauf und der Knopf NOTAD?“. Englisch: „Reiter“ hieß in der Hilfe-Tabelle „Rider“, jetzt „Tab“.
- **Englisch: Zahlen in Millionen (Punkt 447):** „10,77 Mio“ erschien auf Englisch als „10.77mo“ (z. B. Mitte des Sonnendiagramms, Zeile „States“ über dem Cockpit): Die Übersetzung lief über den eigenen Text ein zweites Mal und las „M“ als Monate. Bereits übersetzte Texte werden jetzt nicht noch einmal übersetzt; richtig ist „10.77M“. „0 MB“ steht auf Englisch mit Leerzeichen wie die übrigen Größen.
- **Schema-Freigabe:** HA 2026.12.0 geprüft, Recorder-Schema weiter 53 (`kompatibilitaet.json`, Notiz und Stand).

## 0.7.1b39 (Beta) – Integration ebenfalls 0.7.1b39 (neuer Parameter `vergleich_monate`)
- **Statusbericht, Abschnitt „Hinweis“ (Punkt 443):** Etwas Abstand zwischen der Erläuterung von Rot und Gelb und den Hinweisen zur Datenlage.
- **Statusbericht über Monate (Punkt 444):** Die App hält jetzt 31 Tagesstände (vorher 14) und zusätzlich den letzten Stand jedes der 25 vorangegangenen Monate. Die Aktion `rs_db_hygiene.bericht_erstellen` kennt den neuen Parameter `vergleich_monate` (1–24): Verglichen wird dann mit dem letzten Stand vor dem Monatsbeginn so viele Monate zurück, z. B. am 04.12. mit 3 der Stand vom 31.08.; der Zeitraum für Zuwachs, Schreibratensprünge und Läufe reicht vom 01.09. bis heute. Die Kopfzeile der Mail zeigt dann „Zeitraum 3 Monate (seit 01.09.2026)“. `vergleich_monate` und `zeitraum_tage` gehen nicht zusammen. Die Integration schickt `zeitraum_tage` nur noch, wenn er gesetzt ist; ohne Angabe gelten wie bisher 7 Tage.
  - Die Erkennung umbenannter Entitäten liest weiter nur die Tagesstände (jetzt bis 31 Tage zurück), nicht die Monatsstände.

## 0.7.1b38 (Beta) – Integration ebenfalls 0.7.1b38 (unverändert)
- **App-Konfiguration, Adresse für die Berichtslinks (Punkt 438):** Der Hinweistext sagt jetzt genauer, worauf es ankommt: Eine eingetragene externe Adresse steht im Klartext in jeder Mail und damit auch auf allen Mailservern, über die die Mail läuft.
- **Ampel: Rot nur bei möglichem Datenverlust (Punkt 439):** Rot heißt jetzt immer, dass das Regelwerk möglicherweise ungewollt Daten durch den Manager löschen lässt; alles andere ist Gelb (Pflegeaufforderung, kein drohender Datenverlust). Der Statusbericht erklärt die beiden Farben (Punkt 440).
  - Regelwerk-Check: Eine ganz oder teilweise unwirksame Regel ist nur noch rot, wenn die Regel, die stattdessen gilt, bei mindestens einer Entität einen Wert kürzer hält; sonst gelb. Die Beispieltabelle markiert diese Entitäten mit „▼ kürzer“. Die Stufen heißen jetzt „Datenverlust möglich“, „Pflege“ und „Hinweis“.
  - Umbenannte Entität, die eine Regel noch unter der alten ID nennt: rot, wenn die neue ID dadurch kürzer gehalten (oder nicht mehr geschützt) wird, sonst wie bisher gelb.
  - Löschlauf mit Fehler: gelb statt rot.
  - Die Option `bericht_regelcheck_rot` entfällt. Ein gespeicherter Wert stört nicht; der Supervisor überspringt ihn und schreibt nur eine Warnung ins Supervisor-Log.
- **Statusbericht, Abschnitt „Hinweis“ (Punkt 440):** Unter den Ampelgründen heißt der graue Abschnitt jetzt „Hinweis“ statt „Datenlage“. Er erklärt zuerst Rot (möglicher ungewollter Datenverlust, z. B. durch inkonsistentes Regelwerk) und Gelb (Pflegebedarf, kein Datenverlust zu erwarten), danach folgen wie bisher die Hinweise zur Datenlage. Ohne Marker, damit die Erklärung nicht wie ein Befund aussieht.
- **Abdeckung färbt die Ampel nicht mehr (Punkt 441):** Viele Entitäten nur unter HA:standard sind eine bewusste Entscheidung und kein Pflegefehler; droht dadurch Datenverlust, meldet das der Vorlauf. Der Anteil mit eigener Regel bleibt Kennzahl und Vergleichszeile im Bericht. Die Option `bericht_abdeckung_gelb_pct` entfällt; ein gespeicherter Wert stört nicht (der Supervisor überspringt ihn mit einer Warnung im Supervisor-Log).
- **Option `purge_keep_days` entfällt (Punkt 442):** Die App liest den Wert nur noch aus der configuration.yaml. Ein kleinerer eigener Wert hatte bisher nur bewirkt, dass die App Regeln zwischen beiden Werten nicht ausführte und Prognose und Vorlauf mit einer falschen Grenze rechneten; Home Assistant löschte deswegen nicht früher. Ein gespeicherter Wert wird ignoriert.
- **Option Schreibratensprung (Punkt 442):** Der Hinweistext sagt jetzt, dass ein Sprung die Ampel gelb färbt und Entitäten unter 100 Zeilen pro Tag nicht zählen.

## 0.7.1b37 (Beta) – Integration ebenfalls 0.7.1b37 (unverändert)
- **Knopf „NOTAD“ (Punkt 435):** Der Knopf für ausgeblendete Vorlauf-Warnungen (Punkt 433) heißt jetzt in allen Sprachen „NOTAD (n)“; der Tooltip erklärt die Abkürzung (Notice to Admin).
- **Statusmail, „Mit eigener Regel“ (Punkt 436):** Die Veränderung zeigt zuerst den Anteil, dann die Anzahl, z. B. „▼ −1,0 %-Pkt. (+18)“. Pfeil und Farbe richten sich beide nach dem Anteil; vorher zeigte der Pfeil nach oben, obwohl der Anteil fiel.
- **Statusmail, Zahlen und Prognosezeile (Punkt 437):** Auf Deutsch alle Zahlen mit Tausenderpunkt (z. B. 6.293.814, 1.329,6 MB). Die Zeile der Prognose heißt kurz „Prognose nach ≈ 5 Jahren“ und bricht nicht mehr um; der genaue Zeitraum in Tagen steht im Hinweis unter der Tabelle.

## 0.7.1b36 (Beta) – Integration ebenfalls 0.7.1b36 (unverändert)
- **Dialog „Regel erweitern“: Häkchen mit Beschriftung (Punkt 430):** Das Häkchen „alle Regeln mit Entitätenliste zeigen“ stand mittig allein in einer Zeile, sein Text getrennt darunter. Jetzt steht es links mit dem Text direkt daneben; ein Klick auf den Text schaltet es ebenfalls. Ein Tooltip erklärt, was das Häkchen ändert. Der Hinweis bei leerer Liste nennt das Häkchen mit seinem Namen. Texte deutsch und englisch.
- **Dialoge „Regel erweitern“ und „Aus Regel entfernen“: Spalten sortierbar (Punkte 431, 432):** Regel, Name, Typ und Treffer lassen sich per Klick auf die Überschrift sortieren, wie in den anderen Tabellen (Umschalt+Klick = weitere Sortierstufe). Ohne eigene Sortierung bleibt die bisherige Reihenfolge; die Sortierung merkt sich der Browser. Die gewählte Regel bleibt beim Umsortieren (und beim Umschalten des Häkchens) gewählt.
- **Knopf „Hinweise (n)“ (Punkt 433):** Sind Warnungen zum Vorlauf der Löschgrenzen mit „Verstanden“ quittiert, erscheint links neben „Analyse starten“ ein Knopf mit ihrer Anzahl. Der Tooltip nennt die ausgeblendeten Warnungen; ein Klick blendet alle wieder ein, danach zählen sie wieder in der Ampel des Statusberichts. Ohne Quittung ist der Knopf nicht da. Texte deutsch und englisch.
- **Statusmail einheitlicher (Punkt 434):** Hinter jedem verlinkten Unterpunkt steht jetzt ein kleiner Pfeil ↗ wie bisher nur im Regelcheck (Kennzahlen, Unterzeilen, Empfehlungen). Auch die Karten „Ampelstatus“ und „Was hat sich verändert?“ haben im Kopf „Im Browser öffnen ›“ (führt zum Start der App). In Outlook ist „Datenlage“ jetzt eingerückt und die Lücke neben den Markern weg.

## 0.7.1b35 (Beta) – Integration ebenfalls 0.7.1b35 (unverändert)
- **Löschlauf aus HA analysiert immer vorher neu (Punkt 427):** Jeder Lauf, den HA startet (Knopf, Dienst, Automation), startet zuerst eine Analyse und löscht danach nach diesem frischen Stand. Bisher geschah das nur, wenn die letzte Analyse älter als 6 Stunden war, `purge_keep_days` sich geändert hatte oder (mit Integration) die Analyse vom Vortag stammte. Der Nachtlauf hat schon bisher neu analysiert, betroffen waren Läufe aus HA tagsüber. Ein Lauf aus HA dauert dadurch um eine Analyse länger. Der Hilfetext ist angepasst (deutsch und englisch).
- **Keine Statistik-Löschung für Entitäten, die wieder da sind (Punkt 428):** Galt eine Entität bei der Analyse als verwaist und gibt es sie beim Lauf wieder (Registry oder aktueller Zustand), überspringt der Lauf jetzt auch ihre Aufträge für Langzeit, 5-Minuten-Statistik und Attribute. Bisher wurde das nur bei den States (Punkt 84) und beim Löschen samt `statistics_meta` (Punkt 407) geprüft, sodass für eine zurückgekehrte Entität noch die Verwaist-Regel greifen konnte. Ist die Prüfung nicht möglich, werden diese Aufträge ebenfalls übersprungen.
- **Regeln speichern während eines Löschlaufs gesperrt (Punkt 429):** Wie schon Zurücksetzen, Import und Wiederherstellen. Ein laufender Lauf arbeitet nach seinem Plan vom Start und hätte eine Änderung, etwa eine neue Schutz-Regel, nicht mehr berücksichtigt.

## 0.7.1b34 (Beta) – Integration ebenfalls 0.7.1b34 (unverändert)
- **Warnbanner HA:standard: Zahl im Warnzeitraum (Punkt 426):** Der Text nennt neben allen Entitäten ohne eigene Regel jetzt auch, wie viele davon in den nächsten 60 Tagen betroffen sind – das ist die Zahl, die der Knopf „Betroffene Entitäten“ in der Tabelle zeigt (bei Kurzzeit zählen Event-Typen mit, die die Tabelle nicht zeigt). Neues Feld `anzahl_fenster` in der Warnung. Texte deutsch und englisch.

## 0.7.1b33 (Beta) – Integration ebenfalls 0.7.1b33 (unverändert)
- **Statusmail: Karte „Läufe“ als Liste (Punkt 423):** Gesamt, ok, Fehler, Abgebrochen und Nächte ohne Lauf stehen untereinander, je eine Zeile wie in „Kennzahlen“, statt in einer Zeile. Eingefärbt ist nur der Wert und nur, wenn er größer als 0 ist: ok grün, Fehler rot, Abgebrochen und Nächte ohne Lauf gelb, Gesamt immer schwarz. Die Textfassung der Mail ändert sich nicht. Neue Texte deutsch und englisch.
- **Knopf „Betroffene Entitäten“ nur für den Warnzeitraum (Punkt 424):** Bei der Regel HA:standard zeigt die Tabelle jetzt nur noch Entitäten, deren erster Datensatz in den nächsten 60 Tagen die Löschgrenze erreicht. Entitäten, die erst seit Kurzem Daten schreiben, erscheinen nicht mehr. Das gilt für Kurzzeit und Langzeit; bei purge_keep_days war es schon so.
- **Sicherheit (CodeQL, Punkt 425):** Zwei reguläre Ausdrücke in `static/i18n.js` (Erkennung von ID-Listen) konnten bei ungünstiger Eingabe exponentiell lange laufen (js/redos); sie sind umgeschrieben und liefern dieselben Treffer. Das Prüfwerkzeug `tools/i18n_pruefen.py` erkennt Script-Blöcke jetzt auch in Großschreibung und mit Leerzeichen im End-Tag (py/bad-tag-filter).

## 0.7.1b32 (Beta) – Integration ebenfalls 0.7.1b32 (unverändert)
- **Statusbericht: tote Regelmuster nur noch gelb (Punkt 422):** Tote Regelmuster färben die Ampel jetzt gelb statt rot. Die Option `bericht_tote_muster_rot` behält ihren Namen (damit bestehende Einstellungen gültig bleiben), ist aber jetzt die Schwelle für Gelb.
- Schreibratensprünge („… schreiben mehr als n-mal so oft wie im Zeitraum davor“) waren schon immer gelb. In der Mail sahen sie rot aus, weil alle Marker die Farbe der Gesamtampel hatten. Jetzt hat jeder Grund den Marker seiner eigenen Stufe; dafür neues Feld `ampel_stufen` im Bericht.

## 0.7.1b31 (Beta) – Integration ebenfalls 0.7.1b31 (unverändert)
- **Knopf „Betroffene Entitäten“ im Warnbanner (Punkt 420):** Öffnet die Tabelle Entitäten mit dem passenden Filter, älteste Daten zuerst:
  - Regel HA:standard: alle Entitäten, deren Kurzzeit (bzw. Langzeit) aus HA:standard stammt, sortiert nach dem ersten Kurzzeit- bzw. Langzeit-Datensatz.
  - purge_keep_days: die Entitäten, deren erster Kurzzeit-Datensatz in den nächsten 60 Tagen die Grenze erreicht.
- Spalten, die der Filter braucht, werden eingeblendet; „Filter zurücksetzen“ hebt ihn wieder auf. Event-Typen erscheinen dort nicht (die Tabelle zeigt nur Entitäten). Neue Texte deutsch und englisch.
- **Statusmail: Ampel als Karte (Punkt 421):** Der Ampelstatus steht jetzt in einer Karte wie die Blöcke darunter – Kopfbalken „Ampelstatus: rot“ (nur das Statuswort eingefärbt), darunter die Gründe mit gleichem Einzug, die Hinweise zur Datenlage grau. Titel und Kopfzeile des Berichts stehen ohne Rahmen darüber. Die Textfassung der Mail ändert sich nicht.

## 0.7.1b30 (Beta) – Integration ebenfalls 0.7.1b30 (unverändert)
- **Warnung, bevor eine Löschgrenze alte Daten erreicht (Punkt 419):** Die App rechnet aus, in wie vielen Tagen eine Löschgrenze zum ersten Mal Daten trifft, die heute in der Datenbank liegen, und zeigt ab 60 Tagen ein gelbes, ab 14 Tagen ein rotes Banner. Zwei Grenzen werden geprüft:
  - `purge_keep_days` aus der `configuration.yaml`: HA löscht danach States, Events und 5-Minuten-Statistik – bei `auto_purge` jede Nacht um 04:12, ohne `auto_purge` bei jedem Aufruf von `recorder.purge` ohne `keep_days`, auch beim Repack. Maßgeblich ist der älteste Datensatz der ganzen Datenbank.
  - die Regel HA:standard, wenn sie aktiv ist: die App löscht danach. Maßgeblich sind nur die Entitäten und Event-Typen ohne eigene Regel (ohne geschützte); Kurzzeit und, falls gesetzt, Langzeit getrennt.
- Der Knopf „Verstanden“ blendet eine Warnung aus; ändert sich die Grenze, erscheint sie wieder. Ist eine Grenze erreicht, löscht HA bzw. die App laufend – das Banner bleibt dann bis zur Quittung stehen.
- **Statusbericht:** Nicht quittierte Warnungen färben die Ampel gelb bzw. rot und stehen unter den Gründen; neuer Block `vorlauf` im Bericht. Neue Texte deutsch und englisch.
- Grundlage ist der Stand der letzten Analyse. Die Integration ändert sich nicht, sie trägt nur die gemeinsame Versionsnummer.
- **Drei Beispiel-Automationen statt einer (Punkt 418):** `docs/example_automation_deletion_run.yaml` (Löschlauf täglich 00:30, wartet auf die Analyse von 23:55, bei „nichts zu tun“ ohne Meldung), `docs/example_automation_repack.yaml` (Repack sonntags 04:00, optional monatlich, danach neue Analyse) und `docs/example_automation_status_report.yaml` (Statusbericht sonntags 05:30 per `smtp.send_message`). Kommentare englisch und deutsch, Sprache der eigenen Meldungen über die Variable `sprache`; die Mail selbst folgt wie bisher der Systemsprache. Sie verwenden die festen IDs aus Punkt 417 mit Hinweis für ältere Installationen.
  - Ersetzt `docs/automation_statusmail.yaml` (Nachtlauf, Bericht und Alarm in einer Automation); der Alarm-Zweig entfällt in den Beispielen, die Sensoren `tote_muster` und `ampel` bleiben.
  - README: Abschnitte „Deletion run“, „Repack“ und „Status report“ verweisen auf die neuen Dateien statt eigene YAML-Blöcke zu zeigen.

## 0.7.1b29 (Beta) – Integration ebenfalls 0.7.1b29
- **Feste Entity-IDs (Punkt 417, Integration 0.7.1b29):** Alle Entitäten der Integration bekommen beim ersten Anlegen die feste ID `<domain>.rs_db_hygiene_<schlüssel>`, unabhängig von Systemsprache und Gerätename – z. B. `sensor.rs_db_hygiene_status`, `sensor.rs_db_hygiene_geplante_zeilen`, `binary_sensor.rs_db_hygiene_laeuft`, `button.rs_db_hygiene_loeschlauf_starten`. Bisher galt das nur für die Sensoren aus Punkt 376; die übrigen hießen bei Neuinstallationen seit 0.5.6 `…_rs_db_hygiene_manager_…` und je nach Sprache deutsch oder englisch, sodass die Beispiel-Automationen nicht passten.
  - Bestehende Entitäten behalten ihre IDs (HA nimmt eine vorgegebene ID nur für neue Einträge).
  - README, `docs/automation_statusmail.yaml` und die Hilfe der App nennen diese IDs und weisen darauf hin, dass ältere Installationen andere IDs haben können.
- App und Integration führen ab jetzt dieselbe Versionsnummer (Integration bisher 0.6.2); im Release beide 0.7.1.
- Die App ändert sich nur in der Hilfe (deutsch und englisch): Hinweis zu den Entity-IDs; Schritt 2 nennt statt der entfallenen Option „Uhrzeit der nächtlichen Analyse“ die feste Analyse um 23:55; Schritt 3a heißt die Integration „RS DB Hygiene Manager“.

## 0.7.1b28 (Beta)
- **Löschplan nach der Analyse um 23:55 (Punkt 416):** Plan, Probelauf und Löschvorschläge rechnen ab dem späteren von zwei Tagen: Tag der letzten Analyse oder heutiges Datum. Seit 0.7.1b18 läuft die tägliche Analyse um 23:55; beim Nachtlauf am Morgen stammt sie schon vom Vortag. Bisher galt dieser Vortag als „heute“. Der Plan lag deshalb einen Tag zurück und zeigte am ersten Morgen nach der Umstellung 0 geplante Zeilen, der Status „nichts zu tun“, und die Automation startete keinen Löschlauf.
  - Nach Mitternacht rechnen Plan und Status für HA ohne neue Analyse mit dem neuen Tag; Zeilen nach der Analyse fehlen in der Schätzung, der Lauf zählt vor jedem Paket genau nach.
  - Kurzzeit „keine“, die Untergrenze von 1 Tag und die Grenze lokale Mitternacht bleiben unverändert. Ein Lauf aus HA mit einer Analyse vom Vortag analysiert wie bisher vorher neu.
- Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b27 (Beta)
- **Umbenannte Entitäten zählen nirgends mehr als tote Muster (Punkt 414):** Statusbericht und Statusmail zählen unter „Tote Regelmuster“ nur noch Einträge ohne neue ID; nur sie machen die Ampel rot. Umbenannte Entitäten stehen allein unter „Verdacht auf Umbenennung“ (gelb). Erkannt werden sie jetzt überall gleich, über alle gespeicherten Tagesstände (bisher im Bericht nur über den Vergleichsstand). Der Sensor „Tote Muster“ und die Ampel der Integration übernehmen diese Zahlen; die Integration selbst ändert sich nicht und bleibt 0.6.2.
- **Regeltabelle, Spalte Empfehlung:** Der Chip „tote Muster“ je Regel zeigt nur noch wirklich tote Einträge. Neu ist der Chip „umbenannt (n)“ je Regel, auch bei passiven Regeln; ein Klick öffnet den Dialog „Umbenannte Entitäten“ nur für diese Regel. Der Spaltenfilter hat die Option „Umbenannte Entitäten“; mit ihr zählt die Summe der Spalte die umbenannten Einträge, passend zum Knopf „Umbenannte Entitäten (n)“ im Regelwerk-Check.
- **Titel des Statusberichts (Punkt 415):** Betreff jetzt „RS DB Hygiene Manager – Statusbericht 03.12.2026 (Ampelstatus: rot)“ statt „RS DB Hygiene – Statusbericht 03.12.2026: Ampel rot“; Überschrift der Mail „RS DB Hygiene Manager – Statusbericht“, Fußzeile „Erstellt von der App RS DB Hygiene Manager {Version}“. Im Bericht steht „Ampelstatus: rot“, in der HTML-Mail ist nur das Statuswort eingefärbt. Die Beispiel-Automation in `docs/automation_statusmail.yaml` ist angeglichen.
- Der Vergleich im Statusbericht kann bei „Tote Regelmuster“ einmalig einen Rückgang zeigen, weil ältere Tagesstände die umbenannten noch mitzählen. Fehlender englischer Text aus 0.7.1b26 nachgetragen.

## 0.7.1b26 (Beta)
- **Tote Muster und umbenannte Entitäten getrennt (Punkt 413):** Der Chip „Tote Muster“ im Regelwerk-Check und sein Dialog zeigen nur noch Einträge, deren Entität es in HA wirklich nicht mehr gibt (in der Registry gelöscht oder nirgends bekannt); dort lassen sie sich wie bisher entfernen, der Knopf „Ausgewählte ersetzen“ entfällt dort.
- **Neuer Chip „Umbenannte Entitäten“:** Er erscheint, sobald Regeln Entitäten noch unter einer alten ID nennen, die laut den gespeicherten Tagesständen in HA umbenannt wurde, und zeigt deren Anzahl. Klick öffnet den Dialog „Umbenannte Entitäten“: je Regel alte ID → neue ID, Häkchen leer, Sammelhaken im Tabellenkopf, „Ausgewählte ersetzen“ (wie Punkt 410, Sicherung `umbenannt_ersetzt`) und „Ausgewählte entfernen“. Beide Dialoge verweisen aufeinander. Der Link „Verdacht auf Umbenennung“ der Statusmail öffnet diesen Dialog.
- Statusbericht, Ampel und der Sensor „Tote Muster“ zählen unverändert alle toten Einträge einschließlich der umbenannten. Neue Texte deutsch und englisch. Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b25 (Beta)
- **Veraltete Option `analyse_uhrzeit` wird beim Start entfernt (Punkt 412):** Wer die Option früher gespeichert hatte, bekam seit 0.7.1b18 im Protokoll des Supervisors bei jedem Zugriff der App die Warnung „Option 'analyse_uhrzeit' does not exist in the schema“, während eines Laufs etwa alle 5 Sekunden. Die App entfernt die Option jetzt einmal beim Start aus ihrer gespeicherten Konfiguration; alle übrigen Werte bleiben unverändert. Das wirkt wie einmal „Speichern“ in der App-Konfiguration. Klappt das nicht, steht ein Hinweis im App-Protokoll, und einmal Speichern behebt es wie bisher.
- Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b24 (Beta)
- **Dialog „Tote Muster“: nichts mehr vorgewählt (Punkt 411):** Die Häkchen je Zeile sind beim Öffnen leer, damit ein Klick auf „Ausgewählte ersetzen“ oder „Ausgewählte entfernen“ nicht versehentlich alle Einträge trifft. Der Sammelhaken für alle ein/aus sitzt jetzt im Tabellenkopf über der Häkchenspalte und zeigt auch eine Teilauswahl an.
- Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b23 (Beta)
- **Umbenannte Entitäten in Regeln ersetzen (Punkt 410):** Im Dialog „Tote Muster“ (auch über den Link „Verdacht auf Umbenennung“) gibt es den Knopf „Ausgewählte ersetzen“. Er ersetzt bei den gewählten Einträgen die alte ID in der Regel durch die heutige; steht die neue ID schon in der Regel, entfällt nur der alte Eintrag. Einträge ohne neue ID werden übersprungen. Der Dialog bleibt offen, lädt neu und zeigt das Ergebnis.
- Vorher sichert die App die Regeln (Regeln verwalten … › Sicherungen, Grund `umbenannt_ersetzt`). An HA und der Datenbank ändert sich nichts. Neuer Endpunkt `POST api/regeln/tote/ersetzen`; Befund und Umbenennungen werden dort frisch berechnet.
- Neue Texte deutsch und englisch. Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b22 (Beta)
- **„Verdacht auf Umbenennung“ im Statusbericht verlinkt (Punkt 409):** Die Zeile führt jetzt in den Reiter Regeln und öffnet den Dialog „Tote Muster“ nur mit den Einträgen, deren Entität in HA umbenannt wurde. Darunter stehen die Regeln mit toten Mustern.
- **Tote Muster zeigen Umbenennungen:** Steht eine Entität, die eine Regel noch unter ihrer alten ID nennt, heute unter anderer ID in HA, heißt der Befund „in HA umbenannt“ samt neuer ID (bisher meist „nirgends mehr bekannt“). Erkannt wird das über die Registry-Einträge der gespeicherten Tagesstände (bis 14 Tage zurück); ältere Umbenennungen bleiben beim bisherigen Befund. Entfernen funktioniert wie bisher; die neue ID nimmt man selbst in die Regel auf.
- Neue Texte deutsch und englisch. Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b21 (Beta)
- **Reiter „Statistik ohne Entität“ lädt nach Löschlauf und Analyse neu (Punkt 408):** Bisher lud der Reiter nur beim Klick auf den Reitertitel; nach „Ausgewählte löschen“ und einer Analyse standen die gelöschten Einträge deshalb weiter in der Liste, obwohl sie in der Datenbank schon weg waren. Jetzt lädt der Reiter wie die übrigen nach jedem Lauf und jeder Analyse neu, wenn er offen ist.
- Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b20 (Beta)
- **Statistik ohne Entität: nur noch, was es in HA nicht mehr gibt (Punkt 407):** Entitäten, die noch in HA stehen (Registry oder Zustand), aber nur noch Langzeitstatistik haben, stehen jetzt in der Entitätentabelle (z. B. deaktivierte Entitäten). Im Reiter „Statistik ohne Entität“ bleiben nur Statistiken, deren Entität in HA nicht mehr vorkommt. Registry-Einträge ganz ohne Daten in der DB erscheinen weiter nirgends.
- **Neue Statusnamen:** „verwaist“ heißt in der Anzeige jetzt „nicht mehr in HA“, „verwaist (gelöscht)“ heißt „gelöscht“; der Filter „nicht in HA (alle)“ fasst beide zusammen. Statusbericht und Mail sprechen von „Entitäten nicht in HA“. Interne Schlüssel, Regeltyp „verwaist“ und die Kachel bleiben unverändert.
- **Löschknopf im Reiter „Statistik ohne Entität“:** Ausgewählte Statistiken werden samt Eintrag in `statistics_meta` gelöscht (Langzeit und 5-Min). Vor dem Start prüft die App live, ob die Entität inzwischen wieder in HA ist. Quellen des Energie-Dashboards und von Helfern sind gesperrt (🔒); Zähler (Statistik mit Summe) brauchen eine zweite Bestätigung. Hauptschalter, Backup und Integration wie bei jedem Löschlauf; der Lauf steht im Löschprotokoll.
- **Leere Statistik-Einträge werden aufgeräumt:** Am Ende jedes vollständigen Löschlaufs mit Stufe B entfernt die App Einträge in `statistics_meta` ohne Langzeit- und 5-Min-Zeilen, wenn die Entität nicht mehr in HA ist. Auch hier gelten die Sperre für Energie und Helfer und die Live-Prüfung. Ist der Energie-/Helfer-Abgleich nicht möglich, wird kein Meta-Eintrag gelöscht.
- **Entitäten, die nicht mehr schreiben, aber noch in HA sind**, zählen in der Prognose wie bisher die Verwaisten (kein Zuwachs), sobald ihre letzte Langzeitzeile älter als zwei Tage ist.
- **Einmalige Sprünge nach dem Update:** Die Zahl im Reiter „Statistik ohne Entität“ sinkt deutlich. Die Entitätentabelle wird größer; der Vergleich „neu seit …“ im Statusbericht zeigt diese Entitäten einmalig als neu. Deaktivierte Entitäten mit Langzeitstatistik fallen jetzt unter passende Muster-Regeln und werden danach gekürzt.
- Neue Texte deutsch und englisch. Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b19 (Beta)
- **Filter „ohne Regel“ in den Entitäten war immer leer (Punkt 406):** Seit der HA-Standard eine echte Regel ist (Muster `*`), hatte jede Entität eine Regel; „ohne Regel“ zeigte deshalb 0 Treffer und „mit Regel“ alle. Jetzt gilt dieselbe Definition wie im Statusbericht: maßgeblich ist die Kurzzeit, der HA-Standard zählt nicht als eigene Regel. Die Auswahl heißt „mit eigener Regel“ bzw. „ohne eigene Regel“.
- **Neuer Filter „neu seit …“ in den Entitäten (Punkt 406):** zeigt nur Entitäten, die im Tagesstand des gewählten Tages noch nicht aktiv waren. Zur Auswahl stehen die vorhandenen Tagesstände; neuer Parameter `neu_seit=JJJJ-MM-TT` an `api/entitaeten`, die Antwort nennt die Tage unter `staende`.
- **Links der Statusmail treffen die Zahlen (Punkt 406):** „Nur Standard“ öffnet die aktiven Entitäten ohne eigene Regel; „davon ohne Regel“ unter „Neu seit …“ öffnet zusätzlich gefiltert auf „neu seit“ dem Tag des Vergleichsstands. Die Statusspalte wird dafür eingeblendet. Ältere Mails öffnen weiter die aktiven Entitäten ohne eigene Regel.
- Neue Texte deutsch und englisch. Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b18 (Beta)
- **Tägliche Analyse fest um 23:55 (zu Punkt 405):** Die automatische Analyse (mit Attribut-Analyse) läuft jetzt immer um 23:55 statt um 00:05. So zeigt jeder Punkt der Sparklines den Stand kurz vor Mitternacht, also das Ende des Tages. Der Tagesstand zählt für den Tag, an dem die Analyse gestartet ist, auch wenn sie erst nach Mitternacht fertig wird.
  - Die App-Option `analyse_uhrzeit` entfällt. Ein früher gespeicherter Wert wird nicht mehr verwendet; der Supervisor meldet ihn bis zum nächsten Speichern der Konfiguration im Protokoll als unbekannte Option.
  - Handanalysen am Tag überschreibt die Analyse um 23:55; eine Handanalyse nach 23:55 ersetzt sie für diesen Tag.
- Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b17 (Beta)
- **Sparklines nur aus abgeschlossenen Tagen (zu Punkt 405):** Die Linie zeigt die letzten 30 Tage bis gestern; der laufende Tag zählt nie mit, auch wenn heute schon eine Analyse gelaufen ist. Liegt der letzte Tagesstand länger zurück, bleiben die jüngsten Tage als Lücke stehen, statt dass sich das Fenster verschiebt.
  - Der Wert je Tag ist jetzt der Platz der Tabelle samt Indizes aus dem Tagesstand dieses Tages (Events mit event_data, wie die Kachel). Bisher wurden alle Tage mit den heutigen Bytes je Zeile hochgerechnet und der letzte Punkt durch den Kachelwert ersetzt; beides entfällt. Die Linie endet deshalb nicht mehr genau beim Kachelwert.
  - Ein Tagesstand ist der letzte Analyselauf des Tages, nicht der Stand um 24:00 Uhr.
- **Sparklines dezenter:** graue Linie ohne Fläche darunter, statt in der Zeilenfarbe.
- Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b16 (Beta)
- **Sparklines in den Kacheln der Zeile Bestand (Punkt 405):** Daten gesamt, States, 5-Min, Attribute, Langzeit und Events zeigen unter Wert und Zeilenzahl den Verlauf der letzten 30 Tage als kleine Linie. Quelle ist der Tagesstand der Tabellen, den jede Analyse ohnehin anlegt (wie im Cockpit), nicht der Recorder; es entstehen keine neuen Sensoren oder Attribute.
  - Der Wert je Tag ist wie in der Kachel der Speicherbedarf (Zeilen des Tages × heutige Bytes je Zeile); der letzte Punkt ist der Kachelwert. Tage ohne Analyse bleiben Lücken. (In b17 geändert.)
  - Maus über der Linie: Wert des Tages, Minimum und Maximum mit Datum, Zahl der Tagesstände.
  - Unter 5 Tagesständen steht ein Hinweis statt der Linie. Auf schmalen Fenstern (unter 600 px) entfallen die Sparklines.
  - Verwaist, Löschmenge sofort und Prognose bleiben ohne Sparkline: Sie hängen von Regeln, „passive Regeln mitrechnen“ und dem Prognosezeitraum ab.
  - Neuer Endpunkt `api/struktur/verlauf?tage=30` (1–400). Neue Texte deutsch und englisch.
- Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b15 (Beta)
- **Links der Statusmail auch bei interner URL „Automatisch“ (Punkt 404):** Ist in den Netzwerkeinstellungen von HA keine interne URL gespeichert (Voreinstellung „Automatisch“), baut die App die Adresse aus der IP des Hosts und dem Port von HA (Supervisor, beim Start gelesen), z. B. http://192.168.1.5:8123. Die Option `bericht_link_adresse` und eine gespeicherte interne URL haben weiter Vorrang. Beschreibung der Option angepasst.

## 0.7.1b14 (Beta)
- **Einzellinks der Mail springen genauer (Punkt 403):** Ein Link in einer Zeile bleibt nur, wenn er genauer ist als „Im Browser öffnen ›“ der Karte.
  - Regelcheck: jede Stufe öffnet die Regeln, gefiltert auf genau diesen Befund (rot, gelb, grau, tote Muster); „tot“ öffnet zusätzlich die Liste der toten Muster. Stufen ohne Befund haben keinen Link mehr.
  - Empfehlungen: jede Zeile öffnet die Empfehlungen, gefiltert auf ihre Art (z. B. Gruppe, Entität).
  - Kennzahlen: „Tote Regelmuster“ → Regeln mit toten Mustern, „Regeln ohne Treffer“ → aktive Regeln mit 0 Treffern, „Aktive Regeln“ → aktive Regeln. „Aktive Entitäten“ hat keinen eigenen Link mehr (gleiches Ziel wie die Karte).
  - Ältere Mails bleiben gültig: ein unbekannter Filter öffnet nur den Reiter.

## 0.7.1b13 (Beta)
- **Mail im Karten-Layout (Punkt 401):** Die ganze Mail hat eine feste Breite von 680 px (Outlook ignoriert `max-width`, deshalb lief der Kopfbalken bisher über die ganze Fensterbreite). Jeder Themenblock ist eine Karte mit Rahmen und Kopfbalken, zwischen den Karten steht Abstand. Klare Hierarchie: Titel, Karte, Gruppe (Abdeckung, Drift, Wirkung fett in Zeilengröße statt klein und grau), Zeile; Unterzeilen einheitlich eingerückt mit „└“.
  - Abdeckung, Drift und Wirkung stehen nur noch einmal in der Mail: in einer Tabelle Vorher / Heute / Veränderung (ohne Vergleichsstand nur mit dem heutigen Wert). Werte ohne Vergleich (z. B. erwarteter Zuwachs) stehen in derselben Tabelle.
  - Ampel-Gründe und Hinweise zur Datenlage getrennt: die Datenlage steht grau darunter (neues Feld `datenlage` im Bericht). Regelcheck-Stufen ohne Befund grau, Läufe in einer Zeile.
  - Für Outlook: keine Listen mehr, feste Zeilenhöhe, Schrift in jeder Zelle. Betreff und Textfassung bleiben unverändert.
- **Links aus der Mail in die App (Punkt 402):** Kennzahlen, Empfehlungen, Regelcheck-Stufen und „Im Browser öffnen“ in den Kartentiteln führen direkt in den passenden Reiter, z. B. „Tote Regelmuster“ → Regeln, „Verwaiste Entitäten“ → Entitäten mit Filter verwaist, „Nur Standard“ → Entitäten ohne Regel, Läufe → Löschprotokolle. Die Adresse ist die interne URL aus den Netzwerkeinstellungen von HA, bewusst nicht die externe (die Mail läuft über fremde Mailserver); die neue Option `bericht_link_adresse` überschreibt sie. Ohne Adresse enthält die Mail keine Links.
  - Die App liest dazu `?reiter=…&filter=…` aus der Adresse des HA-Fensters (HA reicht sie nicht in die App weiter). Nur bekannte Reiter und Filter wirken.
- Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b12 (Beta)
- **Statusbericht und Mail auf Englisch (Punkt 400):** Bericht und Mail folgen der Systemsprache von Home Assistant (Einstellungen → System → Allgemein): Deutsch bei `de`, sonst Englisch. Der Endpunkt `/bericht` der App nimmt zusätzlich den Parameter `sprache` an (z. B. `en`, `de`); die Aktion `rs_db_hygiene.bericht_erstellen` reicht ihn erst mit dem nächsten Release der Integration durch. Übersetzt sind Betreff, Text- und HTML-Fassung sowie die Texte im Bericht selbst (Ampel-Gründe, Kurzfazit, Hinweise, Empfehlungen, Kennzahlen). Englisch: Datum „Dec 1, 2026“, Zahlen „1,234.5“. Die deutsche Fassung bleibt im Wortlaut unverändert.
  - Eigenes Wörterbuch `app/bericht_en.json` (nicht in der Oberfläche geladen). Die Action „Check translations“ prüft jetzt auch die Statusmail: jeder Text hat einen Eintrag, kein Eintrag ist übrig, kein Text steht außerhalb der Übersetzung.
- **Neues Layout der Mail:** Themenblöcke mit dezenter Kopfzeile voneinander getrennt, Tabellen nur so breit wie ihr Inhalt (die Vergleichstabelle zieht sich nicht mehr über die ganze Breite), Zeilen im Zebramuster, feine Linien; Läufe und Empfehlungen jetzt ebenfalls als Tabelle. Alles mit Inline-Stilen, auch für Outlook.
- Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b11 (Beta)
- **Englische Ansicht, Befunde vom Hauptsystem mit Profil English (US) (Punkte 393/394):**
  - Vorhaltezeiten in Wochen und Monaten englisch („1 week“, „3 months“) in Filtern, Zellen und Tooltips; Spaltenkopf „Ø Größe“ jetzt „Avg. size“.
  - Filter-Platzhalter „>0,1 (MB)“ im Zahlenformat des Profils (>0.1 bei Englisch).
  - Tooltips der Chips in der Entitätsspalte (Schutz 🔒, Hinweise !) und „Zeilen/Tag“ bei Vielschreiber-Regeln übersetzt; die Entity-IDs selbst bleiben unverändert.
  - Löschprotokoll und Monatssumme: Tooltips (Dauer, Überhang) und Leertexte englisch; Regelnamen und Meldungen werden dort nicht doppelt übersetzt.
  - Regelcheck: Hinweis „… Entity-IDs gibt es in HA nicht mehr: …“ auch bei gekürzten langen Listen englisch.
  - Notizen der Regeln (z. B. aus Empfehlungen) werden nicht mehr teilweise übersetzt; sie sind gespeicherter Text und bleiben, wie sie sind.
  - Kleinkram: „weitere“/„ohne“ im Cockpit, Reiter „Events“ groß geschrieben.
- Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b10 (Beta)
- **Englische Ansicht, Löschprotokoll (Punkt 393):**
  - Spalte „Meldung“ der Löschläufe englisch (z. B. „Backup takes longer than 2 h – run ended“); gespeichert bleibt der deutsche Text, fremde Fehlertexte (z. B. aus SQLite) bleiben unverändert.
  - Monat in der Monatssumme im Datumsformat des HA-Profils (z. B. 11/2026), auch in der Filterauswahl; die deutsche Ansicht zeigt wie bisher 11.2026.
  - „Rest im nächsten Lauf“ jetzt „Remainder in the next run“.
  - Das Add-on-Log bleibt deutsch, ebenso die zitierte Logzeile im Hilfetext (Entscheidung 02.12.).
- Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b9 (Beta)
- **Beschreibung der App auf Englisch (Punkt 398):** Der Text unter Einstellungen → Apps erscheint jetzt englisch. HA kann diese Beschreibung nicht je Sprache übersetzen (translations/ gilt nur für Optionen und Ports), deshalb steht sie für alle Sprachen auf Englisch.
- **Englische Ansicht, weitere Befunde (Punkt 394):**
  - Lauf-Detail: Überschrift zeigt den Status englisch („Deletion run … – finished“), Vorhaltedauer „K all“ statt „K alle“, ebenso die Vorhaltezeit im Reiter Löschen.
  - Löschprotokoll: Umfang, Auslöser und Ergebnis in Tabelle und Filtern englisch („all active rules“, „manual“/„automatic“, „finished“/„cancelled“/„interrupted“); gespeicherte Werte und Filter bleiben deutsch. Die Spalte Meldung bleibt deutsch (Punkt 393).
  - Filter Kurzzeit: „gesetzt“ → „set“ (Regeln), Gruppen „aus Regel“/„Wert“ → „from rule“/„Value“ (Entitäten; der Übersetzer liest jetzt auch das Attribut label).
- Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b8 (Beta)
- **App-Konfiguration auf Englisch (Punkt 392):** Namen und Beschreibungen der Optionen unter Einstellungen → Apps → RS DB Hygiene Manager → Konfiguration erscheinen bei englischem HA-Profil auf Englisch (translations/en.yaml war bisher eine deutsche Kopie). Die englische Oberfläche und die README nennen die Schalter jetzt mit ihren englischen Namen „Deletion enabled“ und „Automation enabled“. Das Prüfskript (Action „Check translations“) prüft zusätzlich, dass jede Option in de.yaml und en.yaml Name und Beschreibung hat und en.yaml nicht deutsch ist.
- **Englische Ansicht (Punkt 394):** Im Kasten Regelwerk-Check stand „5 Verdichtung“ – die Stufen heißen jetzt „Consolidation“, „Error or conflict“ und „Note“. Dezimalzahlen, die bisher fest mit Komma geschrieben wurden (Rechendauer des Checks, Jahre, „2,5-Fache“), folgen jetzt dem Zahlenformat des Profils.
- Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b7 (Beta)
- **Englische Ansicht, Befunde der Gesamtprüfung (Punkt 394):**
  - Platzhalter der GB-Filter zeigt das Dezimalzeichen des Profils („>0.5“ statt „>0,5“).
  - „2 von 5“ (z. B. im Dialog „Regel aus Auswahl“) jetzt „2 of 5“.
  - Bei HA-Sprachen außer Deutsch und Englisch (Oberfläche englisch) gelten für Datum und Zahlen britische Standards (Tag vor Monat, 24 h, englische Monatsnamen) statt der Formate der fremden Sprache; Datums-, Zeit- und Zahlenformat des Profils gelten weiter.
- Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b6 (Beta)
- **Englische Ansicht, Restbefunde vom Test mit echten Daten (Punkt 394):**
  - „Nach den aktiven Regeln gibt es nichts zu löschen.“ im Reiter Löschen jetzt vollständig englisch (vorher halb übersetzt).
  - Auswahlkästchen bei sehr langen Entity-IDs (über 80 Zeichen) werden jetzt auch übersetzt; Vorlesetext jetzt „Entität … auswählen“ statt nur „… auswählen“.
  - Regeltyp-Auswahl einheitlich: Gedankenstrich statt Bindestrich, „rows per day“ statt „lines per day“.
- **Datum, Uhrzeit und Zahlen wie im HA-Profil (Punkt 395):** Die App übernimmt Sprache, Datumsformat (Sprache, System, TMJ, MTJ, JMT), Zeitformat (12/24 h) und Zahlenformat aus dem eigenen HA-Profil. Mit Sprache „English“ erscheint ein Datum also wie in HA als 12/1/2026, 8:22 PM, mit „English (GB)“ als 01/12/2026, 20:22. Daten aus dem Python-Teil („am 30.11.26“) werden in der englischen Ansicht ebenso umgestellt. Die deutsche Ansicht bleibt bei Standardeinstellungen unverändert.
- **Filter und restliche Profiloptionen (Punkt 396):**
  - Datumsfilter nehmen das Datum im Format des HA-Profils an (z. B. <9/1/2026 bei „English“), außerdem immer ISO (2026-09-01) und wie bisher 1.9.2026. Der Kalender schreibt das Datum im Profilformat ins Filterfeld; Beispiele und Platzhalter zeigen es ebenso.
  - Zahlenfilter nehmen Dezimalpunkt oder Dezimalkomma wie im Profil an (>0.5 bzw. >0,5, >1,000 bzw. >1.000). Auch in der deutschen Ansicht wird „0.5“ jetzt als 0,5 gelesen (bisher als 5).
  - Zahlenformat „Keine“ (ohne Tausendertrennzeichen) und Zeitzone „Server“ (Zeitpunkte in der Zeitzone von HA) aus dem Profil werden berücksichtigt.
  - Kleinere Übersetzungsfehler: „e.g. B.“ → „e.g.“, „(solid)“ → „(fixed)“.
- Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b5 (Beta)
- **Englische Ansicht nachgebessert (Punkt 394, Befunde aus dem Test mit echten Daten):**
  - Neue Regel: vorbelegter Name und Notiz erscheinen in der Sprache der Oberfläche (gespeichert wird, was im Feld steht). Das Dauer-Suffix „– 14T/∞“ bleibt unverändert, weil die App es beim Speichern daran wiedererkennt.
  - Regeltypen werden in der englischen Ansicht überall mit ihrem Anzeigenamen gezeigt (protection, class, unused, heavy writer, orphaned, integration) statt mit dem internen Schlüssel – in Tabellen, Rangangaben, Filtern und Hilfetexten. Gespeichert wird weiter der Schlüssel; Prüfmeldungen zur Regeldatei nennen ihn weiterhin.
  - Einheitlich „heavy writer“ statt teils „prolific writer“.
  - Lange Listen von Entity-IDs oder Mustern in einer Meldung verhindern die Übersetzung des Satzes nicht mehr („66 entity IDs can be written as 18 patterns: …“).
  - Weitere fehlende Texte ergänzt („Events without their own rule“, Vorrang-Hinweis im Regel-Dialog).
- Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b4 (Beta)
- **Englisch auch für Meldungen aus dem Python-Teil (Punkt 394):** Vorschläge und Tooltips im Reiter Empfehlungen, Hinweise des Regelwerk-Checks, Herkunftsangaben, Prüf- und Fehlermeldungen beim Speichern von Regeln und Meldungen im Reiter Löschen erscheinen in der englischen Ansicht auf Englisch. Der Python-Code bleibt deutsch und unverändert; übersetzt wird wie bisher nur die Anzeige im Browser. Log, Löschprotokolle und Statusmail bleiben deutsch.
- **Zahlen in der englischen Ansicht:** Zahlen, die der Python-Teil deutsch formatiert („1.016 Entitäten“, „2,5 MB“), erscheinen auf Englisch („1,016 entities“, „2.5 MB“). Datum und Versionsnummern bleiben unverändert.
- Weitere Lücken der englischen Ansicht geschlossen: gekürzte Gruppennamen in den Diagrammen („weitere Gerä…“), „am 30/11/26“ beim Erstauftreten, verschachtelte Dauerangaben („7,300 days (20 years)“), Kurzangaben wie „global/1J“, Fehlübersetzung „Lumpensammler“ (jetzt „catch-all“).
- Korrektur auch für Deutsch: Der Vielschreiber-Grund lautete „Ø 7 volle Tage. ≈ alle 18 s“ (Punkt statt Komma) – jetzt „Ø 7 volle Tage, ≈ alle 18 s“.
- Technisch: Das Prüfskript `tools/i18n_pruefen.py` liest zusätzlich die Python-Module der App (ohne Log-Aufrufe, SQL und Statusmail) und meldet fehlende Übersetzungen auch dort. Drei Erkennungslücken behoben (Texte mit Semikolon, mit „:“ am Ende oder am Anfang wurden übersehen).
- Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b3 (Beta)
- **Sprache folgt Home Assistant (Punkt 391):** Die App-Oberfläche nimmt die Sprache, die im HA-Profil eingestellt ist (Deutsch bleibt Deutsch, jede andere Sprache wird Englisch). Wechselt die Sprache im Profil, lädt die App-Seite neu. Der Knopf DE/EN und die App-Option `sprache` aus 0.7.1b2 entfallen; steht `sprache` noch in der Konfiguration, ignoriert der Supervisor sie mit einer Warnung im Log. Ohne HA-Rahmen (direkter Aufruf) gilt die Sprache von HA, sonst die des Browsers.
- **Englisch vollständiger:** In 0.7.1b2 blieben Texte deutsch oder halb übersetzt, in die die App Werte einsetzt (z. B. „5 Entitäten getroffen“, „Typ automatisch: … – von Hand wählbar“, Kachel-Tooltips), Zählwörter („4 Einträge“), Texte direkt nach Auswahlfeldern und Häkchen („aktiv (sonst passiv)“, „Dauer …“) und die Kürzel der Dauer-Knöpfe („7 T“). Rund 600 Texte sind neu übersetzt; einige grobe Fehlübersetzungen sind korrigiert (u. a. „Karenz“ = grace period).
- Die Namen der mitgelieferten Startregeln (z. B. „Geräte-Diagnose“) erscheinen auf Englisch übersetzt; gespeichert bleibt der Name unverändert, eigene Regelnamen werden nicht übersetzt.
- Bewusst deutsch bleiben vorerst die Namen der App-Optionen („Löschen freigegeben“, bis die Optionstexte der App-Konfiguration übersetzt sind), zitierte Logzeilen (bis die App-Protokolle übersetzt sind), die Einträge der Löschprotokolle, das Log der App und die Statusmail.
- Technisch: Das Prüfskript `tools/i18n_pruefen.py` setzt Texte mit eingesetzten Werten jetzt als Ganzes zusammen (Platzhalter `{x}`) und erkennt damit diese Lücken in der GitHub-Prüfung.
- Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b2 (Beta)
- **Oberfläche auf Englisch (Punkt 390):** Oben neben „Analyse starten“ wählt der Knopf DE/EN die Sprache der App-Oberfläche (im Browser gemerkt). Ohne Wahl gilt die neue App-Option `sprache`: `auto` (Vorgabe) folgt der Sprache von Home Assistant (Deutsch bleibt Deutsch, jede andere Sprache wird Englisch), `de` oder `en` legen sie fest. Bei Englisch auch Zahlen und Datum im englischen Format.
- Übersetzt werden Beschriftungen, Hilfetexte, Tooltips und Dialoge. Vorerst deutsch bleiben die Einträge der Löschprotokolle, das Log der App, die Statusmail, Namen von Regeln und Meldungen, die die App selbst zusammensetzt.
- Bei Deutsch ändert sich an der Oberfläche nichts.
- Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.1b1 (Beta)
- **Nur Aufräumen im Code, keine neue Funktion:** Rechnung, Zahlen, Oberfläche und Mail bleiben gleich (Vorher-nachher-Vergleich aller lesenden Schnittstellen auf einer Test-Datenbank).
- Die Bytes je Zeile, mit denen Prognose, Löschmenge, Empfehlungen, Verursacher und Statusbericht rechnen, stehen jetzt in einem eigenen Modul `bytewerte.py` statt in `probelauf.py`.
- Module rufen keine internen Hilfsfunktionen (`_…`) anderer Module mehr auf; die 14 betroffenen Funktionen haben öffentliche Namen bekommen.
- **Beispiel-Automation (Punkt 389):** `docs/automation_statusmail.yaml` startet nicht mehr jede Nacht nach dem Purge eine Analyse und Attribut-Analyse; das macht die App selbst (Zeitplan `analyse_uhrzeit` und nach jedem Löschlauf). Die doppelte Anfrage konnte mit „Es läuft bereits ein Job“ abgelehnt werden und den Nachtlauf-Zweig abbrechen. Nur sonntags nach dem Repack startet die Automation noch eine Analyse (neue Dateigröße für den Statusbericht), mit Wartezeit und `continue_on_error`. Wer eine eigene Automation nach der alten Vorlage nutzt, kann die tägliche Analyse dort ebenso entfernen.
- Die Integration ändert sich nicht und bleibt 0.6.2

## 0.7.0
Release mit den Betas seit 0.6.2 (0.6.3b1 bis 0.6.3b6); Einzelheiten in deren Abschnitten unten. Die Integration ändert sich nicht und bleibt 0.6.2; ein Update der Integration und ein HA-Neustart sind nicht nötig.
- **Neu:** Die App läuft auch auf 64-Bit-ARM (`aarch64`): Raspberry Pi 4/5 mit 64-Bit-HA-OS, Home Assistant Green/Yellow, Macs mit Apple Silicon (HA OS in einer VM). Hinweise zu kleinen Geräten im README (Abschnitt Hardware). 32-Bit-Systeme bleiben ausgeschlossen.
- **Neu:** Statusbericht mit Abschnitt „Veränderung zum Vergleichsstand“ (Kurzfazit und Tabelle) und als fertige Mail aus der App (`mail.betreff`, `mail.text`, `mail.html`); der Vergleich läuft über tägliche Stände statt über einen Stichtag.
- **Behoben:** keine wirkungslosen Attribut-Aufträge mehr im Löschlauf (bei vielen Entitäten Hunderte je Lauf); der Löschplan wird nicht mehr mehrfach gleichzeitig berechnet; Suchausdruck der Verwendungsanalyse ohne exponentielle Laufzeit (CodeQL); Zähler-Schutz in der Entitätentabelle sichtbar.
- **Achtung:** Die Beispiel-Automation für die Statusmail versendet jetzt nur noch `b.mail`; wer eine eigene Automation auf Basis der alten Vorlage nutzt, sollte sie prüfen. `stichtag_setzen` hat keine Wirkung mehr.
- Technisch: Basis-Image im Dockerfile statt `build.yaml` (die App wird beim Update neu gebaut); neue GitHub-Aktion baut und testet die App auf amd64 und aarch64.

## 0.6.3b6 (Beta)
- **Keine wirkungslosen Attribut-Aufträge mehr (Punkt 382):** Der Löschlauf plante bei vielen Entitäten Attribut-Aufträge, die nie etwas abtrennten (bei Andreas 684 je Lauf, rund 39 s und 1.370 Logzeilen). Die Attribut-Analyse zählte jede Attributzeile, die die Entität zuletzt vor der Grenze benutzt hat; die Integration lässt aber dem neuesten State jeder Entität seine Attribute und trennt nur ab, was danach kein State mehr braucht – auch keiner einer anderen Entität (Attribute werden geteilt). Die Attribut-Analyse zählt diese frei werdenden Zeilen jetzt eigens, der Plan nimmt Attribut-Aufträge nur noch damit auf. Wirkt ab der nächsten Attribut-Analyse; bis dahin wie bisher.
- **Löschplan nur einmal gleichzeitig (Punkt 383):** Fragten die App-Oberfläche, der Status der Integration und der Start des Laufs gleichzeitig nach dem Plan, rechnete jede Anfrage für sich (nach einer Analyse je 10–20 s, zwei bis drei auf einmal). Jetzt rechnet die erste, die anderen warten auf dasselbe Ergebnis.
- Log: Die Discovery-Meldung nennt ihre UUID nicht mehr (Punkt 384); „purge_states … für n Entitäten“ nennt die ersten fünf Entitäten (Punkt 385).
- Die Integration ändert sich nicht

## 0.6.3b5 (Beta)
- **Auch auf 64-Bit-ARM installierbar (Punkt 381):** Die App lief bisher nur auf `amd64`; auf Raspberry Pi 4/5 (64-Bit-HA-OS), Home Assistant Green/Yellow und Macs mit Apple Silicon (HA OS in einer VM) bot der Supervisor sie gar nicht erst an. Jetzt `arch: aarch64, amd64`. 32-Bit-Systeme bleiben ausgeschlossen, Home Assistant selbst unterstützt sie nicht mehr. Ob ein kleines Gerät die Analyse und die Löschläufe trägt, entscheidet jeder selbst; Hinweise dazu im README (Abschnitt Hardware).
- Das Basis-Image steht jetzt im Dockerfile (Multi-Arch-Image `ghcr.io/home-assistant/base:3.24`, weiter per Digest festgelegt); `build.yaml` entfällt, sie ist laut HA-Doku veraltet. Gleiche Alpine-Pakete wie bisher (`python3`, `py3-aiohttp`).
- Neue GitHub-Aktion „Build app“: baut das Image auf echten amd64- und aarch64-Runnern und prüft, dass die App startet und antwortet.
- Die Integration ändert sich nicht

## 0.6.3b4 (Beta)
- **Verwendungsanalyse kann nicht mehr hängen (CodeQL-Warnung „Inefficient regular expression“):** Der Suchausdruck für Bereichs-, Label- und Etagenziele (`area_id`, `area`, `label_id`, `floor_id`) konnte bei Texten mit vielen Kommentarzeilen und Windows-Zeilenumbrüchen (CR LF) ohne folgendes Listenelement exponentiell lange rechnen; betroffen waren nur Zeichenketten aus `.storage`. Der Ausdruck schließt das Wagenrücklaufzeichen jetzt in Kommentaren, Zitaten und Listenelementen aus. Die Ergebnisse bleiben gleich.
- Die Integration ändert sich nicht

## 0.6.3b3 (Beta)
- **Statusbericht als fertige Mail aus der App (Punkt 380):** Die Antwort der Aktion `rs_db_hygiene.bericht_erstellen` enthält jetzt das Feld `mail` mit `betreff`, `text` und `html`. Die App setzt den kompletten Bericht zusammen; die Automation versendet ihn nur noch (`smtp.send_message` mit `title: "{{ b.mail.betreff }}"`, `message: "{{ b.mail.text }}"`, `html: "{{ b.mail.html }}"`). Die Jinja-Vorlagen in der Automation entfallen, Änderungen am Aussehen kommen künftig mit App-Updates. Die App sendet weiterhin nichts ins Netz, der Bericht liegt nie in Sensor-Attributen. Sprache der Mail vorerst Deutsch; Zahlen mit Dezimalkomma.
- **Abschnitt „Veränderung zum Vergleichsstand“ (Punkt 380):** Oben ein Kurzfazit „Was hat sich seit … verändert?“ (nur Auffälliges: neue und weggefallene Entitäten, neue und entfernte Regeln, tote Regelmuster, Abdeckung ab 1 Prozentpunkt, Datenbank, Prognose ab 1 %, Zuwachs ab 20 %), darunter eine Tabelle Vergleichsstand – heute – Veränderung für Abdeckung, Regeln, Drift und Wirkung (grün = besser, rot = schlechter). Dafür sichert der Tagesstand jetzt auch die Kennzahlen des Berichts und die IDs der aktiven Regeln. Neuer Block `vergleich` in der Antwort. Stände älterer Versionen liefern nur die Entitäten; volle Vergleichswerte gibt es 7 Tage nach dem Update. Hat sich der Prognosezeitraum geändert, wird die Prognose nicht verglichen.
- Hinweis „Vergleich mit dem Tagesstand nur über n statt 7 Tage …“ nennt jetzt, dass Schreibratensprünge und Zuwachs unabhängig davon über volle Tage rechnen. Zeile „Neu seit TT.MM.JJJJ (n Tage)“ statt „Neu seit dem letzten Bericht“.
- Beispiel-Automation: Statusbericht sonntags 07:00 (nach Nachtlauf und Repack; `mode: queued` lässt ihn erst nach dem Nachtlauf laufen), Versand nur noch über `b.mail`.
- Die Integration ändert sich nicht

## 0.6.3b2 (Beta)
- **Statusbericht vergleicht ohne Stichtag-Flag (Punkt 379):** Bisher verglich der Bericht („Neu seit dem letzten Bericht“, Verdacht auf Umbenennung) nur gegen einen Stichtag, den ausschließlich ein Abruf mit `stichtag_setzen: true` setzte; ohne ihn stand dauerhaft „Erster Bericht – Vergleich ab dem nächsten.“ Jetzt legt die App nach jeder erfolgreichen Analyse selbst einen Tagesstand im Datenordner ab (`bericht_staende/`, eine Datei je Tag, die 14 jüngsten bleiben). Jeder Bericht vergleicht gegen den Stand von vor `zeitraum_tage` Tagen; ist der Verlauf kürzer, gegen den ältesten und mit dem Hinweis „Vergleich nur über n statt 7 Tage“. Neue Felder `stand.vergleich_zeit` und `stand.vergleich_tage`. Test-, Alarm- und Wochenbericht zeigen denselben Vergleich, der Sensor „neu ohne Regel“ ist ein gleitender Wert über 7 Tage und springt nicht mehr auf 0. `stichtag_setzen` wird weiter angenommen, hat aber keine Wirkung. Eine vorhandene `bericht_stichtag.json` wird einmal übernommen und bleibt liegen. Beta- und Release-App führen je einen eigenen Verlauf.
- Die Integration ändert sich nicht

## 0.6.3b1 (Beta)
- **Zähler-Schutz in der Entitätentabelle sichtbar (Punkt 378):** Bei Zählern (`state_class: total` bzw. `total_increasing`) greifen Integrations-, Muster-, Klassen-, unbenutzt- und Vielschreiber-Regeln nie. Bisher sah man in der Kurzzeit-Spalte dann nur „HA:standard“ und der Hinweis „!“ an der Entität verschwand bei langen IDs durch das Abschneiden. Jetzt zeigt die Kurzzeit-Zelle hinter dem Regel-Chip einen Chip „Z“; sein Tooltip nennt die übersprungenen Regeln und die Abhilfe (entity-Regel oder eigene Vorhaltezeit `E:`). Fehlt der Platz, wird in diesen Zellen der Regel-Chip mit „…“ gekürzt (volle Regel-ID im Tooltip, Klickverhalten unverändert). Der Tooltip am Hinweis „!“ nennt den Zähler-Schutz ausdrücklich, die Hilfe ist ergänzt.
- Die Integration ändert sich nicht

## 0.6.2
Release mit den Betas seit 0.6.0 (0.5.8b4, 0.6.1b2, 0.6.2b1); Einzelheiten in deren Abschnitten unten. Nach dem Update der Integration (HACS) HA neu starten.
- **Neu:** Statusbericht zum Regelwerk mit Beispiel-Automation für eine wöchentliche Mail aus HA (die App sendet nichts ins Netz); Löschen pausiert, wenn ein HA-Update den Aufbau der Datenbank ändert (Meldung in App, Status-Sensor und HA-Reparaturen); dynamische Regel „unbenutzt“ mit erweiterter Erkennung der Verwendung; Events-Tabelle mit Drilldown je Event-Typ; Zeitverlauf mit Auffälligkeiten je Eintrag und ein-/ausblendbaren Serien.
- **Achtung:** Der Sensor „Prognose“ der Integration rechnet jetzt über die neue Option `prognose_jahre` (Vorgabe 1 Jahr) statt über `purge_keep_days` – sein Wert ändert sich entsprechend.

## 0.6.2b1 (Beta)
- **Statusbericht zum Regelwerk (Punkt 376):** Die App berechnet einen Bericht darüber, wie gut das Regelwerk bei sich ändernden Entitäten noch greift: Ampel (grün/gelb/rot) mit Gründen, Abdeckung (aktive Entitäten mit eigener Regel, neue Entitäten ohne Regel), Drift (tote Regelmuster, Regeln ohne Treffer, Verdacht auf Umbenennung, Verwaiste, Schreibratensprünge), Wirkung (Datenbankgröße, Zuwachs gegen Prognose, gelöschte Zeilen je Regel), Läufe (ok, Fehler, Nächte ohne Lauf), Regelcheck und Empfehlungen. Neuer Endpunkt `/api/auto/bericht` (nur für die Integration, mit Schlüssel). Der Bericht wird nach jeder Analyse und Attribut-Analyse im Hintergrund vorberechnet; der Status liefert den Zähler `bericht_zaehler`. Die App sendet nichts ins Netz: Die Mail verschickt Home Assistant über die SMTP-Integration (Beispiel: `docs/automation_statusmail.yaml`). Standard `details: zahlen` liefert keine Entity-IDs und keine Regelmuster.
- **Umbenennungserkennung (Punkt 376):** Hat ein Registry-Eintrag dieselbe ID, aber eine andere `entity_id`, und nennt eine Regel die alte ID fest, steht der Fall als Verdacht im Bericht (Treffer: Regel, alte und neue ID).
- **Schwellwert-Optionen (Punkt 376):** Sechs optionale App-Optionen steuern die Ampel: `bericht_abdeckung_gelb_pct` (Vorgabe 80), `bericht_schreibrate_faktor` (3), `bericht_zuwachs_prognose_pct` (120), `bericht_top_n_ohne_regel` (10), `bericht_tote_muster_rot` (1), `bericht_regelcheck_rot` (1). Fehlende oder ungültige Werte gelten als Vorgabe.
- **Integration: Aktion und Sensoren (Punkt 376):** Neue Aktion `rs_db_hygiene.bericht_erstellen` mit Antwortdaten (Felder `zeitraum_tage`, `top_n`, `details`, `stichtag_setzen`; Antwort als `response_variable` nutzbar). Neue Sensoren `sensor.rs_db_hygiene_tote_muster`, `sensor.rs_db_hygiene_regelcheck_rot`, `sensor.rs_db_hygiene_neu_ohne_regel` und `sensor.rs_db_hygiene_ampel` für Alarme. Beispiel-Automation mit Nachtlauf, wöchentlicher Statusmail und Alarm: `docs/automation_statusmail.yaml`.
- **Prognosezeitraum für Sensor und Bericht (Punkte 376, 303):** Neue Option `prognose_jahre` (0,5 bis 20, Vorgabe 1). Über diesen Zeitraum rechnen der Sensor „Prognose“ der Integration (bisher `purge_keep_days`) und der Statusbericht die Prognose der Datenbankgröße; der Bericht auch die Ersparnis der Empfehlungen. Der Bericht nennt den Zeitraum im Feld `wirkung.prognose_tage`, zum Vergleich `wirkung.purge_keep_days`. Die Kacheln der App rechnen weiter mit dem Feld „Prognosezeitraum“ oben in der App (im Browser gemerkt); die Beispiel-Mail erklärt den Unterschied.
- **Empfehlungen im Bericht (Punkt 376):** Statt des internen Schlüssels steht je Vorschlagsart ein fester Klartext (z. B. „Einzelregel für eine Entität …“); das neue Feld `art` nennt den Schlüssel. Regel-IDs vom Typ `E:` (nach ihrer Entität benannt) werden bei `details: zahlen` durch eine laufende Nummer ersetzt.
- **Löschen pausiert bei nicht freigegebenem Datenbank-Aufbau (Punkt 302):** App und Integration führen je einen Bereich freigegebener Recorder-Schemas in `kompatibilitaet.json` (heute 53, geprüft mit HA 2026.11). Die App liest die Schema-Version nur lesend aus `schema_changes`; liegt sie außerhalb, sperrt sie jeden Löschlauf (manuell, aus HA, Nachtlauf), Analysen laufen weiter. Die Meldung nennt die Ursache in Alltagssprache: Integration veraltet, App veraltet, HA-Update noch nicht freigegeben oder HA zu alt. Sie steht als Chip in der App, als Sperre im Reiter Löschen und im Attribut `sperren` des Status-Sensors; die Integration legt beim Start eine Reparaturmeldung in HA an und schickt ihren Bereich im Kopf `X-DBH-Integration-Schema` an die App. Eigene Freigabe ohne Release: `/homeassistant/rs_db_hygiene_kompatibilitaet.json` (Vorrang, Chip „Eigene Freigabe aktiv“; ungültig → Löschen gesperrt). Ist der Aufbau der Datenbank nicht lesbar, bleibt das Löschen ebenfalls gesperrt.
- **Tooltips der Kachel-Köpfe ohne „Empfehlung“ (Punkt 377):** Die Tooltips der Spalten- und Zeilenköpfe im Cockpit zeigen nur noch Bedeutung und Erläuterung; die Empfehlung steht weiter im ⓘ-Dialog.
- Die Integration ändert sich (neue Integrationsversion, Neustart von HA zum Laden)

## 0.6.1b2 (Beta)
- **Dynamische Regel „unbenutzt“ (Punkt 372):** Neuer Regeltyp `unbenutzt`. Er trifft aktive Entitäten, die nirgends verwendet werden (Dashboards, Automationen, Skripte, Szenen, Templates, Helfer, Energie), sobald sie 7 Tage durchgehend unbenutzt waren (feste Karenz). Die Treffer bestimmt jede Analyse neu; wird eine Entität wieder verwendet, verlässt sie die Regel mit der nächsten Berechnung (spätestens der nächsten Analyse), die Karenz beginnt danach von vorn. Das Muster darf leer bleiben (alle unbenutzten Entitäten) oder die Treffer per Entity-Muster einschränken. Die Regel setzt nur Kurzzeit und Attribute, eine Langzeit ist gesperrt. Sie trifft nie Zähler, verwaiste oder deaktivierte Entitäten und nie die Domains `automation` und `script`. Rang: nach `integration`, vor `vielschreiber`. Lässt sich die Verwendung nicht bestimmen, trifft die Regel nichts und die Karenz läuft nicht weiter – bei Lesefehlern, wenn keine Referenzdatei (Dashboards, Helfer, Energie) oder weder eine Dashboard-Quelle noch eine YAML-Datei gelesen werden konnte, wenn die Entity-Registry nicht lesbar ist oder wenn die Zahl der verwendeten Entitäten gegenüber der letzten akzeptierten Analyse um mehr als 30 % sinkt (Plausibilitätssperre; gezählt werden Entitäten, nicht Wörter; ein bleibender Rückgang gilt ab der nächsten Analyse; die Sperre erkennt keinen schleichenden Rückgang in kleinen Schritten und hat beim ersten Lauf keine Vergleichsbasis). In solchen blinden Phasen läuft die Karenz tatsächlich nicht weiter: Die Zustandsdatei vermerkt den Beginn (`blind_ab`), bei der nächsten gültigen Auswertung rücken alle begonnenen Karenzen um die Dauer der Pause nach hinten. Zeiten, in denen die App nicht lief oder nicht gerechnet hat, werden nicht als blinde Phase erkannt und zählen als unbenutzte Zeit. Zeitangaben („seit“) in der Zustandsdatei werden nur übernommen, wenn sie plausibel sind. Der Grund steht im Reiter Regeln. Der Reiter Regeln zeigt die Zu- und Abgänge seit der vorigen Analyse und die Entitäten in der Karenz. Der Stand liegt in der neuen Datei `unbenutzt_halten.json` im Datenordner.
- **Empfehlungen (Punkt 372):** Statt der statischen Sammelregel (Typ `entity` mit fester Liste) schlägt die Empfehlung die dynamische Regel vor. Bereits angelegte Sammelregeln gelten weiter und können danach entfernt werden. Erkannt wird nur die Verwendung innerhalb von Home Assistant, externe Auswertungen (etwa andere Systeme, die Entitäten abfragen) und Custom-Integrationen nicht. Solange die dynamische Regel empfohlen wird oder besteht, entfallen die Einzel- und Bündelvorschläge, deren einziger Grund „nirgends verwendet“ ist; Vorschläge mit weiterem Grund (Vielschreiber, große Attribute, Uhrzeit …) bleiben.
- **Erweiterte Erkennung der Verwendung (Punkt 372):** Zusätzlich zu Dashboards, Automationen, Skripten, Szenen, Helfern und Energie liest die App ESPHome- und Blueprint-YAML, Python-Skripte (`python_scripts`, `pyscript`), Jinja-Makros, Personen und die Freigaben für Sprachassistenten, soweit sie in `homeassistant.exposed_entities` stehen. Dateien in `.storage` werden als JSON gelesen und zusätzlich zum Rohtext entschlüsselt (maskierte Anführungszeichen und Zeilenumbrüche in Templates); die Erkennung beachtet keine Groß-/Kleinschreibung. Templates in der Schreibweise `states.sensor.x.state` zählen für `sensor.x`. Indirekte Ziele werden über die Registry aufgelöst: Registry-ID einer Entität, `device_id` eines Geräts (alle Entitäten des Geräts), `area_id`/`label_id`/`floor_id` und `area_entities(…)`, `floor_areas(…)`, `floor_entities(…)`, `label_entities(…)`, `label_areas(…)` usw. (alle Entitäten des Bereichs, auch über das Gerät, auf der Etage bzw. mit dem Label an Entität, Gerät oder Bereich) sowie `integration_entities(…)`. Frei benannte Schlüssel (z. B. Blueprint-Eingaben) gelten als Ziel, wenn ihr Wert genau einer Bereichs-, Label- oder Etagen-ID oder einem solchen Namen entspricht – bewusst breit. Die YAML-Suche reicht bis zu sechs Ordnerebenen tief; ausgeschlossene Ordner (z. B. `backups`) werden gar nicht erst betreten, jeder Lesefehler wird mit seinem relativen Pfad im Log genannt. Im Zweifel gilt eine Entität als verwendet. Das wirkt auch auf die bestehenden Empfehlungen „nirgends verwendet“ (weniger Fehlvorschläge); lässt sich die Verwendung nicht verlässlich bestimmen, entfallen wie bisher alle Vorschläge, die auf Nichtverwendung beruhen (dynamische Regel, Einzelvorschläge „nirgends verwendet“, Diagnose-Gruppen, Langzeit). Die Bündelvorschläge je Klasse und je Integration prüfen weiter mit dem bis dahin Erkannten, auch wenn es unvollständig ist („von den übrigen werden X verwendet“; die Begründung nennt dann „Verwendung nur teilweise bestimmbar“).
- **Zeitverlauf: auffällige Einträge (Punkt 373):** ▲ kennzeichnet im Reiter Analyse nicht mehr nur den ganzen Tag, sondern auch die Einträge, die ihn verursachen – Integrationen, Geräte und Entitäten in der Liste unter dem Diagramm und die Serien im Balken-Tooltip. Maßstab wie beim Tag: Der Tageswert liegt über dem 2,5-Fachen des eigenen Medians der vollen Tage im Bild und macht mindestens 1 % der Tagessumme aus. Der Tooltip am Symbol nennt Wert, eigenen Median und Faktor; ohne gewählten Tag die auffälligen Tage des Eintrags.
- **Zeitverlauf: Serien aus- und einblenden (Punkt 374):** Ein Klick auf das Farbkästchen eines Eintrags blendet dessen Serie im Diagramm aus oder wieder ein; die Skala richtet sich nach den sichtbaren Serien. So werden kleine Verursacher neben einem großen erkennbar. „übrige“ hat einen eigenen Eintrag am Ende der Liste; bei „nach DB-Tabelle“ schaltet die Tabellen-Legende. Die Auswahl gilt, solange dieselben Serien gezeigt werden.
- **Zeitverlauf: nur eine Serie zeigen (Punkt 375):** Doppelklick oder Strg+Klick auf das Farbkästchen lässt nur diese Serie im Diagramm stehen; derselbe Griff noch einmal blendet wieder alle ein. Sind Serien ausgeblendet, steht über der Liste „alle einblenden“.
- **Korrektur Events aufschlüsseln (Punkt 371):** Die Überschrift der aufgeklappten Unterzeile (Dienst, Ø pro Tag, gestern …) blieb beim Scrollen im Tabellenkopf kleben und überlagerte ihn. Sie scrollt jetzt mit der Unterzeile.
- Die Integration ändert sich nicht

## 0.5.8b4 (Beta)
- **Events aufschlüsseln (Punkt 371):** Im Reiter Events lässt sich ein Event-Typ aufklappen (▸ vor dem Namen; derzeit `call_service`, `automation_triggered`, `script_started`, `logbook_entry`). Die Unterzeile zeigt die Untergruppen – bei `call_service` die Dienste (`domain.service`), bei Automationen und Skripten die Entität – mit Ø pro Tag, gestern, Ø der Tage davor und einer Auffälligkeit („neu“, „× Faktor“). Bei `call_service` zeigt ein Klick auf einen Dienst die Parameter (Entität, Topic oder Beginn der Meldung). So lässt sich ein Sprung der Event-Zahl auf seinen Verursacher zurückführen. Neuer Endpunkt `events/aufschluesselung` (nur lesend; die Abfrage wird erst beim Aufklappen gerechnet). Vorhaltezeiten je Dienst gibt es noch nicht
- Die Integration ändert sich nicht
## 0.6.0
Zusammenfassung der Testversionen 0.5.8b2 und 0.5.8b3 (Einzelheiten darunter). Die Integration ändert sich: Version 0.6.0.
- **Integration, Sicherheit (HACS-Review):** Die Dienste `purge`, `purge_states`, `loeschlauf_starten`, `analyse_starten` und `attribut_analyse_starten` werden mit `async_register_admin_service` registriert und sind nur noch für Administratoren aufrufbar (wie die Recorder-Dienste im Core). Aufrufe der App über den Supervisor und aus Automationen laufen unverändert. Nicht-Administratoren erhalten HTTP 401.
- **Entitäten:** Knopf „Regel erweitern …“ bei Mehrfachauswahl in der Entitätentabelle

## 0.5.8
Zusammenfassung der Testversion 0.5.8b1 (Einzelheiten darunter). Die Integration ändert sich nicht (bleibt 0.5.6).
- **Code-Scanning:** Sicherung lesen nimmt den Pfad aus der Verzeichnisliste statt aus der Eingabe (zwei offene CodeQL-Meldungen `py/path-injection`); Verhalten unverändert

## 0.5.8b3 (Beta)
- **Löschdienste nur für Administratoren (Punkt 370, HACS-Review):** Die Dienste `purge`, `purge_states`, `loeschlauf_starten`, `analyse_starten` und `attribut_analyse_starten` der Integration werden mit `async_register_admin_service` registriert. Nicht-Administratoren können sie nicht mehr aufrufen (wie die Recorder-Dienste im Core). Aufrufe der App über den Supervisor und aus Automationen laufen unverändert.
- Die Integration ändert sich (Release als neue Integrationsversion nötig, Neustart von HA zum Laden)

## 0.5.8b2 (Beta)
- **Regel erweitern (Punkt 369):** In der Entitätentabelle gibt es bei Mehrfachauswahl den Knopf „Regel erweitern …“. Die Maske schlägt die Regeln vor, die in der gefilterten Tabelle vorkommen (mit Trefferzahl), „alle Regeln mit Entitätenliste zeigen“ erweitert auf jede Regel vom Typ entity, glob oder schutz. Nach der Bestätigung stehen die Entitäten als feste Einträge in der Regel (neuer Endpunkt `regeln/entitaeten_hinzufuegen`, mit Sicherung der Regeln); `entitaeten?nur_ids=1` liefert dazu die Regelzähler
- Die Integration ändert sich nicht

## 0.5.8b1 (Beta)
- **Code-Scanning (Punkt 368):** Sicherung lesen (`regeln.lies_sicherung`) nimmt den Pfad aus der Verzeichnisliste und vergleicht nur den Namen mit der Eingabe. Die bisherige Prüfung per `realpath` erkannte CodeQL nicht als Schutz (zwei offene Meldungen `py/path-injection`, `regeln.py`). Verhalten unverändert.
- Die Integration ändert sich nicht

## 0.5.7
Zusammenfassung der Testversionen 0.5.7b1 bis 0.5.7b16 (Einzelheiten darunter). Die Integration ändert sich nicht (bleibt 0.5.6). Nach dem Update startet einmal eine neue Analyse.
- **Prognose:** Unterreiter „Tabelle“ und „Analyse“ (zoombarer Donut der Kurzzeit nach Vorhaltedauer, Regel, Integration, Entität); Tabellenblöcke „Ersparnis (Speicherplatz)“, „Ersparnis (Zeilen)“ und „Bestand nach Regel (Zeilen)“ mit „States : 5-Min“
- **Kacheln:** States und 5-Min getrennt, Spalte „DB-Größe“ entfällt; die Kacheln „Daten gesamt“ öffnen den Chart „Zuwachs-Prognose der DB“ bzw. den Zuwachs pro Tag; DB-Größe ohne Leerraum
- **Cockpit:** neuer Unterreiter „Bestand“ (Bestand im Zeitverlauf), „Zuwachs“ statt „Entwicklung“
- **Entitäten:** Spalten „Integration“, „Attribute (Zeilen)“ und „States : 5-Min (Bestand)“; Hinweis-, Label- und Datumsfilter; „Aus Regel entfernen …“ in der Mehrfachauswahl; „Bestand“ statt „Istzustand“
- **Regeln und Regelwerk-Check:** Rang-Filter, HA-Standard und Attribut-Standard als Chips, Lösung „Entitäten aus der Regel mit Vorrang herausnehmen“
- **Analyse und Löschprotokoll:** Summenzeile in der Analyse-Tabelle, Filter für Start und Dauer der Läufe
- **Härtung:** Maskierung in der Oberfläche, Prüfung schreibender Aufrufe, Testeinstellungen nur außerhalb des Add-ons, Cache-Header, GitHub-Workflows mit minimalen Rechten
- **Kleinigkeiten:** Tooltips (doppelt, nach Neuzeichnen), Prognose-Popup ohne Scrollbalken, Veraltet-Warnung der Analysen synchron

## 0.5.7b16 (Beta)
- **Ersparnis in Zeilen (Punkt 366):** In der Prognose-Tabelle zeigen jetzt beide Blöcke dieselbe Sicht: „Ersparnis (Speicherplatz)“ in GB und „Ersparnis (Zeilen)“ als eingesparte States- und 5-Min-Zeilen (Basis ohne Regeln minus Prognose mit Regel). Vorher zeigte der Zeilenblock den Endbestand nach der Regel. Der Endbestand nach der Regel bleibt als eigener Block „Bestand nach Regel (Zeilen)“ mit States, 5-Min und „States : 5-Min“ erhalten.
- **States : 5-Min im Bestand (Punkt 366):** Die Tabelle Entitäten hat im Block „Aktuell“ die Spalte „States : 5-Min (Bestand)“ – das Verhältnis der heutigen States- und 5-Min-Zeilen, mit Filter, Sortierung, Summe und CSV.
- **Kacheln States und 5-Min getrennt (Punkt 367):** Im Kachelraster ersetzt die Spalte „States, 5-Min“ zwei Spalten „States“ und „5-Min“ mit je eigenem Speicherbedarf und eigener Zeilenzahl (7 statt 6 Spalten); „Daten gesamt“ rechnet wie vorher.

## 0.5.7b15 (Beta)
- **DB-Größe ohne Leerraum (Punkt 360):** „Datei heute“, der Start der Prognose und der Sensor „DB-Größe“ zeigen die Dateigröße abzüglich der freien Seiten (wie nach einem Repack). Der Verlauf des Sensors vor dem Update enthält den Leerraum noch.
- **Verhältnis States : 5-Min (Punkt 365):** Die Spalte „5-Min je State“ heißt „States : 5-Min“ und zeigt das Verhältnis mit der kleineren Seite auf 1 gekürzt („14 : 1“, „1 : 3“) statt „×0,07“.
- **Spaltenblöcke (Punkt 364):** In der Prognose-Tabelle heißen die Blöcke „Prognose (Speicherplatz)“ und „Prognose (Zeilen)“.
- **Tooltip nach Neuzeichnen (Punkt 363):** Wird das Element unter dem Zeiger ersetzt (Bereich neu gezeichnet), übernimmt der eigene Tooltip das neue Element und der Browser-Tooltip bleibt aus; ein verwaister eigener Tooltip verschwindet.
- **Doppelter Tooltip (Punkt 362):** Setzt die Seite den title eines Elements neu, während der Zeiger darauf steht (Knopf „Analyse starten“ bei der Statusabfrage), blendet der Browser seinen Tooltip nicht mehr über den eigenen ein.
- **Prognose-Popup ohne Scrollbalken (Punkt 361):** Ragt das Popup über das Fenster, zeichnet es das Diagramm entsprechend niedriger (mindestens 200 Einheiten statt 380).
- **Legende „bisher“ (Punkt 358):** Die rote Legende im Prognose-Chart zeigt „Bestand“, den heutigen Wert und „seit 07.05.2025“.
- Die Integration ändert sich nicht

## 0.5.7b14 (Beta)
- **Prognose in Unterreitern (Punkt 354):** Der Reiter Prognose hat die Unterreiter „Tabelle“ (die bisherige Regeltabelle) und „Analyse“; sie bleiben beim Scrollen unter den Reitern stehen.
- **Analyse: Kurzzeit nach Vorhaltedauer (Punkt 355):** Zoombarer Donut der Kurzzeit-Prognose nach Vorhaltedauer, Regel, Integration und Entität (Ebenen umschaltbar), Maß Platz oder Zeilen. Der Außenring teilt jedes Segment nach Tabelle auf (States, 5-Min, Attribute; Schraffur in der Farbe des Segments). „5-Min je State“ zeigt das Missverhältnis, „weitere Entitäten“ lassen sich aufklappen, „… in Entitäten öffnen“ zeigt das gezoomte Segment im Tab Entitäten. Die Ansicht füllt die Fensterhöhe ohne Seiten-Scrollbalken.
- **Prognose-Tabelle (Punkt 356):** Neue Gruppe „Zeilen (Prognose)“ mit States-Zeilen, 5-Min-Zeilen und „5-Min je State“ je Regel.
- **Beschriftung (Punkt 357):** Spaltenüberschriften heißen „5-Min“ statt „5-Min-Statistik“; „Stand der Analyse“ entfällt in der Leiste des Reiters Analyse.
- Die Integration ändert sich nicht

## 0.5.7b13 (Beta)
- **Summenzeile in der Analyse (Punkt 350):** Die Tabelle unter Analyse hat unter den Spaltentiteln eine Summenzeile (Entitäten, Zuwachs, Bestand, Anteil, Platz, Geschützt) über die gezeigten Zeilen.
- **Rang-Filter (Punkt 351):** Regeln, Spalte Rang: Auswahl nach Stufe (z. B. 2 – entity).
- **Spalte Typ entfällt (Punkt 352):** Der Rang-Filter ersetzt sie. Die Platzhalter-Warnung steht in der Spalte Muster, das Schloss bei Schutz-Regeln vor dem Namen; „nur Event-Regeln“ filtert auf Stufe 8.
- **Bestand statt Istzustand (Punkt 353):** Die Kachelzeile heißt „Bestand“. Die Spaltengruppen heißen in Entitäten und Events „Aktuell“, in Regeln und Empfehlungen „Treffer“, in Statistik ohne Entität „Bestand“.
- Die Integration ändert sich nicht

## 0.5.7b12 (Beta)
- **Filter in Löschprotokolle › Läufe (Punkt 349):** Die Spalten Start und Dauer haben ein Filterfeld: Start als Datumsfilter mit Kalender (z. B. `<1.10.2026`, `1.10.2026-30.10.2026`, tagesgenau), Dauer als Zahlenfilter in Minuten (z. B. `>5`, `1-3`).
- Die Integration ändert sich nicht

## 0.5.7b11 (Beta)
- **Regelwerk-Check, Vorrang (Punkt 348):** Bei „Regel Rx: bei n Entitäten unwirksam – Ry hat Vorrang“ gibt es eine vierte Lösung: „Ry: n Entitäten herausnehmen“ entfernt aus Ry die Muster, die diese Entitäten treffen, sodass Rx dort greift (statt jede Entität einzeln zu löschen). Trifft ein Platzhalter weitere Entitäten, weist die Variante darauf hin; die Liste zeigt jede Änderung.
- Die Integration ändert sich nicht

## 0.5.7b10 (Beta)
- **Aus Regel entfernen (Punkt 343):** Tabelle Entitäten, Mehrfachauswahl: neuer Knopf „Aus Regel entfernen …“ (hinter „Regel aus Auswahl anlegen“). Der Dialog nennt die Regeln, die die gewählten Entitäten mit fester ID führen (Typ entity, glob, schutz), mit Trefferzahl; nach Rückfrage und mit Sicherung der Regeln werden die Einträge aus der gewählten Regel genommen. Bleibt einer Regel kein Muster, entfällt sie. Neuer Endpunkt `POST /api/regeln/entitaeten_entfernen`.
- **Hinweis-Filter (Punkt 344):** Die Spalte Entität hat über dem Textfeld eine Auswahl nach Hinweisen und Schutz (mit Hinweis oder Schutz, ohne Hinweis, geschützt, Langzeit kürzer als Kurzzeit, Attribute länger als Kurzzeit, Kurzzeit wirkt erst bei höherem purge_keep_days, Entitätsregel überstimmt, Zähler-Schutz greift nicht). Das Kästchen „nur mit Hinweis/Schutz“ entfällt.
- **Label-Auswahl (Punkt 345):** Die Spalte Labels hat eine Auswahl der vorkommenden Labels (genau, Entität oder Gerät) und „ohne Label“; ein Klick auf ein Label in der Tabelle setzt diese Auswahl statt der Textsuche.
- **Datumsfilter Events (Punkt 346):** Events, Spalte „ältestes (Event)“ mit Datumsfilter und Kalender (wie im Tab Entitäten).
- **Seite bleibt stehen (Punkt 347):** Jeder Reiter hält die Seite mindestens so hoch, dass der Reiterstreifen oben stehen bleibt; ein Filter mit wenigen Treffern schiebt die Seite nicht mehr zurück nach oben.
- Die Integration ändert sich nicht

## 0.5.7b9 (Beta)
- **Spalte Integration (Punkt 339):** Die Tabelle Entitäten hat zwischen „Gerät / Herkunft“ und „Klasse“ die Spalte „Integration“ (Plattform laut Entity-Registry) mit Auswahlfilter (auch „ohne Integration“), Sortierung und der Anzahl verschiedener Integrationen in der Summenzeile. Im CSV-Export steht sie als letzte Spalte.
- **Spaltenreihenfolge (Punkte 340, 342):** Entitäten, Istzustand: erster KZe, erster LZe, letzter, Zuwachs, States … – Events, Istzustand: ältestes, Zuwachs, Bestand.
- **Attribute (Zeilen) (Punkt 341):** Die Spalte „Bestand (Attribute · MB)“ zeigt jetzt die Anzahl Zeilen und heißt „Attribute (Zeilen)“; der Platz in MB steht im Tooltip der Summe. Eine gespeicherte Spaltenauswahl wird einmalig umgestellt.
- Die Integration ändert sich nicht

## 0.5.7b8 (Beta)
- **Analyse-Tabelle (Punkt 338):** Die Spalten Zuwachs und Bestand haben jetzt eine feste Reihenfolge (Zuwachs, Bestand, Anteil) und tauschen beim Wechsel der Sicht nicht mehr den Platz. Die Sicht bestimmt nur noch, worauf sich der Anteil bezieht.
- **Code-Scanning (Punkt 337):** Sicherung lesen prüft zusätzlich, dass die Datei im Sicherungsordner liegt; die GitHub-Workflows bekommen `permissions: contents: read`.
- Die Integration ändert sich nicht

## 0.5.7b7 (Beta)
- **Bestand im Zeitverlauf (Punkt 334):** Neuer Unterreiter Cockpit › Bestand (zwischen Zuwachs und Beziehungen); „Entwicklung“ heißt jetzt „Zuwachs“. Dieselbe Ansicht wie beim Zuwachs (Jahr → Monat → Woche → Tag, nach Integration, Gerät, Entität oder Tabelle, Zeilen oder Platz), aber als Stand am Ende des Zeitraums. Neue Datei `bestand.db`: Nach jeder Analyse wird der Bestand je Entität festgehalten (Attribute nach der Attribut-Analyse); beim ersten Lauf werden die Tage davor aus den Zuwachs-Tageswerten mit der heutigen Vorhaltezeit zurückgerechnet (blass, geschätzt; States, 5-Min und Events ab 30 Tage nach Beginn der Zuwachs-Daten, Stundenstatistik ganz, Attribute nur gemessen). Die letzten 90 Tage täglich, ältere je Sonntag und Monatsletztem; Speicherdauer wie beim Zuwachs.
- **Cache-Header (Punkt 332):** Die Seite wird bei jedem Laden beim Server nachgefragt (`no-cache`, 304 ohne Änderung), API-Antworten nie zwischengespeichert (`no-store`). Nach einem Update ist die neue Seite sofort da, ohne Strg+F5.
- **Cockpit (Punkt 333):** Nach dem Neuladen der Seite öffnet immer der Unterreiter „Datenmenge“.
- **Tooltips (Punkte 335, 336):** Erste Zeile im Tooltip der Balken mit fettem Gesamtwert („Oktober 2026: 780 MB · Stand …“); die Donut-Segmente nutzen die eigene Tooltip-Anzeige statt des Browser-Tooltips.
- Die Integration ändert sich nicht

## 0.5.7b6 (Beta)
- **Veraltet-Warnung synchron (Punkt 331):** Die nächtliche Analyse führt beide Analysen aus, deshalb gilt auch die Attribut-Analyse ab 26 Stunden als veraltet (vorher 7 Tage). Im Tooltip von „Analyse starten“ tragen dann beide Zeilen das „!“, mit einem gemeinsamen Hinweis „Beide Analysen sind älter als 26 h“.
- Die Integration ändert sich nicht

## 0.5.7b5 (Beta)
- **HA-Standard und Attribut-Standard als Chips (Punkt 330):** Die Regel HA:standard steht nicht mehr in der Regelliste, das Banner „Attribut-Standard“ im Reiter Regeln entfällt. Beide Standards sind Chips über den Reitern („HA-Standard: 10 Tage · Langzeit unbegrenzt“, „Attribut-Standard: wie Kurzzeit“), größer, mit Rand und ✎; ein Klick öffnet die Einstellungen. Die Trefferzahl von HA-Standard steht im Tooltip des Chips und im Dialog, die Wirkung des Attribut-Standards im Dialog. Der Chip „Schutz“ entfällt.
- Die Regeldaten ändern sich nicht (HA:standard bleibt eine Regel im Datenbestand), die Integration ändert sich nicht

## 0.5.7b4 (Beta)
- **Kacheln (Punkt 329, ergänzt Punkt 324):** Daten gesamt / Prognose öffnet den Chart „Zuwachs-Prognose der DB“, Daten gesamt / Istzustand das Popup „Daten gesamt – Zuwachs pro Tag (Zeilen)“. Daten gesamt / Löschmenge sofort öffnet nichts.
- Die Integration ändert sich nicht

## 0.5.7b3 (Beta)
- **Kacheln (Punkt 324):** Die Spalte „DB-Größe“ entfällt (6 statt 7 Spalten). Die drei Kacheln der Spalte „Daten gesamt“ öffnen den Chart „Zuwachs-Prognose der DB“. Der Zuwachs pro Tag über alle Entitäten ist über das Raster nicht mehr erreichbar; die Kachel Istzustand/Events öffnet weiter ihren Zuwachs pro Tag.
- **Chart „Zuwachs im Zeitverlauf“ (Punkt 325):** Die Reihenfolge der Einzelkategorien im Tooltip entspricht dem Balkenstapel von oben nach unten (samt Farbmarken).
- **Entitätenkarte (Punkt 326):** Das Chart öffnet bei jedem Öffnen der Karte auf „Gespeicherte Werte“, 30 Tage, alle Graphen eingeblendet. Chart und Regeldefinitionen stehen in zwei dezent abgesetzten Feldern. „Alternative Gruppenregeln:“ (vorher „Regel für gleichartige“) steht direkt unter „Herkunft“, mit ⓘ-Erläuterung. An „Kurzzeit“, „Attribute“ und „Langzeit“ erläutert je ein ⓘ die Auswahl; „akt. wirksam“ ersetzt „wirksam“; die Hinweise „gilt für States und 5-Min-Statistik“ und „leer = … (Attribut-Standard)“ und der Satz „Leer lassen = wie bisher …“ entfallen; mehr Abstand zwischen Text und Vorhaltezeiten.
- **Analyse, Reiter (Punkt 327):** Banner (Pfad, Filter) und Tabellenkopf bleiben beim Scrollen unter den Reitern und der Leiste stehen; die Tabelle scrollt in einer Box bis Fensterhöhe. Die Tabelle nutzt getrennte Zellränder, damit keine Zeilen durch den klebenden Kopf scheinen.
- **Regelmaske und Event-Regeln (Punkt 328):** ⓘ-Erläuterungen an den Vorhaltezeiten, Abstände angepasst, Hinweise unter den Feldern entfallen. Bei Event-Regeln stehen Chart und Regelfelder in zwei Feldern, und unter „Vorhaltezeit (Events)“ zeigt „akt. wirksam“, was für die vom Muster getroffenen Event-Typen gilt. Der Hilfetext zum Muster ist klein und gedämpft.
- Die Integration ändert sich nicht

## 0.5.7b2 (Beta)
- **Härtung (Punkte 322/323):** Die Test-Einstellungen `DBH_ERLAUBT` (zusätzlich erlaubte Client-IPs) und die Testdatei `states_test.json` wirken nur noch außerhalb des Add-ons, also ohne `SUPERVISOR_TOKEN`; im Add-on werden sie ignoriert (322). Das Basis-Image in `build.yaml` ist per Digest festgelegt, die GitHub-Actions der CI per Commit (323).
- Die Integration ändert sich nicht

## 0.5.7b1 (Beta)
- **Härtung (Punkte 319–321, aus der Risikoanalyse `docs/RISIKOANALYSE.md`):** Die Oberfläche maskiert in Texten aus der Datenbank auch `'` und `` ` `` (319). Schreibende Aufrufe der Oberfläche lehnt die App ab, wenn der Browser sie als „cross-site“ kennzeichnet (403), oder wenn sie einen Body ohne `application/json` mitschicken (415) (320). Der CSV-Export stellt Textzellen, die mit `=`, `+`, `-` oder `@` beginnen, ein `'` voran, damit Tabellenkalkulationen sie nicht als Formel ausführen (321). Zwei weitere Textstellen (Regeltyp, Attribut-Standard) laufen ebenfalls durch `esc()`. Die Meldung „Werte nicht lesbar“ zeigt keine Datenbank-Einzelheiten mehr (stehen im Protokoll der App).
- Die Integration ändert sich nicht
## 0.5.6
Zusammenfassung der Testversionen 0.5.6b1 bis 0.5.6b39 (Einzelheiten darunter). Nach dem Update startet einmal eine neue Analyse. Die Integration 0.5.6 ist schon veröffentlicht; ihr Update über HACS ist nur nötig, falls sie noch 0.5.5 ist (Attribute gezielt abtrennen, Punkt 295).
- **Neue Reiter:** Cockpit (Aufbau der Datenbank, Donut, Entwicklung im Zeitverlauf, Beziehungen, Platz, Tabellen) und Analyse (wer treibt die Datenmenge: Integration → Gerät → Entität, Pareto-Kurve, Erstauftreten)
- **Regelwerk-Check und Empfehlungen:** Regelwerk prüfen (tote Muster, Verdichtung, Konflikte), Vorschläge erweitern bestehende Regeln, Sammelregeln, Attribut-Empfehlung, Langzeit begrenzen
- **Attribute:** eigene Vorhaltezeit je Regel und Attribut-Standard; die Integration trennt Attribute gezielt ab, mit eigener Obergrenze
- **Charts:** Zuwachs pro Tag je Entität, für alle Entitäten und je Event-Typ (Zuwachs-Statistik mit einstellbarer Speicherdauer), neu das Chart „Gespeicherte Werte“ mit States, 5-Min und Langzeit
- **Kacheln und Tabellen:** Kacheln mit Speicherbedarf und Zeilen als Subtext; Knopfleisten über den Tabellen, Zeilenauswahl und Seitenwechsel, einstellbare Spaltenbreiten, Filter-Hervorhebung
- **Löschprotokoll:** Überhang und Plan je Lauf, Dauer samt Backup-Pause, einheitliche Spaltenfolge
- **Prognose und Löschmenge** rechnen mit den gemessenen Zeilengrößen der Analyse
- **Analyse:** Nachtlauf und Lauf nach einem Löschlauf führen Analyse und Attribut-Analyse aus; Vorgabe der Uhrzeit 00:05

## 0.5.6b39 (Beta)
- **Chart „Gespeicherte Werte“ (Punkt 312):** Im Dialog „Eigene Vorhaltezeiten“ lässt sich das Chart der Entität von „Zuwachs“ (Zeilen pro Tag) auf „Gespeicherte Werte“ umschalten: je ein Graph für States, 5-Min-Statistik und Langzeit mit den Werten, die die Datenbank heute enthält (Zähler: Zählerstand, sonst Mittelwert je Zeitfenster), mit Zeitraum 30 Tage/90 Tage/1 Jahr/alles, Einheit an der Y-Achse und im Tooltip. Neue Datei `werte.py`, neue Schnittstelle `GET /api/werte?entity=…&tage=…` (liest strikt lesend aus der HA-Datenbank, verdichtet auf höchstens 400 Zeitfenster).
- **Knopfleisten (Punkt 313):** Die Knopfleiste jeder Tabelle steht direkt über der Tabelle, Banner und Hinweise darüber, und klebt beim Scrollen unter den Reitern. „Filter zurücksetzen“ färbt sich, solange ein Filter wirkt. „Spaltenbreiten zurücksetzen“ und „Spalten …“ stehen rechts neben „Zeilen“ und CSV am rechten Rand, alles zum Inhalt links. Der Regelwerk-Check im Reiter Regeln bleibt beim Scrollen stehen (Punkt 315).
- **Empfehlungen (Punkt 314):** Auswahl „Zeilen“ (25, 50, 100, 200, alle, automatisch), Standard 25.
- **Kacheln (Punkte 316/317):** zeigen den Speicherbedarf (Zeilen × gemessene Zeilengröße) statt der Zeilenzahlen; die Zeilen stehen als Subtext darunter. „Datenzeilen gesamt“ heißt „Daten gesamt“, „Attribute (Zeilen)“ heißt „Attribute“.
- **Analysen (Punkt 318):** Der Nachtlauf und der Lauf nach einem Löschlauf führen die Analyse und danach die Attribut-Analyse aus (ein Job wie beim Knopf „Analyse starten“); bisher lief nur die Analyse, die Attribut-Daten blieben stehen. Die Vorgabe der Uhrzeit (`analyse_uhrzeit`) ist jetzt 00:05; ein gespeicherter Wert bleibt unverändert.
- Die Integration ändert sich nicht

## 0.5.6b38 (Beta)
- **Löschprotokoll, Plan der States (Punkt 311):** Die Spalten „geplant“ und „Überhang“ im Lauf-Dialog gelten jetzt auch für States-Pakete (Stufe A): Das Protokoll trägt je Paket und Entität den Plan laut Analyse (`geplant`, `geplant_je`). Bisher zeigten nur 5-Min-Statistik, Langzeit, Events und Attribute einen Plan, sodass die Spalte „geplant“ weit unter der Summe „gelöscht“ lag. Läufe vor 0.5.6b38 zeigen für States weiter „–“.

## 0.5.6b37 (Beta)
- **Analyse, Chart „Konzentration der Daten“ (Punkt 310):** Überschrift von „Wie konzentriert ist es?“ geändert; die X-Achse (Rang der Entität) ist linear statt logarithmisch (Beschriftung 0, ¼, ½, ¾, Maximum); der Satz unter dem Chart lautet „Die 460 größten von 8.339 Entitäten erzeugen 80 % des Aufkommens.“ und hat mehr Abstand zur Achsenbeschriftung.

## 0.5.6b36 (Beta)
- **Reiter „Dashboard“ heißt „Cockpit“, „Prognosen je Regel“ heißt „Prognose“** (Texte, Hilfe, Tooltips).
- **Entwicklung (Punkt 308, Fortsetzung):** Legende der Tabellenfarben über der Liste bei „nach DB-Tabelle“ (die Listenmarken sind dort neutral); Knopf „↗ Im Reiter Analyse öffnen“ übernimmt Vorhaltezeit, Integration und Gerät, in Cockpit und Entwicklung am rechten Rand; Text unter dem Diagramm gekürzt; das Diagramm zeichnet sich bei Größenänderung neu (Beschriftung der X-Achse blieb sonst abgeschnitten).
- **Analyse:** „↗ Integration in Entitäten öffnen“ ist ein Knopf in den Farben der Analyse; auf Entitäten-Ebene zusätzlich die Spalten Attribute und Langzeit (Vorhaltezeit mit Regel, wie Kurzzeit).
- **Entitäten (Punkt 309):** „erster“ ist getrennt in „erster KZe“ (States, 5-Min) und „erster LZe“ (Langzeit), mit Filter und Sortierung; die Summenzeile zeigt die jeweils frühesten Werte. `first_ts` bleibt in API und CSV.
- **Läufe:** Die Spalte „gezählt“ ist standardmäßig ausgeblendet (über „Spalten …“ zuschaltbar; neue Tabellenoption `standardAus`).
- Cockpit: Überschriften der Unterreiter größer, „Stand der Analyse“ neben den Überschriften und der Untertext bei „Was in welcher Tabelle steht“ entfallen.

## 0.5.6b35 (Beta)
- **Dashboard: neuer Unterreiter „Entwicklung“ (Punkt 308):** Zuwachs im Zeitverlauf als gestapelte Balken, per Klick hineinzoomen: Jahr → Monat → Woche (mindestens 12 Wochen) → Tag. Vor/zurück-Knöpfe verschieben den gezeigten Zeitraum. Darstellung nach Integration (folgt der Auswahl: Gerät, Entität) oder nach DB-Tabelle; Sicht Zeilen oder Platz (geschätzt); Vorhaltezeit Alle, Kurzzeit, Langzeit.
- **Aufschlüsselung und Filter:** Die Liste unter dem Diagramm zeigt, wer den gezeigten Zeitraum (oder den gewählten Tag) treibt; ein Klick darauf filtert die Balken. ▲ markiert auffällige Tage (über dem 2,5-Fachen des Tagesmedians), blasse Balken sind nicht ganz erfasste Zeiträume, Wochenenden sind hinterlegt.
- **Tooltips im Diagramm** im Design der eigenen Tooltip-Anzeige, mit Farbmarke je Serie.
- **Dashboard:** Überschriften der Unterreiter um etwa 30 % größer; „Stand der Analyse“ neben den Überschriften und der Untertext bei „Was in welcher Tabelle steht“ entfallen (stehen schon im Kopf).
- Neue Datei `verlauf.py`, neue Schnittstelle `GET /api/verlauf` (rechnet nur auf der Zuwachs-Statistik und dem Analyse-Cache). Die Integration ändert sich nicht.

## 0.5.6b34 (Beta)
- **Dashboard in Unterreitern (Punkt 307):** Datenmenge (Donut), Beziehungen, Wo der Platz liegt und Was in welcher Tabelle steht sind eigene Unterreiter, die die Höhe bis zum Fensterrand ohne Scrollbalken füllen (Diagramme skalieren, Texte werden bei Bedarf verkleinert). Der Browser merkt sich den gewählten Unterreiter. Die Legende des Donuts steht in Spalten, ihr Erklärtext liegt hinter dem ⓘ; die Statuszeile ist gekürzt.
- **Dezentere aktive Knöpfe:** im Dashboard (Unterreiter, Vorhaltezeit, Sicht) und im Reiter Analyse (abgetönte Fläche statt voller Füllung).
- **Analyse: Anteil bezogen auf die angezeigte Ebene:** Die Anteile der Zeilen ergeben 100 % (Integrationen: alle Entitäten, Geräte: die gewählte Integration, Entitäten: das gewählte Gerät); bisher bezogen sie sich immer auf alle Integrationen.
- **Analyse: Knopfleiste bleibt beim Scrollen stehen** (Vorhaltezeit, Sicht, Erstauftreten) unter den Reitern.

## 0.5.6b33 (Beta)
- **Dashboard: Donut als Hauptansicht (Punkt 306):** Oben im Reiter Dashboard steht ein zoombarer Donut über Integration → Gerät → Entität. Klick auf ein Segment oder einen Legendeneintrag zoomt hinein, die Mitte und der Pfad darüber gehen eine Ebene zurück. Vorhaltezeit (Alle, Kurzzeit, Langzeit) und Sicht (Zuwachs, Bestand) lassen sich umschalten, der Pfad bleibt dabei erhalten. Der Knopf „Im Reiter Analyse öffnen“ übernimmt Vorhaltezeit, Sicht, Integration und Gerät. Die Farben der größten Integrationen bleiben in allen Ansichten gleich.
- **Bisherige Dashboard-Inhalte einklappbar:** Beziehungen der Tabellen, Wo der Platz liegt und Was in welcher Tabelle steht sind jetzt Blöcke unter dem Donut, standardmäßig zu; der Browser merkt sich die geöffneten.
- **Analyse: Spaltenbreiten einstellbar:** Griff am Spaltenkopf ziehen, Doppelklick stellt die Standardbreite wieder her, „Spaltenbreiten zurücksetzen“ setzt alle zurück. Die Breiten werden je Ebene im Browser gemerkt.
- Neue Schnittstelle `GET /api/verursacher/baum` (Baum aus dem Analyse-Cache). Die Integration ändert sich nicht.

## 0.5.6b32 (Beta)
- **Neuer Reiter „Analyse“ (Punkt 305):** Zeigt, wer die Datenmenge treibt – nach Integration → Gerät → Entität (Klick auf eine Zeile führt eine Ebene tiefer, Pfad und aktive Filter als Chips über der Tabelle). Nur Entitätsdaten: States mit Attributen sowie 5-Min- und Stundenstatistik; Events, Statistik ohne Entität und die Verwaltungstabellen gehören nicht dazu. Der Reiter steht zwischen Dashboard und Entitäten und trägt das Rot der Marke (`--zf-ana`), damit er sich von Istzustand, Löschmenge und Prognose abhebt.
- **Sicht und Vorhaltezeit:** „Sicht“ schaltet zwischen Zuwachs je Tag (Standard, Ø der letzten 7 vollen Kalendertage) und Bestand. „Vorhaltezeit“ wählt Alle, Kurzzeit (States, 5-Min, Attribute) oder Langzeit (Stundenstatistik); Zuwachs, Bestand, geschätzter Platz und Erstauftreten folgen der Auswahl. In der Langzeit schreibt jede aktive Entität mit Statistik gleich viel, die Kurve ist dort flach.
- **Pareto-Kurve und Erstauftreten:** Die Kurve über alle Entitäten nennt, wie viele Entitäten 50, 80 und 90 % ausmachen. Die Balken „Seit wann gibt es die Entitäten?“ gruppieren nach der ersten Langzeitstatistik, nach Alter abgestuft (Tage, Wochen, Monate, Jahre); ein Klick filtert. Das Dropdown „Erstauftreten“ bietet seit 7, 30, 90 Tagen, 1 Jahr, ein Datum aus dem Kalender und „ohne Statistik (unbekannt)“.
- **Bedienung:** Spalten sortierbar wie in den anderen Tabellen (Klick, Umschalt+Klick), Spaltenköpfe mit Gruppenzeile, weißer Pfeil ↓ für den Drilldown, blaues ↗ öffnet den Tab Entitäten (eine Entität, alle einer Integration oder eines Geräts; vorherige Filter werden geleert).
- **Knopf „Analyse starten“** im Design des Reiters (Marken-Rot statt Signalrot).
- Neue Datei `verursacher.py`, neue Schnittstelle `GET /api/verursacher`; sie rechnet nur auf dem Analyse-Cache. Die Integration ändert sich nicht.

## 0.5.6b31 (Beta)
- **Dashboard: Balken je Spalte (Punkt 304):** In den Tabellenkarten steht rechts neben jeder Spalte ein Balken mit der geschätzten Größe der Spaltenwerte. Die Nulllinie liegt am rechten Kartenrand, die Balken wachsen nach links; Maßstab ist die größte Spalte der Karte, Größe und Byte je Zeile im Tooltip. Die Größen werden als Schritt 7 der Analyse aus einer Stichprobe der jüngsten 100.000 Zeilen je Tabelle auf die Zeilenzahl hochgerechnet (ca. 1 s, ohne Indizes) und im Tagesstand `struktur.db` gespeichert; bis zur nächsten Analyse zeigt das Dashboard noch keine Balken. Die Karten sind dafür etwas breiter

## 0.5.6b30 (Beta)
- **Vorhaltung im Löschplan (Punkt 299):** Die Spalte „Vorhaltung · in diesem Lauf“ schreibt die Tage wie sonst in der App ohne Leerzeichen und deutsch: „K 7T · L 7T“ statt „K 7 d · L 7 d“, ebenso „(Ziel 30T)“ und die Gruppen in der Rückfrage („12 × 7T“)
- **Warnung im Tooltip „Analyse starten“ (Punkt 300):** Zeigt der Knopf das gelbe Ausrufezeichen, beginnt die auslösende Zeile im Tooltip mit „! Analyse:“ bzw. „! Attribut-Analyse:“, fett in der Warnfarbe
- **Dashboard „Was in welcher Tabelle steht“ (Punkt 301):** Aufzählungen (Domains, häufigste Event-Typen, Statistik-Arten, Quellen, Einheiten, Schema-Versionen) stehen als eingerückte Liste „Kategorie: Wert“ statt als Fließtext
- **Integration 0.5.6 (Punkte 296–298):** heißt jetzt „RS DB Hygiene Manager“ (Integration, Eintrag, Gerät; Domain, Dienste und Entitäts-IDs bleiben), zeigt ihre Version in den Gerätedaten (`sw_version`) und als Diagnose-Sensor `sensor.rs_db_hygiene_version_integration`. Sie erscheint als Release 0.5.6 in HACS; die App 0.5.5 bleibt das aktuelle App-Release

## 0.5.6b29 (Beta)
- **Attribute gezielt abtrennen (Punkt 295, Integration):** Bei Regeln, die Attribute kürzer halten als die States, trennte die Integration bisher jeden alten State von seiner Attributzeile – auch wenn neuere States dieselbe Zeile weiter benutzen und sie deshalb gar nicht frei wird. Bei Sensoren mit gleichbleibenden Attributen hieß das: z. B. 213.000 geänderte States für eine einzige entfernte Attributzeile. Jetzt trennt die Integration nur noch States ab, deren Attributzeile danach wirklich frei wird; die übrigen alten States behalten ihre (noch gebrauchten) Attribute. Freigegeben wird genau so viel Platz wie vorher. Im Live-System sinkt die Arbeit dadurch von 247.811 auf 89.854 geänderte States (−64 %). Die Antwort von `rs_db_hygiene.purge` (Tabelle `states_attribute`) nennt zusätzlich `behalten`; Löschprotokoll und Laufdialog zeigen, wie viele alte States ihre Attribute behalten
- **Eigene Obergrenze fürs Abtrennen (Punkt 295):** Abgetrennte States zählten bisher auf die Obergrenze für Statistik und Events. Im Lauf vom 21.10. war sie damit voll (360.193 gelöscht + 1.639.807 abgetrennt = 2 Mio.); 202 Attribut-Aufträge blieben liegen und erschienen als Überhang – darunter genau die mit dem Platzgewinn (Adaptive Lighting, EnOcean). Neue App-Option `loeschen_max_zeilen_attr` „Höchstens abgetrennte States pro Lauf (Attribute)“, Vorgabe 2.000.000. Der Löschplan rechnet Attribut-Aufträge nicht mehr gegen die Grenze von Statistik und Events. Überhang-Begründung, Obergrenzen-Text und Hilfe nennen die neue Grenze; ältere Läufe behalten ihre bisherige Begründung
- Die Integration muss mit aktualisiert werden (HA-Neustart); mit der alten Integration trennt die App wie bisher pauschal ab, aber schon mit der eigenen Grenze

## 0.5.6b28 (Beta)
- **Zuwachs-Statistik aus einer alten Datenbank nachtragen (Punkt 294):** Neues Skript `nachtrag.py` zählt in einer Kopie der Recorder-Datenbank von vorher (etwa aus einem Backup) je vollem Kalendertag dieselben Werte wie die Analyse – States, 5-Min, Langzeit, Events je Typ und neue Attribute – und schreibt sie in `zuwachs.db`. So bekommen die Zuwachs-Charts die Tage zurück, die die App oder der Recorder schon gelöscht hatte. Werte werden nie kleiner (MAX), der erste und letzte Tag der Kopie bleiben außen vor, die Kopie wird nur gelesen. Aufruf im Container: `python3 nachtrag.py --alt <Kopie> --ziel /data/zuwachs.db [--probe]` (vorher `zuwachs.db` sichern; Zeitzone wie im Add-on)
- **Lücken in der Zuwachs-Statistik:** Liegen zwischen nachgetragenen und bisherigen Tagen Tage ohne Messung, merkt sich `zuwachs.db` sie als Lücke (`<quelle>_luecken`). Dort liefern `GET /api/zuwachs` und `GET /api/zuwachs/events` keinen Wert statt 0; die Linien der Zuwachs-Charts (auch Events und Event-Regelkarte) sind an diesen Tagen unterbrochen, der Tooltip zeigt „–“. Lücken vor der Speichergrenze (`zuwachs_monate`) entfallen mit ihren Tagen
- Die Integration ändert sich nur in der Versionsnummer

## 0.5.6b27 (Beta)
- **Eigene Farben im Dashboard (Punkt 289):** Die Zweige im Reiter Dashboard nutzen nicht mehr die Farben der Zuwachs-Charts, sondern ein eigenes Schema, das sich von den Signalfarben der App abhebt (Istzustand rot, Löschmenge gelb, Prognose grün, Vorhaltezeiten blau, Tote Muster magenta): Zustandsverlauf Nachtblau, Event-Bus Purpur, Statistik Bronze, Verwaltung grau. Im hellen Modus dunkler, im dunklen heller als die Signalfarben; die Abstände sind gemessen (OKLab). Logische Verbindungen ohne Fremdschlüssel sind schwarz bzw. weiß gestrichelt statt rot, die Veränderung im Platzbalken steht in Textfarbe mit ▲/▼ statt gelb/grün
- **Anteil je Tabelle im Diagramm (Punkt 290):** Jeder Tabellenkasten im Reiter Dashboard zeigt oben rechts in einem Ring den Anteil der Tabelle am belegten Speicherplatz (Daten und Indizes); der Bogen wächst mit dem Anteil. Der Tooltip nennt den Platz und zum Vergleich den Anteil an allen Datenzeilen – der Speicherplatz ist der aussagekräftigere Wert, weil Zeilen je Tabelle sehr unterschiedlich groß sind
- **Ersparnis in der Regelkarte passt zu „Prognosen je Regel“ (Punkt 291):** Eine gespeicherte Regel zeigte in ihrer Karte „Ersparnis im Prognosezeitraum 0,00 MB“, während die Tabelle z. B. 21,5 GB auswies. Die Karte verglich mit dem heutigen Regelwerk, in dem die Regel selbst schon steckt; die Tabelle vergleicht mit „ohne Regeln“. Jetzt zeigt die Karte bei gespeicherten Regeln die Ersparnis wie die Tabelle und, sobald in der Maske etwas geändert ist, „davon durch die Änderung …“ (mit der Aufteilung Kurzzeit/Attribute/Langzeit). Neue Regeln heißen „zusätzliche Ersparnis“ (gegenüber den heutigen Regeln). Der Tooltip erklärt den Vergleich
- **Zuwachs-Chart in der Event-Regelkarte (Punkt 292):** Regeln vom Typ event haben direkt unter der Überschrift der Karte den aufklappbaren Bereich „Zeilen pro Tag (Zuwachs)“ wie die Entitäten-Karte. Er zeigt die neuen Event-Zeilen pro Tag aller Event-Typen, auf die die Muster passen (bei `script_*` die Summe aller passenden Typen; gleiche Prüfung wie die Regel selbst), dazu wie in der Kachel Events auf Knopfdruck die Einzelverläufe (Top 5, Top 10, alle). Bei einem genauen Namen trägt die Linie den Namen des Event-Typs. Darüber: Zahl und Namen der passenden Typen und der Schnitt der letzten 7 Tage. Lädt erst beim Aufklappen und folgt Änderungen der Muster. `GET /api/zuwachs/events` nimmt dafür `?muster=…` (kommagetrennt)
- **Gemessene Zeilengrößen (Punkt 293):** Prognose, Löschmenge sofort, Prognose-Verlauf und Empfehlungen rechnen nicht mehr mit festen Größen je Zeile vom 10.10.2026, sondern mit den Werten der letzten Analyse aus `struktur.db` (Platz der Tabelle samt Indizes ÷ Zeilen): States, 5-Min, Langzeit, Events (events + event_data je Event-Zeile) und der Attribut-Faktor (Platz samt Index ÷ JSON-Länge). Fehlt eine Messung oder ist sie unplausibel (unter 10.000 Zeilen oder außerhalb fester Grenzen), gilt für diesen Wert weiter der Festwert. Der Reiter Dashboard nennt unter „Wo der Platz liegt“, womit gerechnet wird. Im Testsystem: States 175 B statt 181 B, Events 150 B statt 145 B, Attribute ×1,23 statt ×1,15 – die Prognose sinkt um 2,7 %, die Löschmenge sofort steigt um 6,5 %. Die Prognosezahlen ändern sich dadurch nach jeder Analyse leicht mit
- Die Integration ändert sich nur in der Versionsnummer

## 0.5.6b26 (Beta)
- **Reiter „Dashboard“ (Punkt 288):** ganz links, graue Oberkante, öffnet sich beim Laden der Seite (bisher Entitäten); zeigt den Aufbau der Recorder-Datenbank mit den Zahlen der letzten Analyse: die Beziehungen der Tabellen als Diagramm (Zustandsverlauf, Event-Bus, Statistik, mit Zeilen je Tabelle und den Verbindungen ohne Fremdschlüssel), „Wo der Platz liegt“ (Daten und Indizes je Tabelle, Tooltip mit den einzelnen Indizes, Veränderung gegenüber dem Stand davor) und „Was in welcher Tabelle steht“ (je Tabelle Begriff, Inhalt, Zeitraum, Zeilen und Platz)
- Die Analyse erfasst dafür als Schritt 7 einen Tagesstand in `struktur.db` (Platz per `dbstat`, ca. 10–20 s; Zeilen der großen Tabellen aus den Tageszahlen der Analyse, die kleinen per Zählung). Die Datei wird fortgeschrieben, Stände älter als die Speicherdauer der Zuwachsdaten (`zuwachs_monate`) entfallen. Fehlt die Datei beim Start, läuft einmal sofort eine Analyse. Neue Schnittstelle `GET /api/struktur`
- Die Integration ändert sich nur in der Versionsnummer

## 0.5.6b25 (Beta)
- **Zuwachs-Chart der Kachel „Datenzeilen gesamt“ (Punkt 283):** Ein Klick auf die Kachel Istzustand / Datenzeilen gesamt öffnet „Neue Zeilen pro Tag“ über alle Entitäten (States, 5-Min-Statistik, Langzeit, Attribute, Events) im Stil des Entitäten-Charts. Die Y-Achse hat jetzt Schritte bis in die Milliarden und kürzt ab einer Million als „2 Mio.“ (vorher blieb bei Summen nur eine abgeschnittene Marke)
- **Events in der Zuwachs-Statistik (Punkt 284):** `zuwachs.db` führt die Event-Zeilen pro Tag als fünfte Quelle „events“ je Event-Typ (Kennung `ev:<Typ>`); sie zählen nur in der Summe über alle Entitäten. Eine ältere Datei bekommt die Spalte bei der nächsten Analyse nachgerüstet, die Daten bleiben. Events reichen nur so weit zurück, wie die Events-Tabelle der Datenbank Zeilen hält
- **Einheitliche Spaltenfolge (Punkt 285):** Summe | States | 5-Min | Attribute | Langzeit | Events – im Tab Löschen, im Löschprotokoll (Läufe, Monatssumme, Einzellauf), in den Prognosen je Regel (Ersparnis) und im Kachelraster oben (Attribute vor Langzeit und Events). Gilt ab jetzt statt der Folge aus 0.5.6b6 (Punkt 243)
- **Event-Chart je Typ (Punkt 286):** Die Kachel Istzustand / Events öffnet „Events – Zuwachs pro Tag“: die Summe aller Event-Typen und auf Knopfdruck die Einzelverläufe der Top 5, Top 10 oder aller Event-Typen (Rangfolge nach den Zeilen im gewählten Zeitraum), mit Legende zum Ein- und Ausblenden und Tooltip. Neue Schnittstelle `GET /api/zuwachs/events`. Jede der drei Kacheln öffnet genau ein Popup
- **Speicherdauer der Zuwachsdaten (Punkt 287):** Neue App-Option `zuwachs_monate` („Speicherung Zuwachsdaten (Monate)“, 1 bis 240, Vorgabe 24). Ältere Tageswerte entfernt die nächste Analyse und kürzt die Abdeckung der Charts; entfernte Tage werden nicht wieder aus dem Analyse-Cache geholt. Beide Zuwachs-Dialoge nennen die Einstellung, dazu ein FAQ-Eintrag in der Hilfe
- Die Integration ändert sich nur in der Versionsnummer

## 0.5.6b24 (Beta)
- **Dauer und Backup-Pause in einer Spalte (Punkt 282):** Im Löschprotokoll entfällt die Spalte „Backup-Pause (davon)“. Hat ein Lauf auf ein HA-Backup gewartet, steht seine Dauer als gelber Chip; der Tooltip nennt die Pause (Länge, Zahl der Pausen) und erklärt sie. Läufe ohne Pause zeigen die Dauer wie bisher. Sortierung nach der Gesamtdauer; der CSV-Export behält beide Werte als „Dauer (s)“ und „davon Backup-Pause (s)“. Hilfetexte angepasst
- Die Integration ändert sich nur in der Versionsnummer

## 0.5.6b23 (Beta)
- **Banner Regelwerk-Check aufgeräumt:** Chips und Haken erscheinen nur noch, wenn sie Werte haben; ohne jeden Eintrag verschwindet das ganze Banner. Der Text „alle Vorschläge übernommen: Regeln … → …“ und der Chip „keine Befunde“ entfallen. Reihenfolge: rot, magenta (Tote Muster), gelb, grau; rot und magenta fett, auch in der Spalte „Empfehlung“. Tote Muster zählen nicht mehr als Hinweis (grau), sondern für sich; neuer Filterwert „Tote Muster“. Der Knopf „Tote Muster (n) …“ zählt alle Regeln, auch passive
- **Aktivität im Dialog:** Der blaue Knopf jedes Dialogs zeigt nach dem Klick einen drehenden Ring, bis die Aktion fertig ist; ein zweiter Klick wird ignoriert
- Die Integration ändert sich nur in der Versionsnummer

## 0.5.6b22 (Beta)
- **Tote Muster in Regeln (Punkt 281):** Der Regelwerk-Check prüft Muster mit genauer Entity-ID (entity, E:, glob und schutz ohne Platzhalter) jetzt live gegen Registry und HA-Zustände; bisher galt nur „fehlt in der Analyse“, umbenannte oder gelöschte Entitäten mit Altdaten wurden nicht erkannt. Fallback bei nicht erreichbarem HA: letzte Analyse (verwaiste zählen als tot). Deaktivierte Entitäten gelten als lebendig
- **Knopf „Tote Muster …“ im Regelwerk-Check:** Liste über alle Regeln (auch passive) mit Befund (in der Registry gelöscht / nirgends bekannt) und den Daten, die noch in der DB liegen; Auswahl per Haken, Entfernen mit Rückfrage und Sicherung der Regeln. Regeln ohne Muster entfallen. Neue Schnittstellen `GET /api/regeln/tote`, `POST /api/regeln/tote/entfernen`
- Die Integration ändert sich nur in der Versionsnummer

## 0.5.6b21 (Beta)
- **Zuwachs-Chart ohne Statistik (Punkt 280):** Entitäten ohne `state_class` (und ohne Statistikzeilen) haben in Home Assistant keine 5-Min- und keine Langzeit-Statistik. Das Chart „Zeilen pro Tag (Zuwachs)“ zeigte dafür bisher 0 und wirkte wie ein Fehler. Jetzt entfallen diese beiden Linien, die Legendenknöpfe sind ausgegraut („Keine Statistik: Die Entität hat keine state_class“), und über dem Chart steht ein Hinweis
- Die Integration ändert sich nur in der Versionsnummer

## 0.5.6b20 (Beta)
- **Wartesignal beim Laden (Punkt 278):** Bis die ersten Tabellen geladen sind, zeigt die Seite in der Mitte das Piktogramm mit einem dezent pulsierenden Glimmen in seiner Form und „please wait…“ – die Seite wirkt nicht mehr defekt. Blendet von selbst aus, ist nicht im Weg und läuft bei „Bewegung reduzieren“ ohne Animation
- **Neue Spalten trotz gemerkter Spaltenauswahl (Punkt 279):** Wer in einer Tabelle schon Spalten abgewählt hatte, sah neue Spalten nie (so fehlte „Überhang“ in den Läufen). Eine neue Spalte erscheint jetzt einmal von selbst; danach gilt wieder die eigene Auswahl
- Die Integration ändert sich nur in der Versionsnummer

## 0.5.6b19 (Beta)
- **Löschprotokoll: neue Spalte „Überhang“ (Punkt 277):** zeigt, was ein Lauf geplant, aber nicht gelöscht hat (Zeilen und Attributzeilen). Roter Chip: Aufträge, die wegen der Obergrenze gar nicht begonnen wurden; gelber Chip: nur teilweise abgearbeitete Aufträge. Der Tooltip nennt den Grund (z. B. „Obergrenze Statistik/Events 2.000.000 = 222.187 gelöscht + 1.777.813 States abgetrennt“) und wie viel nach dem Lauf insgesamt noch fällig ist. Die Spalte steht als rote Gruppe zwischen Langzeit und Aufrufe und ersetzt „Rest danach“
- **Einzellauf:** Kasten „Überhang“ mit den Gründen, nicht begonnene Aufträge stehen jetzt in der Liste, Spalten „geplant“ und „Überhang“ je Auftrag (die Plan-Zahl je Auftrag trägt das Protokoll erst ab dieser Version, die Gründe werden auch für ältere Läufe angezeigt)
- Kopfzeile des Einzellaufs ohne „purge_keep_days“ und „Grenze lokale Mitternacht“
- Die Integration ändert sich nur in der Versionsnummer

## 0.5.6b18 (Beta)
- **Tabellen mit Zeilenauswahl und Seitenwechsel (Punkt 276):** Regeln, Löschen, Prognosen je Regel, Läufe und Gelöscht je Entität und Monat haben vor „CSV“ bzw. über der Tabelle die Auswahl „Zeilen“ (Regeln, Löschen, Prognosen: 25, 50, 100, 250; Läufe und Monatssumme wie bisher) und unter der Tabelle den Seitenwechsler ‹ › wie im Tab Entitäten
- **Neue Stufe „automatisch“:** zeigt so viele Zeilen, wie in die Tabellenbox passen – ohne senkrechte Leiste, der Kopf bleibt stehen; rechnet bei Fenstergröße und Reiterwechsel neu. Regeln und Prognosen reichen bis zum unteren Fensterrand
- **Reiter Regeln:** der Textblock „Ohne eigene Kurzzeit …“ und der Rang-Hinweis unter der Tabelle entfallen; das Banner „Attribut-Standard“ steht zwischen Chips und Knöpfen und scrollt weg, die Knopfleiste bleibt oben stehen
- **Abstände:** Reiter → Chips → Knopfleiste auf allen Reitern gleich groß (ca. 12 px); die Kopfleiste ist dafür in Reiter plus Chips und die Knopfleisten geteilt
- Die Integration ändert sich nur in der Versionsnummer

## 0.5.6b17 (Beta)
- **Zuwachs-Statistik (neue Datei `zuwachs.db`):** Nach jeder Analyse schreibt die App je Entität und abgeschlossenem Kalendertag vier Zahlen fort: neue Zeilen in States, 5-Min-Statistik, Langzeit und Attributen. Anders als der Cache wird die Datei nie neu aufgebaut, die Tageswerte bleiben also auch nach Purge und Löschläufen erhalten (ein erfasster Tag wird nie kleiner). Abruf: `GET /api/zuwachs?entity=sensor.x&von=2026-09-01&bis=2026-10-01` (ohne `entity` die Summe aller Entitäten; `null` = Tag außerhalb der Abdeckung der Quelle, `0` = keine neuen Zeilen)
- Beim ersten Lauf wird übernommen, was die Recorder-Datenbank noch hat (ohne den angeschnittenen ältesten Tag); was die App vorher schon gelöscht hat, ist zu niedrig erfasst. Attribute lassen sich nicht rückwirkend ermitteln und werden erst ab dem übernächsten Tag nach dem ersten Lauf erfasst. Chart „Zeilen pro Tag (Zuwachs)“ im Dialog einer Entität (aufklappbar; 30 Tage, 90 Tage, 1 Jahr, alles; Linien per Klick auf die Legende ein-/ausblenden). Aufbewahrung unbegrenzt (ca. 30–50 MB pro Jahr bei 3.000 Entitäten)
- Die Integration ändert sich nur in der Versionsnummer

## 0.5.6b16 (Beta)
- **Status-Chips auf den Reitern mit Entitäten (Punkte 270 bis 272):** unter der Tab-Leiste (Entitäten, Empfehlungen, Regeln, Löschen, Löschprotokolle, Prognosen je Regel) stehen jetzt Chips: **Lösch-Standard** (Regel HA:standard: „Lösch-Standard: 90 Tage · Langzeit 1 Jahr“ bzw. orange „global 7.300 Tage“ bei passiver Regel), **Attribute** („wie Kurzzeit“ oder „Standard 30 Tage“), **Schutz** (Regeln, Entitäten, ob die Attribute mitgeschützt sind) und – nur bei Auffälligem – **Veraltet** (Analyse oder Attribut-Analyse älter als 26 Stunden), **Integration** (fehlt, zu alt) und **Sperre** („Löschen aus“, „Automatik aus“). Ein Klick öffnet bzw. zeigt, was dahintersteht. Der Kasten „Attribut-Standard“ im Reiter Regeln aktualisiert sich nach dem Speichern und nennt die Wirkung
- **Integration (Punkt 272):** schickt ab dieser Version ihre Versionsnummer mit jeder Anfrage an die App; die App zeigt im Chip, wenn sie zu alt für das Löschen der Attribute ist (Betas der Integration müssen von Hand nach HA kopiert werden)
- **Tabelle Entitäten (Punkte 273, 274):** Klick auf den Chip der Herkunft (Gerät, UI, YAML …) wählt die Herkunftsart im Spaltenkopf und filtert; Klick auf den Regel-Chip bzw. „Std.“ in Kurzzeit, Attribute und Langzeit filtert nach dieser Regel bzw. nach „nur Standard“ (Umschalt+Klick öffnet die Regel wie bisher)
- **Warnung vor dem Löschlauf (Punkt 268):** „Die App läuft im HA-Standard“ erscheint nur noch, wenn der Lauf HA:standard anfasst (alle aktiven Regeln oder diese Regel), nicht bei einem Lauf für eine einzelne andere Regel
- **Attribute in der Regelmaske (Punkt 269):** die leere Option heißt auch bei den Attributen „– nicht gesetzt –“

## 0.5.6b15 (Beta)
- **„gezählt“ bei Attribut-Läufen genau (Punkt 267):** die Spalte „gezählt“ im Löschprotokoll und der Banner zählen bei Attribut-Aufträgen nur noch die Attributzeilen, die nach dem Abtrennen wirklich wegfallen – also ohne die, die ein neuerer State derselben Entität, der neueste State oder eine andere Entität noch benutzt. „gezählt“ entspricht damit genau dem, was danach unter „gelöscht“ steht (bisher stand dort bis zu doppelt so viel)
- Die Integration ändert sich nur in der Versionsnummer

## 0.5.6b14 (Beta)
- **Löschprotokoll und Banner bei Attribut-Läufen (Punkt 266):** „gezählt“ und „gelöscht“ rechnen bei Attribut-Aufträgen jetzt beide in Attributzeilen (bisher stand bei „gezählt“ die Zahl der abgetrennten States, bei „gelöscht“ die der Attributzeilen); der Banner und der Fortschritt zählen die entfernten Attributzeilen gegen „geplant“ und „gezählt“. „gelöscht“ kann kleiner als „gezählt“ sein, wenn neuere States dieselbe Attributzeile noch benutzen (Tooltip der Spalte)
- Die Integration ändert sich nur in der Versionsnummer

## 0.5.6b13 (Beta)
- **Plan nach einem Attribut-Lauf (Punkt 260):** nach einem Lauf nimmt die App die erledigten Attributzeilen selbst aus der Attribut-Analyse (`attribute.db`), sodass Plan, Kasten und Löschmenge sofort stimmen – bisher zeigte der Plan bis zur nächsten Attribut-Analyse die alten Zahlen; neben „Analyse“ steht im Tab Löschen ein Chip mit dem Stand der Attribut-Analyse, und „Plan neu laden“ meldet „berechne …“ und „✓ neu berechnet“
- **Recorder beschäftigt (Punkt 261):** dauert ein Auftrag mindestens 60 s bei wenig Arbeit, steht im Löschprotokoll „Recorder war beschäftigt (vermutlich Repack oder Backup)“ (und im App-Log) – etwa wenn eine HA-Automation nach dem Lauf ein `VACUUM` startet
- **Events-Prognose (Punkt 255):** der Tageszuwachs der Events wird durch die Zahl der Tage geteilt, für die es Daten geben kann (bei einer 7-Tage-Regel 6, höchstens 7), statt fest durch 7 – die Prognose lag dort etwa 14 % zu niedrig; die States rechnen unverändert fest durch 7 (Punkt 192)
- Die Integration ändert sich nur in der Versionsnummer

## 0.5.6b12 (Beta)
- **Attribute in der Oberfläche (Punkte 258, 262):** der Dialog „Eigene Vorhaltezeiten“ für einzelne Entitäten hat jetzt einen Block „Attribute“ (Regel `E:<Entität>` mit Attribut-Wert); die Live-Vorschau der Regelmaske hält einen reinen Attribut-Wert nicht mehr für „kein Wert“; der Block heißt „Attribute“, der Hinweis darunter „leer = wie Kurzzeit“ (bzw. die Dauer des Attribut-Standards)
- **Rückfrage und Kasten im Tab Löschen (Punkt 259):** Attributzeilen werden als gelöscht beschrieben („die States bleiben erhalten, verlieren aber ihre Attribute“) und zählen in der Zeilensumme mit
- **Oberfläche (Punkte 263 bis 265):** Popups 15 % breiter, Titeltext doppelt so groß; die Auswahlfelder der Wertblöcke (Kurzzeit, Attribute, Langzeit) stehen nebeneinander auf einer Höhe; ID, Name und Typ in der Regelmaske stehen bündig
- Die Integration ändert sich nur in der Versionsnummer

## 0.5.6b11 (Beta)
- **Anzeige beim Abtrennen der Attribute (Punkt 257):** während eines Laufs mit Attribut-Aufträgen stand der Fortschritt auf „0 von … Zeilen gelöscht“, obwohl die Attribute abgetrennt wurden – die abgetrennten States zählen jetzt im Fortschritt mit („… Zeilen gelöscht bzw. States von ihren Attributen abgetrennt“), und das App-Log nennt „States abgetrennt“ samt entfernter Attributzeilen statt „gelöscht“
- Die Integration ändert sich nur in der Versionsnummer

## 0.5.6b10 (Beta)
- **Löschplan und Protokoll (Punkt 256):** Attribut-Aufträge (Attribute von den States trennen) zählen nicht mehr in „geplant“, Überhang und „Läufe nötig“ – sie trennen ab und löschen nicht, deshalb stand bisher dauerhaft die Zahl der Attributzeilen als Differenz zwischen „geplant“ und „gelöscht“. Der Plan führt sie getrennt (`attr_getrennt`); im Tab Löschen nennen Kasten und Rückfrage „Attribute … werden von den States getrennt (die States bleiben)“, auch wenn sonst nichts gelöscht wird
- **Integration zu alt (Punkt 256):** kennt die Integration die neue Tabelle nicht, bricht der Lauf die Attribut-Aufträge nach dem ersten Fehler ab und schreibt einen Sammelhinweis („– N weitere Attribut-Aufträge übersprungen“) statt hunderter Einträge; die übrigen Aufträge laufen weiter
- Die Integration ändert sich nur in der Versionsnummer (der Dienst für die Attribute kam mit 0.5.6b9)

## 0.5.6b9 (Beta)
- **Attribut-Standard und Attribut-Wert je Regel (Punkt 254):** Attribute haben wieder eine eigene Frist. Im Reiter Regeln gibt es unter der Tabelle den Kasten „Attribut-Standard“ (Voreinstellung „wie Kurzzeit“, z. B. 30 Tage einstellbar); jede Regel kann einen eigenen Attribut-Wert setzen (leer = Standard, nie länger als die Kurzzeit). Nach der Frist trennt der Löschlauf die Attribute von den States (die States bleiben bis zu ihrer Kurzzeit) und entfernt die danach unbenutzten Attributzeilen. Schutz-Regeln haben die Option „Attribute mitschützen“ (Voreinstellung an, wie bisher)
- **Neue Empfehlung „Attribute“ (Punkt 254):** Sammelregel nur mit Attribut-Wert 14 Tage für Entitäten mit großem Attribut-Zuwachs (ab 100 MB im Prognosezeitraum je Entität); die Kurzzeit bleibt. Ersetzt den bisherigen Grund „große Attribute“ bei den Kurzzeit-Vorschlägen
- **Regelwerk-Check und Empfehlungen** rechnen die Attribute mit (Gewinn und Überstimmung, wirksame Tage, Ersparnis und Löschmenge der Attribute getrennt ausgewiesen); Spalte „Attribute“ in den Tabellen Entitäten und Regeln, Teil „A“ im Löschplan, Namenssuffix „– A 14T“ bei reinen Attribut-Regeln
- **Integration:** neue Tabelle `states_attribute` im Dienst `rs_db_hygiene.purge` (setzt `states.attributes_id` alter States auf NULL, löscht unbenutzte `state_attributes`-Zeilen, bereinigt den Cache des Recorders). **Die Integration muss mit aktualisiert werden** (HACS, danach HA-Neustart); ohne sie meldet der Löschlauf bei Attribut-Aufträgen „Integration zu alt“ und lässt die übrigen Aufträge laufen

## 0.5.6b8 (Beta)
- **„Ansehen“ bei mehreren Entitäten (Punkt 251):** in Empfehlungen mit mehr als einer Entität (z. B. Langzeit nirgends verwendeter Entitäten, Sammelregeln) zeigt „Ansehen“ jetzt nur die betroffenen Entitäten; Chip „Empfehlung: …“ mit ✕ über der Tabelle
- **Langzeit-Empfehlung (Punkt 252):** der Vorschlagswert für die Langzeit nirgends verwendeter Entitäten ist 1 Jahr statt 90 Tage
- **Ersparnis in MB und getrennt (Punkt 253):** die Vorschau „Neue Regel“ zeigt die Ersparnis ab unter 1 GB in MB und getrennt nach Kurzzeit und Langzeit; ebenso die Ersparnis im Kasten „Wer schreibt am meisten?“

## 0.5.6b7 (Beta)
- **Langzeit begrenzen (Punkt 249):** die Regel HA-Standard hat jetzt auch eine einstellbare Langzeit (Dauer oder unbegrenzt) und wird damit zum „Lumpensammler“ für alle Entitäten ohne eigene Langzeit-Regel. Zähler behalten ihre Langzeit immer. Neue Empfehlung der Art „Langzeit“: Sammelregel mit 90 Tagen Langzeit für alle nirgends verwendeten Entitäten (ohne Kurzzeit); Spalte „Wirkt auf“ in den Empfehlungen
- **Ersparnis mit Langzeit (Punkt 248):** die Vorschau „Neue Regel“ und die Empfehlungen rechnen die Langzeit jetzt in die Ersparnis ein (bisher nur in „sofort löschbar“)
- **Tabelle Empfehlungen (Punkt 249):** Spalte „Zuwachs“ entfernt (bei Langzeit-Vorschlägen irreführend), Spaltenköpfe wie im Reiter Regeln, Summe bei „Treffer“ entfällt; Tooltips von Zeilen, Speicher und Ersparnis nennen die Langzeit; Hilfe um die FAQ „Wie begrenze ich die Langzeitstatistik?“ ergänzt
- **Tooltips (Punkt 250):** nach einem Klick, einer Taste oder dem Mausrad erscheint nicht mehr der Browser-Tooltip, bis der Zeiger das Element verlässt

## 0.5.6b6 (Beta)
- **Löschtabellen einheitlich (Punkt 243):** Spaltenfolge in allen Löschtabellen Summe | States | 5-Min | Attribute | Events | Langzeit (Plan, Läufe, Lauf-Details, Monatssumme, Entitäten; bei Prognosen je Regel Summe | States | Attribute | Events | Langzeit). Die Summe enthält jetzt immer die Attribute; im Plan keine „≤“-Kennzeichnung mehr, in den Lauf-Details entfällt „Rest“. Läufe aus früheren Versionen bleiben unverändert (Summe ohne Attribute)
- **Vorhaltedauer im Löschprotokoll (Punkt 242):** die Spalte „keep_days“ heißt „Vorhaltedauer“ und zeigt „K 7T/L 1J“ (K = States, 5-Min, Attribute, Events; L = Langzeit; Einheit wie in der Regel gewählt, „alle“ bei vollständigem Löschen); ältere Läufe zeigen Tage
- **„integration“ statt „herkunft“ (Punkt 246):** der Regeltyp heißt in der Anzeige „integration“ (Typ-Spalte, Filter, Regelmaske, Rang-Texte, Empfehlungen, Regelwerk-Check); der interne Schlüssel „herkunft“ bleibt, keine Migration
- **Integration (Punkt 244):** der Sensor „DB-Größe“ übernimmt neue Werte höchstens alle 30 Minuten

## 0.5.6b5 (Beta)
- **Hilfe überarbeitet (Punkt 247):** Reiter „Hilfe“ auf den aktuellen Stand gebracht, u. a. FAQ „In welcher Reihenfolge lege ich Regeln an?“ (6 Schritte), neues Kapitel „Regelwerk-Check“, Sprungziele jetzt unter der klebenden Leiste sichtbar; Erwähnungen von purge_keep_days und configuration.yaml verlinken auf „Home Assistant vorbereiten“; Versionsangaben aus dem Hilfetext entfernt
- Die Integration ändert sich nur in der Versionsnummer

## 0.5.6b4 (Beta)
- **Korrektur Löschprotokolle:** die Tabelle „Läufe“ war seit 0.5.6b3 auf ihre Mindesthöhe geschrumpft und zeigte keine Zeilen; die Höhenbegrenzung aus Punkt 240 gilt jetzt nur für die letzte Tabelle eines Reiters
- Die Integration ändert sich nur in der Versionsnummer

## 0.5.6b3 (Beta)
- **Regelnamen (Punkt 241):** beim Speichern bekommt der Name das Suffix der Vorhaltedauer „– 30T/2J“ (Kurzzeit/Langzeit, ∞ = unbegrenzt, Event-Regeln „– 7T“); ein altes Suffix wird ersetzt. Gilt für alle Regeln, auch Schutz und HA-Standard („HA-Standard – 90T/∞“), und für alle Namen aus Empfehlungen und Regelwerk-Check
- **Tab Löschen (Punkt 229):** Umfang-Auswahl und „Plan neu laden“ stehen direkt neben „Jetzt ausführen“, der Umfang-Text daneben entfällt
- **5-Min-Statistik (Punkt 230):** wird im Löschlauf immer mit demselben keep_days wie die States der Entität gelöscht (auch bei Obergrenze); die Spalte Vorhaltung zeigt nur noch K und L
- **Löschprotokolle (Punkt 228):** nach einem neuen Lauf stehen Sortierung und Filter der Tabellen wieder im Ausgangszustand – auch nach dem Nachtlauf
- **Empfehlungen:** Regel für verwaiste Entitäten erscheint immer, solange keine aktive verwaist-Regel existiert (Punkt 239); Tabellenkopf bleibt beim Scrollen sichtbar, nach dem Speichern springt die Seite nicht mehr nach oben (Punkt 240)
- Die Integration ändert sich nur in der Versionsnummer

## 0.5.6b2 (Beta)
- **Erweitern statt neu (Punkt 232):** passt ein Vorschlag in eine bestehende Regel gleichen Typs, bietet der Reiter Empfehlungen „In Rxx aufnehmen …“ an (⚠, wenn die Zielregel die Langzeit kürzt); bei der Massenauswahl fragt die App, ob aufgenommen oder neu angelegt wird
- **Sammelregel (Punkte 233/234):** ist eine Klassen- oder Integrationsregel nicht sicher (zu viele der Entitäten werden verwendet, oder sie verlängert die Kurzzeit anderer), schlagen die Empfehlungen eine Regel mit allen unbenutzten Entitäten der Klasse bzw. Integration vor
- **Integrationsregeln:** Kurzzeit wie bei den Einzelvorschlägen statt fest 30 Tage, Verwendungsprüfung wie bei Klassen, schon ab 3 Einzelvorschlägen
- **Wenig schreibende unbenutzte Entitäten (Punkt 236):** ab 100 Zeilen je Tag zählen sie für Klassen-, Integrations- und Sammelregeln mit; eigene Karten weiter erst ab 500
- **Diagnosewerte (Punkt 237):** Gruppen auch aus der HA-Kategorie „Diagnose“ (nur unbenutzte, Muster trifft nur solche), deutsche Endungen wie `_signalstarke` oder `_paket_id`
- **Regelwerk-Check (Punkt 238):** beim Zusammenlegen keine doppelte Notiz mehr
- Die Integration ändert sich nur in der Versionsnummer

## 0.5.6b1 (Beta)
- **Regelwerk-Check im Reiter Regeln (Punkt 232):** prüft das bestehende Regelwerk – Gegenstück zum Reiter Empfehlungen, der nur neue Regeln vorschlägt. Kasten über der Tabelle mit Zählern und „Regeln vorher → nachher“, neue Spalte „Empfehlung“ mit einem Chip je Befund
  - rot: Regel unwirksam (setzt nirgends einen Wert) oder teilweise unwirksam (ein anderer Regeltyp hat Vorrang und setzt einen anderen Wert)
  - gelb: Muster doppelt, Regeln gleichen Typs mit gleichen Werten zusammenlegen, lange ID-Listen als Platzhalter, Event-Liste als `*`
  - grau: Muster ohne Entität, überflüssige Regel, meist überstimmt
- **Dialog je Befund:** Begründung, Vorschläge zur Wahl (bei „teilweise unwirksam“ ohne Vorauswahl: Ausnahme-Regel oder Werte angleichen), Liste „Änderungen am Regelwerk“ (gelöschte, neue, geänderte Regeln), Wirkung – „wirkungsneutral“ oder die betroffenen Entitäten mit Werten vorher und nachher. Der Knopf heißt wie die Aktion, z. B. „Regel R28 löschen“. Vor jeder Übernahme wird das Regelwerk gesichert; „Bewusst so“ blendet einen Befund aus
- Die Integration ändert sich nur in der Versionsnummer

## 0.5.5
Zusammenfassung der Testversionen 0.5.5b1 bis 0.5.5b14 (Einzelheiten darunter). Nach dem Update startet einmal eine neue Analyse (neuer Aufbau des Analyse-Speichers).
- **Neue Regeltypen:** `herkunft` (alles einer Integration, z. B. `unifi`) und `vielschreiber` (ab einer Schwelle in Zeilen je Tag, mit Hysterese – wer dazugehört, bleibt bis unter 80 % der Schwelle)
- **HA-Standard als Auffangregel:** Kurzzeit einstellbar; Hinweis im Reiter Empfehlungen nur bei der Grundeinstellung 10 Tage
- **Empfehlungen:** Vorschläge je Integration und je Geräteklasse statt vieler Einzelregeln; Kasten „Wer schreibt am meisten?“; Mehrfachauswahl mit „als passive Regeln anlegen“, „als aktive Regeln anlegen …“ (mit Warnprüfung) und „zu einer Regel zusammenfassen …“; Ersparnis unter 1 GB in MB; FAQ „In welcher Reihenfolge lege ich Regeln an?“
- **Prognose-Chart** an den DB-Größe-Kacheln, mit Vergangenheit und HA-Standard
- **Rangnummer der Regeln** (Stufe.Position) und einheitlich „X hat Vorrang vor: Y – Wert“
- **Tab Löschen:** Rückstand in Läufen, Spalte „Überhang (weitere Läufe)“ statt „fällig“ (zählte die States nicht), „Summe (excl. Attribute)“, Status als farbige Chips, Erklärung „Integration fehlt“
- **Reiter Events:** eine Spalte „Vorhaltezeit“ (Wert, Regel, wirksame Tage); Hinweis auf Event-Typen ohne eigene Event-Regel
- **Tooltips:** eigene Anzeige nach dem Schema „**Thema:** Inhalt“, kontextbezogen, Bedienhinweise je in eigener Zeile
- Zuwachs je Tag aus den 7 vollen Tagen vor heute; deaktivierte Entitäten mit eigenem Status; Spalte „Speicher frei (MB)“
- Die Integration ändert sich nur in der Versionsnummer; ihr Update über HACS ist optional

## 0.5.5b14 (Beta)
- **„hat Vorrang vor“ (Punkt 225):** einheitlich statt „überstimmt“ bzw. „gewinnt vor“, mit dem Wert der unterlegenen Regel – z. B. „EV:alle hat Vorrang vor: HA:standard – 90 Tage“; in der Regelmaske „R07 hat Vorrang (bei 12 Entitäten)“
- **Reiter Events (Punkte 226/227):** Regel, Vorhaltezeit und wirksame Tage in einer Spalte „Vorhaltezeit“ wie im Tab Entitäten, mit gemeinsamem Filter; Spalte Prognose entfällt
- **Reiter Prognosen je Regel (Punkt 224):** Block „Löschmenge sofort“ entfällt
- **Tooltips (Punkt 223):** Bedienhinweise wie „Klick:“ oder „Umschalt+Klick:“ stehen je in eigener Zeile, die Aktion fett

## 0.5.5b13 (Beta)
- **Löschplan: Überhang statt „fällig“ (Punkte 219, 222):** Die Spalte zählte die States nicht mit (Fehler seit 0.5.0). Jetzt „Überhang (weitere Läufe)“ – was dieser Lauf wegen der Obergrenzen nicht schafft; als eigene rote Spaltengruppe. Übersprungenes (Integration fehlt) zählt nicht dazu
- **Löschplan: Summe und Attribute (Punkt 221):** „Summe (excl. Attribute)“, „Attributzeilen (zus. zu Summe)“ direkt hinter der 5-Min-Statistik
- **„Integration fehlt“ erklärt (Punkt 222):** Tooltip – 5-Min-Statistik, Langzeit und Events löscht die App nur über die installierte und betriebsbereite Integration RS DB Hygiene
- **Event-Typen ohne eigene Regel (Punkt 204):** Hinweis im Reiter Events, unabhängig von der Menge, mit Knopf „Event-Regel für diese anlegen …“
- Tooltip-Thema auch unter fixierten Spalten richtig (Punkt 220)

## 0.5.5b12 (Beta)
- **Vielschreiber ohne Pendeln (Punkt 201):** Wer zu einer vielschreiber-Regel gehört, bleibt dabei, bis sein Zuwachs unter 80 % der Schwelle fällt (Hysterese, Stand je Analyse)
- **Empfehlungen per Massenauswahl (Punkte 212/213):** „als aktive Regeln anlegen …“ mit Warnprüfung vorab; „zu einer Regel zusammenfassen …“ – gleiche Regeltypen werden eine Regel, entity und glob eine glob-Regel, bei verschiedenen Kurzzeiten die längste oder je Kurzzeit eine Regel; ergibt sich genau eine Regel, öffnet sich die Regelmaske
- **Rückstand in Läufen (Punkt 200):** Tab Löschen schätzt, wie viele Läufe der Rückstand braucht; Tabelle Läufe mit Spalte „Rest danach (≈ Läufe)“
- **Tooltips (Punkte 215–218):** eigene Tooltip-Anzeige, überall nach dem Schema „**Thema:** Inhalt“ und kontextbezogen (Status-Chip im Löschplan, Kacheln nur ihre Zeile); Status im Löschplan als farbige Chips (grün vollständig, gelb teilweise, rot übersprungen)
- **Kleinigkeiten:** Spalten „Speicher frei (MB)“ / „Speicher (MB)“ statt „Platz“ (Punkt 209); Notiz der Empfehlungen „Empfehlung des RS DB HM“, ausgeschrieben im Tooltip (Punkt 211); neue FAQ „In welcher Reihenfolge lege ich Regeln an?“, verlinkt neben „Wer schreibt am meisten?“ (Punkt 214)

## 0.5.5b11 (Beta)
- **Empfehlungen je Integration (Punkt 205):** Ab 5 Einzelvorschlägen einer Integration (z. B. proxmoxve, unifi) kommt eine herkunft-Regel mit 30 Tagen statt vieler einzelner Regeln; nicht für Sammel-Integrationen wie mqtt, esphome oder template
- **Empfehlungen je Klasse (Punkt 208):** Mehrere Vorschläge derselben Geräteklasse (z. B. `sensor|frequency`) werden zu einer klasse-Regel, wenn die übrigen Entitäten der Klasse kaum verwendet werden; Uhrzeit-Sensoren (`time_date`) mit 1 Tag. Vorschläge für Integration oder Klasse entfallen, wenn sie eine heute kürzere Kurzzeit verlängern würden
- **„Nirgends verwendet“ nicht mehr für Automationen und Skripte (Punkt 206)**
- **Ersparnis in MB (Punkt 207):** unter 1 GB in MB, auch in der Summenzeile; „Ansehen“ filtert im Tab Entitäten nach Integration bzw. Klasse
- **Hinweis „HA-Standard aktiv“ (Punkt 210):** nur noch bei aktiver Regel mit 10 Tagen
- HACS-Prüfung (Validate) prüft wieder die Brand-Bilder

## 0.5.5b10 (Beta)
- **Rangnummer der Regeln (Punkt 199):** Jede Regel trägt ihren Rang als Stufe.Position – 0 Schutz, 1 E:, 2 entity, 3 glob, 4 klasse, 5 herkunft, 6 vielschreiber, 7 verwaist, 8 event, 99 HA-Standard. Zu sehen in der Löschtabelle (Spalte „Regel (Rang)“, Tooltip: gegen welche Regeln sie je Wert gewonnen hat) und im Reiter Regeln (Sortierung nach Rang = tatsächliche Vorrangfolge; ▲ verschiebt innerhalb der Stufe)
- **Statistik ohne Entität erklärt (Punkt 198):** Hinweis oben im Reiter – nur Anzeige, nie gelöscht, zählt nicht in Löschmenge und Prognose; endgültig entfernen in HA unter Entwicklerwerkzeuge → Statistiken

## 0.5.5b9 (Beta)
- **Regeltyp vielschreiber (Punkt 193):** Muster ist eine Schwelle in Zeilen je Tag (z. B. `1000`), optional mit Entity-Mustern als Einschränkung. Trifft aktive Entitäten ab dieser Schreibrate (ohne Zähler) – dynamisch nach jeder Analyse. Rang nach herkunft, vor verwaist
- **Regeltyp herkunft (Punkt 196):** alles einer Integration (z. B. `unifi`, `mobile_app`), Auswahl als Liste wie bei klasse; ohne Zähler und verwaiste, Rang nach klasse. Der Analyse-Cache kennt dafür die Integration je Entität (neuer Aufbau → nach dem Update einmal neue Analyse)
- **Wer schreibt am meisten? (Punkt 194):** Kasten im Reiter Empfehlungen – Top 10/25/50/100/250 mit Anteil am Zuwachs, Schwelle und Ersparnis bei wählbarer Kurzzeit; je Stufe „als Vielschreiber-Regel“ oder „als entity-Regel“
- **Empfehlungen mit Mehrfachauswahl (Punkt 195):** Auswahlspalte und Banner „als passive Regeln anlegen“ / „ignorieren“
- **Zuwachs je Tag aus 7 vollen Tagen (Punkt 192):** Spalte Zuwachs, Prognose und Empfehlungen rechnen mit dem Mittel der 7 vollen Kalendertage vor heute (fest ÷ 7) statt mit den letzten 24 Stunden; Events ebenso
- **Spalte „Platz frei (MB)“ (Punkt 197):** ersetzt im Tab Entitäten die Spalte „Attribute (MB)“ – Platz der ganzen Löschmenge sofort (States, 5-Min, Langzeit, Attribute), direkt neben der Summe

## 0.5.5b8 (Beta)
- **Prognose-Chart mit HA-Standard (Punkt 191, ersetzt Punkt 180):** Gelb und Grün rechnen die Regel HA:standard in ihrer eingestellten Kurzzeit mit – Grün immer, Gelb nur, wenn sie aktiv ist (oder mit Haken „passive Regeln mitrechnen“). Grau („nur HA-Standard“) bleibt fest bei 10 Tagen als Vergleich mit HA in der Grundeinstellung

## 0.5.5b7 (Beta)
- **HA-Standard als Auffangregel (Punkt 190):** Die Kurzzeit der Regel HA:standard ist einstellbar (Klick auf die Regel, nur Dauer; gilt auch für die Events, Langzeit bleibt unbegrenzt). Mit z. B. 90 Tagen fängt sie alles ohne eigene Regel auf – mit niedrigstem Rang und auch für Zähler, anders als eine glob-Regel `*`, die alle klasse-Regeln überstimmt. Die Linie „nur HA-Standard“ im Prognose-Verlauf rechnet weiter mit 10 Tagen
- **GUI hängt nach Wechsel des Prognosezeitraums (Punkt 189):** Gleichzeitige Anfragen rechnen denselben Probelauf nicht mehr mehrfach parallel; Rechnungen laufen nacheinander, wartende Anfragen übernehmen das Ergebnis

## 0.5.5b6 (Beta)
- **Prognose-Chart mit Vergangenheit (Punkt 188):** Links von „heute“ zeigt eine rote, durchgezogene Linie die bisherige DB-Größe aus der Langzeitstatistik des Integrations-Sensors „DB-Größe“ (Tagesmittel, höchstens 2 Jahre); eigener Legendeneintrag, per Klick ausblendbar, Tooltip je Tag. Die Prognoselinien sind gestrichelt und 1 px dick, „ohne Regeln“ ist violett statt rot

## 0.5.5b5 (Beta)
- **Deaktivierte Entitäten (Punkte 185/186):** Eigener Entitäts-Status „deaktiviert“ (in der Registry abgeschaltet, ohne Zustand) statt „aktiv“; Filter, Summenzeile und Hilfe kennen ihn. Die Regelart `deaktiviert` im Typ verwaist trifft sie (`alle` gilt nur für echte Verwaiste). Ihr Statistik-Eintrag bleibt auch bei Langzeit „keine“ erhalten; die Prognose rechnet keinen Zuwachs mehr für sie
- **Klasse und Einheit ohne Zustand (185):** Bei Entitäten ohne Zustand (deaktivierte) kommen device_class, state_class und Einheit aus der Registry – die Spalte Klasse ist gefüllt, klasse-Regeln und der Zähler-Schutz greifen. Die erste Analyse nach dem Update läuft automatisch (Cache-Aufbau 6)

## 0.5.5b4 (Beta)
- **Logo:** Der Schriftzug „DB Hygiene Manager“ im Kopf ist im dunklen Modus jetzt kräftig dunkelrot statt hellrot

## 0.5.5b3 (Beta)
- **Prognose-Chart:** Die Linien „eigene Regeln“ (gelb, grün) rechnen ohne die Regel HA-Standard – sie zeigen, was die eigenen Regeln allein bewirken
- **Empfehlungen:** Hinweis, solange HA-Standard aktiv ist – dann entfallen alle Vorschläge mit mehr als 10 Tagen; neue FAQ dazu im Reiter Hilfe
- **Regeln verwalten:** Stände mit genau dem Inhalt der Startregeln tragen den Vermerk „= Startregeln“ (aktuell und in der Sicherungsliste)
- **Regelmaske:** Beim Typ entity zeigt die Vorschlagsliste bei Platzhaltern „trifft keine Entität“ mit Knopf „Typ auf glob ändern“; neuer Knopf „alle … als Entity-IDs übernehmen“ übernimmt alle Treffer eines Musters als genaue IDs – auch Zähler

## 0.5.5b2 (Beta)
- **Prognose-Chart:** Klick auf eine Kachel der Spalte „DB-Größe“ zeigt die erwartete Entwicklung der DB in Monatsschritten über den Prognosezeitraum – ohne Regeln, nur HA-Standard, eigene aktive Regeln (passive mit Haken „passive Regeln mitrechnen“) und eigene Regeln aktiv + passiv; Monatswerte beim Überfahren, Linien per Legende ausblendbar

## 0.5.5b1 (Beta)
- **Beta-Version, nur auf dem Branch `beta`:** Stand wie 0.5.4, Grundlage für die nächsten Testversionen (noch keine neuen Punkte)

## 0.5.4
Zusammenfassung der Testversionen 0.5.4b1 bis 0.5.4b7 und des Nachtrags (Einzelheiten darunter).
- **Neuer Reiter „Empfehlungen“:** Regelvorschläge aus der letzten Analyse – gleichartige Entitäten als ein Muster, Vielschreiber, große Attribute, nirgends verwendete und deaktivierte Entitäten, verwaiste ohne Regel, Event-Typen ohne Event-Regel; je mit Treffern, Löschmenge sofort und Ersparnis, Hinweis auf passende passive Regeln. „Übernehmen …“ öffnet die Regelmaske ausgefüllt und passiv, „ignorieren“ merkt sich die App. Nie für Zähler, geschützte Entitäten oder Quellen von Energie-Dashboard und Helfern; die Langzeit bleibt unverändert
- **Einfachere Regelanlage:** Live-Vorschau mit Treffern, Löschmenge sofort und Ersparnis; viele einzelne IDs werden zu Mustern verdichtet; „Regel für gleichartige“ im Entitäts-Dialog; Autovervollständigung im Musterfeld; Schnellknöpfe für die Werte; Regeltypen im Klartext, der Typ ergibt sich aus den Mustern; beim Typ „klasse“ Auswahl aus allen vorhandenen Klassen
- **Neue Spalte „Klasse“** (device_class) im Tab Entitäten, auch im CSV-Export
- **Auswahl im Tab Entitäten** gilt nur für den aktuellen Filter
- **Verbindungswächter:** Ist die App nicht erreichbar, zeigt die Oberfläche ein rotes Banner und sperrt ändernde Knöpfe; neben dem Logo steht die Version
- **Logo und Icons:** neues Logo in der Oberfläche (Schrift im Rot des Piktogramms), eigene Icons für App und Integration (bei der Integration ab Home Assistant 2026.3)
- Tab Löschen: die Knöpfe zur Tabelle stehen direkt über der Tabelle
- Die Integration ändert sich nur bei Icons und Logo; ihr Update über HACS ist dafür nötig, sonst optional

## Nachtrag zu 0.5.4 (nach 0.5.4b7, ohne eigene Beta)
- Logo: Schrift „DB Hygiene Manager“ im Rot des Piktogramms (#5c0000; im dunklen Modus bleibt das hellere Rot); Reiter „Optimierungen“ heißt jetzt „Empfehlungen“

## 0.5.4b7 (Beta)
- **Neuer Reiter „Optimierungen“ (Punkt 176):** Regelvorschläge aus der letzten Analyse – Gruppen gleichartiger Entitäten als ein Muster, Vielschreiber, große Attribute, nirgends verwendete und deaktivierte Entitäten, verwaiste ohne Regel, Event-Typen ohne Event-Regel. Je Vorschlag Treffer, Zuwachs, Löschmenge sofort und Ersparnis im Prognosezeitraum; Hinweis, wenn eine passive Regel die Daten schon abdeckt. „Übernehmen …“ öffnet die Regelmaske ausgefüllt und passiv, „ignorieren“ merkt sich die App. Nie vorgeschlagen werden Zähler, geschützte Entitäten und Quellen des Energie-Dashboards oder von Helfern; die Langzeit bleibt unverändert
- **Live-Vorschau in der Regelmaske (Punkt 170):** Treffer, Überstimmungen, zusätzliche Löschmenge sofort und Ersparnis erscheinen beim Eingeben; der Knopf „Treffer anzeigen“ entfällt
- **Auswahl zu Mustern verdichten (Punkt 171):** Bei vielen einzelnen IDs schlägt die Maske Muster mit Platzhaltern vor, die genau dieselben Entitäten treffen
- **„Regel für gleichartige“ (Punkt 172):** Im Entitäts-Dialog Knöpfe für gleiches Präfix, gleiche Endung und gleiche Klasse, je mit Trefferzahl
- **Autovervollständigung (Punkt 173)** im Musterfeld, **Schnellknöpfe (Punkt 174)** für Kurzzeit und Langzeit, **Regeltypen im Klartext (Punkt 175)**; bei neuen Regeln ergibt sich der Typ aus den Mustern
- Nur die App ändert sich. Die Integration bekommt nur die neue Versionsnummer

## 0.5.4b6 (Beta)
- **Auswahl gilt nur für den aktuellen Filter (Punkt 169):** Ändert sich ein Filter im Tab Entitäten (Spaltenfilter, Domain, Regel-Filter, „nur mit Hinweis/Schutz“, Gerät), werden ausgewählte Entitäten abgewählt, die nicht mehr passen; die Leiste meldet, wie viele. Sortieren und Blättern lassen die Auswahl unverändert. „Regel/Schutz aus Auswahl anlegen“ und „Auswahl als CSV“ nehmen damit keine ausgefilterten Entitäten mehr mit
- Nur die App ändert sich. Die Integration bekommt nur die neue Versionsnummer

## 0.5.4b5 (Beta)
- **Regelmaske, Typ klasse (Punkt 168, Korrektur zu 166):** Eine lange Klassen-Auswahl macht die Maske nicht mehr breiter als das Fenster (ID, Name und Typ blieben sonst unerreichbar). Beim Wechsel auf „klasse“ werden Entity-IDs (z. B. aus „Regel aus Auswahl anlegen“) in ihre Klassen umgesetzt statt als ungültige Muster übernommen; beim Wechsel zurück stehen die vorherigen Muster wieder da
- Nur die App ändert sich. Die Integration bekommt nur die neue Versionsnummer

## 0.5.4b4 (Beta)
- **Neue Spalte „Klasse“ (Punkt 167):** Tab Entitäten, Gruppe Stammdaten, hinter „Gerät / Herkunft“: die `device_class` der Entität. Sortierbar, Filter als Auswahl (alle vorkommenden Klassen oder „ohne Klasse“); sichtbar in den Ansichten Standard und States & Statistik. Auch im CSV-Export und im Regel-Dialog der Entität
- **Klassen-Auswahl in der Regelmaske (Punkt 166):** Beim Typ „klasse“ werden die Klassen nicht mehr eingetippt, sondern aus einer aufklappbaren Liste gewählt (Mehrfachauswahl, mit Suche). Je Klasse steht die Anzahl aktiver Entitäten, davon Zähler (vom Zähler-Schutz ausgenommen). Gespeicherte Klassen, die die Analyse nicht mehr kennt, bleiben markiert in der Liste
- Nur die App ändert sich. Die Integration bekommt nur die neue Versionsnummer

## 0.5.4b3 (Beta)
- **Logo (Punkt 165):** Die Oberfläche zeigt oben das neue Logo statt der Überschrift, daneben die Version; der Knopf „Analyse starten“ ist genauso hoch wie das Logo
- **Icons:** App und Integration haben eigene Icons und Logos (im App-Store bzw. ab Home Assistant 2026.3 bei der Integration)
- Die Integration ändert sich sonst nicht; ihr Update über HACS ist nur für das Icon nötig

## 0.5.4b2 (Beta)
- **Verbindungswächter (Punkt 164):** Ist die App nicht erreichbar (gestoppt, Neustart), zeigt die Oberfläche ein rotes Banner und sperrt alle ändernden Knöpfe; Speichern wird abgewiesen. Sobald die App wieder antwortet, verschwindet das Banner und die Daten werden neu geladen
- **Kennung (Punkt 164):** Neben der Überschrift steht die Version, bei der Beta auffällig als „Beta 0.5.4b2“; der Fenstertitel der Beta endet auf „(Beta)“
- **Tab Löschen (Punkt 163):** „Filter zurücksetzen“, „Spaltenbreiten zurücksetzen“, „Spalten …“ und „CSV“ stehen jetzt direkt über der Tabelle; oben bleiben „Umfang“ und „Plan neu laden“
- Nur die App ändert sich. Die Integration bekommt nur die neue Versionsnummer

## 0.5.4b1 (Beta)
- **Beta-Version, nur auf dem Branch `beta`:** Stand wie 0.5.3, Grundlage für die nächsten Testversionen (noch keine neuen Punkte)

## 0.5.3
Zusammenfassung der Testversionen 0.5.3b1 bis 0.5.3b7 (Einzelheiten darunter).
- **Neue Startregel HA-Standard:** bildet das Löschverhalten von Home Assistant in der Grundeinstellung ab (10 Tage, Langzeit unbegrenzt); bei bestehenden Installationen passiv ergänzt, nicht löschbar
- **Prüfung der Recorder-Einrichtung:** Banner mit Verweis auf die neue Hilfe-FAQ „Erstinbetriebnahme“, wenn `auto_purge`/`auto_repack` nicht auf false stehen oder `purge_keep_days` unter 10 Jahren liegt
- **Nachtlauf nach Mitternacht:** Stammt die Analyse vom Vortag, analysiert die App vor dem Lauf neu
- **Neues Aussehen aller Tabellen:** farbige Spaltengruppen passend zu den Kacheln, zweizeilige Spaltenköpfe, schlanke Summenzeile, fixierte erste Spalte(n), Spaltendialog nach Gruppen mit Ansichten; neue Spalte „5-Min (Zeilen)“
- **Regel-Chips** öffnen die Regel; eigene Regeln erscheinen als „E“
- **Bedienung:** Reiter mit farbiger Oberkante in neuer Reihenfolge („Löschprotokolle“), Knopf „Analyse starten“ im Kachel-Stil, im Tab Löschen bleibt „Jetzt ausführen“ beim Scrollen stehen und erklärt im Tooltip den Umfang
- Kürzere Spaltentitel; der CSV-Export der Tabellen übernimmt sie
- Die Integration ändert sich nicht, nur ihre Versionsnummer; ihr Update über HACS ist optional

## 0.5.3b7 (Beta)
- **Tab Löschen:** Der Knopf „Jetzt ausführen“ erklärt im Tooltip, dass er den ganzen Plan des gewählten Umfangs löscht und die Tabellenfilter nur die Anzeige betreffen; ist im Umfang eine einzelne Regel gewählt, steht daneben ein Hinweis (Punkt 161). Der Text „Letzter Lauf …“ neben dem Knopf entfällt (Punkt 162)
- Nur die App ändert sich. Die Integration bekommt nur die neue Versionsnummer

## 0.5.3b6 (Beta)
- **Behoben (Punkt 160):** Bei eigenen Regeln (E:…) verdrängte die lange Regel-ID im Chip die Vorhaltezeit in den Spalten Kurzzeit/Langzeit. Der Chip zeigt jetzt nur „E“ (volle ID im Tooltip); Chips sind höchstens etwa 8 Zeichen breit
- Nur die App ändert sich. Die Integration bekommt nur die neue Versionsnummer

## 0.5.3b5 (Beta)
- **Reiter (Punkt 158):** neue Reihenfolge Entitäten, Events, Statistik ohne Entität, Regeln, Löschen, Löschprotokolle, Prognosen je Regel; „Regeln“ mit gelber Oberkante wie Löschen; „Löschprotokoll“ heißt jetzt „Löschprotokolle“
- Behoben: In der Überschrift wurden „g“ und „y“ unten abgeschnitten (Punkt 159)
- Nur die App ändert sich. Die Integration bekommt nur die neue Versionsnummer

## 0.5.3b4 (Beta)
- **Alle Tabellen im Look & Feel des Tabs Entitäten (Punkte 144–151):** Events, Regeln, Prognosen je Regel, Statistik ohne Entität, Löschen, Löschprotokoll (Läufe, Lauf-Details, Monatssumme) haben jetzt farbige Spaltengruppen (Stammdaten/Lauf blau, Vorhaltezeiten/Wirkung/Plan zweites Blau, Istzustand rot, Löschmenge/Gelöscht gelb, Prognose grün), zweizeilige Spaltenköpfe, eine schlanke Summenzeile, Filter in zwei Ebenen, fixierte erste Spalte(n) und einen nach Gruppen geordneten Spaltendialog
- Kürzere Spaltentitel nach dem Muster „Titel / Zusatz“ (z. B. „States“ statt „davon States“); der CSV-Export übernimmt die neuen Titel
- Tab Events: Regel-Chip öffnet die Regel
- Knopf „Analyse starten“ im Stil der Kacheln (rot, Rahmen signalrot), 40 px breiter, unten bündig mit der Unterkante des „g“ der Überschrift und rechts bündig mit den Kacheln (Punkt 156)
- Reiter: Oberkante in der Farbe ihres Inhalts wie Kacheln und Spaltengruppen (Istzustand rot, Regeln blau, Prognosen grün, Löschen gelb) (Punkt 157)
- Tab Löschen: Beim Scrollen bleibt der Knopf „Jetzt ausführen“ oben stehen, der Text darüber verschwindet (Punkt 155)
- Tab Entitäten: Die Ansicht „Attribute“ im Spaltendialog zeigt auch die Kurzzeit (sie gilt für die Attribute) und die Attributzeilen, die mit den States wegfallen (Punkt 154)
- Zwischen den Knöpfen oben und der Tabelle bleiben immer 8 px Abstand, auch beim Scrollen (Punkte 152/153)
- Die Zeile mit Anzahl und Bereich über den Tabellen entfällt (die Anzahl steht in der Summenzeile); sie erscheint nur noch für Gerätefilter, Warnungen und die Auswahl „Zeilen“ (Punkt 153)
- Nur die App ändert sich. Die Integration bekommt nur die neue Versionsnummer

## 0.5.3b3 (Beta)
- **Tab Entitäten:** Summenzeile schlanker – je Spalte nur noch ein Wert, die Gesamtzahl in Klammern nur bei gesetztem Filter, Details im Tooltip (Punkt 139). Die Spalte „Entität“ bleibt beim Scrollen nach rechts stehen (Punkt 140). Dezente Trennlinie in der Gruppenfarbe zwischen Kopf und Daten, Kopf etwas kräftiger getönt (Punkt 142)
- **Regel-Chip:** Ein Klick auf den Chip einer Regel (z. B. „R32“) in Kurzzeit/Langzeit öffnet jetzt die Maske dieser Regel statt der Filtermaske; „Std.“ ist nicht mehr anklickbar; der Chip wird nicht mehr abgeschnitten (Punkt 143)
- **HA-Standard:** Symbol von Home Assistant (Material Design Icons) im HA-Blau statt Haus-Emoji (Punkt 141)
- Nur die App ändert sich. Die Integration bekommt nur die neue Versionsnummer

## 0.5.3b2 (Beta)
- **Prüfung der Recorder-Einrichtung (Punkt 133):** Beim Start, bei jeder Änderung der configuration.yaml und vor jeder Analyse prüft die App, ob `auto_purge: false`, `auto_repack: false` und `purge_keep_days` (mindestens 3650 Tage) gesetzt sind und `db_url` – falls vorhanden – auf die SQLite-Datei zeigt. Fehlt etwas, erscheint ein Banner mit Verweis auf die Hilfe. `recorder: !include …` wird mitgelesen
- **Hilfe:** neue erste FAQ „Erstinbetriebnahme“ mit Beispielen für die configuration.yaml und die beiden Automationen Löschlauf und Verdichten (Punkt 134)
- **Tab Entitäten (Punkt 132):** jede Spaltengruppe in eigener Farbe (Stammdaten und Vorhaltezeiten blau, Istzustand rot und Löschmenge sofort gelb wie die Kachelzeilen), Gruppennamen größer, Spaltenköpfe zweizeilig (Titel, darunter Zusatz bzw. Einheit). Die Gruppe „Aktuell“ heißt jetzt „Istzustand“. Die Statusspalte heißt „Entitäts-Status“ (Punkt 128)
- **Tab Entitäten (Punkt 135):** neue Spalte „5-Min (Zeilen)“, neue Ansicht „States & Statistik“ im Spaltendialog; der Dialog ist nach Gruppen geordnet, die Ansichtsknöpfe sind deutlicher und zeigen, welche Ansicht gerade gilt
- **Tab Entitäten (Punkt 136):** In der Filterzeile stehen Auswahlfelder oben und Textfelder unten, jeweils auf einer Linie
- **Tab Entitäten (Punkt 137):** Die Auswahlspalte (☐) gehört farblich zum Block Stammdaten
- **Hilfe (Punkt 138):** In der FAQ sind die Antworten unter jeder Frage eingerückt
- Behoben: Seit 0.5.3b1 fehlten im Tab Entitäten die Griffe zum Ändern der Spaltenbreite an der richtigen Stelle (die Gruppenzeile war die erste Kopfzeile)
- Nur die App ändert sich. Die Integration bekommt nur die neue Versionsnummer

## 0.5.3b1 (Beta)
- **Beta-Version, nur auf dem Branch `beta`:** Normale Nutzer sehen sie nicht; die Integration ist als GitHub-Pre-Release vorgesehen
- **Neue Startregel HA-Standard (Punkt 127):** Regel `HA:standard` bildet das Löschverhalten von Home Assistant in der Grundeinstellung ab (10 Tage für States, 5-Min-Statistik, Attribute und Events, Langzeit unbegrenzt). Sie ist bei einer Neuinstallation aktiv, bei bestehenden Installationen wird sie passiv ergänzt. Name, Muster und Werte sind fest; sie lässt sich nicht entfernen, nur passiv schalten. Niedrigster Rang: Jede andere Regel geht vor. Ist sie aktiv, warnt die App vor einem Löschlauf aus dem Tab Löschen, dass sie im HA-Standard läuft
- **Lauf aus HA nach Mitternacht (Punkt 126):** Stammt die Analyse von einem früheren Kalendertag, analysiert die App vor dem Lauf neu. Bisher überging der Nachtlauf Regeln, die am Vortag schon bereinigt waren, und holte sie erst in der folgenden Nacht nach
- **Tab Entitäten:** neue Spaltenreihenfolge in vier Gruppen (Stammdaten, Vorhaltezeiten, Aktuell, Löschmenge sofort) mit Gruppenzeile über den Spaltenköpfen (Punkt 130). Die Statusspalte heißt wie im Tab Löschen „Entität“ und hat einen Tooltip (Punkt 128). Klick auf das Label in Kurzzeit/Langzeit öffnet die Filtermaske der Spalte, vorbelegt mit dem angeklickten Wert (Punkt 129)
- Nur die App ändert sich. Die Integration bekommt nur die neue Versionsnummer

## 0.5.2
- **Regeln verwalten (Punkte 123, 124):** neuer Knopf im Reiter Regeln. Darüber lassen sich die Regeln als JSON exportieren und importieren (mit Prüfung, Vorschau und Rückfrage), auf die Startregeln zurücksetzen und frühere Stände wiederherstellen. Vor jedem Ersetzen sichert die App die bisherigen Regeln; die letzten 10 Sicherungen bleiben. Solange ein Löschlauf läuft, ist das Ersetzen gesperrt
- **Knopf „Analyse starten“ (Punkt 125):** doppelt so breit wie hoch. Der Stand-Text daneben entfällt; der Stand steht jetzt im Tooltip und in der Rückfrage. Ist eine Analyse veraltet, zeigt ein gelbes Ausrufezeichen am Knopf das an
- Hilfe: zwei neue FAQ (Regeln von vorn, Regeln mitnehmen)
- Nur die App ändert sich. Die Integration bekommt nur die neue Versionsnummer; der HA-Neustart für ihr HACS-Update kann bis zum nächsten geplanten Neustart warten

## 0.5.1
- **Häkchen und Scrollbalken im App-Design (Punkt 122):** Checkboxen zeigen das Blau der App, Scrollbalken den Grauton der Reiterränder; im dunklen Modus sind beide dunkel statt weiß
- Nur die Web-GUI ändert sich. Die Integration bekommt nur die neue Versionsnummer; ihr Update in HACS ist inhaltlich gleich, der dafür gemeldete HA-Neustart kann bis zum nächsten geplanten Neustart warten

## 0.5.0
- **Neue Heimat GitHub:** App über das App-Store-Repository, Integration über HACS – Updates kommen ab jetzt über HA bzw. HACS
- App und Integration haben ab jetzt dieselbe Versionsnummer
- Funktional unverändert gegenüber App 0.4.12 und Integration 0.4.5
- **Umstieg von der lokalen App:** neue App-Kennung, deshalb einmalig Regeln und Löschprotokoll übernehmen; die Integration findet die neue App selbst

## 0.4.12
- **Löschen nach vollen Kalendertagen (Punkt 121):** Die Grenze ist jetzt immer Mitternacht (Ortszeit) statt „jetzt minus N × 24 Stunden“. Vorhaltung 14 Tage = heute plus 14 volle Tage; Kurzzeit „keine“ = alles vor heute 0:00. Gilt für States, 5-Min-Statistik, Langzeit und Events
- **Braucht die Integration RS DB Hygiene 0.4.5 und danach einen HA-Neustart.** Bis dahin löscht die App wie bisher („Grenze: jetzt − keep_days“ im Tab Löschen)
- Analyse und Plan zählen in lokalen Kalendertagen statt in UTC-Tagen; nach dem Update läuft einmal automatisch eine Analyse

## 0.4.11
- **„erster“ und „letzter“ über alle Datenarten (Punkte 118, 120):** Die Spalten im Tab Entitäten heißen jetzt „erster/letzter (States, 5-Min, Langzeit)“ und zeigen den frühesten bzw. spätesten Zeitstempel aus States, 5-Min-Statistik und Langzeit (bisher nur States); der Tooltip der Zelle zeigt die Zeiten je Datenart, das CSV hat sie als eigene Spalten. Nach dem Update läuft einmal automatisch eine Analyse (neuer Cache-Aufbau)
- **Hilfe (Punkt 119):** Verweise im Text springen direkt zum Thema (Abschnitt öffnet sich, Ziel wird kurz hervorgehoben); „Häufige Fragen“ heißt jetzt „FAQ“

## 0.4.10
- **Spalte „Labels“ im Tab Entitäten (Punkt 115):** HA-Labels der Entität und ihres Geräts, Tooltip „an der Entität“ / „am Gerät“; Klick auf ein Label filtert danach, sortierbar, im CSV – so lassen sich z. B. alle Präsenzmelder auf einmal auswählen
- **Löschtabelle (Punkte 113, 114):** Tooltip je Zelle „Vorhaltung · in diesem Lauf“ erklärt die Kürzel mit den Werten der Zeile; Spalte „Status“ heißt jetzt „Entität“ und zeigt „verwaist (gelöscht)“
- **Backup-Pause im Löschprotokoll (Punkt 116):** neue Spalte „davon Backup-Pause“; auch in den Einzelheiten und im Tab Löschen beim letzten Lauf
- **Ruhigeres App-Protokoll (Punkt 117):** langsame Schritte erst ab 10 s als Warnung, darunter als Info
- **Hilfe:** neue Fragen zu „passiv“ in der Löschtabelle und zu Backups während eines Laufs; Backup-Zeile berichtigt

## 0.4.9
- **Reiter „Hilfe“ (Punkt 112):** rechts in der Reiterleiste – Einstieg, Datenarten, Werte einer Vorhaltezeit, Regeln und Rangfolge, Löschlauf, Sicherheit, häufige Fragen
- **Regeltyp „Schutz“ (Punkt 111):** Entitäten nie kürzen – höchster Rang (auch vor E:-Regeln), Kurzzeit global und Langzeit unbegrenzt fest, Platzhalter erlaubt, gilt auch für Verwaiste und Zähler; 🔒 in den Tabellen; „Schutz aus Auswahl anlegen“ im Tab Entitäten
- **Backups (Punkt 110):** Läuft ein Backup, wartet ein Löschlauf (bis 2 h), statt nach 10 min mit „Stillstand“ abzubrechen; ein neuer Lauf startet erst danach
- **Gesprächigeres App-Protokoll (Punkt 109):** Löschlauf jede Minute mit Fortschritt, Analysen je Schritt und alle 30 s ein Lebenszeichen
- **Status für HA hängt nicht mehr (Punkt 108):** Die App antwortet sofort aus dem letzten Stand und rechnet im Hintergrund nach; langsame Schritte stehen im Protokoll
- **Platzhalter bei Typ entity (Punkt 106):** Rückfrage beim Speichern („auf glob ändern?“) und Hinweis in der Regeltabelle
- **Knopf „Analyse starten“ rot (Punkt 107)**, lange IDs in Dialogen brechen um (Punkt 105)
- **Integration 0.4.4:** einzelne Aussetzer der App machen die Entitäten nicht mehr sofort „nicht verfügbar“ (erst nach 3 Fehlschlägen), Fehlermeldungen mit Typ – **HA-Neustart nötig**

## 0.4.8
- **Werte ändern in der Mehrfachauswahl (Punkt 104):** Tab Regeln, „Werte ändern …“ setzt Kurzzeit und/oder Langzeit aller ausgewählten Regeln in einer Maske („unverändert lassen“, „nicht setzen“ oder ein Wert), mit Rückfrage und Warnungen je Regel
- **„wirksam“ und Löschmenge sofort mit purge_keep_days (Punkt 102):** Bisher rechneten sie mit dem Prognosezeitraum (z. B. „wirksam 365“ bei Events trotz purge_keep_days 7300). Jetzt gilt überall purge_keep_days wie im Löschlauf; nur die Prognose rechnet höchstens mit dem Prognosezeitraum
- **Untergrenze 1 Tag (Punkt 100):** Kurzzeit „keine“ zählt in Kacheln, Prognosen und Entitäten wie im Löschlauf erst ab 1 Tag; der Tab Löschen nennt Zeilen, die deshalb noch warten
- **configuration.yaml hat Vorrang (Punkt 103):** Die App-Option purge_keep_days wirkt nur noch, wenn sie kleiner ist; ein größerer Wert wird ignoriert (Hinweis im Banner). Neuer Hilfetext, empfohlen ist 0
- **Prognosen je Regel (Punkt 101):** Spalten heißen „Entitäten mit Kurzzeit/Langzeit aus dieser Regel“
- Integration unverändert (0.4.3) – kein HA-Neustart nötig

## 0.4.7
- **Regeln direkt öffnen (Punkt 97):** Im Tab Löschen öffnet ein Klick auf einen Regel-Chip die Regel zum Bearbeiten, in „Prognosen je Regel“ ein Klick auf die Zeile bzw. den Chip
- **Kopfzeile (Punkt 98):** 10 px mehr Abstand zum Kachelblock; „Analyse starten“ als quadratischer Knopf (zweizeilig) in der Höhe der Überschrift, alles senkrecht mittig
- **Reiter (Punkt 99):** Schrift größer (16,5 px)
- Integration unverändert (0.4.3) – kein HA-Neustart nötig

## 0.4.6
- **Regeln entfernen (Punkt 93):** in der Mehrfachauswahl im Tab Regeln der Knopf „Entfernen“, mit Rückfrage; es ändert sich nur die Regeldatei, keine Daten
- **Tabellenköpfe (Punkt 94):** Titel etwas größer (14,5 px) und immer oben ausgerichtet
- **Reiter (Punkt 95):** Text aller Reiter fett
- **Kopfzeile (Punkt 96):** „Analyse starten“ ganz rechts, der Stand links davor in derselben Zeile („Analyse Stand … · vor … · **Laufzeit**“), mittig zwischen Seitenrand und Kachelblock. Bei schmalen Fenstern bleibt alles rechts; Überschrift und Stand werden gekürzt, der volle Text steht im Tooltip
- Integration unverändert (0.4.3) – kein HA-Neustart nötig

## 0.4.5
- **Ein Knopf „Analyse starten“ (Punkt 90):** rechts in der Kopfzeile; führt die Analyse und direkt danach die Attribut-Analyse aus (Fortschritt „Schritt 1/2“, „2/2“). Darunter der Stand der zuletzt gelaufenen Analyse und fett die Laufzeit beider zusammen; orange, wenn die Attribut-Analyse älter als 7 Tage ist. Überschrift jetzt „RS DB Hygiene Manager“. Die Knöpfe der Integration in HA bleiben getrennt
- **Massenauswahl in Entitäten und Events (Punkt 91):** Spalte „Auswahl“ mit Kästchen; im Kopf wählt es bei Entitäten die angezeigte Seite, in der Leiste gibt es „alle N gefilterten auswählen“. Aktionen: „Regel aus Auswahl anlegen“ und „Auswahl als CSV“ (Entitäten), „Event-Regel aus Auswahl anlegen“ (Events). Im Tab Regeln entfällt „Auswahl aufheben“
- **Tabellenköpfe (Punkt 92):** Titel in allen Tabellen größer, fett und in Textfarbe; ein Klammerteil bleibt klein und grau
- Integration unverändert (0.4.3) – kein HA-Neustart nötig

## 0.4.4
- **Fehler behoben (Punkt 87):** Die Konfiguration ließ sich nach dem Update auf 0.4.3 nicht speichern („Missing option loeschen_max_zeilen_b“). Die Option ist jetzt optional; ohne Wert gilt 2.000.000
- **Banner (Punkte 88, 89):** je Hinweis ein eigenes Banner, der Titel fett („Löschen gesperrt:“, „Automatik gesperrt:“, „purge_keep_days:“, „Regeln länger als purge_keep_days:“); richtige Fälle im Text („mit 7.300 Tagen“)
- **Reiterleiste ohne senkrechten Scrollbalken (Punkt 80)**; bei schmalen Fenstern bleibt das waagerechte Blättern
- **Lange Spaltenköpfe** brechen in allen Tabellen um, statt abgeschnitten zu werden (Punkt 78)
- **Tab Löschen (Punkt 75):** „Dieser Lauf“, Rückfrage und Sensor „Geplante Zeilen“ nennen je Tabelle nur, was in diesem Lauf gelöscht wird; dazu „Insgesamt fällig (alle Tabellen)“
- **Monatssumme (Punkt 76):** Bei Paketen mit genau einer Entität bzw. einem Event-Typ zählt die tatsächlich gelöschte Zahl (gilt für neue Läufe)
- **Texte (Punkt 77):** Startmeldung, Beschreibung und Hauptschalter nennen die Läufe aus HA (Automatik)
- Die Integration bleibt 0.4.3 – kein HA-Neustart nötig

## 0.4.3
- **Kachelraster oben (Punkt 86):** 3 Zeilen (Istzustand, Löschmenge sofort, Prognose) × 7 Spalten (DB-Größe, Datenzeilen gesamt, States/5-Min, Langzeit, Events, Attribute, Verwaist) mit dezent rot/gelb/grün abgestuften Rahmen. Kein waagerechtes Scrollen: Bei schmalen Fenstern werden Zahlen und Köpfe gekürzt, der volle Wert steht im Tooltip
- **Prüfung purge_keep_days (Punkt 85):** Der Infotext „HA Recordereinstellung …“ im Kopf entfällt. Ist purge_keep_days in der configuration.yaml kleiner als die App-Option oder als die Kurzzeit bzw. Event-Vorhaltezeit aktiver Regeln, erscheint ein Hinweis im gelben Banner mit Lösungsweg (auch beim Start im App-Log)
- **Statistik und Events mit eigener Obergrenze (Punkt 82):** neue Option „Höchstens gelöschte Zeilen pro Lauf (Statistik und Events)“, Standard 2.000.000. Stufe B läuft zuerst und kommt so auch bei großem States-Rückstand an die Reihe
- **Frischer Plan (Punkt 83):** Läufe aus HA analysieren vorher neu, wenn die Analyse älter als 6 h ist oder sich purge_keep_days geändert hat. Darf der Lauf danach nicht starten, steht „nicht gestartet“ im Löschprotokoll (die Automation bekommt trotzdem ihr Ende-Event). Im Tab Löschen sperrt ein geänderter purge_keep_days bis zur nächsten Analyse
- **Verwaiste, die wieder auftauchen (Punkt 84):** Der Lauf prüft vor jedem Paket, ob verwaiste Entitäten inzwischen wieder in HA existieren (z. B. Blitz- oder Waldbrand-Meldungen), und überspringt sie; das Protokoll nennt sie
- **Integration 0.4.3 (Punkt 81):** Sensor „Prognose DB Größe (Vorhaltezeit)“ statt „(1 Jahr)“ mit den Attributen tage und jahre. Für die Integration ist ein HA-Neustart nötig

## 0.4.2
- **20 Jahre Vorhaltung (Punkt 79):** Kurzzeit, 5-Min-Statistik, Langzeit und Events lassen sich jetzt bis 7300 Tage löschen (bisher States höchstens 365, Statistik und Events höchstens 3650 Tage). Damit wirken z. B. Regeln „5 Jahre“, wenn purge_keep_days 7300 ist
- Tab Regeln: neuer Hinweis, wie viele aktive Entitäten keine eigene Kurzzeit haben, also „global“ = purge_keep_days, und was sich davon in dieser Zeit ansammelt
- Tage ab einem Jahr mit Jahresangabe, z. B. „7.300 Tage (20 Jahre)“; Prognosezeitraum bis 20 Jahre; App-Option purge_keep_days bis 7300
- Für die Integration RS DB Hygiene 0.4.2 (keep_days bis 7300) ist ein HA-Neustart nötig

## 0.4.1
- **Mehrfachsortierung** in allen Tabellen: Klick sortiert nach einer Spalte, Umschalt+Klick fügt eine Stufe hinzu (nochmals: umkehren, ein drittes Mal: entfernen); Anzeige „↓1“, „↑2“. Die Sortierung bleibt je Tabelle gemerkt, „Filter zurücksetzen“ setzt sie zurück
- Löschprotokoll: Zeilenauswahl für „Läufe“ (10/25/50/250) und die Monatssumme (50/250/1000/2500); „Einzelheiten je Lauf“ mit Filtern und Summen
- Prognosezeitraum bleibt im Browser gemerkt
- Gelber Hinweis oben nur noch, wenn „Löschen freigegeben“ oder „Automatik freigegeben“ aus ist; Tab „Löschen“ mit Chip „Automatik an/aus“ und neuer Erläuterung; leerer Plan zeigt „nichts zu löschen“
- Einheitliche Beschriftung: Kurzzeit (States, 5-Min, Attribute), Langzeit (Stundenstatistik, 1 h), Vorhaltezeit (Events)
- Kopfzeile: „HA Recordereinstellung: 365 Tage (configuration.yaml/recorder/purge_keep_days)“
- Sperrtexte nennen den Ort der Schalter; ein Neustart der App ist nach dem Umschalten nicht nötig
- Für die Integration RS DB Hygiene 0.4.1: Attribut-Analyse aus HA starten (Knopf, Dienst), Sensor „Letzte Attribut-Analyse“ – dafür ist ein HA-Neustart nötig

## 0.4.0
- **Automatisierung:** Die App meldet sich bei HA (Discovery). Die Integration RS DB Hygiene 0.4.0 stellt das Gerät „RS DB Hygiene“ bereit: Knöpfe (Löschlauf starten, Analyse starten, Abbrechen), Sensoren (Status, Fortschritt, geplante Zeilen, letzter Lauf, DB-Größe, Prognose), Binärsensor „Läuft“, Dienst rs_db_hygiene.loeschlauf_starten und Event rs_db_hygiene_lauf_beendet
- Neue Option „Automatik freigegeben“ (ab Werk aus): erlaubt Läufe aus HA heraus, zusätzlich zu „Löschen freigegeben“
- Beispiel-Automation für den Nachtlauf mit anschließendem Purge und wöchentlichem Repack (Projektordner)
- Alle Tabellen mit Löschmengen im gleichen Aufbau: gelöschte Zeilen | davon States | 5-Min | Langzeit | Events | Attributzeilen (mit den States, nicht in der Summe)
- Tab „Löschen“: eine Zeile je Entität bzw. Event-Typ; Rückfrage mit Attributzeilen
- Löschprotokoll: Attributzeilen im Lauf gemessen, Spalte „Auslöser“ (manuell/automatik)
- Prognosen je Regel: Attribut-Ersparnis wieder bei der Kurzzeit-Regel
- Für die neue Integration ist ein HA-Neustart nötig

## 0.3.4
- Attribute haben keine eigene Vorhaltezeit mehr: Sie werden immer mit den Kurzzeit-States gelöscht (Eingabe „Attribute“ und die Spalte „Attribute“ entfallen; ein gesetzter Wert wird beim Laden verworfen)
- Angaben zu den Attribut-Datenmengen bleiben: Kacheln, Spalten im Tab Entitäten (Ansicht „Attribute“), „davon Attribute“ in Prognosen je Regel
- Texte und Hinweise angepasst („inkl. Attribute – sie werden mit den States gelöscht“)

## 0.3.3
- Rückfrage „Löschlauf starten“ mit Knopf „Starten“; sie nennt je Tabelle nur, was wirklich gelöscht wird
- Neue Event-Regeln bekommen die ID EV:<Event-Typ>; Warnung, wenn eine andere Event-Regel dasselbe Muster hat
- Löschprotokoll: „geplant (Schätzung)“ und neue Spalte „gezählt“ als Vergleich zu „gelöscht“

## 0.3.2
- Neuer Reiter „Events“ (Übersicht je Event-Typ, Knopf „Neue Event-Regel“); im Tab Regeln Schnellfilter „nur Event-Regeln“
- Warnungen vor dem Speichern bzw. Aktivschalten einer Regel: Energie-Dashboard und Zähler (Langzeit), Kurzzeit unter 7 Tagen, Quellen von Helfern mit Verlauf (history_stats, statistics, filter, trend), breite Event-Muster
- Tab „Löschen“: „Risiken dieses Laufs“
- Obergrenze: Entitäten, die genau gezählt nicht mehr passen, werden mit größerem keep_days nachgezogen statt übersprungen; ist schon der älteste Tag größer als die Grenze, kann sie für einen Lauf einmalig überschritten werden
- Integration unverändert, kein HA-Neustart nötig

## 0.3.1
- Events in der Regelliste: neuer Regeltyp „event“ (Muster = Event-Typen, auch mit *, Wert = Vorhaltezeit); aktiv/passiv, Treffer, Vorschau und Prognosen je Regel wie bei anderen Regeln
- Die bisherige Event-Einstellung wird automatisch zur Regel EV:call_service (7 Tage)
- „Events je Typ“ zeigt die gültige Regel; Klick öffnet sie oder legt eine an
- Ohne aktive Integration zählt Stufe B nicht mehr in die geplante Menge („übersprungen“)
- Integration unverändert, kein HA-Neustart nötig

## 0.3.0
- **Stufe B:** löscht zusätzlich 5-Min-Statistik, Langzeitstatistik und Events, über die neue Integration „RS DB Hygiene“ (Dienst rs_db_hygiene.purge, läuft in der Warteschlange des Recorders)
- Integration einmalig einrichten: nach dem HA-Neustart unter Einstellungen → Geräte & Dienste → „RS DB Hygiene“ hinzufügen; ohne sie überspringt die App Stufe B
- Events: Vorhaltezeit je Event-Typ im Tab Regeln („Events je Typ“), Startwert call_service 7 Tage, sonst global; neue Kachel „Löschmenge sofort: Events“
- Langzeit „keine“: alle Stundenwerte löschen (bei Verwaisten samt Meta)
- Tab „Löschen“ mit Spalte Tabelle und Umfang „Events“; Obergrenze gilt für alles zusammen
- Löschprotokoll und Monatssumme getrennt nach States / 5-Min / Langzeit / Events
- Erster Start analysiert neu (Events je Typ, ca. 50 s)

## 0.2.1
- Neuer Reiter „Löschprotokoll“: alle Läufe mit Filtern und CSV, dazu „Gelöscht je Entität und Monat“
- Aufbewahrung des Protokolls einstellbar (App-Option protokoll_tage, Standard 365 Tage); die Monatssumme bleibt immer erhalten
- Reiter deutlicher abgesetzt; „Löschen“ und „Löschprotokoll“ mit roter Linie
- Tab „Löschen“: Hinweis auf verwaiste Entitäten, die eine glob-Regel nicht erfasst, mit Knopf „Regel ‚verwaist' anlegen“; Zeile „Nicht in diesem Lauf“ (Langzeit, 5-Min-Statistik, Attribute, Events)
- Bei Attribute und Langzeit: „wird noch nicht gelöscht (Stufe B)“
- Laufhinweis zählt gelöschte Zeilen live und zeigt die genau gezählte Menge
- Kopfzeile: purge_keep_days „laut configuration.yaml“; Sperrgründe mit Klarnamen

## 0.2.0
- **Löschfunktion Stufe A:** neuer Tab „Löschen“ mit Plan, „Jetzt ausführen“ (alle aktiven Regeln oder eine Regel) und Protokoll der letzten Läufe
- Gelöscht werden nur Kurzzeit-States über den HA-Dienst recorder.purge_entities; Statistik, Events und Recorder-Einstellungen bleiben unberührt, die App schreibt nicht selbst in die DB
- Hauptschalter „Löschen freigegeben“ in der App-Konfiguration (ab Werk aus), Obergrenze 5 Mio. Zeilen pro Lauf (einstellbar)
- Nur aktive Regeln, nur Kurzzeit unter purge_keep_days, Untergrenze 1 Tag; vor jedem Paket wird nachgezählt
- Laufhinweis mit Fortschritt und Abbruch; danach startet automatisch eine Analyse
- Kein Nachtlauf zum Löschen – die nächtliche Analyse bleibt nur lesend

## 0.1.7
- Eingabe der Vorhaltezeiten aufgeräumt: Einstellung in Zeile 1, Zahl und Einheit nebeneinander in Zeile 2, alle drei Spalten auf gleicher Höhe
- Eigene Vorhaltezeiten (E:-Regeln) haben immer Vorrang – unabhängig von ihrer Position; Warnung, wenn eine weitere Entitätsregel dieselbe Entität nennt
- Nachvollziehbar: Der Entitäts-Dialog zeigt je Wert die gewinnende und die überstimmten Regeln; die Regel-Vorschau zeigt, wo eine Regel überstimmt wird
- E:-Regeln gelten weiter, wenn die Entität verwaist (Hinweis „Entität verwaist“ an der Regel)
- Erstmals mit Changelog im Update-Dialog

## 0.1.6
- Begriffe: „Löschmenge sofort“ (Bestand) und „Ersparnis (Dauerbetrieb)“ (Zufluss); Tab heißt „Prognosen je Regel“, mit ⓘ-Erklärung
- Attribute separat: Kachelgruppe „Attribute“, fünf Attributspalten in der Tabelle Entitäten, Ersparnis aufgeteilt in States / Attribute / Langzeit
- Spaltenauswahl „Spalten …“ in allen Tabellen (Ansichten Standard / Attribute / Alle)
- Prognosezeitraum in Jahren (Standard 1 Jahr); Langzeitstatistik rechnet über denselben Zeitraum
- Neue Regel: ID-Vorschlag (nächste R-Nummer)
- Neuer Regeltyp „verwaist“ (alle / gelöscht / ohne Spur, Vorlage 30 Tage; Kurzzeit „keine“ nur mit Rückfrage)

## 0.1.5
- Tab Regeln: Schalter aktiv/passiv, Massenauswahl mit „Aktiv setzen / Passiv setzen“
- Alle Tabellen mit Sortierung, Spaltenfiltern, Summen, Spaltenbreiten und CSV
- Begriffe: „passiv“ statt „vorgemerkt“, „Löschpotenzial“ statt „löschbar“

## 0.1.4
- Spaltenbreiten ziehbar, Summenzeile im Tabellenkopf, Zebramuster, Kalender für Datumsfilter
- Neue Spalte „Gerät / Herkunft“ (Gerät, Integration, UI-Helfer, YAML-Datei:Zeile, gelöscht …); Klick auf ein Gerät filtert seine Entitäten
- Tooltips für Prognosezeitraum und passive Regeln

## 0.1.3
- Kacheln gruppiert, mit Tooltips und ⓘ; Stand beider Analysen am jeweiligen Knopf
- Zeilenauswahl 100 / 500 / 1000 / 5000 / alle, fixierter Tabellenkopf, Spaltenfilter
- Fehler behoben: Laufhinweis blieb nach Ende der Analyse stehen

## 0.1.2
- Prognose: Entitäten, die nicht mehr schreiben, bekommen keinen Attribut-Zuwachs mehr (vorher deutlich zu hoch)

## 0.1.1
- Hinweis bei laufender Analyse mit Fortschritt; eigene Rückfragen statt Browser-Dialogen (die im HA-Fenster unterdrückt wurden)

## 0.1.0
- Erste Version: Analyse, Attribut-Analyse, Regeln mit Kurzzeit / Attribute / Langzeit, Probelauf mit Größenprognose
