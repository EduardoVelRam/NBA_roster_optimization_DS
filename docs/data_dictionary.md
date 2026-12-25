# Modelo de datos

Cada snapshot se conserva como un documento JSONB en PostgreSQL con ID UUID, temporada y fecha de creación. La escritura es atómica. El payload incluye cuatro tablas lógicas y una opcional de quintetos, más metadatos; este diseño simplifica el versionado y evita mezclar fechas. No es un esquema OLTP normalizado.

| Tabla lógica | Clave o granularidad | Contenido |
|---|---|---|
| players | player_id | Nombre, equipo, posición, edad, GP, minutos totales, EPM actual y previo, BPM, VORP, WS, Net Rating, TS%, USG%, O/D EPM, salario millones USD, two_way, lesión |
| contracts | player_id + year | Año final de temporada, salario programado, garantía si conocida, tipo, fuente |
| payroll | pago reportado por equipo/jugador | Equipo, ID (puede faltar en pagos de jugadores cortados), salario millones USD |
| teams | equipo | Victorias y derrotas |
| lineups | equipo + quinteto observado | Minutos, rating ofensivo/defensivo/neto por 100 posesiones |
| meta | snapshot | modo, temporada, instante de adquisición, fuentes y advertencias |

La vista de valoración añade projected_impact, impact_basis, availability, expected_impact, impact_per_m, cap_pct, market_salary_m y salary_surplus_m. Nulos significan no disponible. `not_listed` significa que no aparece en la lista ESPN reciente, no confirma salud. Los informes NBA se usan en una ventana de 36 horas y ESPN en 48 horas, con resolución conservadora de conflictos; verificar manualmente el estado específico del partido.
