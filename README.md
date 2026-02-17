# Rollenbasierte Architektur – Role-Based Designmuster

Implementierung einer flachen, rollenbasierten Multi-Agenten-Architektur mit zentralem Dispatcher. Kein hierarchischer Baum – Agenten werden in Rollengruppen organisiert; der Dispatcher verteilt Aufgaben nach `required_role` und Load-Balancing.

## Architektur-Übersicht

Die Topologie variiert je nach Aufgabenklasse – der Dispatcher bleibt zentral, die Rollengruppen ändern sich.

### Klasse A – Sequenzielles Projekt

```
                    ┌─────────────────┐
                    │   Dispatcher    │
                    └────────┬────────┘
                             │
         ┌───────────────────┼───────────────────┐
         │                   │                   │
    ┌────▼────┐         ┌────▼────┐         ┌────▼────┐
    │ analyst │         │developer│         │   ops   │
    │ -0, -1  │         │ -0..-2  │         │ -0, -1  │
    └─────────┘         └─────────┘         └─────────┘
```

### Klasse B – Rollenbasiertes Review

```
                    ┌─────────────────┐
                    │   Dispatcher    │
                    └────────┬────────┘
                             │
    ┌────────┬────────┬────────┬────────┬────────┬──────────┐
    │security│perform.│usability│ quality│  arch  │generalist│
    │-expert │-expert │-expert │-expert │-expert │ (worker) │
    └────────┴────────┴────────┴────────┴────────┴──────────┘
```

### Klasse C – Ressourcenallokation

```
                    ┌─────────────────┐
                    │   Dispatcher    │
                    └────────┬────────┘
                             │
         ┌───────────┬───────┼───────┬───────────┐
         │           │       │       │           │
    ┌────▼────┐ ┌────▼────┐ ┌────▼────┐ ┌────▼────┐
    │ worker-0│ │ worker-1│ │ worker-2│ │ worker-3│
    └─────────┘ └─────────┘ └─────────┘ └─────────┘
              Homogener Worker-Pool (4 Agenten)
```

### Kernprinzipien

| Aspekt | Beschreibung |
|--------|--------------|
| **Zentraler Dispatcher** | Ein Dispatcher verteilt alle Tasks an passende Agenten |
| **Feste Rollen** | Jeder Agent hat eine feste Rolle (z.B. `analyst`, `developer`, `ops`) |
| **Rollengruppen** | Agenten werden nach Rolle gruppiert; Tasks mit `required_role` nur an passende Gruppe |
| **Load-Balancing** | Bei mehreren Kandidaten: Auswahl des am wenigsten ausgelasteten Agenten |
| **Keine Hierarchie** | Flache Topologie – kein Baum, keine Sub-Koordinatoren |
| **Dependencies** | Dispatcher wartet auf erfüllte Abhängigkeiten vor Delegation |

## Projektstruktur

```
rollenbasiert/
├── agent.py      # RoleBasedAgent, RoleBasedDispatcher
├── models.py     # Task, AgentMetrics, SystemMetrics
├── tasks.py      # Aufgabenklassen A/B/C, Agent-Builder
├── runner.py     # Test-Runner, Metriken-Ausgabe
├── logs/         # rolebased_results.log
└── README.md
```

## Komponenten

### `RoleBasedAgent`

- Feste Rolle (`role`), Kapazität (`capacity`), optionale Fehlerrate
- `matches_role(task)`: Prüft, ob `task.required_role == self.role` (oder `None` → beliebiger Agent)
- `can_accept_task(task)`: Prüft `current_load + capacity_cost <= capacity`
- `execute_task(task)`: Simuliert Bearbeitung mit `time.sleep(complexity / processing_speed)`

### `RoleBasedDispatcher`

- Gruppiert Agenten nach Rolle (`_role_groups`)
- `_find_best_agent(task)`:
  - Mit `required_role` → nur Agenten dieser Rolle
  - Ohne `required_role` → alle Agenten
  - Auswahl: geringste relative Auslastung (`current_load / capacity`)
- Wartet auf Dependencies via Polling; bei fehlgeschlagener Dependency → Task FAILED
- Parallele Ausführung via `ThreadPoolExecutor`

## Ablauf

1. **Setup**: Dispatcher erhält Agentenliste, baut `_role_groups` auf.
2. **Task-Submission**: Jeder Task wird als Future an den Executor übergeben.
3. **Pro Task** (parallel):
   - Dependencies prüfen (Polling bis erfüllt oder fehlgeschlagen)
   - Besten Agenten finden (Rolle + Kapazität)
   - Task an Agent delegieren → `execute_task()`
   - Ergebnis in `completed_tasks` speichern
4. **Metriken**: Latenz, Nachrichten, Auslastung, Bottleneck-Events sammeln.

## Aufgabenklassen

| Klasse | Beschreibung | Agenten-Setup |
|--------|--------------|---------------|
| **A** | Sequenzielles Projekt mit Dependencies (Requirements → Design → Module → Integration → Test → Deployment) | 2 Analysten, 3 Entwickler, 2 Ops |
| **B** | Rollenbasiertes Review (6 parallele Reviews → Consolidation → Recommendation) | 5 Experten (security, performance, usability, quality, architecture) + 1 Generalist |
| **C** | Ressourcenallokation mit Kapazitätslimits (10 Workload-Units, zufällige Dependencies) | 4 Worker mit variabler Geschwindigkeit |

## Verwendung

```bash
# Alle Aufgabenklassen 5× ausführen
python runner.py
```

```python
from tasks import create_task_class_a, build_dispatcher
from runner import run_rolebased_tests

# Einzelner Lauf
tasks = create_task_class_a()
dispatcher = build_dispatcher("A")
metrics = dispatcher.execute(tasks)

# Oder: alle Klassen mehrfach
results = run_rolebased_tests(num_runs=5)
```

## Metriken

- **Gesamtlatenz**, **Erfolgsrate**, **Durchsatz** (Aufgaben/s)
- **Nachrichten gesamt** (sent + received pro Agent)
- **Delegations-Overhead** (Wartezeit auf Dependencies + Suche nach freiem Agenten)
- **Bottleneck-Events** (Anzahl Wartezyklen bei Dependencies oder kein freier Agent)
- **Agentenauslastung** pro Agent (relative Bearbeitungszeit)

## Abhängigkeiten

- Python 3.10+
- Nur Standardbibliothek (`threading`, `logging`, `random`, `time`, `dataclasses`, `enum`, `concurrent.futures`)
