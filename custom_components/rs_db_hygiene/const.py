"""Konstanten der Integration RS DB Hygiene Manager."""
DOMAIN = "rs_db_hygiene"
KOPF = "X-DBH-Schluessel"
KOPF_VERSION = "X-DBH-Integration-Version"   # Die App zeigt die Version der Integration im Chip
KOPF_SCHEMA = "X-DBH-Integration-Schema"     # Bereich freigegebener Recorder-Schemas, z. B. „53-53“
EVENT_LAUF_BEENDET = "rs_db_hygiene_lauf_beendet"
NAME = "RS DB Hygiene Manager"      # Name der Integration, des Eintrags und des Geräts
ALTER_TITEL = "RS DB Hygiene"       # Titel älterer Installationen, wird beim Start einmal angeglichen
