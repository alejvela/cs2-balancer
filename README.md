# CS2 Team Balancer

See the [v1.0 public contracts and migration policy](docs/v1_public_contracts.md).

For v0.8.0 engine contracts, see the
[v0.7 to v0.8 migration guide](docs/v07_to_v08_migration.md) and
[acceptance evidence and release checklist](docs/v08_release_readiness.md).
Package versioning and publication remain separate release steps.

CS2 tools for LAN events. The current release candidate is `0.9.0`, with two main
capabilities: **LAN Team Balancing** and **LAN Tournament Analytics & Reporting**.
Version `0.5.0` established Engine Stabilization; v0.6.0 delivered Tournament
Analytics, from map CSV imports to a standalone HTML report. v0.7.0 delivered
**Application Foundation**: typed configuration, explicit composition, a reusable
balancing API and a thin developer entrypoint, preserving engine behavior.
v0.8.0 hardens numeric, identity, transaction, STABLE and GLOBAL contracts,
including safe proof certificates and explicit budget/result semantics.
This candidate is not yet published. Tagging and publication require separate
approval after review and merge; see [release notes](RELEASE_NOTES.md).

The installed `cs2-balancer balance` command accepts a statistics CSV or a
FACEIT roster. The Python API and the legacy `python main.py` entrypoint are
also available.

```sh
cs2-balancer balance --source csv --input stats.csv --output offline.html
cs2-balancer balance --source faceit --input roster.csv --stats-output stats.csv --output online.html
```

For FACEIT, set `FACEIT_API_KEY` in the process environment. The roster uses
`Nick` and can include `FaceitNickname`, `Seed`, and `Team`. Complete team
assignments select evaluation-only mode. The default generated statistics path
is `data/players_stats.csv`. Failed player lookups can produce diagnostics at
`data/faceit_errors.csv`. CSV mode reads the supplied statistics offline.

An explicit v1 TOML file can supply `balance.source`, `balance.input`,
`balance.stats_output` (FACEIT only), and `balance.output`. Paths in TOML are
relative to that file. Explicit CLI flags override individual fields and resolve
relative to the working directory.

The CLI checks all potential destinations before contacting FACEIT. Add
`--overwrite` to replace existing output files. Each file is published
atomically. If import fails, balancing stops. If report generation fails after
the statistics have been published, the complete new statistics remain and
any previous report is preserved.

## Operator quick start

With Python 3.11 or later, run `python -m pip install .` from the candidate
checkout in an activated virtual environment. From your event directory run
`cs2-balancer balance --help` or `cs2-balancer tournament-report --help`.
Choose FAST, STABLE or bounded GLOBAL with `--mode`. A completely assigned
roster selects PREASSIGNED evaluation automatically.

```sh
cs2-balancer tournament-report --input torneo --output torneo.html --tournament-id lan-2026 --best-of final=5 --allow-partial --json
```

Supply BestOf per series. A published partial report returns 4 unless explicitly
accepted. With `--json`, parse stdout and retain stderr for diagnostics. See the
[operator guide](docs/v09_operator_guide.md) for all exit codes and TOML fields,
the [migration guide](docs/v08_to_v09_migration.md) for API differences, and
the [release checklist](docs/v09_release_readiness.md) for certification.

## LAN Team Balancing

The balancing engine retains the v0.5 baseline capabilities:

- the production player scoring model;
- `ObjectiveEngine` as the authoritative team-quality evaluation;
- FAST local optimization;
- deterministic STABLE multi-start optimization;
- advanced, bounded GLOBAL search;
- structural optimizer invariants and fresh score reevaluation;
- unit, acceptance, and frozen LAN 2026 regression tests.

## Requirements and installation

- Python >= 3.11 is the installation minimum. The [CI certification matrix](docs/distribution.md#matriz-de-certificación)
  covers standard CPython 3.11–3.14 on Ubuntu and Windows.
- A FACEIT API key for the default live refresh in the balancing application
  (the tournament CSV-to-report flow does not require FACEIT)

`pyproject.toml` is the authoritative source for project metadata and
dependencies. Create and activate a virtual environment, then install the project
with its development dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

Validate a development checkout with:

```powershell
python -m pytest
ruff check .
```

## Balancing application execution

Run the application from the repository root:

```powershell
python main.py
```

`main.py` is an entrypoint; the reusable API is `BalancingApplication`. The v0.7
release candidate uses typed Python configuration from
`ApplicationConfig.production_defaults()`. Customize it with `dataclasses.replace`
and select the mode in each request:

```python
from application.balancing_application import BalancingApplication
from application.balancing_request import BalancingRequest
from configuration.application_config import ApplicationConfig
from optimizer.modes.optimization_mode import OptimizationMode

config = ApplicationConfig.production_defaults()
app = BalancingApplication(config)
# players is a Sequence[Player] supplied by the caller.
result = app.run(
    BalancingRequest(
        players=players,
        number_of_teams=4,
        optimization_mode=OptimizationMode.STABLE,
    )
)
```

For manual customization of `python main.py`, update the local config construction
at the start of `main()` using `dataclasses.replace`, for example:

```python
from dataclasses import replace

config = ApplicationConfig.production_defaults()
config = replace(config, faceit=replace(config.faceit, run_import=False))
```

Paths, event dimensions/title, debug switches and optimization mode all come from
that same config. There are no import-time operator aliases to synchronize.

The service returns `BaseReportResult` and performs no file import or export.
See [application architecture](docs/application_architecture.md) for composition,
results and acceptance evidence. `main.py` is the supported developer entrypoint;
`ApplicationConfig` is the typed source of truth. The installed CLI accepts explicit TOML configuration for balance runs.

- **FAST** starts from the generated composition and performs local optimization.
- **STABLE** performs deterministic multi-start local optimization and selects a
  reproducible result.
- **GLOBAL** uses a verified STABLE result as its incumbent, builds a
  `GlobalSearchProblem`, runs the bounded `GlobalOptimizer`, reevaluates the
  selected teams with a fresh `ObjectiveEngine` evaluation, and adapts the result
  to `GlobalReportResult` for reporting.

GLOBAL is an advanced bounded-search mode. It can improve or retain the verified
incumbent, but normal node, evaluation, or time limits may stop a run before the
complete search space is exhausted. A normal GLOBAL result therefore does not by
itself prove mathematical optimality. Optimality is proven only when the solver
explicitly establishes it under its admissibility and precondition assumptions.

## Player data and FACEIT

The source roster is `data/players.csv`, with these columns:

```text
Nick,FaceitNickname,Seed,Team
```

`Team` may be empty for automatic optimization. Default balancing execution has
`FaceitConfig.run_import=True`. It requires `FACEIT_API_KEY`, refreshes
the roster through FACEIT, and writes the enriched runtime data to
`data/players_stats.csv` before balancing. Configure the key in the environment;
never commit credentials or `.env` files:

```powershell
$env:FACEIT_API_KEY="your_key_here"
```

When `config.faceit.run_import` is `False`, the application does not enrich
`data/players.csv` directly. It reuses an existing `data/players_stats.csv` and
fails with `FileNotFoundError` if that generated file does not exist. The enriched
CSV, FACEIT error CSV, and generated output are ignored by Git.

The test suite is fully offline: it does not call FACEIT and does not require
FACEIT credentials or ignored runtime data. This differs from running the
application with its default live-refresh setting.

## Balancing output

The application writes the HTML report to:

```text
output/lan_report.html
```

Files generated under `output/` are ignored by Git.

## Tournament analytics

The LAN Tournament Analytics & Reporting pipeline is:

```text
Tournament folder
    ↓
Series folders
    ↓
Map CSV files
    ↓
Validation + deduplication
    ↓
Statistics aggregation
    ↓
Player Impact Rating v1
    ↓
Deterministic rankings / MVP
    ↓
Merit titles
    ↓
Standalone HTML tournament report
```

Each direct child folder of the tournament represents a series; its immediate
CSV files represent played maps. Root-level CSVs and nested directories are
ignored. For example:

```text
tournament/
  group-a/
    map-0.csv
  semifinal/
    map-0.csv
    map-1.csv
  final/
    map-0.csv
    map-1.csv
    map-2.csv
```

The folder defines the series boundary, **not `matchid`**. Supply `BestOf`
explicitly as metadata keyed by the exact folder name, using `BestOf` enum
values. BO1/BO3/BO5 must never be inferred by counting CSVs: a series can have
fewer played maps than its BestOf limit without proving completion or an outcome.

`steamid64` is the canonical player identity across maps, series, and the
tournament. Nicknames are presentation data and may change; aggregation retains
aliases without splitting the player into separate identities.

The importer supports diagnostics and partial success: invalid CSVs are reported
while valid maps remain available. Exact duplicates of parsed map data are
skipped tournament-wide and never counted twice, even under another filename or
series folder. Missing or invalid series metadata is also reported; validated,
deduplicated maps from those folders still contribute to global statistics,
rankings, and merits, and appear in report diagnostics. A missing or invalid
tournament root fails the import.

### Public tournament report flow

After installation, call the existing public Python API from a script or Python
session with access to the project packages:

```python
from application.tournament_report import generate_tournament_report
from models.lan_match import BestOf

output = generate_tournament_report(
    r"D:\LAN\tournament",
    r"D:\LAN\reports\tournament.html",
    best_of_by_series={
        "group-a": BestOf.BO1,
        "semifinal": BestOf.BO3,
        "final": BestOf.BO5,
    },
    tournament_id="lan-2026",
    title="LAN 2026 / Informe del torneo",
)
```

Open the returned `Path` locally in a browser. The generated HTML is standalone,
in Spanish, with embedded CSS; it requires no server or JavaScript. Original
source names and technical importer messages are preserved. Parent directories
are created, a non-HTML suffix is replaced with `.html`, and an existing
destination is overwritten. Keep reports outside the source series folders.

The report contains:

- an overview of the tournament and import counts;
- the global leaderboard and competitive MVP;
- merit titles with recipients and statistical evidence;
- statistics and rankings for accepted series and their maps;
- player details, including aliases, raw totals, derived statistics, and Impact
  components;
- data-quality diagnostics for invalid CSVs, skipped duplicates, and series
  metadata issues, including valid maps awaiting accepted series metadata.

Rankings are deterministic. The MVP is the first tournament-ranked player who
meets the existing participation eligibility rule; ineligible players remain on
the leaderboard. With no eligible player, MVP is unavailable. Merit titles are
independent awards: a player may receive several, and they do not change rankings
or Impact scores.

### Player Impact

v0.6 includes **Player Impact Rating v1.0**, a deterministic score in the range
0–100. It is our own transparent LAN metric, not HLTV Rating 2.0 or 3.0. It is
calculated from aggregated statistics at map, series, or tournament scope;
series and tournament Impact scores are not averages of map scores.
The full formula remains in [Player Impact Rating v1](docs/player_impact_rating_v1.md).

## Technical documentation

The detailed contracts remain the source for schemas, formulas, and edge cases:

- [Balancing application architecture](docs/application_architecture.md): typed
  configuration, public API, execution flows, report consumers and acceptance.
- [LAN match CSV contract](docs/lan_match_csv_contract.md): required schema,
  validation, folder boundaries, BestOf metadata, deduplication, and diagnostics.
- [Player statistics contract](docs/player_statistics_contract.md): canonical
  identity, aliases, aggregation scopes, raw totals, and derived metrics.
- [Player Impact Rating v1](docs/player_impact_rating_v1.md): versioned formula,
  components, evidence, and tournament participation eligibility.
- [Player ranking contract](docs/player_ranking_contract.md): deterministic
  ordering, tie-breaks, and ranking eligibility data.
- [Player merit titles](docs/player_merit_titles.md): active catalog, recipient
  rules, tie-breaks, and evidence.
- [Tournament HTML report](docs/tournament_html_report.md): public APIs,
  presentation sections, partial imports, and standalone output behavior.

## Test architecture

The offline suite covers four layers:

- `tests/unit`: component contracts, scoring and objective behavior, structural
  invariants, moves, neighborhoods, optimizer behavior, and tournament domain
  contracts (statistics, Impact, rankings, and merit titles).
- `tests/integration`: tournament folder import, report generation, and the
  complete tournament analytics pipeline.
- `tests/acceptance`: synthetic 20-player FAST/STABLE/GLOBAL cross-component
  behavior, public application and PREASSIGNED flows, offline bootstrap, real HTML
  export and consistency with a fresh `ObjectiveEngine` evaluation.
- `tests/regression`: the reviewed LAN 2026 historical fixture, 20-player power
  fingerprint, deterministic initial generation, and deterministic STABLE
  behavioral fingerprint.

The [frozen tournament acceptance fixture](tests/fixtures/lan_tournament_acceptance/README.md)
is exercised by `tests/integration/test_lan_tournament_statistics.py`. It protects
the complete CSV-to-Spanish-HTML pipeline, including validation, deduplication,
aggregation, Impact, rankings/MVP, merit titles, canonical identity, and
diagnostics, against independently reviewed frozen expectations.

Run the full suite or coverage report with:

```powershell
python -m pytest
python -m pytest --cov --cov-report=term-missing
```

## Project architecture

```text
application/     balancing API/orchestration/results, tournament analytics/report flow
configuration/   typed application config, factories and fresh composition root
evaluation/      internal evaluation models and services
exporters/       balancing HTML and standalone Spanish tournament HTML/CSS
generators/      initial team generation
importers/       player import, LAN map CSV validation, tournament folder import
models/          player/team, map/series, statistics, Impact, ranking, report models
objective/       authoritative objective engine and restrictions
optimizer/       FAST, STABLE, and GLOBAL optimization
scoring/         individual player scoring
scrapers/        FACEIT data acquisition
tests/unit/      component-level tests
tests/integration/ tournament import/report flow and frozen tournament acceptance
tests/acceptance/ cross-component engine and public application/report acceptance
tests/regression/ frozen LAN 2026 engine regression tests
docs/            application architecture and tournament analytics/reporting contracts
```

## Development workflow

The intended repository workflow is:

```text
Jira issue
  -> feature/SCRUM-XX-short-description
  -> development
  -> python -m pytest + ruff check .
  -> pull request
  -> GitHub Actions green
  -> squash merge to main
```

See `CONTRIBUTING.md` and `RELEASE_NOTES.md`.
