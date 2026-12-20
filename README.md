# MotionLib Studio 1.0.1

Lokale Bewegungsanalyse für Blender und StoryPipe. Die [Messwerte und Grenzen](VERIFICATION.md) stammen aus synthetischen und realen Aufnahmen. Browser, CLI und REST-Endpunkte verwenden denselben Python-Kern. Die private Bibliothek liegt außerhalb des Repositories. Für Videoanalyse und Export wird kein KI-Konto benötigt.

**Modes** (CLI `--mode`): **fast** = MediaPipe Full preview; **quality** = spatial 3D depth + temporal stabilization (default); **production** = hands/fingers, 3D contacts, IK, StoryPipe hooks. Backends: `motionlib backends` (experimental adapters are labeled). Model compare: `motionlib compare-models video.mp4`. GitHub library: `library/index.json` + [docs/CI.md](docs/CI.md). DoD matrix: [docs/PRODUCTION_READINESS.md](docs/PRODUCTION_READINESS.md). Install: [docs/INSTALL.md](docs/INSTALL.md). Changelog: [docs/CHANGELOG.md](docs/CHANGELOG.md).

![Studio mit synthetischem Winktest](studio.png)

## Schnellstart (Studio)

Im Projektordner startet **`./studio`** die Weboberfläche: zuerst erscheinen Paketname und Version (aus `pyproject.toml` / `motionlib-studio`), danach der lokale Server auf Port **8877**.

```bash
chmod +x studio   # einmalig, falls nötig
./studio
```

Ausgabe z. B. `MotionLib Studio v1.0.1 → http://127.0.0.1:8877` — diese URL im Browser öffnen. Alternativ: `motionlib serve` (gleicher Port und Banner). Anderer Port: `./studio --port 9000` oder `MOTIONLIB_STUDIO_PORT=9000 ./studio`. Beenden mit Ctrl+C.

Unter macOS öffnet ein Doppelklick auf **`start.command`** dieselbe Logik (inkl. venv-Setup).

## Start auf Apple Silicon

Vorausgesetzt sind macOS 13 oder höher und Homebrew. Im Terminal in den entpackten Ordner wechseln. Den ersten Befehl nur für fehlende Abhängigkeiten ausführen.

```bash
brew install python@3.12 ffmpeg
./studio
```

Der erste Start legt eine lokale Python-Umgebung an und lädt die Abhängigkeiten. Der Browser öffnet [127.0.0.1:8877](http://127.0.0.1:8877). Das Terminal bleibt geöffnet. Mit Ctrl+C beenden. Bei verschobenem Projekt die Umgebung neu erstellen. Blender 4.3 ist optional für den Import von Rig-Dateien und den FBX-Export. Auf macOS wird auch der Standardpfad in Applications erkannt.

## Linux und manueller Start

Python 3.12, FFmpeg mit libx264, libGL und PortAudio bereitstellen. Unter Debian/Ubuntu sind die Systempakete ffmpeg, libgl1 und libportaudio2 relevant.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
motionlib doctor
./studio
# oder: motionlib serve
```

## Erste Aufnahme

1. Über **10 Testbewegungen laden** synthetische FK-Beispiele anlegen. Das funktioniert ohne KI-Modelle. Die enthaltenen Vorschauen zeigen Gelenke und sind keine geeigneten Eingaben für Personenerkennung.
2. **Analyse einstellen** öffnen, **Frontale 2D-Bewegung** aktivieren und [golden/wave-input.mp4](golden/wave-input.mp4) ablegen. Die erste Analyse lädt bei Bedarf die Google-Modelle für Körper, Hände und Gesicht und prüft ihre SHA-256-Werte. Danach funktioniert diese Analyse ohne Netz.
3. Aufnahme und Skelett vergleichen. Zum Drehen ziehen, einzelne Frames mit dem Regler prüfen. Für echte räumliche Bewegungen den 2D-Modus wieder ausschalten. Quelldateien ohne Browser-Codec vorab als H.264-MP4 konvertieren.
4. Tags prüfen und speichern. Paket als ZIP, GLB, BVH, JSON oder Vorschau herunterladen. GLB in Blender über den glTF-Importer öffnen und die Timeline abspielen. Die private ZIP enthält Beobachtungen, sofern vorhanden. Die Originalaufnahme bleibt lokal.
5. Die **Community**-Funktion bereitet einen Beitrag vor. Vor dem Teilen Titel und Tags auf private Angaben prüfen. Die Veröffentlichung ist ein eigener [Pull Request](CONTRIBUTING.md).

## Terminal und Agenten

Im Projektordner nach dem Startskript in einem neuen Terminal zuerst die virtuelle Umgebung aktivieren. Die folgenden Beispiele beziehen sich auf die mitgelieferte Winkbewegung. Die Videoanalyse gibt eine neue ID aus.

```bash
source .venv/bin/activate
motionlib demo
motionlib search "Winken"
motionlib import golden/wave-input.mp4 --planar --hands --face --camera
motionlib validate 00000000000a
motionlib export 00000000000a wave.glb
motionlib export 00000000000a wave.bvh
motionlib export 00000000000a wave.fbx
motionlib export 00000000000a wave.zip
motionlib retarget 00000000000a small-rig.json > small-motion.json
motionlib storypipe 00000000000a hero L01 wave_center
motionlib clip 00000000000a wave-map.json hero L01 > shot-fragment.json
```

- **Video** verarbeitet MP4, MOV, WebM, MKV oder AVI bis 60 Sekunden und 256 MiB. Eine Person, konstante Bildrate, möglichst fester Bildausschnitt. Größere Bildraten werden auf höchstens 30 Abtastungen pro Sekunde reduziert. Optional verfolgt `--roi 0.4 0.5 0.1 0.2` einen Bereich ab dem ersten Bild. Koordinaten sind relative Werte für linke Kante, obere Kante, Breite, Höhe.
- **Rig-Import** verwendet Blender ohne GUI und übernimmt die erste aktive Armature-Animation. Die Namen müssen zu den 20 Gelenken in [motion.schema.json](motionlib/motion.schema.json) passen. Namensräume wie mixamorig: sind möglich. BVH wird in Zentimetern interpretiert. GLB muss alle Ressourcen eingebettet enthalten. Nur vertrauenswürdige lokale Dateien öffnen. Die Anwendung ist kein Mehrbenutzerdienst oder Sandbox.
- **Speicher** liegt unter ~/.motionlib. Mit MOTIONLIB_HOME ist ein anderer Pfad möglich. Für veröffentlichungsfähige Projekte außerhalb des Git-Verzeichnisses bleiben. Lokale Rohdaten sind unverschlüsselt. Löschen im Studio entfernt die jeweilige lokale Aufnahme einschließlich der Analyse. Exportierte Kopien bleiben bestehen.
- **Bibliothek:** Der Git-Ordner `library/` (`index.json` + `assets/`) ist der veröffentlichte Katalog; Studio-Uploads liegen optional unter `~/.motionlib/library`. Details: [docs/STUDIO_LIBRARY.md](docs/STUDIO_LIBRARY.md).
- **Suche** kombiniert Titel, Tags und Synonyme (DE/EN, z. B. `winken` → wave-ähnliche Einträge) über `GET /items?q=…`. Die Basistags folgen geometrischen Regeln. Zusätzliche Beschreibungen sind optional. `motionlib tag ID` nutzt **automatisch OpenRouter**, wenn `OPENROUTER_API_KEY` gesetzt ist (Cloud-Vision, kein lokales Modell nötig). Sonst Ollama auf Port 11434 (`MOTIONLIB_MODEL`, Standard `qwen2.5vl:7b`). Optional: `MOTIONLIB_CLOUD_MODEL` (Standard `openai/gpt-4o-mini`), `MOTIONLIB_OPENROUTER_BASE_URL`, `MOTIONLIB_TAG_BACKEND=auto|cloud|local`. Erzwingen: `--send-six-frames-to-openrouter` bzw. `--local`. Im Studio bestätigt die Cloud-Schaltfläche den Versand von sechs Bildern. Details: [docs/INSTALL.md](docs/INSTALL.md). Keine Schlüssel in Git speichern.
- **API** liefert JSON über GET /items?q=Winken, /items/ID/points und /jobs/JOB. Schreiboperationen erfordern den Sitzungstoken der lokalen Seite im Header X-Motion. Automatisierung bevorzugt die CLI. stdout enthält Ergebnisdaten, Diagnoseausgaben gehen an stderr.

## 3D und mehrere Aufnahmen

Die Voreinstellung verwendet das Heavy-Modell von MediaPipe und einen geometrischen Abgleich der perspektivischen Verkürzung. Den Schalter für frontale 2D-Bewegung bei räumlichen Bewegungen deaktiviert lassen. Der Schnellmodus verwendet den bisherigen Full-Schätzer. Die neue Anwendung lädt das Heavy-Modell beim ersten Einsatz separat herunter. Vorhandene Bibliotheken bleiben lesbar. Die Modellwahl wirkt auf neue Importe.

**Mehrere Kameras**. Pro Kamera ein synchronisiertes Video derselben Person einzeln importieren. Die IDs in der Reihenfolge der aktiven Kameras aus der QCA-Datei eintragen. Im Studio unter Mehrere Kameras die Kalibrierung auswählen und 3D kombinieren. Unterstützt sind ungebinnte Qualisys-QCA-Daten im Format des Pose2Sim-Beispiels, Z nach oben, unveränderte Pixelgeometrie. Bildrate und Länge müssen übereinstimmen. Synchronität, richtige Reihenfolge und gleichbleibende Personenidentität sind vom Aufnahme-Setup abhängig. Falsche Zuordnung kann trotz niedriger Rückprojektionsfehler unplausible Ergebnisse liefern.

**Mehrere Personen**. Unter Analyse einstellen die Personenzahl festlegen. Jede ausreichend lange Spur erscheint als separater Körperclip. Die Zuordnung erfolgt nach Position und Geschwindigkeit. Bei Verdeckung oder Kreuzung sind Spurwechsel möglich. Dieser Modus speichert keine Kopie der Aufnahme und bearbeitet weder Hände noch Gesicht noch Kamera. Er rekonstruiert keine gemeinsame 3D-Szene. Die CLI unterstützt bis zu sechs Personen.

```bash
motionlib import aufnahme.mp4
motionlib import aufnahme.mp4 --mode fast
motionlib import aufnahme.mp4 --mode quality
motionlib import aufnahme.mp4 --mode production --backend spatial
motionlib compare-models aufnahme.mp4 --out compare.json
motionlib people gruppe.mp4 --limit 2
motionlib multiview Calib.qca.txt ID1 ID2 ID3 ID4
motionlib storypipe-bundle ID hero L01 --mapping wave-map.json --out /tmp/sp
motionlib acceptance ID
motionlib catalog build
motionlib catalog search winken
motionlib backends
```

Der [Realvideotest](VERIFICATION.md) lädt die verwendeten Beispieldateien nur nach ausdrücklichem CLI-Aufruf. Die fremden Aufnahmen und Modellgewichte sind nicht Teil dieses Repositories.

## StoryPipe

Der [Beispielexport](storypipe-example.json) ordnet 48 Frames anhand der räumlichen Positionen von Unterarm und Hand drei Posen zu. Jede Pose in [wave-map.json](wave-map.json) verweist mit ID und nullbasiertem Frame auf eine kalibrierte Referenz aus der Bibliothek. Pose-Namen an das Ziel-Rig anpassen. Ziel-FPS, Gelenke und Referenzframes festlegen. Jede Zuordnung wird nach mittlerer Gelenkdistanz zur Referenz ausgewählt. Ein Wechsel benötigt 15 mm Verbesserung. Die resultierenden Zeiten sind relativ zum Start der angegebenen Dialogzeile.

**Einbau**. Die Einträge unter clips in die Rig-Clips übernehmen, actions an die Blockaktionen und events an die Shot-Events anhängen. Die review-Daten bleiben separat. Actor, Line, Posen und Aktions-IDs müssen im Zielprojekt passen. Ein Clip darf die Shot-Dauer nicht überschreiten. Vor der Freigabe StoryPipe-Preflight und visuellen Render prüfen. Die Namen im Beispiel sind keine Zusicherung vorhandener Katulu-Posen. Für eine Einzelzuordnung unterstützt das Studio pose, body und hand. Der CLI-Clip erzeugt eine zeitliche Folge. Das Projekt modifiziert keine StoryPipe-Dateien automatisch.

## Datenvertrag und Tests

Siehe [Prüfbericht](VERIFICATION.md) und [Datenvertrag](FORMAT.md). Code und mitgelieferte eigene synthetische Beispiele unter Apache-2.0. Externe Modelle, Bibliotheken und importierte Medien behalten ihre jeweiligen Bedingungen. Keine fremden Filme oder Modellgewichte im Repository.

## Recent changes
- **2026-12-19** — wrist post-len MLP: real mono **54.57 mm** FAIL (multicam 21.27 PASS); thresholds unchanged (`docs/CHANGELOG.md`)
- **2026-12-18** — DoD: synth MPJPE 5.48 mm, Katulu technical render PASS, real mono/multicam improved but still FAIL (128.1 / 31.1 mm); Mixamo/Meshy SKIPPED (`docs/PRODUCTION_READINESS.md`)
- **2026-12-18** — Earlier: synth 8.10 mm, 126 CMU assets, process-motion E2E, contact gates PASS
- 2026-12-17: Motion library bootstrap — multi-source importers + `import-source` CI ([docs/LIBRARY_BOOTSTRAP.md](docs/LIBRARY_BOOTSTRAP.md)).
- **2026-12-17** — 1.0.1 production readiness: P0 checksum/acceptance, lossless community roundtrip, GitHub library + Actions (`docs/PRODUCTION_READINESS.md`, `docs/CI.md`)
- **2026-12-17** — MotionLib Studio 1.0.0: Modes/adapters, StoryPipe, OpenRouter cloud tagging (`docs/INSTALL.md`, `docs/CHANGELOG.md`)

## Auf GitHub stellen

Zuerst ein leeres Repository ohne initiale README anlegen. Im entpackten Ordner ausführen. Die letzte Zeile veröffentlicht den gewählten Git-Stand. Bei abweichendem Namen die Remote-URL anpassen.

```bash
git init -b main
git add .
git status --short
git commit -m "MotionLib 1.0.0 — roadmap adapters/modes/StoryPipe/cloud tagging"
git remote add origin https://github.com/iamthamanic/motion-lib.git
git push -u origin main
```
