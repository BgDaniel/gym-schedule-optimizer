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

**Debuggen in VS Code:** Interpreter `.venv` wählen (Python: Select Interpreter), dann im Run-and-Debug-Panel
„Streamlit: Gym Planner (debug)“ starten (F5). Breakpoints in `app/` und `gym_schedule/` greifen; mit
`--server.runOnSave` lädt die App bei jedem Speichern neu. Weitere Konfigurationen in `.vscode/launch.json`:
App fürs Handy im WLAN, eine Woche ohne App planen (`scripts/plan_week.py`) und die Tests.

**Debuggen in PyCharm:** Die Run-Konfigurationen „Streamlit: Gym Planner“ und „Plan one week (optimizer)“ liegen
in `.run/` und erscheinen oben rechts in der Auswahl; Interpreter `.venv` wählen, dann den Käfer-Knopf (Debug) drücken.

## Seiten

* **Heute:** Plan wählen, Datum und Training des Tages (Aufwärmen + Übungen in Reihenfolge, Sätze, Gewicht, Dauer),
  Vortag/Folgetag, Wochenübersicht.
* **Woche:** sieben Tage, Sätze pro Muskelgruppe gegen das Ziel, Belastung Muskelgruppe × Tag.
* **Trainingspläne:** Pläne bearbeiten, kopieren, Standardplan festlegen.
* **Übungen:** die Liste `data/exercises.json` als bearbeitbare Tabelle (hinzufügen, ändern, deaktivieren).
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
