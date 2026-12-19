# Öffentliche Bewegungen

**Agent / Feature-Branch Persistenz:** Während aktiver Entwicklung auf dem Feature-Branch mindestens alle 15 Minuten committen und pushen; `STATE.md` (UTC) mitführen. Details: [`docs/GIT_PERSISTENCE.md`](docs/GIT_PERSISTENCE.md).

Der Code ist Apache-2.0. Beiträge im Ordner community behalten die im Manifest angegebene Datenlizenz. Bei eigenen Beiträgen die Urheberschaft und sämtliche nötigen Rechte vorab prüfen. Personen, Titel, Tags und charakteristische Bewegungen können identifizierbar sein. Der Export ist keine Anonymisierung. Keine ungeklärten Film- oder Plattformdaten einreichen.

1. In einem eigenen Fork auf einem neuen Branch arbeiten. Die lokale Installation aktivieren.
2. Aufnahme sichten. Sichtbarkeit, Stand, Hände, Titel, Tags und Lizenz prüfen. Die persönliche Freigabe erfolgt außerhalb der technischen Prüfung.
3. Im Browser ein Community-ZIP erstellen. Es lokal als community/ID.zip ablegen, wobei ID exakt dem Feld id in manifest.json entspricht. Alternativ im Terminal mit echten Werten ausführen.

```bash
motionlib community "$ID" "community/$ID.zip" --license CC-BY-4.0 --credit "$CREDIT" --rights-confirmed
motionlib index community > index.tmp && mv index.tmp community/index.json
git add "community/$ID.zip" community/index.json
git diff --cached --stat
git commit -m "Add reviewed motion $ID"
git push -u origin HEAD
```

4. Pull Request mit Quelle, Rechtebeleg, Modellherkunft und bekannten Fehlern erstellen. Der Maintainer prüft den vollständigen Inhalt und die Lizenz vor dem Merge. Kein Auto-Merge. Die CI prüft die technische Struktur. Keine persönlichen Belege öffentlich hochladen.
5. Nach dem Merge kann jeder das Paket aus dem öffentlichen Repo beziehen und mit `motionlib install community/ID.zip` lokal einlesen. Nur die geprüften numerischen Daten werden übernommen. Vorschau und Austauschformate werden neu erzeugt. Doppel-IDs werden abgelehnt.

Für ein größeres Archiv den Ordner community in ein separates Repository übernehmen. Der Index lässt sich mit einem beliebigen Ordnerpfad erzeugen. Das vorliegende Projekt nutzt einen gemeinsamen Git-Stand, damit Software und Katalog mit einem Push bereitstehen.
