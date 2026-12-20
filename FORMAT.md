# MotionLib 0.1

Ein Paket ist ein Verzeichnis oder ZIP. Das versionierte motion.json ist die Datenquelle. Das [Schema](motionlib/motion.schema.json) definiert die feste Reihenfolge und Dimension. Die Laufzeit prüft zusätzlich Quaternionennormen, Frameanzahl und Prüfsummen.

| Datei | Bedeutung |
|---|---|
| manifest.json | ID, Titel, Tags, Quelle, Lizenzstatus, Zeitachse und SHA-256 je Nutzdatei. Prüfsummen schützen vor versehentlicher Veränderung, keine digitale Signatur. |
| motion.json | Rechtshändiges Koordinatensystem, Meter, Y nach oben, Figur blickt in +Z. Lokale Einheitsquaternionen als x,y,z,w. Root ist absolute Translation. Bild i entspricht i/fps Sekunden. Die Dauer ist frames/fps. |
| motion.glb | Animiertes glTF 2.0 mit Skin und geometrischem Referenzkörper. |
| motion.bvh | Hierarchie mit ZXY-Rotationen in Grad und Translation in Zentimetern. |
| preview.mp4 | Frontale Skelettvorschau. Die Golden-Ordner enthalten zusätzlich zwei Ansichten. |
| observations.json | Optional privat. Pro Frame Zeit in ms, Pose mit x,y,z und Sichtbarkeit, optionale Handlandmarks und Blendshapes. x,y normiert relativ zum analysierten Bild, z ist modellrelative Tiefe. Die optionale affine Bildbewegung beschreibt Pixel im skalierten Bild bis 960 px. Das Objektfeld enthält eine normierte Trackingbox oder null. |
| contacts.json | Geschätzte Fußkontakte über Höhe und Geschwindigkeit, Intervalle [start, stop). Keine verifizierten Griffe. |
| validation.json | Fehlende und unsichere Frames, Abdeckung und größter Gelenksprung. needs_review bleibt bis zur externen Sichtprüfung bestehen. |

Die 20 Gelenke bilden eine Hierarchie mit konstanten Knochenlängen. Zum Vorwärtsrechnen Elternrotation mit lokaler Rotation multiplizieren. Position ist Elternposition plus mit der Elternrotation gedrehter Ruheoffset. Ein alternatives Profil kann die Offsets und Root-Skalierung für ein kompatibles Skelett ändern. Fehlende Messungen werden linear interpoliert, an Rändern gehalten und geglättet. Die Tiefe des Hüftzentrums bleibt konstant. Gelenkdrall ist aus Positionen allein nicht eindeutig bestimmbar. Die 2D-Option verwendet die Bildkoordinaten und feste Fußausrichtung.

## Herkunft

- [MediaPipe](https://github.com/google-ai-edge/mediapipe) für Pose, Hände und Gesicht. Modell-URLs und Prüfsummen stehen in motionlib/capture.py.
- [OpenCV](https://github.com/opencv/opencv) für Videodekodierung, CSRT und optischen Fluss.
- [Blender](https://www.blender.org/) und [FFmpeg](https://ffmpeg.org/) als separate lokale Programme.
- Python-Pakete und Versionsgrenzen in pyproject.toml. Kamera- und Objektmessungen sind zweidimensional. Finger und Gesicht bleiben separate Beobachtungen außerhalb der 20 Körpergelenke.

## Ergänzungen der Anwendung 0.2.0

Der Datenvertrag bleibt bei 0.1. Die Felder in validation.json sind abwärtskompatibel ergänzt. jump_frames markiert Gelenkgeschwindigkeiten über 8 m/s. below_floor markiert Fußpunkte tiefer als −5 cm. wrist_torso_overlap benutzt einen vereinfachten Bereich von 11,5 cm um die Rumpfachse. cut_frames weist auf starke Helligkeits- und Farbwechsel hin. Die Glättung endet an vermuteten Schnitten. Der Detektor erzeugt daraus keine getrennten Shots.

image_overlap_only bedeutet, dass mindestens drei erkannte Handpunkte innerhalb der zweidimensionalen Objektbox liegen. Das belegt weder Berührung noch Druck. Der Multiview-Modus schreibt den Median der Rückprojektionsfehler in source.metrics.median_reprojection_px, außerdem die Anzahl interpolierter Gelenkmessungen und betroffene Frames. Bei diesen Paketen sind die normalen Einzelkamera-Felder missing und coverage nicht zur Bewertung der Sichtbarkeit geeignet. Die Körperlage wird aus der Kalibrierung bestimmt. Der erste horizontale Hüftpunkt bildet den Ursprung, die Höhe bleibt erhalten.

Beim manuellen Import eines GLB in Blender vorab die Bildrate des MotionLib-Manifests setzen. Der integrierte Blender-Konverter ermittelt diese für MotionLib-GLBs anhand der gleichmäßig verteilten Zeitstempel.

## Ergänzungen ab 0.3.0–1.0.0

Der motion.json-Vertrag bleibt bei Version 0.1 (20 Körpergelenke). Zusätzliche optionale Paketdateien:

| Datei | Bedeutung |
|---|---|
| hands.json | Fingerketten (21 Landmarks/Seite) in Weltmetern, an LeftHand/RightHand gebunden |
| face.json | Optional: Blendshapes pro Frame (MediaPipe → Retarget-Mapping) |
| reference.json | Charakterunabhängige Referenzgelenke mit confidence + t_ms |
| storypipe-hook.json | Render-/Preflight-Hinweise für StoryPipe/Katulu |
| keyframes/NNN.webp | Optionale Original-Stills (nur bei geklärten Rechten) |
| contacts.json | Zusätzlich `contact_3d` mit distance_m / penetration_m (echte 3D-Nähe) |

**Prüfsummen:** `manifest.json` enthält **niemals** eine Prüfsumme von sich selbst. `motionlib.core.file_digests()` schließt `manifest.json` aus.

**GitHub-Bibliothek:** versionierte Pakete unter `library/assets/<id>/`, Katalog `library/index.json` (`motionlib.library.index/2`). Agenten: `motionlib catalog search|show` (CLI-Standard: `TECHNICALLY_VALIDATED` / `--dev`; strikte Production: `--production`) — siehe [docs/AGENT_RUNBOOK.md](docs/AGENT_RUNBOOK.md), [docs/CATALOG_AGENT.md](docs/CATALOG_AGENT.md) und [docs/CI.md](docs/CI.md).

validation.json ergänzt jump_count, root_z_range_m, contact_error_m, max_penetration_m. Die absolute Hüfttiefe (Root-Z) ist bei monokularer Qualitätsschätzung nicht mehr fest null — siehe depth.apply_root_motion. Retarget-Profile dürfen `axes` / `axis_map` für Achsenausrichtung enthalten.
