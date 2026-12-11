# Das Optimierungsproblem

## Braucht man überhaupt eine Optimierung?

Es geht auch ohne, zum Beispiel mit einem festen Split (Push/Pull/Beine) oder einer Greedy-Regel („nimm die
Übung, deren Muskelgruppe am längsten nicht dran war, bis die Zeit voll ist“). Das scheitert aber an
den Wechselwirkungen der Anforderungen:

* **Zeitlimit pro Tag** (≤ 75 min Übungszeit, das Aufwärmen kommt zusätzlich dazu) – ein Rucksackproblem pro Tag,
* **Erholungszeiten** je Muskelgruppe (24/48/72 h) – sie koppeln die Tage, auch über das Wochenende,
* **Pausentage** (max. Trainingstage, max. Tage am Stück, mögliche Wochentage),
* **jede Übung mindestens einmal pro Woche**, Varianten (2a/2b) höchstens einmal am Tag,
* **alle Muskelgruppen gleich stark** – ein globales Ziel über die ganze Woche,
* **Abwechslung** von Woche zu Woche.

Eine Greedy-Regel verletzt schnell eine dieser Bedingungen oder findet keine Lösung, obwohl es eine gibt.
Das Problem ist aber klein (≈ 30 Übungen × 7 Tage ≈ 200 Binärvariablen). Ein gemischt-ganzzahliges
lineares Programm (MILP) löst es mit CBC/HiGHS in 1–2 s exakt. Damit ist garantiert, dass alle
Nebenbedingungen erfüllt sind. Darum ist hier das MILP die richtige Wahl.

## Was optimiert wird – und was nicht

Sätze, Wiederholungsbereich und Reserve sind pro Übung fest (aus der Literatur, `data/exercises.json`).
Optimiert wird nur, **welche Übung an welchem Tag** drankommt. Die Trainingspläne (`data/training_plans.json`)
setzen die maximale Dauer, die Länge des Aufwärmens, die Gewichtung der Muskelgruppen und optional einen Fokus
(max. Hauptmuskelgruppen pro Tag).

## Formulierung (eine Woche, Tage d = 0..6)

Mengen und Daten

| Symbol | Bedeutung |
|---|---|
| E, G, M | Übungen (ohne Aufwärmen), Übungsgruppen (Varianten), Muskelgruppen |
| P(e) ⊆ M | Hauptmuskeln der Übung e, S(e) Hilfsmuskeln |
| τ_e | Dauer = Sätze · Satzdauer + (Sätze − 1) · Satzpause + Wechselzeit |
| a_{e,m} | gewichtete Sätze: Sätze_e für m ∈ P(e), α · Sätze_e für m ∈ S(e) (α = 0.5) |
| k_m | ⌈Erholung_m / 24 h⌉ – Abstand in Tagen bis m wieder Hauptmuskel sein darf |
| T | max. Übungszeit einer Einheit (ohne Aufwärmen) |
| V*, V̄, s̄ | Wochenziel (12), Wochen-Obergrenze (20), Grenze pro Einheit (11) Sätze je Muskel |

Variablen: x_{e,d} ∈ {0,1} (Übung e an Tag d), t_d ∈ {0,1} (Trainingstag), y_{m,d} ∈ {0,1} (m ist an Tag d
Hauptmuskel), dazu stetige Hilfsvariablen ≥ 0 für die weichen Ziele.

Nebenbedingungen

1. Zeit: Σ_e τ_e x_{e,d} ≤ T  (jede Einheit beginnt zusätzlich mit genau einem Aufwärmprogramm; a und b wechseln sich ab)
2. Kopplung: x_{e,d} ≤ t_d, t_d ≤ Σ_e x_{e,d}, t_d = 0 an nicht möglichen Wochentagen
3. Trainingstage: D_min ≤ Σ_d t_d ≤ D_max; in jedem Fenster von C+1 Tagen (inkl. Ende der Vorwoche) Σ t ≤ C
4. Varianten: Σ_{e∈g} x_{e,d} ≤ 1 pro Tag, Σ_{e∈g,d} x_{e,d} ≤ F pro Woche; ≥ 1, wenn die Übung in den letzten
   (coverage_weeks − 1) Wochen nicht dran war (jede Übung mindestens einmal in coverage_weeks Wochen)
5a. Fokus (optional): Σ_m y_{m,d} ≤ K
5. Erholung: x_{e,d} ≤ y_{m,d} für m ∈ P(e); y_{m,d} + y_{m,d'} ≤ 1 für 0 < d' − d < k_m;
   war m in der Vorwoche an Tag h Hauptmuskel, ist y_{m,d} = 0 für d < h + k_m
6. Volumen: V_m = Σ_{e,d} a_{e,m} x_{e,d}

Zielfunktion (minimieren)

```
10 · Σ_m max(0, w_m V* − V_m)                Unterschreitung des Wochenziels
+ 2 · Σ_m max(0, V_m − V̄)                    Überschreitung der Wochen-Obergrenze
+ 3 · Σ_{m,d} max(0, Σ_e a_{e,m} x_{e,d} − s̄)  zu viele Sätze für einen Muskel in einer Einheit
+ 25 · Σ_m | V_m / (w_m V*) − mittel |        Ungleichheit minimieren (w_m = Gewicht im Trainingsplan)
+ 3 · Σ_m max(0, 2 − Trainingstage von m)      jede Muskelgruppe mind. 2× pro Woche
+ 0.2 · Σ_d Minuten unter T/2 an Trainingstagen    keine Mini-Einheiten
+ Σ_{e,d} (3 · [e lief letzte Woche am selben Wochentag] + v · ξ_{e,d}) x_{e,d}   Abwechslung
+ Σ_d (1 · [letzte Woche Training an Tag d] + v · ξ_d) t_d                     Trainingstage variieren
```

ξ ∈ [0,1) sind Zufallszahlen, v ist die einstellbare Abwechslung (Standard 1.5). ξ mit festem Startwert pro Woche. Unter gleich guten Plänen wählt sie
jede Woche einen anderen, und dieselbe Woche ergibt immer denselben Plan.

## Ablauf

* Die Wochen laufen von Montag bis Sonntag ab dem Planstart. Woche k wird mit den Tagen von Woche k − 1 als
  Historie gelöst (Erholung und Trainingstage am Stück über das Wochenende).
* Die Reihenfolge innerhalb eines Tages ist bewusst nicht die der JSON-Datei: große Muskeln und
  Mehrgelenksübungen (Beine, Rücken, Brust) zuerst, Bauch zuletzt, gleichrangige Übungen zufällig, und nie
  zweimal hintereinander derselbe Hauptmuskel.
* Gelöste Wochen werden in `data/plans/` gespeichert. Ändern sich Übungen oder Einstellungen, wird ab der
  aktuellen Woche neu geplant; vergangene Wochen bleiben unverändert.
