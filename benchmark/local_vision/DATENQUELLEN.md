# Echte FDM-Kamerabilder für das lokale Training

Stand 27.12.2026. Geprüft wurden Veröffentlichungen, Dateilisten und Metadaten.
Keine der geprüften Quellen kombiniert Bambu-Kammerbilder, verlässliche Druck-IDs
und Labels für alle vier Fehler. Für einen Vergleich mit GLM 5.3 Flash brauchen
wir deshalb separat zurückgehaltene, von Menschen bewertete Bambu-Drucke.

| Quelle und Zugang | Perspektive und nutzbare Labels | Trennung nach Druck und Grenzen |
|---|---|---|
| [Bambu Timelapse Dataset](https://huggingface.co/datasets/v2thegreat/bambu-timelapse-dataset) · CC BY 4.0 | Bordkameras der P1-/X1-Reihen. Die CSV-Dateien listen [405 Zeitraffer](https://huggingface.co/datasets/v2thegreat/bambu-timelapse-dataset/raw/main/train/timelapses/timelapses_metadata.csv) und [135 Kameraclips](https://huggingface.co/datasets/v2thegreat/bambu-timelapse-dataset/raw/main/train/videos/video_metadata.csv). Einzelne Videos über den jeweiligen Dateipfad auswählen und selbst beschriften. | Die CSV-Zahlen weichen von der Beschreibung ab. Keine Fehlerlabels oder Druck-IDs. Clips desselben Drucks anhand von Nutzer, Zeit und Motiv zusammenführen, einschließlich Zeitraffer und Vorschaubild. |
| [YOLO-Strings v2](https://zenodo.org/records/14711320) · Zenodo-ZIP, CC BY 4.0 | **Stringing** mit YOLO-Boxen und Negativbeispielen. [Versuchsaufbau](https://www.mdpi.com/2504-4494/9/3/74) mit seitlicher Industriekamera und frontalem Mikroskop, gezielt erzeugten Fäden und geparktem Druckkopf. | Beste dokumentierte Gruppierung. 28 Druckläufe mit provoziertem Stringing ergeben 56 Kamerasequenzen. Beide Ansichten eines Laufs aus `sequences/` zusammenhalten und die Zuordnung zu `yolo/` prüfen. |
| [SKZ Plattformkamera](https://huggingface.co/datasets/DasKunststoffZentrumSKZ/Errors_Additive_Manufacturing_Plattform_Cam) · PNG und YOLO-TXT, CC BY-SA 4.0 | Gesamtes Druckbett. [3.145 Bilder](https://huggingface.co/datasets/DasKunststoffZentrumSKZ/Errors_Additive_Manufacturing_Plattform_Cam/raw/main/summary_splits.csv) mit [3.094 Boxen für **Spaghetti**, 29 für Stringing und keinem Warping-Eintrag](https://huggingface.co/datasets/DasKunststoffZentrumSKZ/Errors_Additive_Manufacturing_Plattform_Cam/raw/main/summary_classes.csv). | Keine bestätigte Druck-ID. Eigene Auszählung der [Dateiliste](https://huggingface.co/api/datasets/DasKunststoffZentrumSKZ/Errors_Additive_Manufacturing_Plattform_Cam/revision/ca192db90b68cd5df4f8a0adcd7dbb9c1b8699fa) ergibt 78 Profilpräfixe vor `__`, davon 72 in allen drei Teilmengen. Mindestens nach Profil neu gruppieren. |
| [Hu et al.](https://github.com/wengmhu/FDM-3D-Printing-Defect-Dataset) · [Kaggle](https://www.kaggle.com/datasets/wengmhu/fdm-3d-printing-defect-dataset) oder Google Drive, MIT | [Industriekamera am Ender 3 mit Ringlicht](https://doi.org/10.21203/rs.3.rs-4380689/v1). Ordner mit 364 Dateien für **Layer-Shift**, 538 für **Warping** und 447 für Stringing. | [Dateiliste](https://api.kaggle.com/v1/datasets/list/wengmhu/fdm-3d-printing-defect-dataset?pageSize=200) mit Zeitstempeln und Varianten wie `_aug` und `_original`. Keine dokumentierten Druck-IDs, keine Gutklasse. Nur als ergänzende Trainingsbilder verwenden. |

Die [kleine Auswahl von 3d-cli](https://huggingface.co/datasets/Alex-Ultra/3d-cli-print-monitoring-frames#split-and-leakage-policy)
gruppiert 277 SKZ-Bilder nach Profil. Sie eignet sich für einen ersten Versuch,
überschneidet sich aber mit dem SKZ-Original. Die [SKZ-Düsenkamera](https://huggingface.co/datasets/DasKunststoffZentrumSKZ/Errors_Additive_Manufacturing_Nozzle_Cam)
(CC BY-SA 4.0) liefert Nahaufnahmen mit [670 Stringing- und nur zwei Warping-Boxen](https://huggingface.co/datasets/DasKunststoffZentrumSKZ/Errors_Additive_Manufacturing_Nozzle_Cam/raw/main/summary_classes.csv).
Bei [Bhandarkar](https://zenodo.org/records/19200472) sind die Dateien trotz
[CC BY 4.0 in den Metadaten](https://api.datacite.org/dois/10.5281/zenodo.19200472)
[zugriffsbeschränkt](https://zenodo.org/records/19200472/export/json).

**Für den Test** jeden Druck vollständig genau einer Teilmenge zuordnen.
Pro Bild jeden Fehler einzeln als sichtbar, abwesend oder unklar erfassen.
Fehlende Labels bleiben unbekannt. Auch fehlerfreie Drucke aufnehmen und
Fehlalarme pro Druck sowie Zeit bis zur ersten korrekten Warnung messen.

**Bei Weitergabe** für [CC BY](https://creativecommons.org/licenses/by/4.0/deed.de)
Urheber, Quelle, Lizenzlink und Änderungen angeben. Für bearbeitetes
[CC BY-SA-Material](https://creativecommons.org/licenses/by-sa/4.0/deed.de)
zusätzlich die gleichen Lizenzbedingungen einhalten. Bei Hu den MIT-Lizenztext
mit Copyright-Hinweis beilegen.
