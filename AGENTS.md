# AGENTS.md — HABambulabStringing

Custom-Integration `bambu_stringing` für Home Assistant: erkennt Stringing,
Spaghetti, Warping und Layer-Shift auf Bambu-Lab-Kammerbildern über die
Mistral-Chat-Completions-API. Aktuelle Architektur aus Code und README
(README-Beispiele teils veraltet, s. u.); `SPEC.md` ist ein historischer
Entwurf (v0.1, nennt Warping/Layer-Shift noch als Nicht-Ziele) und nicht mehr
maßgeblich.

## Setup & Befehle

- Python >= 3.13 (`pyproject.toml`); lokal läuft 3.14.8. Aktuell ist kein
  `.venv/` vorhanden (gitignored) — Befehle mit `python3`.
- Mindest-HA-Version: 2026.3 (`hacs.json`; nötig für das `brand/`-Icon).
- Tests brauchen kein Home Assistant: `tests/test_smoke_integration.py` stubbt
  die HA-APIs. `pillow` ist Manifest-Requirement; ohne Pillow überspringt
  `test_image.py` und Preprocessing liefert das Originalbild.
- Nur `pytest` ist konfiguriert; kein Linter/Typecheck/Test-CI. Der einzige
  Workflow ist `.github/workflows/release.yml`. `pytest-asyncio` läuft mit
  `asyncio_mode=auto` (async Tests brauchen keinen Marker).

```bash
python3 -m pytest -q
python3 -m pytest tests/test_decision.py -q
python3 -m pytest tests/test_decision.py::test_streak_required_before_event -q
```

- Nach Testläufen Caches löschen (Projekt liegt in Nextcloud):
  `find . -type d \( -name __pycache__ -o -name .pytest_cache \) -prune -exec rm -rf {} +`
- Benchmark: `cd benchmark`, `pip install aiohttp`, `export MISTRAL_API_KEY=...`,
  `python3 run_benchmark.py`. Bilder müssen lokal in `benchmark/images/` liegen
  (kein Download). `--from-results` wertet `results.json` ohne API-Calls neu aus.

## Architektur

- `custom_components/bambu_stringing/core/` ist HA-frei. HTTP und Basisverzeichnis
  werden injiziert; diese Trennung nicht aufweichen, sonst laufen die Core-Tests
  nicht mehr ohne HA.
- `runtime.py`: ein `PrinterRuntime` pro Config Entry. Gate ist fail-closed:
  ohne `print_state_entity` wird nie analysiert. Gelesen wird zuerst
  `attributes["gcode_state"]`, sonst der State; Vergleich case-insensitiv,
  Default `RUNNING,PAUSE`. Bildquelle: Camera-Entity oder MJPEG-URL.
- `core/decision.py`: Confidence-Filter vor der Auswertung; EMA-Smoothing nur
  für Stringing/Warping, Spaghetti/Layer-Shift bleiben roh und sofort.
  Stringing/Warping: Streak + Hysterese + Cooldown. Spaghetti/Layer-Shift:
  einmal pro Druck, Auto-Recovery nach `stringing_streak` Frames unter Schwelle.
  `reset()` behält Mute; `start_print()` löscht Mute.
- `core/mistral.py`: Chat-Completions mit `temperature=0` und `top_p=1`
  (Reasoning-Modelle lehnen sonst ab). Pflichtfelder: `stringing_score`,
  `spaghetti_score`, `bed_adhesion_failure`, `observations`; optionale
  v2/v3-Felder defaulten (`warping_score`/`layer_shift_score` 0,
  `other_defects` (), `confidence` 1.0). Plausibility Rules sind in der
  Integration standardmäßig AUS (Benchmark-Accuracy sinkt); nicht versehentlich
  aktivieren. `analyze_with_stringing_specialist` (v3.5) ruft das Hauptmodell
  immer und den Spezialisten nur bei Stringing-Unsicherheit auf (Score nahe
  der Schwelle oder Confidence < 0.85); übernommen wird nur ein höherer
  Stringing-Score. Benchmark-Kosten der Kombination sind eine Schätzung.
- `core/prompt.py`: Prompt v3.2. Wortlaut nicht ohne Benchmark/Kalibrierung
  ändern; `tests/test_prompt.py` prüft Version und Pflichtbeispiele.
- `core/image.py`: Pillow-Preprocessing (Crop, 1024x768, Kontrast/Schärfe),
  per Default an; fehlendes Pillow ist kein Fehler.
- `core/archive.py`: `<config>/www/snapshots/<slug>/` mit `latest.jpg`,
  `frame_*.jpg`, `scores_<print_id>.jsonl`; Prune lässt `latest.jpg` stehen.
- `dashboard.py`: nutzt interne Lovelace-Storage-APIs, nur im Storage-Modus.
  Lazy Imports + try/except mit deutschen Logs; darf Setup nie brechen.
  Dashboard wird bei jedem (Re)Load komplett neu erzeugt, manuelle Edits sind weg.
  `DashboardsCollection` liegt nicht in `hass.data` — eigene Instanz + manuelle
  Panel-Registrierung.
- `version_check.py` + `repairs.py`: stündlicher Vergleich der geladenen Version
  mit `manifest.json` auf Platte; bei Abweichung Repair-Issue `restart_required`,
  dessen Fix-Flow HA nicht-blockierend neu startet.
- `config_flow.py`: ein Drucker pro Flow. Modell-Dropdown kommt aus
  `benchmark_models()` (also aus `benchmark_data.json`), nicht aus einer
  statischen Liste. Leerer API-Key in den Optionen behält den alten Key.
  Options-Änderungen reloaden den Entry. Legacy-Modelle außerhalb des Benchmarks
  fallen im Options-Flow auf `DEFAULT_MODEL` zurück.
- `benchmark_data.json` ist generiert und committed. Sie speist Modell-Dropdown,
  Options-Flow-Vorschläge und den Benchmark-Sensor; fehlt sie, ist das
  Modell-Dropdown leer. Die getestete Modellliste/Preise stehen in
  `benchmark/run_benchmark.py` (`MODELS`/`PRICING`); `benchmark_data.json` ist
  der Export. Ein Benchmark-Lauf schreibt `benchmark/results.json` +
  `benchmark_data.json`; `--apply-default` schreibt zusätzlich
  `DEFAULT_MODEL`/`DEFAULT_*` sowie die Stringing-Spezialist-Defaults in
  `const.py`. Danach Diff prüfen. Wenn `DEFAULT_MODEL` geändert wird, muss das
  Modell auch in `benchmark_data.json` stehen, sonst ist es im Dropdown nicht
  wählbar. Die Kombination wird über `recommended_mode`,
  `recommended_specialist_model` und `recommended_combination` exportiert;
  Kombinationskosten sind Schätzungen aus der Trigger-Rate.

## Konventionen

- Code/Identifier Englisch; UI-Strings, Benachrichtigungen, Logs Deutsch.
- Bei neuen Optionen/Services: `translations/de.json`, `translations/en.json`
  und `strings.json` synchron pflegen. `strings.json` ist aktuell byte-identisch
  mit `en.json`; `de.json` separat.
- Integrations-Schwellen nur in `const.py` (MIN/MAX/DEFAULT) pflegen; Runtime
  und Config Flow dürfen keine eigenen Zahlen hardcoden. `EngineConfig`-Defaults
  (z. B. `min_confidence=0.6`) sind nicht die Integrations-Defaults aus
  `const.py` (0.8).
- Interne HA-APIs immer defensiv: lazy import, try/except, deutsche Logs.
- Version lebt ausschließlich in `manifest.json`; `pyproject.toml`-Version
  (0.1.0) ist nur Metadaten. Keine API-Keys, `.venv/` oder `benchmark/.env`
  committen.
- Modell: `DEFAULT_MODEL` ist derzeit `deepseek-v4-1-flash-1017` (über die
  Mistral-API); nicht von `mistral-*` als Default ausgehen. Der
  Stringing-Spezialist ist standardmäßig aktiv (`zai-glm-5-3-flash`), wird
  aber nur bei Stringing-Unsicherheit aufgerufen. Ensemble-Defaults verwenden
  weiterhin `mistral-medium-latest` — nicht verwechseln.

## Tests & Doku-Fallstricke

- `tests/conftest.py` lädt `custom_components/bambu_stringing/core` als Alias
  `bs_core`; Core-Tests importieren `bs_core.*` bzw. `from conftest import CORE`.
  Nicht direkt `custom_components...core` importieren.
- `test_smoke_integration.py` installiert HA-Stubs beim Modulimport, bevor die
  Integration importiert wird. Neue HA-Imports brauchen passende Stubs; HA-nahe
  Imports in Tests lazy halten.
- Dashboard-Smoke-Tests asserten die exakte Struktur (`max_columns == 2`,
  `grid_options`, Badge-Reihenfolge/Namen). Bei Layout-Änderungen Tests anpassen.
- Default-Tests vergleichen gegen `DEFAULT_*` aus `const.py`, nicht gegen feste
  Zahlen; Benchmark-`--apply-default` darf diese Defaults ändern.
- `RELEASE.md` nennt noch 0.6.0/86 Tests; `README.md` nennt
  `mistral-medium-latest` als Default. Maßgeblich sind `manifest.json`,
  `const.py` und die Tests.

## Release

- `RELEASE.md` beschreibt den Ablauf; Kurzfassung: Version in `manifest.json`
  erhöhen, `python3 -m pytest -q`, committen, auf `main` pushen.
- `.github/workflows/release.yml` erzeugt bei Push auf `main` automatisch Tag
  `v<version>` + GitHub-Release, aber nur wenn der Tag noch nicht existiert
  (Tag-Check). Nutzt `GITHUB_TOKEN` (`contents: write`), kein Secret nötig;
  manuell via `workflow_dispatch`.
- Der Workflow testet nicht. Vor dem Push lokal testen.
- Vor dem Release die statischen Badges in `README.md` aktualisieren
  (`version-x.y.z`, `tests-N passed`); sie werden nicht automatisch gepflegt.
- HACS liest die GitHub-Releases; HA zeigt sie als `update.*`. Repo muss public
  bleiben. Deployment manuell: `custom_components/bambu_stringing` auf den Pi
  kopieren, HA neu starten/Entry neu laden; Dashboard regeneriert sich.
