# v1.0 public contracts and migration policy

SCRUM-72 audits v0.9.0 at `7ad4d3e01f7dabca9e18552b10b18fee9b540680`.
This is the support boundary for v1.0.0. Linked specifications govern the
named semantics only. Their historical task lists and implementation examples
do not expand the public surface.

## Compatibility matrix and inventory

| Surface in 0.9 | 1.0 status | Migration |
|---|---|---|
| Python calls and result observations below | Stable, unchanged | Keep module imports and keyword arguments |
| FAST, STABLE, GLOBAL and assigned evaluation | Stable semantics | Branch on report mode and proof flag |
| Both installed commands, TOML 1, operational JSON 1 | Stable, unchanged | Keep schema version and check status |
| Roster, statistics and LAN CSV, analytics v1 | Stable, unchanged | Keep headers, identity and explicit series metadata |
| Runner injection, composition, custom optimizers and scoring configuration | Advanced | Pin and retest custom integrations on minor upgrades |
| Factories, workflows, search state, caches, transaction machinery, scraper clients, templates, presentation strings | Internal | Use the application or CLI |
| `python main.py`, `main.main()` | Deprecated, functional throughout 1.0 | Use `cs2-balancer balance` or construct requests |
| `config.yaml`, `core.config.Config(file)`, PyYAML | Removed in SCRUM-73, outside supported configuration | [Manual migration and inventory](legacy_configuration.md). No YAML discovery or conversion |
| `GlobalExecutionUnavailableError` | Legacy import compatibility | Production supplies a runner |

Only listed behavior is stable. Patch releases may fix deviations with
regression evidence. Minor releases may add opt-in features, optional keywords
with equivalent defaults and ignorable output fields. Advanced changes require
release notes and migration guidance. Internals may change without notice.
Removing imports, changing defaults, positional order, accepted valid inputs,
identity, scoring semantics, nullability, closed enums, exit mappings or
required fields requires a major release for stable interfaces. Document
deprecations with first version, replacement, before/after example and earliest
removal, retain the old route through the current major, then publish migration
steps and parity tests before removal. Review material discrepancies before
changing behavior.

Version file and wire schemas independently of the package. Reject unsupported
TOML versions and unknown keys. Readers should check JSON version, reject
unsupported versions and ignore additional fields. Breaking format changes
require a new schema, explicit selection or conversion, old-reader fixtures
and a documented coexistence period. Keep v1 support throughout 1.x. Never
silently reinterpret old CSV columns or historical evidence.

## Python calls

Use the [application example](balancing_application_api.md) for imports.

- `configuration.application_config.ApplicationConfig.production_defaults()`
  returns a typed frozen configuration. `ApplicationConfig()` has defaulted
  fields event, paths, faceit, scoring, objective, pipeline, restart,
  optimization_mode, debug_players, debug_final_teams, stable and global_search.
  Use `dataclasses.replace` on sections and then the root. Stable event sizing
  uses `EventConfig(number_of_teams=4, team_size=5, ...)` with positive counts.
  See [typed configuration](typed_application_configuration.md) for section
  validation. PathsConfig and FaceitConfig describe workflow I/O. Search
  settings use `optimizer.modes.stable_optimization_config.StableOptimizationConfig`
  and `optimizer.global_search.global_optimization_config.GlobalOptimizationConfig`.
  Custom component wiring is advanced.
- `application.balancing_request.BalancingRequest(players, number_of_teams,
  optimization_mode, title=None, metadata=None)` snapshots a nonempty sequence
  as a tuple and a mapping as a read-only shallow copy (default empty).
  Supply a positive integer excluding bool, an actual
  `optimizer.modes.optimization_mode.OptimizationMode` member and optional
  string title. Wrong types raise TypeError, empty players or nonpositive
  count ValueError. Element and assignment checks occur downstream.
- `application.balancing_application.BalancingApplication(config,
  global_runner=None, *, composition_factory=create_balancing_composition)`
  exposes `run(request) -> BaseReportResult`. Each call composes fresh state,
  overriding team count and mode from the request without changing config.
  No CSV, credential or export step is required. Advanced factories must
  return fresh BalancingComposition instances. A custom GlobalRunner implements
  `run(*, request, composition, warm_start)` and must return BaseReportResult
  (otherwise TypeError). Warm start is absent when incumbent use is disabled.
- `models.player.Player(nick, elo, level, kd, rating, adr, kpr, dpr, hs,
  kast, winrate, recent_winrate, clutch, matches, steam_id, role, seed,
  team_number, activity, source, profile_url, faceit_url, csstats_url)`.
  Every argument after nonblank nick defaults to None. Use strings for IDs,
  role, source and URLs, nonnegative integers for ELO and matches, level 1–10,
  positive integer seed/team, nonnegative performance numbers and percentages
  0–100 from hs through clutch. Activity accepts a mapping or
  `scrapers.player_record.ActivityRecord`. Invalid types/ranges can raise
  TypeError or ValueError. Identity prefers case-folded Steam ID, falling back
  to case-folded nick with distinct steam: and nick: prefixes. Use canonical
  IDs. The facade's own Steam duplicate check strips whitespace but compares
  case sensitively. Do not rely on every layer rejecting aliases identically.
- Callers own players and nested metadata. Results may share references and
  contain mutable teams and dictionaries. Treat them as observations. Editing
  them does not recompute scores. No deep freeze, concurrent mutation support,
  thread safety or stable object addresses across runs.

### Lower-level facade

`application.lan_balancer.LanBalancer(importer, generator, optimizer,
preassigned_generator=None, preassigned_evaluator=None, exporter=None,
optimization_mode=OptimizationMode.FAST, stable_optimizer=None)` accepts
mode strings too. Constructor injection is advanced. Use the configured
facade from `configuration.composition_root.create_balancing_composition(config).balancer`.

| Stable call | Outcome |
|---|---|
| `detect_mode(players)` | ReportMode.OPTIMIZED or PREASSIGNED |
| `run(source, number_of_teams, title=None, metadata=None)` | BaseReportResult from statistics path (str or Path) |
| `run_players(players, number_of_teams, title=None, metadata=None)` | Same dispatch from Player sequence |
| `balance(source, number_of_teams)`, `balance_players(players, number_of_teams)` | OptimizationResult only, assigned input raises ValueError |
| `export(result, output)` | Path from configured exporter |
| `run_and_export(source, number_of_teams, output, title=None, metadata=None)` | Writes report and returns BaseReportResult |

Supply STABLE optimizer for STABLE, and evaluation/export collaborators for
those operations. Invalid construction or rosters can raise TypeError or
ValueError, missing runtime collaborators RuntimeError, import failures
`importers.csstats_importer.CsvImportError` or I/O errors. Direct GLOBAL
optimization raises NotImplementedError. Production composition maps GLOBAL
to STABLE here. Only the application coordinates the subsequent global search.

### Result and engine semantics

Import each class directly from `application.results` submodules
`base_report_result`, `optimization_result`, `evaluation_result`,
`global_report_result` and `report_mode` respectively. Consume returned
objects. Constructor details, history layouts, metadata extensions and exact
`as_dict()` keys are outside the freeze. This Python dictionary has no CLI
schema guarantee and arbitrary metadata may prevent JSON encoding.

BaseReportResult exposes mode (ReportMode), optimized, evaluation_only, title,
metadata, teams (iterable `models.team.Team` objects), players, team_sizes,
player_count, team_count and objective_result (`objective.objective_result.ObjectiveResult`).
ObjectiveEngine is authoritative for restrictions, is_valid, penalty and
score = final_score. For positive total weight clamp weighted mean minus
penalty to 0–100. Higher is better. Improvement is final minus initial when
available. Compare elapsed_ms separately from deterministic evidence.

Supply distinct players exactly once, N teams of configured size S. CLI
checks N × S before balancing. Direct local dispatch need not enforce this
same preflight. Production draft separates level-1 seeds (at most one per
team), local swaps preserve sizes. Distinguish scored size/seed restrictions
from [GLOBAL feasibility rules](global_input_config_contracts.md).
Mixed assignments raise `models.roster_error.RosterDataError` (ValueError)
on detection. Complete assignments must cover teams 1..N at expected size
under defaults. Preserve membership even when the objective penalizes it.

| Selection | Returned observations |
|---|---|
| FAST (fast) | OptimizationResult, snake draft and local improvement. Iterations count accepted movements, total_evaluations counts evaluated candidates from history |
| STABLE (stable) | OptimizationResult for selected local run after [restarts](stable_restart_contracts.md). Its history is not aggregate restart telemetry |
| PREASSIGNED | EvaluationResult for complete Team data regardless of requested mode. No optimizer or GLOBAL runner. Initial equals final, improvement and iterations zero, empty history, one evaluation |
| GLOBAL (global) | GlobalReportResult, optionally seeded by STABLE. Requires ELO and KD. No incumbent means initial_score and improvement are None. Empty history, zero iterations, total_evaluations equals complete_solutions_evaluated |

FAST and STABLE are heuristics. Production STABLE uses base seed 2026,
minimum/maximum restarts 30/150 and patience 30. Its optional aggregate
evaluation and elapsed limits default to None. Convergence is checked
between restarts, so a completed local run can cross a threshold. Preserve
team count, size multiset and logical pool across restarts. Verify the
selected result independently without charging a local movement.

GLOBAL limits are checked at admission in node, evaluation, elapsed order,
then evaluation/time before a leaf evaluation. None disables a limit.
Time is cooperative. Production require_proof is false. Explicit proof
mode requires all three limits disabled. Protected seed level 1 has a hard
maximum of one per team in production GLOBAL even with seed pruning off. Exact last-unit exhaustion need not trigger a limit.
nodes_visited counts admitted states. DFS complete evaluations exclude
incumbent and independent verification. capacity_prunes + seed_prunes +
bound_prunes = pruned_nodes. Prunes plus evaluations cannot exceed visits.
See [budget and timing definitions](global_budget_result_contracts.md).

`stop_reason` NODE_LIMIT, EVALUATION_LIMIT or TIME_LIMIT means
stopped_by_limit and no proof. A feasible incumbent can still be returned.
Without usable teams expect `optimizer.global_search.global_optimizer.NoUsableResultError`.
SEARCH_EXHAUSTED and PROOF_NOT_COMPLETED imply search_exhausted. The latter
never proves optimality. Require `optimality_proven` and a valid
`optimizer.global_search.global_proof_certificate.GlobalProofCertificate`
in proof_certificate, including exhaustion, complete root, safe symmetry and
pruning, exact ranking, in-domain incumbent, verified traversal and exact
independent score verification.
See [certificate conditions](global_bound_proof_contracts.md). Inconsistent
verification can raise RuntimeError.

SCRUM-74 corrects the legacy console wording to match the CLI. When final
teams are printed, GLOBAL uses `EQUIPOS ÓPTIMOS GLOBAL` only if
`optimality_proven` is true. Other usable GLOBAL results now print
`EQUIPOS GLOBAL` even in legacy mode. This is a text-only correction.
Use the result flag and certificate for proof, not the heading.

## CLI and operational formats

Use `cs2-balancer --version` or `--help` for human output. Both commands
accept `--json`, mutually exclusive `--quiet` / `--verbose`, and
`--overwrite` (all off by default). Normal output is human-readable.
Quiet suppresses progress. With JSON, recognized command executions emit
one document on stdout and diagnostics/progress on stderr. Errors and
partial warnings can survive quiet mode. Help/version are separate.

### balance

The [operator guide](v09_operator_guide.md#explicit-balance-configuration)
defines TOML field names, types and allowed values for integer
`schema_version = 1`. Production defaults → explicit `--config FILE` →
explicit flags, field by field. TOML paths start at its parent, CLI paths
at the working directory. No implicit file. Unknown keys fail validation.

| Flags | Effective default or requirement |
|---|---|
| `--source csv\|faceit`, `--input PATH` | Both required via file or flags. CSV offline, FACEIT requires nonblank FACEIT_API_KEY in environment |
| `--output`, `--stats-output` | output/lan_report.html and data/players_stats.csv (statistics destination only for FACEIT) |
| `--teams`, `--team-size`, `--title` | 4, 5, LAN CS2 — Análisis de equipos |
| `--mode fast\|stable\|global` | global, complete assignments select evaluation |
| `--global-use-incumbent` / `--global-no-incumbent` | use_incumbent true |
| `--global-max-nodes`, `--global-max-evaluations`, `--global-max-seconds` | maximum_nodes 500000, maximum_evaluations 100000, maximum_elapsed_seconds 60 |

### tournament-report

Require `--input DIR --output PATH --tournament-id ID` with nonblank ID.
Optional `--title` defaults to “CS2 LAN · Informe del torneo”.
Repeat `--best-of SERIES=N` once per known series (default none). N is
1, 3 or 5. Duplicate declarations, unknown folders and malformed values
are usage errors. No valid map means no publication. With valid maps,
invalid files or series issues produce partial HTML. Skipped duplicates
alone do not. `--allow-partial` changes partial exit 4 to 0, retaining
status partial and diagnostics.

### JSON schema_version 1 and exits

Common fields are integer schema_version 1, command string, status
(success, partial or error) and artifacts (object of published path strings
keyed by html, statistics or diagnostics as applicable, possibly empty).
On failure inspect error.code (integer exit), error.identifier and
error.message (strings). Distinguish an absent key from a JSON `null`.
Rejected partial retains partial status, counts, HTML and error.

- `balance` always includes `source`, `mode`, `evaluation_only` and `result`.
  All four start as `null` and remain so on early argument or configuration
  errors. Once configuration resolves, source and requested mode are strings
  even if execution fails. On success, mode reflects actual dispatch,
  evaluation_only is boolean and result contains usable true and numeric
  final_score. Optimization includes initial_score (number or explicit
  `null` without an incumbent). Evaluation (mode preassigned) omits
  initial_score. GLOBAL adds boolean optimality_proven and stopped_by_limit
  inside result. No proof follows from exit 0.
- `tournament-report` omits `result` until counts are available, including
  on invalid arguments, directory or BestOf declarations. Once available,
  result contains integer counts valid_maps, accepted_series, invalid_files,
  duplicates and series_issues, even for NO_VALID_MAPS (valid_maps = 0).

| Exit | Stable diagnostic identifiers |
|---:|---|
| 0 | Success or accepted partial, no error |
| 1 | INTERNAL_ERROR |
| 2 | INVALID_ARGUMENT, INVALID_CONFIGURATION, MISSING_FACEIT_CREDENTIAL, INVALID_BEST_OF |
| 3 | INVALID_ROSTER, INVALID_TOURNAMENT_DIRECTORY, NO_VALID_MAPS |
| 4 | PARTIAL_RESULT_NOT_ACCEPTED |
| 5 | FACEIT_AUTH_FAILURE (401/403) |
| 6 | FACEIT_SERVICE_FAILURE (network/service) |
| 7 | ARTIFACT_COLLISION, ARTIFACT_PERMISSION_DENIED, ARTIFACT_PUBLICATION_FAILURE, FILESYSTEM_FAILURE |
| 8 | NO_USABLE_RESULT |
| 130 | INTERRUPTED |

Protect inputs, explicit configuration, sibling destinations and the
tournament tree, including resolved overlaps and existing file aliases.
Check both requested and normalized HTML paths. Overwrite permits regular
file replacement only. Stage beside each destination and publish atomically
per file. Failed FACEIT player rows can publish data/faceit_errors.csv
and fail as invalid roster. Validated statistics can survive later HTML
failure. Inspect artifacts even on errors. No multi-file rollback.

## Data and direct tournament API

- Use UTF-8 CSV with a header. For the FACEIT roster use canonical Nick
  and optional FaceitNickname, SteamID, Role, Seed and Team. Use positive
  Seed and Team numbers and assign all players or none. Keep nicknames
  unique. Accepted input aliases include nickname for Nick, faceit_nickname
  for FaceitNickname, game_player_id or steam_id for SteamID, player_role
  for Role, seed_level for Seed and team_number for Team.
- FACEIT selects one lookup per player by the first populated field:
  **FaceitNickname > SteamID/game_player_id > Nick**. A supplied FACEIT
  nickname takes precedence even with a Steam ID. Otherwise the ID selects
  lookup by game player ID. Only when both are missing is the event Nick
  used for nickname lookup. This priority describes input selection, not
  retries after lookup errors. Generated statistics preserve the event Nick
  and carry provenance in Source.
- Canonical statistics headers consumed by the importer are Nick, SteamID, ProfileURL, FaceitURL,
  CssStatsURL, ELO, FaceitLevel, KD, Rating, ADR, KPR, DPR, HS, KAST,
  Winrate, RecentWinrate, Clutch, Matches, Matches0_7Days, Matches8_30Days,
  Matches31_90Days, TotalMatches90Days, LastMatchAt, DaysSinceLastMatch,
  ActivityHistoryComplete, Role, Seed, Team and Source. Accepted input
  aliases include game_player_id for SteamID, faceit_elo for ELO,
  skill_level for FaceitLevel, kd_ratio for KD and data_source for Source.
  Prefer canonical names when writing files. The exporter also writes
  BannedMatchesPercentage and Error outside the imported Player fields.
  UTF-8 BOM accepted, delimiter
  detection considers comma, semicolon and tab. Nick is required at import,
  duplicate nicknames rejected. The operator guide's Nick/SteamID/ELO/KD
  recipe is a portable input profile. Import alone does not establish
  eligibility for GLOBAL. Do not substitute zero for missing metrics.
- The [36-column map schema](lan_match_csv_contract.md) governs validation
  and deduplication. Expect one CSV per 5v5 map under a direct series
  folder. The importer requires exactly ten rows with unique steamid64
  values, one matchid and mapnumber across the file, nonempty team and
  name fields and nonnegative integer metrics. It checks neither the
  number of distinct team labels nor the number of players per label.
  A 6/4 split passes these checks. Folder defines series even when
  matchid repeats. Count the first valid normalized content fingerprint once
  across folders. Names and row order cannot serve as player identity.
- `application.tournament_report.generate_tournament_report(root, output,
  *, best_of_by_series, tournament_id, title="CS2 LAN · Informe del torneo")
  -> Path` accepts str or Path paths and string ID. Map exact folder names
  to `models.lan_match.BestOf.BO1`, BO3 or BO5 members. Never infer format
  from map count. Missing or invalid metadata can yield issues while maps
  remain available. Incomplete BO3/BO5 is allowed. Blank tournament ID raises ValueError. Missing/non-directory root
  raises `importers.tournament_folder.TournamentFolderError`. I/O errors can
  propagate. Direct export creates parents, replaces non-HTML suffix with
  .html, writes UTF-8 even for empty events and returns the actual path.
  Callers must protect destinations themselves. Existing files can be
  replaced without CLI staging or acceptance checks.
- Preserve [statistics](player_statistics_contract.md) by steamid64 and
  compute [Player Impact v1](player_impact_rating_v1.md) on aggregate
  statistics at each scope. Never average map ratings. [Ranking](player_ranking_contract.md)
  orders by descending impact, damage/map, clutch wins, entry wins and
  kills/map, then ascending player ID.
- The [HTML report MVP contract](tournament_html_report.md#mvp-and-merit-semantics)
  selects the first player in the overall tournament ranking whose
  `tournament_eligibility.eligible` is true. Ineligible players keep their
  ranking positions. If nobody qualifies, MVP is unavailable. MVP selection
  is independent of [merit awards](player_merit_titles.md). Merit rules
  apply eligibility independently of ordinal rank. Generic utility damage
  cannot establish fire damage. Linked formulas and tie rules remain unchanged.

Existing documented analytics entry points retain their linked contracts:
`application.statistics_aggregation.aggregate_map/aggregate_series/aggregate_tournament`,
`application.player_impact.calculate_player_impact`,
`application.player_rankings.rank_map/rank_series/rank_tournament` and
`application.player_merits.generate_tournament_merits`. Impact is 0-100
without intermediate rounding. Tournament impact eligibility requires at
least half the maximum maps played by any player, rounded up. Preserve
merit catalog order, positive denominators and one recipient per awarded
title. A player may receive several titles.

## Verification

The [CI matrix](distribution.md#matriz-de-certificación) defines the tested
interpreters and platforms. The package requirement `>=3.11` sets the
installation minimum only.

Run the full suite. In tests/acceptance, test_balancing_application_api,
test_application_behavior_contract, test_v08_engine_contracts and
test_v08_fingerprint_evidence protect dispatch, reports and frozen evidence.
Use tests/regression/test_lan_2026_regression.py for historical parity,
tests/unit/optimizer/global_search for limits and certificates, integration
CLI and tournament suites for operator semantics, and
tests/acceptance/test_public_tournament_api.py for direct publication.
