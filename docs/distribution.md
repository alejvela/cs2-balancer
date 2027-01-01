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
temporal. La CI ejecuta la suite y los fingerprints en Ubuntu y Windows con
Python 3.11 y 3.12 y mide cobertura en 3.12.
