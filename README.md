# gym-schedule-optimizer

Trainingsplan für jeden Tag aus einer Übungsliste. Ein gemischt-ganzzahliges lineares Programm (MILP)
verteilt die Übungen so auf die Woche, dass alle Muskelgruppen gleich stark trainiert werden. Dabei gelten
eine maximale Übungszeit pro Einheit (z. B. 1 h 15 min, das Aufwärmen kommt zusätzlich dazu), die Erholungszeiten je
Muskelgruppe und Pausentage. Die App hat dieselbe Optik wie die BESS-Valuation-App.

## Start

```bash
poetry config virtualenvs.in-project true   # einmalig: venv als .venv im Projektordner
poetry install                               # legt .venv an und installiert alles (inkl. Streamlit)
poetry run streamlit run app/streamlit_app.py
```

Ohne Poetry: `pip install pandas "pulp<4" highspy streamlit` und `streamlit run app/streamlit_app.py`.
Immer aus dem Projektordner starten, damit `.streamlit/config.toml` (Theme) gefunden wird.

**Starten/Debuggen aus der IDE:** `run_app.py` im Projektordner direkt ausführen bzw. debuggen
(PyCharm: Rechtsklick auf `run_app.py` → Debug; Arbeitsverzeichnis = Projektordner, Interpreter `.venv`).
Breakpoints in `app/` und `gym_schedule/` greifen; die App lädt bei jedem Speichern neu.
Eine Woche ohne App planen: `scripts/plan_week.py [datum] [plan_id]`.

**Online mit Konten für Freunde (AWS):** siehe [docs/AWS_DEPLOY.md](docs/AWS_DEPLOY.md) – Lightsail-Server
mit Docker, HTTPS über Caddy, Login über Amazon Cognito; jedes Konto hat eigene Daten.

## Seiten

* **Heute:** Plan wählen, Datum und Training des Tages (Aufwärmen + Übungen in Reihenfolge, Sätze, Gewicht, Dauer),
  Vortag/Folgetag, Wochenübersicht.
* **Woche:** sieben Tage, Sätze pro Muskelgruppe gegen das Ziel, Belastung Muskelgruppe × Tag; „Re-optimise“
  plant den Rest der Woche neu (vergangene Tage bleiben).
* **Monat:** gleitende 7-Tage-Summe der Sätze pro Muskelgruppe.
* **Trainingspläne:** Pläne bearbeiten, neu anlegen (Dialog, vorausgefüllt), löschen, Standardplan festlegen.
* **Muskelgruppen:** Ziel / geplant / möglich pro Muskelgruppe; Muskelgruppen anlegen, bearbeiten, löschen
  (`data/muscle_groups.json`).
* **Übungen:** Übungen pro Muskelgruppe und Aufwärmübungen; hinzufügen, bearbeiten, löschen per Dialog
  (`data/exercises.json`).
* **Einstellungen:** max. Dauer, Trainings-/Pausentage, Erholungszeiten, Volumenziele, Variation.

## Aufbau

| Datei | Inhalt |
|---|---|
| `gym_schedule/exercise.py` | Klasse `Exercise` (Name, Haupt-/Hilfsmuskeln, Sätze, Wdh., Gewicht, Satzdauer, Pause, Variantengruppe) |
| `data/exercises.json` | die Übungen aus dem bisherigen Plan mit Sätzen, Wdh.-Bereich und Reserve aus der Literatur |
| `gym_schedule/plan_config.py`, `data/training_plans.json` | Trainingspläne: Dauer, Aufwärmen, Gewichtung der Muskelgruppen, Fokus |
| `gym_schedule/muscles.py` | Muskelgruppen, Erholungszeiten mit Quellen |
| `gym_schedule/settings.py`, `data/settings.json` | Einstellungen |
| `gym_schedule/optimizer.py` | das MILP für eine Woche (PuLP, CBC/HiGHS) |
| `gym_schedule/planner.py` | Wochen nacheinander lösen, Reihenfolge am Tag, Aufwärmen abwechseln, Cache |
| `app/streamlit_app.py` | Streamlit-App |
| `docs/MODEL.md` | die mathematische Formulierung |
| `docs/EXERCISE_REVIEW.md` | Check der Wiederholungen/Gewichte für Muskelaufbau |

## Tests

```bash
poetry run pytest
```
