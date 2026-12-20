# MotionLib Studio — Bibliothek & Suche

## Zwei Speicherorte

| Ort | Rolle |
|-----|--------|
| **`library/` im Git-Repo** (`index.json` + `assets/<id>/`) | **Katalog-Datenbank** — veröffentlichte Motions, Basis für Studio-Liste, CLI `motionlib catalog`, Agent-Zugriff |
| **`~/.motionlib/library/`** | **Lokale Sandbox** — Studio-Uploads, Demos, private Aufnahmen (nicht automatisch im Git-Katalog) |

Standard für `./studio`: Katalog aus dem Repo (`library/index.json`), ergänzt um **nur-lokale** IDs, die noch nicht im Index stehen.

Override: `MOTIONLIB_CATALOG_ROOT=/pfad/zum/library`.

Uploads landen weiterhin unter `~/.motionlib/library/<id>/`; Abspielen und Export funktionieren für Katalog- und Sandbox-Einträge (`get()` sucht zuerst `library/assets/`, dann lokal).

## Suche

- **Studio:** Suchfeld → `GET /items?q=…&field=…`
- **CLI:** `motionlib search <query>` und `motionlib catalog search …`

Implementierung: `motionlib/library_search.py` — Tokenisierung, deutsche/englische **Synonyme** (z. B. `winken` ↔ `wave`), leichtes Stemming, gewichtete Feld-Scores (Titel, Tags, `action_class`, semantische Beschreibung), Fuzzy-Token-Matching. Kein externer KI-Dienst nötig.

### Beispiel-Queries

| Eingabe | Typische Treffer |
|---------|------------------|
| `winken` | Einträge mit wave/Wink-/Hand-oben-Tags oder Titel |
| `fall zur seite` | `seitwärts`, Fall-/Sturz-nahe Tags und Titel |
| `mann fällt` | Kombination aus Person-/Fall-Synonymen |

Optional kann später `semantic` in Manifests die Scores verstärken (Ollama/OpenRouter bleiben optional).

## API

- `GET /items` — schlanke Liste (Katalog + lokale Zusätze)
- `GET /items/{id}` — vollständiges Manifest für die Detailansicht
- `GET /items/search-fields` — Suchfelder für das Studio-Dropdown