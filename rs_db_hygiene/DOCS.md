# RS DB Hygiene Manager

Retention times per entity and per event type for the Home Assistant recorder database (SQLite).
The app analyses the database, lets you define rules, shows a forecast of what the rules would delete and runs the deletion.

Full documentation, screenshots and example automations: [README on GitHub](https://github.com/Raketenschnecke/rs-db-hygiene-manager#readme).

## Before you start

- Recorder with **SQLite** (MariaDB, MySQL and PostgreSQL are not supported).
- Install the **integration** “RS DB Hygiene” as well (Settings → Marketplace). The app alone can only delete states.
  Statistics, events and deletion runs from automations need the integration. After the app has started, the integration
  announces itself under Settings → Devices & services; confirm it there.
- Make a backup first. Deleted rows cannot be restored without one.

## First steps

1. Start the app and open it from the sidebar (“DB Hygiene”).
2. Let it analyse the database. Then review the tabs “Entitäten” (entities), “Events” and “Empfehlungen” (recommendations)
   and create rules.
3. Check the effect in the tab “Prognose” (forecast).
4. Switch on **Deletion enabled** in the configuration of the app and start a deletion run in the tab “Löschen” (delete).

Without the main switch **Deletion enabled** the app never deletes anything.

## Configuration

| Option | Meaning |
|---|---|
| `db_pfad` | Path of the recorder database. Opened read-only; default `/homeassistant/home-assistant_v2.db`. |
| `loeschen_freigegeben` | **Deletion enabled** (main switch). Only when on can a deletion run start. |
| `automatik_freigegeben` | **Automation enabled.** Allows deletion runs from Home Assistant (button, action `rs_db_hygiene.loeschlauf_starten`, automations). Needs the main switch as well. |
| `vollpruefung` | **Full database check** (default on). Off: deletion runs from Home Assistant only do the quick check, and there is no check at night. See [Check for a damaged database](#check-for-a-damaged-database). |
| `loeschen_max_zeilen` | Maximum states rows deleted per run; the rest follows in the next run. |
| `loeschen_max_zeilen_b` | Separate limit for 5-minute statistics, long-term statistics and events (via the integration). |
| `loeschen_max_zeilen_attr` | Separate limit for attribute rules. |
| `protokoll_tage` | Retention of the deletion log in days; 0 = unlimited. |
| `zuwachs_monate` | Retention of the daily growth values in months (1–240, default 24). |
| `prognose_jahre` | Forecast period of the “Forecast” sensor and the status report in years (0.5–20, default 1). |
| `bericht_*` | Optional thresholds of the status report (write rate jump, growth versus forecast, ranking, dead patterns) and the address used for its links. |
| `regelcheck_kaum_volumen_mb` | Rule check: below this volume a shorter rule is shown in grey only (default 20 MB, 0 = off). |
| `design` | Look of the interface: `rs-classic` (default) or `rs-aura`, a calm soft UI in shades of grey. Light or dark follows the system. The design rs-aura is inspired by [Aura domu](https://github.com/krystianokris/aura-domu) by krystianokris (MIT license). |

Each option is also explained in the configuration tab of the app. Changed options only take effect after restarting the app; this also applies to switching off “Deletion enabled”.

## Automations and status report

Example automations for the nightly deletion run, the repack and the weekly status report are in the
[`docs/` folder on GitHub](https://github.com/Raketenschnecke/rs-db-hygiene-manager/tree/main/docs).

## Restore and move long-term data

Select entities in the tab “Entitäten” (entities) and choose **Restore …**. The app adds missing hourly values (long-term statistics) to
an existing entity, either from a Home Assistant backup, from a single database file, from a CSV file with your own data or from another entity in the running database, for example after
replacing a sensor. Existing values stay unchanged unless you choose to replace them in the preview of a single entity. Measurements, meters (energy, gas, water …), angles such as wind direction and external statistics are supported, short-term states are not.
Home Assistant writes the values itself; the app only hands them over.

- The entity does not need long-term data yet: for a sensor with measurements (`state_class: measurement`)
  Home Assistant creates the statistics during the restore, even while the sensor reports `unknown`.
- **Different unit:** the app converts the values with the same factors as Home Assistant, for example from Wh to kWh. Units that cannot be converted are refused.
- **Angles** need a version of the RS DB Hygiene Manager integration with the action `rs_db_hygiene.winkel_importieren`. Angles and normal mean values cannot be mixed.
- **Deleted entities and external statistics:** after reading a backup or a database file, “Without entity in HA …” lists all statistics in it that have no entity, for example
  those written by Tibber. Home Assistant creates the long-term data again, but not the entity. A rule for deleted entities can delete the data again later.
- **Backups:** the app lists all backups with a database that Home Assistant knows, local or on network storage. Backups that exist only in the
  cloud must be downloaded first; put the file into the `share` folder, or add network storage with the usage “Share”.
- **Database file:** put `home-assistant_v2.db` into the `share` folder and it is listed next to the backups. The app only reads it and works on a
  copy if there is enough space. The name may have additions, such as `home-assistant_v2.db.old`. Files the app cannot use are listed with the reason. Copy the file while Home Assistant is stopped. If there is a file ending in `-wal` next to it, always copy it as well; it holds the latest changes.
- **CSV file with your own data:** put a CSV file into the `share` folder to import long-term data from any other source, even from before your Home Assistant installation. There is one
  fixed format with the column names of Home Assistant's long-term statistics: `statistic_id`, `unit`, `start`, then `mean`, `min`, `max`, `mean_weight` for measurements and angles or
  `state`, `sum`, `delta`, `last_reset` for meters. `start` is always the start of the hour: 14:00 stands for 14:00 to 15:00, and a meter reading is the one at the end of that hour. The app offers a template for
  download, its help explains every column. If a line is wrong, nothing is imported from the file and the errors are listed with their line numbers.
- **Database started anew:** with some kinds of damage Home Assistant renames the database itself (`home-assistant_v2.db.corrupt.<time>`) and starts with an empty one.
  The app shows a note and lists the old file as an import source. If its long-term data is damaged too, the app extracts what is still readable. If damage had already been reported, it checks the new database right away and lifts the lock if that one is fine.
- **Disk space:** the app puts a copy of the database into its data folder. This needs as much free space as the database is large plus 1 GB; in a
  backup the database is larger than the packed file. If the space is clearly not enough, the selection says so. If Home Assistant runs in a VM, the easiest way is to enlarge its disk.
  Otherwise a single database file is
  read directly from its folder without a copy; this can take much longer depending on the network, so leave the file there until you are done. It does not work with a `-wal` file next to it.
  If a backup is too large to unpack: download the backup in Home Assistant and unpack it on your PC. The file home-assistant_v2.db is inside homeassistant.tar.gz in the folder data. Put it on network storage that is connected to Home Assistant with the usage “Share”. Then select it as a database file in the restore; the app reads it directly from there. The copy the app makes is deleted 2 hours after its
  last use, when the app restarts or when you read another backup, and it is excluded from Home Assistant backups. The encryption key is neither stored nor logged; only the open
  browser tab remembers it until you choose “Done” or reload the page.
- “Data from” offers only entities that fit: the same kind of data and the same or a convertible unit.
- **Preview:** the mouse wheel or “+” and “−” zoom into the chart. This only changes the view, not the period of the restore.
- **Replacing faulty values:** choose the period in the preview and switch on “Replace existing values in this period”. The app saves the old values
  first; “Undo …” writes them back: in the message after the restore, or later under “Previous restores and undo” (the last 20).
- If the app stops during a restore, the hours already added stay. Just repeat the restore; only the missing hours are added.
- Added hours cannot be undone. Make a backup first.

### What can be restored, and what cannot

| Data | Can be restored? |
|---|---|
| Hourly values of measurements (mean, minimum, maximum) | yes |
| Meters: energy, gas, water | yes, once the meter has been running in Home Assistant for about five minutes |
| Angles such as wind direction | yes, with the integration 0.7.6 or newer |
| Deleted entities, external statistics | yes, the long-term data, but not the entity itself |
| Disabled entity without long-term data | only after you enable it |
| Short-term data: single states, attributes, events, 5-minute values | no |
| Hours on destroyed pages of a damaged database | no, the app extracts only what is still readable |

Possible sources: a Home Assistant backup, a single database file (from Home Assistant 2023.3), a damaged database file, a CSV file, or another entity in the running database.
While the running database itself is damaged, all restores are locked. The app cannot tell whether readable values are correct, so check the preview.

## Check for a damaged database

Every deletion run and every restore first checks the Home Assistant database file for damage (read-only) and only continues if the check is good.

| When | Check |
|---|---|
| Deletion run started from Home Assistant (automation, action, button) | full (`PRAGMA integrity_check`, also finds damage that affects only an index) |
| Deletion run or restore started in the app | quick (`PRAGMA quick_check`) |
| At night after the analysis, if no deletion run did a full check in the last 24 hours | full |
| After damage: button “Check database again” in the red banner of the app | full |

If the app finds damage, it stops deletion runs and restores, shows a red banner and, with the integration, a message under Settings → System → Repairs.
It is best to first copy the damaged database (`home-assistant_v2.db`) to another place. Then restore a backup from before the damage and click “Check database again” in the banner. Only a good full check lifts the block; the app then
runs a new analysis. If you do not click, the app checks at night by itself. The “Repack” example automation skips
the repack while the database is damaged or the app does not answer; if you already use it, add the new condition. A database extracted from a backup is checked right after reading.
The check covers the file only, not whether the values make sense, and the app does not repair anything.

**Switching off the full check:** on large databases or weak hardware (e.g. a Raspberry Pi with an SD card) the full check can take a long time and
put a heavy load on the system. The option `vollpruefung` switches it off. Deletion runs from Home Assistant then only do the quick check, and there is
no check at night. Some damage to an index goes unnoticed, and the app deletes anyway; you accept this risk knowingly. The quick check
cannot be switched off. The button “Check database again” in the damage banner does a full check anyway, and only this button then lifts a block.

## Security

- The web interface is only reachable through Home Assistant (Ingress).
- The Home Assistant configuration folder is mounted read-only; the app deletes only through the recorder of Home Assistant.
- The app has the Supervisor role `backup` to list and read your backups. This role would also allow deleting and restoring them; Home Assistant
  offers no read-only role. The app only uses the list (and has it refreshed), the details and the download, and an automatic test guards this.
- `/share` is mounted read-only, only for restoring data. The app opens `.tar`, SQLite and CSV files there to find
  backups, databases of the recorder and your own data.

## Removal

**Before you remove the app, check `recorder:` in `configuration.yaml`.** Removing the app does not change this file:

- If you remove `purge_keep_days` and `auto_purge: false`, the default of Home Assistant applies after the next restart: every night at 04:12 it
  permanently deletes all states, 5-minute statistics and events older than **10 days**, including everything your rules kept for longer.
- If you leave both lines as they are, nothing is deleted any more and the database keeps growing.
- If Home Assistant should clean up but keep more than 10 days, set your own value first, for example `purge_keep_days: 90` with `auto_purge: true`
  and `auto_repack: true`.

Long-term statistics are not affected; Home Assistant never deletes them on its own.

Stop and uninstall the app under Settings → Apps. Home Assistant also removes the data folder of the app with your rules,
so export your rules first if you want to keep them. Remove the integration under Settings → Devices & services.

## Support

Bug reports and questions: [GitHub issues](https://github.com/Raketenschnecke/rs-db-hygiene-manager/issues).
