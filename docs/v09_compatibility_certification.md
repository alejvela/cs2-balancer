# Certificación de compatibilidad v0.8 → CLI v0.9

SCRUM-62 certifica los contratos del motor y de la API a partir de
`5d577420e5e6e7c3a2e31d864034cce6806d227f`. Los comandos y JSON de v0.9 se
contrastan con el resultado del dominio y con sus propias pruebas de aceptación.

## Evidencia histórica congelada

[El inventario aprobado](v08_fingerprint_evidence.json) conserva los resultados
v0.7 y v0.8, las excepciones revisadas y los hashes de las dos fixtures LAN.
[La prueba de fingerprints](../tests/acceptance/test_v08_fingerprint_evidence.py)
comprueba el SHA-256 del inventario y los de las fixtures del árbol de trabajo.
Los hashes representan los bytes LF de Git. Se admite la conversión completa a
CRLF de un checkout Windows y se rechazan terminadores mezclados. La prueba
funcional ejecuta las factorías de producción y compara las claves, equipos,
restricciones y contadores con la evidencia. La tolerancia absoluta histórica
para floats es 1e-6, con tolerancia relativa cero.

| Modo del probe histórico | Score inicial | Score final | Evaluaciones | Resultado |
| --- | ---: | ---: | ---: | --- |
| FAST | 85.90274787398944 | 98.82055970041648 | 1037 | Membresías, penalización y componentes congelados |
| STABLE | 81.92748970563993 | 92.78213695058761 | 433 | Misma comparación, con tres reinicios configurados |
| GLOBAL con incumbent | 92.78213695058761 | 94.43911302364742 | 50 | EVALUATION_LIMIT, 219 nodos, 24 podas por cota, optimalidad sin demostrar |

Las únicas diferencias autorizadas **de v0.7 a v0.8** son SCRUM-47 (FAST
737→1037 y STABLE 133→433 por contabilizar búsquedas sin movimiento aceptado)
y SCRUM-49 (retirada de los campos GLOBAL inertes base_seed, deterministic y
use_elo_bound). El probe usa 20 jugadores sintéticos. La regresión LAN de 2026
tiene sus propias fixtures y comprueba scoring, generación inicial y STABLE.
[Pruebas LAN](../tests/regression/test_lan_2026_regression.py)

## Matriz de regresiones

| Contrato | Comprobación reproducible |
| --- | --- |
| API FAST/STABLE/GLOBAL | `test_application_contracts` reconstruye el ObjectiveEngine y comprueba score, restricciones, penalización, tamaño, seeds, identidades y metadatos. `test_invalid_objective_numbers_cross_application_boundary` rechaza valores no finitos. [Motor](../tests/acceptance/test_v08_engine_contracts.py) |
| Tipos, aislamiento y reinicios | `test_api_matches_scrum37_reports`, `test_fast_stable_fast_on_same_application_has_no_cross_run_state` y `test_stable_is_reproducible_through_application_flow` ejercitan los resultados y la repetibilidad. [API](../tests/acceptance/test_balancing_application_api.py) · [Aceptación](../tests/acceptance/test_engine_acceptance.py) |
| GLOBAL sin incumbent y por presupuesto | `test_global_without_incumbent_proof_and_nullable_serialization` y las pruebas de GlobalReportResult comprueban nulos en score inicial y mejora. La suite de cotas contrasta el óptimo con una referencia exhaustiva y comprueba que agotar un presupuesto impide certificar optimalidad. [Resultado](../tests/unit/test_global_report_result.py) · [Certificados y cotas](../tests/unit/optimizer/global_search/test_global_bound_proof_contracts.py) |
| PREASSIGNED | `test_preassigned_is_evaluation_only_for_every_mode` comprueba la ruta de evaluación; `test_invalid_roster` cubre asignaciones parciales o inconsistentes. El subprocess de producción coteja los 20 nombres y su Team en el CSV generado y en las cuatro tarjetas HTML en orden. [API](../tests/acceptance/test_balancing_application_api.py) · [Subprocess](../tests/acceptance/test_legacy_production_subprocess.py) |
| Entrypoint y HTML legacy | `test_python_main_csv_engine_report_subprocess` ejecuta FAST, STABLE, GLOBAL con/sin incumbent y con límite. Comprueba paneles, estado nulo y el encabezado histórico EQUIPOS ÓPTIMOS GLOBAL incluso con presupuesto. `test_python_main_with_production_defaults` ejecuta el script desde un directorio vacío con roster local, defaults reales y transporte HTTP simulado. Verifica los encabezados PREASSIGNED y el fallo por credencial ausente. [Matriz de modos](../tests/acceptance/test_v08_engine_contracts.py) · [Consola y exportador](../tests/acceptance/test_main_entrypoint.py) |
| CLI balance y robustez | `test_offline_results` coteja el score JSON con el único resultado devuelto por la API. `test_operational_projection` y `test_operational_errors` distinguen GLOBAL utilizable (0) y sin resultado (8). Incluye canales, quiet/verbose, overwrite y roster inválido. FACEIT utiliza dobles HTTP, comprueba los fallos de servicio/autenticación, la publicación y la ausencia de fallback a estadísticas antiguas. [CSV](../tests/integration/test_cli_balance.py) · [FACEIT](../tests/integration/test_cli_faceit.py) · [Metadatos y excepciones de BalancingRequest](../tests/unit/test_balancing_request.py) |
| API y HTML de torneo | `test_folder_to_html_series_and_map_rankings` ejercita generate_tournament_report y el orden semántico. Se comprueban mapas de series pendientes, MVP, elegibilidad, méritos, diagnósticos y escapado. La aceptación LAN compara ranking y premios con su fixture. [HTML](../tests/integration/test_tournament_report.py) · [Estadísticas LAN](../tests/integration/test_lan_tournament_statistics.py) |
| CLI tournament-report y distribución | La suite de torneo comprueba BestOf exacto, duplicados, destinos protegidos y estados completo/parcial/sin mapas. `test_installed_wheel_console_script` ejecuta ambos comandos desde una instalación fuera del checkout. [Torneo](../tests/integration/test_tournament_cli.py) · [Wheel](../tests/integration/test_cli_distribution.py) |

## Alcance del resultado

La comparación histórica usa los escenarios y magnitudes del inventario. La
proyección JSON, las políticas operativas de v0.9 y el PREASSIGNED de 20
jugadores a través de main.py aportan evidencia adicional de integración. El
HTML se certifica por su estructura y contenido observable. Los tiempos de
ejecución y la disponibilidad real de FACEIT quedan fuera de la certificación.

La prueba de identidad de las configuraciones que reciben las factorías GLOBAL
y STABLE se encuentra en `tests/unit/test_composition_root.py`, junto a la
construcción del grafo. Conserva las aserciones de la prueba de configuración.

## Reproducción

Desde el checkout con las dependencias de desarrollo instaladas:

```sh
ruff check .
pytest -q tests/acceptance/test_v08_fingerprint_evidence.py tests/regression/test_lan_2026_regression.py
pytest -q
pytest --cov --cov-report=term-missing
git diff --check
```

El criterio de certificación es la comparación íntegra de fingerprints y la
suite verde en Python 3.11 y 3.12. La CI ejecuta además la cobertura en 3.12.
Los entornos Windows que bloquean ejecutables temporales pueden construir e
instalar la wheel y fallar al lanzar el comando instalado.

## Resultado de SCRUM-62

Las cinco pruebas de fingerprints y regresión LAN pasaron. Coinciden los tres
hashes, las membresías, las puntuaciones y los contadores de la tabla. Los dos
subprocess de defaults de producción pasaron con el transporte HTTP simulado.
La revisión de cambios frente al baseline sólo contiene pruebas y este documento.
La ejecución de Ruff, la suite completa, la wheel y la cobertura para el HEAD
revisado se pueden consultar en los [checks del PR de certificación](https://github.com/alejvela/cs2-balancer/pull/51/checks).
