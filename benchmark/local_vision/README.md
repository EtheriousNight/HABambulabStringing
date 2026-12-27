# Kann ein lokales Netz die externe Bilderkennung ersetzen?

**[Nachtraining mit P1S-Bildern und Test auf 107 Fotos](NACHTRAINING.md)** ·
Beide nachtrainierten Netze erreichen 102/107 im Spaghetti-Vergleich.
Bei den eigenen Druckverläufen verpassen sie zu viele Fehlerbilder.
Die bestehende Integration bleibt unverändert.

## Erster Versuch ohne P1S-Training

Beide lokalen Kandidaten verfehlten alle neun sauberen Kontrollbilder und beide
Layer-Shifts. Selbst sehr hohe lokale Scores lagen teils falsch. Eine automatische
Pause wäre damit nicht vertretbar. Der aussichtsreichste engere Anwendungsfall ist
eine lokale Spaghetti-Erkennung im Beobachtungsbetrieb.

## Ergebnisse auf Bildern außerhalb des Trainings

| Prüfgruppe | GLM 5.3 Flash | EfficientNet-B0 | ConvNeXt-Tiny |
|---|---:|---:|---:|
| Stringing | 6/6 | 6/6 | 6/6 |
| Spaghetti | 4/4 | 4/4 | 3/4 |
| Warping | 1/1 | 0/1 | 1/1 |
| Layer-Shift | 1/2 | 0/2 | 0/2 |
| Sauber | 9/9 | 0/9 | 0/9 |
| **Projekt insgesamt** | **21/22** | **10/22** | **10/22** |
| Separater Kameratest, nur Spaghetti | 25/26 | 25/26 | 25/26 |

[Einzelentscheidungen und Scores](vergleich.csv) · [Datenquellen und Lizenzen](DATENQUELLEN.md)

**Projekt.** Maßgeblich sind die Erwartungen pro Bild in
[run_benchmark.py](../run_benchmark.py), auch bei irreführenden Dateinamen.
GLM stammt aus dem [gespeicherten Lauf](../results.json) vom 06.12.2026,
15:46:26. Die ungewichtete Zahl zählt jedes Bild genau einmal. Die vorhandene
Kennzahl von 83,4 % gewichtet richtige Antworten zusätzlich mit der gemeldeten
Konfidenz. Bei `layer_shift_2.png` vergab GLM 40 Punkte, gefordert waren 50.
Die aus denselben Bildern optimierten Alarmschwellen wären kein unabhängiger Test.

Die lokalen Scores sind auf 0–100 gerundete Softmax-Werte. Die fünf Klassen
schließen sich im Versuch gegenseitig aus. GLM liefert getrennte Schweregrade.
Die Zahlen haben daher unterschiedliche Bedeutung. Auch bei Wahl der jeweils
wahrscheinlichsten Klasse verfehlen beide Netze alle neun Kontrollen. Die 22
Beispiele enthalten Webfotos und nur ein Warping-Bild. Aus ihnen lässt sich
keine Fehlalarmrate pro Druck ableiten.

**Kameratest.** 26 Aufnahmen aus sieben zurückgehaltenen SKZ-Profilen im
[annotierten Testsplit von 3d-cli](https://huggingface.co/datasets/Alex-Ultra/3d-cli-print-monitoring-frames/tree/4e51f01634fd54ff2a70c9d4158d6e461da83eff/data/annotated).
Für GLM 5.3 Flash über Vibe ACP wurden die Originalbilder unter Hash-Dateinamen
gemeinsam vorgelegt, ohne Labels. Gefragt war nach losen Knäueln oder vielen
unkontrollierten Schleifen. Einzelne Fäden, Infill und Reinigungslinien zählten
nicht. Gewertet wurden die [26 binären Einzelantworten](glm_skz.json).
Der einleitende Freitext widersprach den acht positiven JSON-Werten.
Lokal galt eine Spaghetti-Wahrscheinlichkeit ab 0,5. Alle drei trafen dieselben
acht von neun Positivbildern und alle 17 Bilder ohne Fehlerannotation.
Bei `099147c9dbf45e0e.jpg` verfehlten alle die sehr kleine markierte Stelle.
Fehlende Annotationen sind keine garantierte Fehlerfreiheit. Mehrere Bilder
gehören jeweils zu einem Profil. Dieser Vergleich ist explorativ und verwendet
einen anderen Auftrag als der Projektbenchmark.

## Training und Grenzen

Beide vortrainierten ImageNet-Bildnetze blieben eingefroren. Auf den
Bildmerkmalen wurde jeweils ein eigener Klassifikator mit einer verborgenen
Schicht von 128 Einheiten trainiert. Eingabe 224 × 224 Pixel, gewichtete
Kreuzentropie, AdamW, 40 Epochen, Startwert 1729. Keine Optimierung auf
den beiden Testsätzen. Die 672 Trainingsbilder verteilen sich wie folgt.

| Herkunft | Sauber¹ | Stringing | Spaghetti | Warping | Layer-Shift |
|---|---:|---:|---:|---:|---:|
| [HCMUT über GeekELement, CC BY 4.0](https://github.com/GeekELement/3D-Print-Error-Detection/blob/2b2988f559551ada13832052e2d606fc5530727f/3D-printing-defects-database/data.yaml) | – | 102 | 223 | – | – |
| [Hu et al., MIT](https://github.com/wengmhu/FDM-3D-Printing-Defect-Dataset) | – | 23 | – | 46 | 46 |
| [Justin900429, CC BY-SA 4.0](https://www.kaggle.com/datasets/justin900429/3d-printer-defected-dataset) | 48 | – | – | – | – |
| [SKZ über Alex-Ultra, CC BY-SA 4.0](https://huggingface.co/datasets/Alex-Ultra/3d-cli-print-monitoring-frames) | 94 | – | 90 | – | – |

¹ Bei SKZ dient „kein Fehler annotiert“ nur vorläufig als Negativbeispiel.

Die Verteilung macht Kamera und Hintergrund zu möglichen Abkürzungen für die
Klassifikation. Alle Beispiele für Warping und Layer-Shift stammen aus derselben
Quelle. Feine Fäden und kleine Defekte können beim Verkleinern verschwinden.
Ein Modell kann dadurch im selben Kameraaufbau gut abschneiden und auf einer
anderen Kamera scheitern. Die Ursachen sind einzeln noch nicht nachgewiesen.

Der Import prüft SHA-256 auf bildgleiche Dateien, sortiert nahe Kopien der
Projektbilder über einen Differenzhash aus und trennt die 52 verwendeten
SKZ-Trainingsprofile von den sieben Testprofilen. Er wählt maximal eine Variante
je HCMUT-Dateipräfix. Andere Ausschnitte desselben Webfotos oder unbekannte
Druckzusammenhänge lassen sich damit nicht vollständig ausschließen.

## Weiterer Datenbedarf

Das [Nachtraining](NACHTRAINING.md) umfasst die 156 ursprünglichen
P1S-Aufnahmen und einen separaten Verlaufstest. Für eine belastbare Entscheidung
fehlen weitere unabhängige Drucke mit echten Fehlern an verschiedenen Tagen.
Zu jedem Vorfall braucht es den Verlauf vor und nach dem ersten sichtbaren
Fehler, eine Kontrolle am Werkstück und einen unabhängigen Test mit denselben
Alarmregeln. Mehr Bilder desselben Vorfalls erhöhen die zeitliche Auflösung.
Die Zahl unabhängiger Vorfälle bleibt gleich.

## Ersten Versuch lokal nachrechnen

Alle Aufrufe erfolgen aus dem Projektstamm. Die Trainingsumgebung und Bilder
liegen außerhalb von Git und Nextcloud. Der Vergleich benötigt nur Python und
liest die aktuelle `benchmark/results.json`. Die CSV hält den Stand dieses
Versuchs fest, auch wenn ein späterer Benchmark diese Datei überschreibt.

```bash
D="$HOME/.local/share/bambu-stringing/vision"
python3 -m benchmark.local_vision.compare "$D/pilot/run.json"
```

Der vorhandene Versuch enthält in `pilot/` beide Klassifikator-Gewichte,
das Manifest mit Prüfsummen, die Vorhersagen und `metrics.json`. Die Gewichte
benötigen das jeweilige unveränderte Torchvision-Bildnetz. Die privaten
P1S-Dateien liegen separat in `p1s/`. Die Datei `Sichtung.html` lokal im Browser
öffnen. Die CSV verwendet 1 für sichtbar, 0 für abwesend und ? für unklar.
Eine lokale Kopie bleibt auch nach dem Löschen des HA-Archivs erhalten.

Für eine Wiederholung wurden Python 3.13, Torch 2.8.0+cpu, Torchvision
0.23.0+cpu, Pillow 13.0.0, NumPy 2.5.5 und PyArrow 27.0.0 verwendet.
Torchvision benötigt die ImageNet-V1-Gewichte im Cache oder lädt sie erstmals
herunter. Der Import erwartet unter `$D` folgende lokale Eingaben.

- `hcmut.zip` aus dem [festen GitHub-Stand](https://codeload.github.com/GeekELement/3D-Print-Error-Detection/zip/2b2988f559551ada13832052e2d606fc5530727f). Es werden nur Trainingsbilder und Textlabels gelesen.
- `justin.zip` aus dem [Ender-3-Pro-Datensatz](https://www.kaggle.com/datasets/justin900429/3d-printer-defected-dataset). Verwendet werden 48 gleichmäßig ausgewählte Bilder aus `no_defected/`.
- `hu/{Layer_shifting,Warping,Stringing}/` aus dem [Hu-Datensatz](https://www.kaggle.com/datasets/wengmhu/fdm-3d-printing-defect-dataset). Die lokale Teilmenge entspricht 48, 48 und 24 gleichmäßig ausgewählten Dateinamen aus den sortierten Verzeichnissen. Fünf Varianten mit dem Suffix `_aug` entfallen vor dem Training.
- `skz.parquet` und `skz-test.parquet` entsprechen `train.parquet` und `test.parquet` aus [data/annotated](https://huggingface.co/datasets/Alex-Ultra/3d-cli-print-monitoring-frames/tree/4e51f01634fd54ff2a70c9d4158d6e461da83eff/data/annotated).

```bash
"$D/env/bin/python" -m benchmark.local_vision.train "$D" "$D/wiederholung"
python3 -m benchmark.local_vision.compare "$D/wiederholung/run.json"
```

Der Ausgabeordner muss neu sein. Die Skripte ändern weder HA noch
`benchmark/results.json`, Integrations-Defaults oder den Prompt.
