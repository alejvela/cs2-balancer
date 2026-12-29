# Operating the v0.9 CLI

Install the candidate in a virtual environment using the [distribution guide](distribution.md).
Use a separate event directory. Quote paths containing spaces. Examples assume
fresh destinations and rosters matching the default four teams of five.
For a different event size set both `--teams` and `--team-size`.

## Balance a roster

```bash
cs2-balancer balance --source csv --input stats.csv --output report.html --json
```

Supply a statistics CSV with Nick, SteamID, ELO and KD. CSV runs offline.
Use lowercase fast, stable or global with --mode. Complete team assignments
select PREASSIGNED evaluation. GLOBAL can return usable teams at a search limit.

```bash
cs2-balancer balance --source faceit --input roster.csv --stats-output generated.csv --output report.html --json
```

Set FACEIT_API_KEY in the process environment. Supply a Nick column in the
roster and optionally FaceitNickname, Seed and Team. Use a fresh directory
for this example if report.html already exists. Review destinations before
passing --overwrite. Publication is atomic per file. A later report failure
can leave a completed statistics CSV.

## Explicit balance configuration

Run `cs2-balancer balance --config event.toml --json`. Effective precedence
is production_defaults → explicit TOML → explicitly supplied CLI flags, per field.
Source and input must be supplied by TOML or flags. Relative paths in TOML
start at the file's parent. Relative flags start at the working directory.
Unknown keys are errors.

```toml
schema_version = 1

[balance]
source = "csv"
input = "stats.csv"
output = "report.html"
mode = "global"
teams = 4
team_size = 5
title = "LAN final"

[global]
use_incumbent = true
maximum_nodes = 1000
maximum_evaluations = 100
maximum_elapsed_seconds = 5.0
```

| Field | Accepted values |
|---|---|
| schema_version | Integer 1 |
| balance.source | String csv or faceit |
| balance.input, balance.output | Nonempty path strings |
| balance.stats_output | Nonempty destination path string, FACEIT only |
| balance.mode | String fast, stable or global |
| balance.teams, balance.team_size | Positive integers |
| balance.title | Nonblank string |
| global.use_incumbent | Boolean |
| global.maximum_nodes, global.maximum_evaluations | Positive integers |
| global.maximum_elapsed_seconds | Finite positive integer or float |

## Publish a tournament

```bash
cs2-balancer tournament-report --input torneo --output torneo.html --tournament-id lan-2026 --best-of final=5 --allow-partial --json
```

Input directory, output path and tournament ID are required. Put map CSVs in
series subdirectories, e.g. torneo/final/map1.csv. Repeat --best-of SERIES=N
for each known format. Keep the output outside the tournament input tree.
Review partial results even when your script accepts them.

## Automation and troubleshooting

With --json, read one JSON v1 document from stdout and keep stderr for
diagnostics. A success is a completed run. Partial means an incomplete
tournament report was published. Error identifies a failed operation.
Always inspect the exit code and status before consuming artifacts.

```python
import json
import subprocess

run = subprocess.run(
    ["cs2-balancer", "balance", "--source", "csv", "--input", "stats.csv", "--json"],
    capture_output=True, text=True, encoding="utf-8",
)
document = json.loads(run.stdout)
if run.returncode:
    raise SystemExit(document.get("error", {}).get("message") or run.stderr)
print(document["artifacts"])
```

| Exit | Operator action |
|---:|---|
| 0 | Consume the result. Check status for an explicitly accepted partial. |
| 1 | Record diagnostics for an unexpected internal failure. |
| 2 | Correct arguments, TOML, BestOf declarations or missing FACEIT_API_KEY. |
| 3 | Check roster data, tournament directory and valid maps. |
| 4 | Inspect the published partial report. Use --allow-partial to accept it with code 0. |
| 5 | Verify FACEIT credentials and authorization. |
| 6 | Check connectivity and FACEIT service availability. |
| 7 | Check paths, permissions and collisions. Use --overwrite only for intended replacements. |
| 8 | GLOBAL produced no usable teams. Review the budget and incumbent settings. |
| 130 | The run was interrupted. Inspect destinations before restarting. |
