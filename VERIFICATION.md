# Prüfbericht MotionLib Studio (Basis 0.2.0, Ziele 1.0.0)

Ab 1.0.0 gelten die Acceptance-Ziele in `motionlib/acceptance.py` (Synthetisch ≤10 mm, Real mono ≤50 mm, Multi-Cam ≤25 mm, Kontakt ≤2 mm, Penetration ≤1 mm, 0 ID-Swaps, 0 Gelenksprünge). Die unten stehenden 0.2.0-Messwerte bleiben die letzte veröffentlichte Realprobe; neue Läufe mit `real_benchmark.py` und `motionlib compare-models` fortschreiben.

Getestet unter Linux x86_64 mit Python 3.12.16, MediaPipe 0.10.21, OpenCV 4.11, FFmpeg und Blender 4.3.2. Die Tests verwenden 6 echte Videodateien aus drei unterschiedlichen Szenen und ein selbst erzeugtes Video. Die vier Kameras des ersten Versuchs zeigen dieselbe Bewegung. Die Stichprobe ist klein und wurde während der Entwicklung ausgewertet. Sie ist kein unabhängiger allgemeiner Genauigkeitsnachweis.

## Synthetischer Vergleich mit bekannten Gelenkpositionen

Eingabe [wave-input.mp4](golden/wave-input.mp4), Referenz [Motion](golden/00000000000a/motion.json). Alle 48 Bilder und 20 Gelenke, euklidischer Abstand nach Abzug der Hüftposition, keine zusätzliche Ausrichtung oder Skalierung. Der 3D-Lauf verwendet keine Referenzdatei im Schätzer.

| Verfahren | Mittel | 95. Perzentil | Separater Hüftfehler |
|---|---:|---:|---:|
| 0.1.0 räumlich | 136,60 mm | 313,15 mm | 2,16 mm |
| 0.2.0 räumlich | 17,38 mm | 35,12 mm | 7,28 mm |
| Frontale 2D-Vorgabe | 7,86 mm | 21,50 mm | 2,16 mm |

Die Figur winkt in der Bildebene. Der neue Schätzer vergleicht projizierte Segmentlängen mit dem Rig und dämpft unplausible Tiefe bei geringer Streuung. Eine Person mit anderen Proportionen oder weiter zur Kamera ausgestreckten Gliedmaßen kann diesen Test nicht ersetzen. Die separate Hüftabweichung hat sich verschlechtert. Die absolute Tiefe des Körpers ist mit einer Kamera weiterhin unbestimmt.

## Reale Aufnahmen

Quelle [Pose2Sim Demo SinglePerson](https://github.com/perfanalytics/pose2sim/tree/87f252c81e4e97dd5a5433615bbc01cc3a52f74a/Pose2Sim/Demo_SinglePerson). Eine Person auf einem Laufband mit starken seitlichen Ausweichbewegungen. Vier Kameras mit je 100 Bildern bei 60 FPS, davon je 50 gleichmäßig abgetastete Bilder. Kein Frame der Auswertung wurde wegen schlechter Qualität entfernt.

Für jede Einzelansicht wurde RTMPose-M auf den anderen drei Kameras ausgewertet. Ein fester Bildbereich begrenzt die Personensuche. Die übrigen 2D-Koordinaten wurden nach Entzerrung mit den QCA-Parametern linear trianguliert und ins Koordinatensystem der Testkamera transformiert. Vergleich über Schultern, Ellbogen, Handgelenke, Hüftgelenke, Knie und Knöchel beider Seiten, relativ zur Hüftmitte. Keine Optimierung der zeitlichen Verschiebung. Diese geschätzte Referenz enthält Fehler durch Verdeckung, Kalibrierung, verschiedene Definitionen der Gelenkzentren und das zweite Modell. Es liegen keine synchronen Markerpositionen als absolute Wahrheit vor.

| Ansicht | Version 0.1.0 | Version 0.2.0 | 95. Perzentil neu |
|---|---:|---:|---:|
| 1 | 134,2 mm | 125,8 mm | 232,1 mm |
| 2 | 241,4 mm | 94,0 mm | 244,4 mm |
| 3 | 143,4 mm | 135,1 mm | 277,4 mm |
| 4 | 151,3 mm | 156,6 mm | 340,7 mm |
| Mittel | 167,6 mm | 127,9 mm | – |

Ansicht 4 ist im Mittel um 5,3 mm schlechter. Ansicht 2 verbessert sich am stärksten. Der größte Gelenksprung dort sinkt von 1,147 m auf 0,179 m.

Bei der kombinierten Vierkamera-Rekonstruktion beträgt der Abstand zur RTMPose-Vierkamera-Referenz im Mittel 58,18 mm, im Median 47,91 mm und am 95. Perzentil 119,19 mm. Beide Verfahren verwenden hier dieselben Kameraansichten und dieselbe Kalibrierung. Die Werte sind deshalb nicht direkt mit der Einzelkamera-Messung vergleichbar. Die mediane Rückprojektion beträgt 9,53 Pixel. Die Einzelwerte stehen in [real-results.json](real-results.json).

- [NTU RGB+D, Einzelaufnahme](https://github.com/open-mmlab/mmaction2/blob/a5a167dff2399e2d182a60332325f9c0d4663517/tools/data/skeleton/S001C001P001R001A001_rgb.avi). 103 analysierte Bilder, vollständige Detektion, maximale Gelenkänderung 60,3 mm pro analysiertem Bild.
- [OpenPose, Straßenszene](https://github.com/CMU-Perceptual-Computing-Lab/openpose/blob/5c5d96523ef917bd30301245fdc8343937cae48d/examples/media/video.avi). Beim Test mit zwei Zielpersonen entstanden Spuren mit 103 und 84 Bildern. Eine Messlücke wurde ergänzt. Spur 1 hat vier Warnungen bei den nullbasierten Frames 2, 3, 74 und 78. Größter Schritt 491,6 mm. Spur 2 hat keinen Sprung über 8 m/s und maximal 243,8 mm pro Bild. Diese beiden Zusatzvideos sind Funktionstests ohne 3D-Referenz.

## Integrationsprüfungen

20 Tests mit eingeschalteten Video- und Blender-Tests. Der 30-FPS-Import war zunächst fehlerhaft. Nach Korrektur blieben alle 50 Frames aus Kamera 2 bei GLB, BVH und FBX erhalten. Der größte absolute Koordinatenunterschied zwischen exportiertem Skelett und Blender-Rückimport liegt unter 0,001 mm. Das misst nur die Konvertierung.

Chromium Headless prüfte Upload per Dateifeld mit Kamera 2, Wiedergabe, Titeländerung, Community-Download und Seitenbreite 390 px. Die vier Aufnahmen wurden über den Browser mit einer QCA-Datei kombiniert und abgespielt. Das Community-Paket enthielt weder Quelle noch observations.json. Die zehn synthetischen Testbewegungen prüfen FK und Datenintegrität.

Das StoryPipe-Beispiel wurde in 0.1.0 auf die Schemaausschnitte actions und events geprüft. 0.2.0 prüft Zuordnung, Dauer und Posenanzahl erneut. Kein Endrender mit Katulu. Protokolltests für die KI-Anbindung verwenden lokale Testantworten. Keine Live-Anfrage an Ollama oder OpenRouter. Kein macOS-Lauf, kein GitHub-Push und kein Hosted-CI-Lauf. Die Workflowdatei sieht macOS und Linux vor.

## Wiederholung

Im entpackten Projekt mit eingerichteter Umgebung und Blender ausführen.

```bash
source .venv/bin/activate
ML_VIDEO=1 ML_BLENDER=1 python -m unittest -v
```

Der optionale Realvideotest holt die fremden Quelldateien und Modellgewichte mit curl und prüft SHA-256. Die Lizenzen und Nutzungsbedingungen der Quellen gelten separat. Eine eigene Testumgebung verhindert, dass die Testimporte in der persönlichen Library landen. rtmlib wird ohne weitere Abhängigkeiten installiert, da OpenCV bereits als Contrib-Paket vorliegt.

```bash
python3.12 -m venv .venv-benchmark
source .venv-benchmark/bin/activate
python -m pip install -e . onnxruntime==1.32.0 tqdm
python -m pip install --no-deps rtmlib==0.0.16
export MOTIONLIB_HOME="$HOME/.motionlib-benchmark"
python real_benchmark.py --download
python verify_real.py --download
```

Der Schnellmodus im Vergleich reproduziert den alten Körper-Schätzer. Die ausgegebenen Werte können durch Betriebssystem und Modellruntime leicht variieren. Die im Bericht genannten Originalwerte stammen aus Läufen vor und nach der Anpassung. Der Download ist zum Betrieb des Studios nicht nötig.

## Freigabegrenzen

Spurwechsel bei Verdeckungen, Kameraschnitte, tatsächlicher Fingerkontakt, Kollisionsfreiheit und die visuelle Qualität auf einem neuen Rig sind nicht automatisch abgesichert. Sprung-, Bodenkontakt-, Rumpf- und Schnittprüfungen sind Warnhinweise. Eine Projektion auf ein Objekt beweist keinen Griff. Keine automatische Produktionsfreigabe.
