# Distribución y CI

Desde el checkout con Python 3.11 o posterior:

```sh
python -m pip install -e ".[dev]"
python -m build
python -m twine check dist/*
pytest -q tests/integration/test_cli_distribution.py
```

Build genera el sdist y construye la wheel desde él. En un directorio externo,
cree un entorno con `python -m venv installed`. En Linux ejecute:

```sh
installed/bin/python -m pip install "/ruta/dist/cs2_balancer-0.9.0-py3-none-any.whl"
installed/bin/cs2-balancer --version
installed/bin/cs2-balancer balance --help
installed/bin/cs2-balancer tournament-report --help
```

En Windows use `installed\Scripts\python.exe` y
`installed\Scripts\cs2-balancer.exe`. pip instala requests y sus dependencias.
Ante WinError 4551, compruebe el evento de Control de aplicaciones para el
launcher y ejecute desde el directorio externo:

```powershell
installed\Scripts\python.exe -I -c "from cs2_balancer_cli import main; raise SystemExit(main(['--version']))"
```

Esto diagnostica la instalación. El launcher se certifica ejecutando el .exe.
Si la creación del entorno falla, compruebe el permiso de escritura en la ruta
temporal.

## Matriz de certificación

`requires-python = ">=3.11"` fija el mínimo de instalación. La certificación
se limita a CPython estándar estable en los runners de la tabla. Quedan fuera
macOS, las variantes sin GIL y las versiones posteriores.

| CPython | ubuntu-latest | windows-latest |
|---|---|---|
| 3.11 | Suite completa | Suite completa |
| 3.12 | Suite con cobertura | Suite con cobertura |
| 3.13 | Suite completa | Suite completa |
| 3.14 | Suite completa | Suite completa |

Para certificar un commit, compruebe los ocho resultados de
[CI](https://github.com/alejvela/cs2-balancer/actions/workflows/tests.yml)
del mismo SHA. Cada job debe pasar Ruff, la suite sin omisiones, la
construcción del sdist y la wheel y la validación de ambos con Twine.
La suite incluye los fingerprints, la regresión LAN 2026 y la instalación
de la wheel en un entorno temporal con ejecución del launcher fuera del
checkout. FACEIT se prueba con un doble HTTP sin acceso al servicio real.
