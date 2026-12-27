# Bambu Lab Stringing Detection · Installation und freiwilliger Bildvergleich

## Installation über HACS

Ist die Integration bereits über HACS installiert, wähle das Update für **Bambu Lab Stringing Detection** und starte Home Assistant zwischen zwei Drucken neu. Bei einer Neuinstallation folge der [HACS-Anleitung](https://github.com/EtheriousNight/HABambulabStringing#installation). Anschließend kannst du [den lokalen Vergleich aktivieren](#lokalen-vergleich-aktivieren).

## Manuelle Installation per ZIP

1. Sichere bei einem Update den vorhandenen Ordner `/config/custom_components/bambu_stringing/` außerhalb von `custom_components`. Wähle einen Zeitpunkt ohne laufenden Druck, da die Überwachung beim Neustart kurz aussetzt.
2. Entpacke die Installations-ZIP lokal. Kopiere den enthaltenen Ordner `custom_components/bambu_stringing/` vollständig nach `/config/custom_components/bambu_stringing/`. Die Datei `manifest.json` muss direkt darin liegen. Ein HACS-Update kann eine manuelle Installation später überschreiben.
3. Starte Home Assistant neu.

## Lokalen Vergleich aktivieren

1. Eine vorhandene Druckerkonfiguration bleibt erhalten. Bei einer Neuinstallation öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen** und wähle **Bambu Lab Stringing Detection**. Hinterlege Mistral-API-Schlüssel, Kamera und Druckstatus.
2. Wähle beim Einrichten oder unter **Einstellungen → Geräte & Dienste → Bambu Lab Stringing Detection → Konfigurieren** für den gewünschten Drucker **Lokalen Spaghetti-Vergleich aktivieren und Bilder sammeln**. Die Option ist bei Neuinstallationen und Updates zunächst aus. Speichere die Einstellung.
3. Beim nächsten überwachten Druck sollte der Diagnosesensor **Gesammelte Vergleichsbilder** am Gerät hochzählen. Beim ersten Bild dauert es wegen des Modelldownloads länger.

## Was wird gespeichert und übertragen?

Die reguläre Analyse sendet Kamerabilder und den konfigurierten Kontext weiterhin an Mistral. Die bisherige Integration speichert außerdem unabhängig vom Vergleich Bilder und Protokolle unter `/config/www/snapshots/`. Dateien unter `/local/` können ohne Anmeldung erreichbar sein. Prüfe, wer deine Home-Assistant-Instanz erreicht.

Der freiwillige Vergleich verwendet das Bild aus demselben Analysezyklus. Er nimmt keine zusätzlichen Kamerabilder auf und löst keine weiteren Anfragen an das Cloud-Modell aus. Er läuft nur für den gewählten Drucker in den eingestellten Druckzuständen, standardmäßig RUNNING und PAUSE. Ein eigenes Programm wertet das Gesamtbild und sechs Ausschnitte lokal auf Spaghetti aus. Alarme, Stummschaltung, Druckersteuerung und automatische Pausen richten sich ausschließlich nach der bisherigen Erkennung. Die Vergleichsbilder trainieren kein Modell automatisch.

- Beim ersten Vergleich lädt Home Assistant einmalig das [ConvNeXt-Tiny-Grundmodell](https://download.pytorch.org/models/convnext_tiny-983f1562.pth) von PyTorch, gegebenenfalls über `download-r2.pytorch.org`. Der Download enthält keine Kameradaten. Die Integration prüft Größe und SHA-256. Die ca. 109 MiB große Datei bleibt als gemeinsamer Cache in `/config/bambu_stringing/models/` und kann nach Abschalten aller Vergleiche entfernt werden. Bei fehlendem Internet lässt sich dieselbe Datei vorab dort ablegen.
- Je Drucker liegen maximal **256 MiB JPEG-Daten** mit zugehörigen Bewertungen in einer eigenen Datenbank unter `/config/bambu_stringing/comparison/`. Datenbank und temporäre Dateien brauchen zusätzlichen Platz. Die eingestellte Snapshot-Aufbewahrung gilt auch hier, standardmäßig 14 Tage. Ältere Bilder entfallen zuerst. Der Export filtert abgelaufene Bilder auch zwischen den regelmäßigen Bereinigungen.
- **Ausschalten und Speichern löscht die Vergleichssammlung dieses Druckers.** Das gilt auch beim Entfernen des Eintrags. Der Modellcache, das bisherige Snapshot-Archiv, bereits erstellte Downloads und mögliche Sicherungskopien sind davon unabhängig.

## ZIP freiwillig weitergeben

1. Öffne als Administrator nach dem Sammeln erneut **Konfigurieren**. Wähle oben **↓ ZIP**. Der Link gilt fünf Minuten. Bei Ablauf öffne die Optionen neu. Die ZIP enthält alle noch gespeicherten Vergleichsbilder dieses Druckers. Plane für den Download zusätzlich Platz in Größe der Sammlung ein.
2. Öffne die Datei lokal und prüfe die Bilder auf Personen, Spiegelungen, Texte und private oder geschützte Werkstücke. Bildinhalte können Rückschlüsse ermöglichen. Die Integration kodiert die JPEGs ohne EXIF-Daten neu. Das Archiv enthält nummerierte Drucke und relative Aufnahmezeiten, keine Kameradressen, API-Schlüssel, Druckernamen, absoluten Aufnahmezeiten, Prompt-Texte oder freien KI-Antworten.
3. Optional kannst du in `labels.csv` eigene Beobachtungen eintragen. Verwende **1** für sichtbar, **0** für nicht sichtbar und **?** für unklar. Lass ungeprüfte Felder leer. Die Rohwerte der Verfahren stehen separat in `predictions.jsonl`. Fehlende Vorhersagen sind `null`. Die Datei `dataset.json` nennt Format, Modell und Schwellen.
4. Möchtest du die Bilder zur Verbesserung des Modells zur Verfügung stellen, vereinbare zuerst mit der Projektbetreuung einen privaten Übertragungsweg und den Verwendungszweck. Sende nur die geprüfte ZIP. Bei sensiblen Inhalten verzichte auf die Weitergabe oder entferne die betreffenden Bilder und zugehörigen Tabellenzeilen. **Teile den Downloadlink nie und hänge die ZIP an kein öffentliches GitHub-Issue an.** Es gibt keinen automatischen Upload.

## Diagnose

Der Sensor zeigt die Zahl der noch gespeicherten Bilder. Sie kann durch Ablauf oder Platzbegrenzung wieder sinken.

| Attribut | Bedeutung |
|---|---|
| `status` | `waiting` wartet auf die erste Auswertung, `ok` lokal ausgewertet, `model_unavailable` lokale Auswertung ausgefallen, `storage_error` Speicherung fehlgeschlagen |
| `local_detected` | Experimenteller Spaghetti-Treffer, ohne Steuerwirkung |
| `local_whole` und `local_tiles` | Ungerundete lokale Modellwerte für Gesamtbild und auffälligsten Ausschnitt, keine kalibrierten Wahrscheinlichkeiten |
| `remote_spaghetti_score` | Regulärer Spaghetti-Wert desselben Bildes von 0 bis 100 |
| `dropped` | Seit dem Start verworfene Aufnahmen, etwa bei voller Warteschlange |

Bei einem Ausfall des lokalen Modells bleiben Bilder und verfügbare Cloud-Werte erhalten. Der nächste Modellversuch erfolgt frühestens nach 15 Minuten. Der Hintergrundprozess nutzt jeweils einen Rechenthread. Für alle Drucker zusammen läuft höchstens eine lokale Auswertung gleichzeitig. Bei Überlastung werden Vergleichsbilder ausgelassen. Die reguläre Erkennung wartet nicht darauf.

Für einen Rückbau schalte zuerst den Vergleich aus, stelle anschließend den gesicherten Integrationsordner wieder her und starte Home Assistant neu.
