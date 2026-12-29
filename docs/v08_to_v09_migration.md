# Migrating event operations from v0.8 to v0.9

Keep existing Python integrations on BalancingApplication and
generate_tournament_report(). The APIs return Python results. The installed
CLI reads files, publishes artifacts, emits operational JSON and returns a
process exit code. Existing checkout workflows can still invoke python main.py
with the historical console and typed defaults.

1. Install the candidate wheel in a clean environment. Run cs2-balancer --version.
2. For reproducible offline balance, supply --source csv and --input. To refresh
   statistics explicitly, select --source faceit and set FACEIT_API_KEY in the
   environment. Move per-event overrides into a version 1 TOML file.
3. Choose fresh output paths. Existing files require --overwrite. Protected
   inputs remain protected. Multiple published files can complete independently.
4. For tournament-report, specify the event ID, input tree, external HTML
   destination and known series BestOf values. A partial report is published
   with exit 4. Accepting it changes the exit code to 0 and preserves partial status.
5. Update automation to read JSON schema_version 1 from stdout and route
   diagnostics from stderr. Use the [exit-code table and examples](v09_operator_guide.md)
   to distinguish input, service, filesystem and search failures.

The release preserves the v0.8 scores, memberships, budget semantics and
optimizer contracts. A bounded GLOBAL result can be usable before optimality
is proven. See the [SCRUM-62 certification matrix](v09_compatibility_certification.md)
and [frozen fingerprints](v08_fingerprint_evidence.json).
Windows application policy can block a temporary executable. See the
[installed interpreter diagnostic](distribution.md).
