# Foundational Methodology for Data Science (IBM)

| Etapa | Implementación | Verificación o siguiente paso |
|---|---|---|
| 1. Business understanding | Competitividad bajo restricciones económicas y deportivas | Definir con dirección deportiva presupuesto y objetivo de temporada |
| 2. Analytic approach | Descriptiva, valoración predictiva heurística, programación entera mixta | Comparar heurística con baseline y alternativas temporales |
| 3. Data requirements | ID, equipo, edad, posición, rendimiento, contrato por año, disponibilidad, victorias | Cobertura por equipo y fecha de referencia |
| 4. Data collection | Parquet público, NBA Stats opcional, CSV/HTML contractual, informes de lesión | Registrar fuentes, tiempos de descarga y errores |
| 5. Data understanding | Nulos, estados, distribución salarial, concentración y correlación | Revisar cobertura, extremos, jugadores sin minutos |
| 6. Data preparation | Unión por NBA ID, normalización de nombre para tablas externas, salarios USD millones | Validar duplicados, unidades, años y no confundir desconocido con cero |
| 7. Modeling | Shrinkage EPM, ridge descriptiva, MILP y matching | Revisar pesos, gap, sensibilidad y restricciones |
| 8. Evaluation | Pruebas sintéticas de factibilidad y parsing; benchmark temporal pendiente | MAE de EPM posterior, rank correlation, evaluación por minutos; comparación con baseline previo y sin leakage |
| 9. Deployment | Streamlit, CLI, PostgreSQL, Docker Compose, CPU | Verificar instalación real y descarga en entorno del usuario |
| 10. Feedback | Snapshots, escenarios, overrides auditables y exportaciones | Incorporar revisiones de especialistas, cambios de CBA y nuevas fuentes |

## Protocolo de validación externa propuesto

1. Conservar snapshots fechados antes de partidos y cierres de temporada. No utilizar métricas corregidas a posteriori como si fueran conocidas al tomar la decisión.
2. Separar cronológicamente entrenamiento, ajuste y evaluación. Comparar con EPM previo y un baseline de minutos; reportar MAE, correlación de rangos y cobertura.
3. Comparar disponibilidad pronosticada con participación real por partido (Brier y calibración) antes de interpretar los pesos como probabilidades.
4. Medir estabilidad de plantillas frente a variaciones de presupuesto, lesión, ponderación edad e impacto, y calidad de datos.
5. Comparar escenarios con nómina original, minutos observados y rendimiento posterior; no atribuir causalidad a correlaciones. Las pruebas de factibilidad no validan el rendimiento deportivo.

Referencia: John B. Rollins, IBM, *Foundational Methodology for Data Science* (2015).
