# NBA Roster Optimization

**Basketball operations · Salary efficiency · Operations research**

Proyecto de portafolio profesional para analizar la eficiencia salarial y construir plantillas hipotéticas de la NBA mediante optimización matemática. Interfaz y visualizaciones en inglés; documentación y comentarios técnicos en español. Ejecución en CPU y sin API keys ni suscripciones.

## Pregunta de investigación

¿Cómo construir una plantilla competitiva maximizando su rendimiento esperado bajo restricciones presupuestarias, deportivas y contractuales?

El proyecto distingue tres niveles: análisis descriptivo de la liga, valoración individual y optimización de escenarios. Una solución óptima en el modelo no implica que un intercambio sea legal, realizable ni que el equipo obtenga un número determinado de victorias.

## Funcionalidades

| Módulo | Alcance |
|---|---|
| League overview | Nómina reportada, concentración salarial, impacto agregado, correlación con porcentaje de victorias |
| Player value | EPM, BPM, VORP, WS, edad, Net Rating, impacto proyectado, impacto por millón y excedente salarial descriptivo |
| Contracts | Salarios por año, horizonte observado, garantías y opciones si están verificadas, años desconocidos |
| Roster optimizer | MILP: 14/15 jugadores, presupuesto, años futuros, retención de jugadores, límite de incorporaciones y escenarios contender/rebuild |
| Rotation lab | Titulares por posición, 240 minutos, límite individual, exclusión de bajas, cronograma factible de quintetos; Net Rating observado opcional |
| Data quality | Trazabilidad, cobertura de variables, estados de lesiones, antigüedad de fuentes y advertencias |

## Instalación

Python 3.11–3.14 (preferiblemente 3.12 o 3.13), PostgreSQL 16 opcional para demo y requerido para persistir datos reales, Git opcional. No requiere CUDA. Ejecutar desde la raíz del proyecto.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
python -m streamlit run app/dashboard.py
```

En Windows PowerShell, activar con `.venv\Scripts\Activate.ps1`. Si no se desea configurar PostgreSQL todavía, seleccionar **Synthetic demo** en el menú lateral. Los datos simulados (120 jugadores en ocho equipos ficticios) están identificados en toda la interfaz. No son resultados NBA.

### PostgreSQL con Docker (recomendado si ya tiene Docker instalado)

```bash
cp .env.example .env
docker compose up -d
docker compose ps
nba-roster init-db
nba-roster refresh --lineups
python -m streamlit run app/dashboard.py
```

La instancia utiliza el puerto local 5433 para no interferir con una instalación previa en 5432. Docker es opcional; para una instalación nativa, crear una base `nba_roster` y un rol propietario `nba`, y configurar `DATABASE_URL` en `.env` con el puerto real. No publicar el archivo `.env`. Cambiar contraseña de ejemplo si se utiliza fuera de una máquina de desarrollo; URL y contraseña de Compose deben coincidir. `docker compose stop` conserva los datos. No usar `down -v` salvo que se quiera eliminar el volumen.

### Datos actuales

La temporada se calcula automáticamente por año de finalización (2027 = 2026-27). El dashboard intenta cargar datos reales primero, sin sustituirlos por simulaciones si falla la conexión. `refresh` obtiene un snapshot completo de la fuente pública y lo persiste transaccionalmente en PostgreSQL. Se pueden seleccionar snapshots anteriores desde el dashboard.

```bash
nba-roster refresh --season 2027
nba-roster refresh --season 2027 --lineups
nba-roster snapshots --season 2027
```

`--lineups` solicita estadísticas históricas de quintetos mediante NBA Stats. Es opcional; si falla, los demás datos siguen disponibles. En temporada baja o si cambia el proveedor, puede no existir un snapshot actual. El pipeline requiere las tablas de plantilla, nombres, equipos, estadísticas y salarios; si falta una de ellas no publica un snapshot incompleto. Las fuentes opcionales generan advertencias, no datos inventados.

Para actualizaciones periódicas, ejecutar `nba-roster refresh` manualmente o con cron/systemd en la máquina local; no hay un proceso de actualización en segundo plano incluido. Los tiempos de publicación dependen del proveedor.

### Importación de datos complementarios

Basketball Reference puede bloquear solicitudes automáticas. Si ocurre, consultar las páginas desde el navegador, exportar las tablas como CSV (con los encabezados originales) o guardarlas como HTML en `data/input/`, y ejecutar `nba-roster refresh --offline-tables --lineups`. Esta opción omite peticiones HTML a Basketball Reference, pero sigue descargando las tablas públicas principales. Los CSV `.example.csv` son esquemas sin datos: copiarlos a los nombres indicados y completarlos.

| Archivo | Campos / origen |
|---|---|
| `advanced.csv` o `advanced.html` | Player, Age, MP, BPM, VORP, WS; https://www.basketball-reference.com/leagues/NBA_2027_advanced.html |
| `contracts.csv` o `contracts.html` | Player, 2026-27, 2027-28, etc.; https://www.basketball-reference.com/contracts/players.html ; importes en USD, no millones |
| `contract_overrides.csv` | player_id, year, salary_m, guarantee_m, kind, source; importes en millones USD |
| `injury_overrides.csv` | player_id, status; verificar https://www.nba.com/players/injury-report |
| `lineups.csv` | TEAM_ABBREVIATION, GROUP_NAME, MIN, OFF_RATING, DEF_RATING, NET_RATING; tabla NBA Stats de quintetos |

Obtener `player_id` mediante la exportación de Player value. En overrides se pueden registrar `guaranteed`, `player_option`, `team_option`, `non_guaranteed`, `expired`, `reported_unverified`; el campo `kind` es descriptivo y no ejecuta opciones automáticamente. Un cero explícito tras verificar la expiración representa ausencia de salario programado, no un jugador gratuito para otra temporada. No confundir salario, cap hit y dinero garantizado. Los años vacíos permanecen desconocidos; si se impone un techo futuro, los candidatos sin dato de ese año son excluidos del escenario. Confirmar las garantías y extensiones mediante fuentes públicas y conservar su procedencia. La coincidencia por nombres es exacta después de normalizar acentos y signos; revisar cobertura, homónimos y discrepancias. Los contratos de jugadores traspasados se unen al ID del jugador; la nómina reportada por equipo mantiene los pagos del equipo anterior si aparecen en la fuente.

## Modelado

Se usa un baseline interpretable de contracción de EPM: `w = minutos/(minutos+750)`, `impacto = w × EPM_actual + (1−w) × EPM_previo`. Cuando no hay EPM actual, se usa BPM si existe; si no, EPM previo; sin ambos se usa un prior neutral cero. EPM y BPM no son idénticos y el fallback es una aproximación. Las cifras de disponibilidad (0 Out/Suspension, 0.15 Doubtful, 0.5 Questionable/Unknown, 0.85 Probable, 0.9 Not listed, 1 Available) son supuestos configurados en código, no probabilidades calibradas. El índice de impacto ajustado es `max(0, impacto+2) × disponibilidad`; se divide entre el salario en millones para medir eficiencia. Se ajusta una regresión lineal ridge descriptiva de salario frente a impacto para estimar un excedente salarial; no es un valor de mercado causal. VORP y WS se presentan como métricas originales, no se fabrican ni se agregan a EPM.

El MILP combina selección binaria, minutos enteros por jugador/posición y titulares binarios. Las restricciones imponen tamaño, presupuesto corriente, presupuesto futuro opcional, retención, máximo de incorporaciones, cobertura posicional, mínimo de jugadores utilizables y 48 minutos por posición. Las bajas no consumen minutos, pero mantienen el salario si se seleccionan. El escenario contender pondera impacto disponible y rebuild recompensa edad joven e impacto de largo plazo mediante pesos heurísticos. Los quintetos se descomponen en intervalos factibles por matching bipartito. Ver [formulación](docs/optimization.md).

## Metodología FMDS

Se siguen las diez etapas de la Foundational Methodology for Data Science de IBM; ver [metodología y validación](docs/FMDS.md). La aplicación es un prototipo de investigación de operaciones, no una predicción validada de victorias ni un sistema comercial de gestión contractual.

## Fuentes gratuitas

- NBA Stats API y `nba_api`: https://github.com/swar/nba_api
- Dataset público actualizado de llimllib/nba_data: https://github.com/llimllib/nba_data (diccionario: `docs/DATA_DICTIONARY.md`; datos Parquet por temporada en https://basketball-data.billmill.org/nba/metadata.json). Integra NBA Stats, ESPN, Basketball Reference y Dunks & Threes; es una dependencia externa no oficial.
- Basketball Reference: estadísticas avanzadas, salarios y calendario contractual (páginas anteriores).
- Dunks & Threes: https://dunksandthrees.com/epm/actual (EPM, vía dataset público).
- Informe oficial de lesiones: https://www.nba.com/players/injury-report ; lista ESPN vía dataset público. Los informes son puntuales y pueden cambiar.
- CBA NBA/NBPA: https://nbpa.com/cba ; límites 2026-27: https://www.nba.com/news/nba-salary-cap-2026-27-season . Cap $164.961M, floor $148.465M, tax $200.428M, first apron $209.015M, second apron $221.686M.

No se redistribuyen datasets de terceros en el ZIP. El acceso gratuito no implica una licencia libre de redistribución ni garantías de servicio. Respetar los términos de uso y límites de petición de cada proveedor. Los futuros límites salariales se ingresan como supuestos, no como cifras oficiales.

## Validación

```bash
python -m pytest -q
```

Las pruebas comprueban restricciones, lesiones, ausencia de años futuros, casos infactibles, parsing contractual y consistencia de quintetos. El solver informa estado y gap relativo; si expira el límite de 30 segundos, solo se muestra una solución incumbente si cumple las restricciones verificadas. No se afirma optimalidad exacta cuando no se acredita. La evaluación retrospectiva de rendimiento real y la calibración con ventanas temporales siguen pendientes; no reportar métricas de precisión inventadas.

## Estructura

```text
NBA_Roster_Optimization/
├── app/dashboard.py
├── src/nba_roster/
│   ├── acquire.py       # fuentes y normalización
│   ├── config.py        # temporada, cap y estados
│   ├── model.py         # valoración y métricas
│   ├── optimize.py      # MILP y rotación
│   ├── storage.py       # snapshots PostgreSQL
│   ├── demo.py          # datos sintéticos reproducibles
│   └── cli.py
├── data/input/          # plantillas de importación
├── docs/                # FMDS, formulación y datos
├── tests/
├── compose.yaml
├── pyproject.toml
└── LICENSE
```

## Limitaciones y trabajo futuro

No implementa todo el CBA: Bird rights, trade matching, sign-and-trade, cap holds, bonus, dead money trasladado, reglas de apron, restricciones de traspaso, derechos de draft, excepciones y negociación requieren un motor contractual separado. El cap se trata como techo de escenario configurable (no como hard cap universal). No optimiza simultáneamente los fichajes de los 30 equipos. Los salarios reportados pueden diferir del cap hit y los años futuros pueden estar incompletos. El modelo asigna minutos por posición sin química conjunta causal ni contrapartes; la rotación no simula fatiga, faltas ni continuidad táctica. EPM/BPM no constituyen una predicción calibrada de victorias. El historial de plantillas depende de la cobertura del proveedor (desde 2027 para rosters_daily). Si el feed de lesiones no está disponible, el estado desconocido no equivale a sano. La exclusión conservadora se puede activar y puede producir infactibilidad. Los jugadores two-way se excluyen de los escenarios de contratos estándar.

## Licencia

MIT para el código propio. Los datos externos conservan sus condiciones de uso y atribución.
