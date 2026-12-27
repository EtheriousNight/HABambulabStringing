# P1S-Nachtraining und erweiterter Bildvergleich

Stand 27.12.2026. **Weiterhin bei der bestehenden Integration bleiben.**
Im öffentlichen Spaghetti-Test liegen die nachtrainierten Netze zwei Bilder vor
GLM 5.3 Flash. Auf der eigenen P1S-Kamera verpasst ConvNeXt bei getrennten
Druckgruppen 22 von 39 Bildern mit sichtbaren Spaghetti. Im breiteren
[Projektbenchmark](README.md) liegt GLM deutlich vorn.

## Direkter Vergleich auf 107 öffentlichen Bildern

Gezählt wird pro Bild, ob sichtbare Spaghetti vorliegen. Die Referenz sind die
Annotationen der jeweiligen Quelle. [Alle Entscheidungen](spaghetti_107.csv)
stehen in derselben Reihenfolge nebeneinander. Die 81 neuen Bilder wurden
vor dem Nachtraining ausgewählt. Alle 107 blieben vom Training ausgeschlossen.

| Bildgruppe | GLM 5.3 Flash | EfficientNet-B0 vorher → nachher | ConvNeXt-Tiny vorher → nachher | Spezialist |
|---|---:|---:|---:|---:|
| SKZ bisher, 26 | 25 | 25 → 25 | 25 → 25 | 25 |
| SKZ zusätzlich, 48 | 47 | 48 → 48 | 48 → 48 | 48 |
| HCMUT zusätzlich, 33 | 28 | 28 → 29 | 29 → 29 | 29 |
| **Richtig von 107** | **100** | **101 → 102** | **102 → 102** | **102** |
| Spaghetti erkannt von 48 | 44 | 44 → 45 | 45 → 44 | 45 |
| Fehlalarme bei 59 Negativbildern | 3 | 2 → 2 | 2 → 1 | 2 |

Gegenüber GLM liegen bei jedem nachtrainierten Modell fünf Entscheidungen
richtig, bei denen GLM danebenliegt. Dreimal ist es umgekehrt. Bei 99 Bildern
stimmen die Entscheidungen überein. Dieser kleine Unterschied und die Abhängigkeit
von Bildern aus demselben Kameraprofil erlauben keine belastbare Rangfolge.
Das Nachtraining bringt EfficientNet einen weiteren Treffer. Bei ConvNeXt
gleichen sich ein vermiedener Fehlalarm und ein zusätzlich übersehener Fehler aus.

### Daten und Ablauf

- **74 SKZ-Kamerabilder** aus 20 Profilen. Zu den sieben Testprofilen kommen
  13 aus dem [Validierungssplit von 3d-cli](https://huggingface.co/datasets/Alex-Ultra/3d-cli-print-monitoring-frames/tree/4e51f01634fd54ff2a70c9d4158d6e461da83eff/data/annotated)
  (SKZ über Alex-Ultra, CC BY-SA 4.0). Vier Bilder eines bereits verwendeten
  Profils entfallen nach Zusammenführung nummerierter Kopien. Die neuen 48
  enthalten 20 Spaghetti-Fälle, 25 Bilder ohne Fehlerannotation und drei mit
  Unterextrusion. Für diese Frage zählen die letzten beiden Gruppen als negativ.
- **33 HCMUT-Fotos** aus den Ordnern für Validierung und Test
  [über GeekELement](https://github.com/GeekELement/3D-Print-Error-Detection/blob/2b2988f559551ada13832052e2d606fc5530727f/3D-printing-defects-database/data.yaml)
  (CC BY 4.0). Die 19 Spaghetti- und 14 Stringing-Fotos prüfen die Abgrenzung
  beider Fehler. Einige zeigen fertige Teile außerhalb der Kammer. Je ein Bild
  pro Dateistamm, keine bekannten Trainingsstämme. Ein Differenzhash über acht
  Orientierungen filtert nahe Kopien der Trainings-, Projekt- und bereits
  ausgewählten Webbilder. Andere Ausschnitte können unerkannt bleiben.
- **GLM 5.3 Flash über Vibe ACP** erhielt die Bilder unter neutralen Dateinamen
  ohne Referenzlabels. Gefragt war nach einem chaotischen Knäuel oder vielen
  unkontrollierten Schleifen. Einzelne Fäden, reguläres Infill und Reinigungslinien
  zählen als negativ. Die [26 bisherigen](glm_skz.json) und [81 neuen Antworten](glm_extra.json)
  sind pro Bild gespeichert. Die Bilder wurden gruppenweise vorgelegt.
  Lokale Modelle entscheiden einzeln ab einem Spaghetti-Score von 0,5.
  Die Scores wurden nicht nachträglich kalibriert. Die P1S-Aufnahmen wurden
  für diesen Vergleich nicht an GLM geschickt.

## Was aus den 156 P1S-Bildern wurde

Codex hat die Aufnahmen visuell bewertet, ohne die bisherigen Modell-Scores
als Referenz zu verwenden. Die Bewertungen sind vorläufig. Eine unabhängige
menschliche Kontrolle oder Prüfung der Werkstücke fehlt. Eine Null bedeutet
„im Bild kein entsprechender Fehler sichtbar“. Ein Fragezeichen kennzeichnet
unklare oder bei den Zusatzbildern ungeprüfte Fehlerarten.

| Verwendung der ursprünglichen Stichprobe | Bilder |
|---|---:|
| Für alle vier Fehler beurteilbar, ohne sichtbaren Fehler | 65 |
| Eindeutige Spaghetti | 8 |
| Nur für die binäre Auswertung geeignet, keine Spaghetti sichtbar | 23 |
| Kein erkennbares Druckobjekt | 42 |
| Zu dunkel, verdeckt, alte Filamentreste oder unklare Ansammlung | 18 |
| **Insgesamt aus 28 Druck-IDs** | **156** |

Für Stringing, Warping und Layer-Shift gab es keinen hinreichend eindeutigen
positiven P1S-Fall. Das volle Training kombiniert die 672 öffentlichen Beispiele
aus dem [ersten Versuch](README.md) mit 73 Bildern der eigenen Kamera. Die beiden
ImageNet-Netze bleiben eingefroren. Ihre Klassifikatoren wurden mit demselben
Verfahren wie zuvor neu trainiert. Der zusätzliche Spaghetti-Spezialist ist ein
explorativer Folgeversuch nach Sichtung dieser Ergebnisse. Er kombiniert die
beiden L2-normalisierten Merkmalsvektoren in einer logistischen Regression.
Beide Klassen erhalten gleiches Gewicht. Innerhalb jeder Klasse wird es zu
gleichen Teilen auf die verfügbaren Quellen P1S und öffentliche Fotos verteilt.

## Prüfung an eigenen Druckverläufen

103 zusätzliche Bilder aus vier Druck-IDs ergänzen den zeitlichen Verlauf,
soweit im Archiv verfügbar meist im Abstand von 45 Sekunden. Sie blieben in
allen Durchläufen vom Training ausgeschlossen. Auswertbar sind 96 ursprüngliche
und 83 zusätzliche Bilder aus 26 Druck-IDs. **Alle 39 positiven Bilder stammen
aus nur zwei Fehlerverläufen am selben Tag.** Die 140 Negativbilder schließen
auch sichtbare einzelne Filamentstränge ein.

Für jede der neun manuell zugeordneten Gruppen wurde der Klassifikator ohne
diese Gruppe neu trainiert. Damit sind sämtliche Bilder derselben Druck-ID und
zusammengefasste Wiederholungen gemeinsam aus dem jeweiligen Training entfernt.
Die Zeitangaben messen den Abstand vom ersten klaren Fehlerbild bis zum ersten
positiven Treffer auf einem klaren Fehlerbild. Sie enthalten weder die
Rechenzeit noch die Alarmlogik von Home Assistant. Ausgelassene Bilder und
unterschiedliche Abstände begrenzen die Genauigkeit.

| Modell | Spaghetti erkannt von 39 | Fehlalarme bei 140 Negativbildern | Druck-IDs mit Fehlalarm von 26 | Erster Treffer im Verlauf 1 / 2 |
|---|---:|---:|---:|---|
| EfficientNet vorher | 39 | 105 | 22 | sofort / sofort |
| EfficientNet nachher | 6 | 12 | 5 | 8 min 15 s / 27 min 45 s |
| ConvNeXt vorher | 36 | 78 | 24 | sofort / sofort |
| ConvNeXt nachher | 17 | 17 | 9 | sofort / 27 min 45 s |
| Spezialist | 4 | 15 | 5 | 6 min / 27 min 45 s |

Bei den 65 unauffälligen P1S-Bildern war „sauber“ nach dem Training für beide
Netze 52-mal die wahrscheinlichste Klasse. Vorher gelang das EfficientNet
keinmal und ConvNeXt einmal. Diese Verbesserung geht mit deutlich mehr
übersehenen Fehlern einher. Ein Treffer im ersten Fehlerbild kann zudem
auf frühere Fehlalarme im selben Druck folgen.

**Strengere Gegenprobe.** Bleibt der gesamte Tag der zwei Fehldrucke aus dem
Training, gibt es keine positiven P1S-Beispiele mehr im Training. Von 39 klaren
Fehlerbildern erkennt EfficientNet dann drei, ConvNeXt zwei und der Spezialist
keines. Alle drei bleiben bei den 65 auswertbaren Negativbildern dieses Tages
unter der Spaghetti-Schwelle. Beide Fehldrucke bleiben damit für den Spezialisten unentdeckt,
einer auch für ConvNeXt. Diese Stichprobe erlaubt keine Aussage zur
Zuverlässigkeit von GLM auf dem P1S.

## Bisheriger Projektbenchmark mit vier Fehlerarten

Gleiche 22 Bilder und Erwartungsbereiche wie [zuvor](README.md), ungewichtet.
Die GLM-Werte stammen aus dem gespeicherten Projektlauf. Der reine
Spaghetti-Spezialist gibt keine Werte für die anderen Fehlerarten aus.

| Kategorie | GLM 5.3 Flash | EfficientNet nachher | ConvNeXt nachher |
|---|---:|---:|---:|
| Stringing | 6/6 | 6/6 | 6/6 |
| Spaghetti | 4/4 | 4/4 | 3/4 |
| Warping | 1/1 | 0/1 | 1/1 |
| Layer-Shift | 1/2 | 0/2 | 0/2 |
| Sauber | 9/9 | 2/9 | 3/9 |
| **Gesamt** | **21/22** | **12/22** | **13/22** |

## Lokal wiederholen

Zusätzlich zu den [Eingaben des ersten Versuchs](README.md) werden dessen
Ausgabeordner `pilot/`, der SKZ-Validierungssplit als `skz-validation.parquet`
und der private Ordner `p1s/` mit `bewertungen.csv` und den referenzierten
Originalbildern benötigt. Die CSV enthält pro Bild Druck-ID, Gruppe, UTC-Zeit,
relativen Pfad, SHA-256, vier Bewertungen, Quelle, Sichtbarkeit und eine Notiz.
Die lokale Vergleichsansicht `p1s/Bewertungen.html` zeigt alle 259 Bilder samt
Begründung und erlaubt die Auswahl verpasster Fehler und falscher Alarme von
ConvNeXt. Die ursprüngliche Sichtungsvorlage bleibt separat erhalten.

```bash
D="$HOME/.local/share/bambu-stringing/vision"
"$D/env/bin/python" -m benchmark.local_vision.retrain "$D" "$D/neuer-versuch"
```

Der Ausgabeordner muss neu sein. Die drei Gewichtsdateien enthalten nur die
Klassifikatoren. `run.json` enthält Manifest, Bewertungen und Scores,
`metrics.json` die aggregierten Ergebnisse und `p1s.csv` die privaten
Einzelbewertungen mit Modellausgaben. Nur `public.csv` ist für den Export als
[öffentlicher Vergleich](spaghetti_107.csv) vorgesehen. Neue private Aufnahmen
bleiben außerhalb des Projektordners. Das Skript verändert weder die aktive
Integration noch den gespeicherten Projektbenchmark.

## Vergleichsbetrieb auf Home Assistant

Die [optionale Integration](../../INSTALLATION.md) verwendet den auf den
672 öffentlichen Trainingsbildern trainierten ConvNeXt-Tiny-Klassifikator des
ersten Versuchs. Die Modellgewichte enthalten keine P1S-Fotos. Der
[NumPy-Code](../../custom_components/bambu_stringing/core/convnext.py) liest die
numerischen Arrays des festgelegten Torchvision-V1-Modells und des exportierten
Klassifikators. Die beiden Schwellen stammen aus 60 unauffälligen P1S-Bildern
vor dem Fehlertag. Pro Ansicht wurde der Wert am 95. Perzentil gewählt.
Ein Treffer in einer der beiden Ansichten genügt. Die lokalen Werte werden
vor der Entscheidung nicht auf Prozent gerundet.

Im ergänzenden Entwicklungsversuch mit gruppenweise bestimmten Schwellen
erkannte das Verfahren 21 von 39 Fehlerbildern und markierte 8 von 140
Negativbildern fälschlich. Die erste korrekte Meldung kam nach 45 Sekunden
beziehungsweise sofort. Im zweiten Verlauf dauerte es danach 18 Minuten und
45 Sekunden bis zum nächsten Treffer. Die zwei Vorfälle reichen nur zur
Entwicklung. Der Vergleich wirkt sich deshalb auf keine Druckeraktion aus.

So lässt sich der mitgelieferte Klassifikator aus dem ursprünglichen Pilotlauf
reproduzieren. Der Export benötigt die Trainingsumgebung. Die laufende
Integration verwendet Pillow und NumPy.

```bash
D="$HOME/.local/share/bambu-stringing/vision"
"$D/env/bin/python" -m benchmark.local_vision.export_head \
  "$D/pilot/convnext_tiny.pt" custom_components/bambu_stringing/core/convnext_head.npz
```
