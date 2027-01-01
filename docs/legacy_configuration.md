# Legacy configuration inventory and migration (SCRUM-73)

At revision 208c653, the [public contract](v1_public_contracts.md) excluded
the YAML helper from supported configuration. A search of tracked sources,
entry points, dynamic imports, tests, scripts, workflows and packaging found
the following uses.

| Component | Consumer and decision |
|---|---|
| Root `config.yaml` | Inactive example included by MANIFEST.in in the source archive. No application reader. Remove both the example and its manifest entry. |
| `core/config.py` | Its only class, `core.config.Config(file)`, called `yaml.safe_load` on a caller-supplied file and exposed teams, weights and constraints. No direct or indirect callers or supported import. Remove the module. |
| `core.Config` | No such reexport. The directory had no initializer and no other tracked files. Setuptools namespace discovery included the helper via `core*`. Remove that pattern and the obsolete Ruff first-party entry. |
| PyYAML | Only the helper imported it. Remove the runtime requirement and update the installation guide. |
| Application and commands | Keep typed production defaults, explicit balance TOML and CLI overrides. Legacy `main.main()` and `python main.py` still use typed configuration. |
| Tests | CLI discovery tests create their own decoy files. Keep them and check effective configuration parity and distribution contents. |
| Other mentions | Historical contracts, release records and migration notes describe previous scope or archives. The normalization factory docstring discusses a hypothetical use. EditorConfig covers workflow syntax. None loads application settings. Leave these intact. |

## Moving a local event

If you ran the application with a nearby YAML file, it had no effect.
No action is required to preserve that behavior. If a separate script used
the helper, review its settings manually. There is no automatic conversion.

For example, to request four teams of five explicitly, save this as
`event.toml` alongside a compatible statistics CSV and run
`cs2-balancer balance --config event.toml`.

```toml
schema_version = 1

[balance]
source = "csv"
input = "stats.csv"
teams = 4
team_size = 5
```

[Explicit flags](v09_operator_guide.md#explicit-balance-configuration)
override individual TOML fields. Omitted optional fields retain production
defaults. For Python, start with
[`ApplicationConfig.production_defaults()`](typed_application_configuration.md)
and use `dataclasses.replace` on the event section and then the root.
Do not copy legacy weights, constraints or optimizer phases into TOML.
There is no supported one-to-one mapping for them.
