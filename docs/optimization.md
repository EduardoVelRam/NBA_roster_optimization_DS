# Formulación de optimización

Índices: jugador i, posición p ∈ {PG, SG, SF, PF, C}, año y. Variables: x_i binaria (selección), m_ip entera no negativa (minutos), z_ip binaria (titular). a_i es disponibilidad, I_i impacto proyectado, s_iy salario conocido, B_y techo de escenario, M máximo individual de minutos.

Restricciones:

- Σ_i x_i = N, N ∈ {14,15} para construcción de plantilla.
- Σ_i s_iy x_i ≤ B_y para año corriente y años futuros seleccionados; si s_iy falta, x_i=0 en ese escenario.
- Σ_p m_ip ≤ M x_i, Σ_p z_ip ≤ x_i, z_ip ≤ m_ip.
- Σ_i m_ip = 48 y Σ_i z_ip = 1 para cada posición.
- m_ip=z_ip=0 si posición no elegible o disponibilidad cero.
- Σ_{i:a_i>0} x_i ≥ mínimo de jugadores utilizables.
- x_i=1 para jugadores retenidos; Σ_{i fuera de franquicia} x_i ≤ límite de incorporaciones.

Objetivo: maximizar Σ_ip [(I_i+2)a_i/48]m_ip + 0.02 Σ_ip I_i a_i z_ip + Σ_i b_i x_i. Para contender, b_i=0.15(I_i+2)a_i. Para rebuild, b_i=0.20(I_i+2)+0.30max(0,27−edad_i). Pesos heurísticos, no aprendidos. Edad desconocida se aproxima a 27 solo en este término. El objetivo es un índice adimensional, no victorias. Para rotación de plantilla existente, se fija x_i=1 y se omiten techos; el salario de jugadores no disponibles sigue en la nómina. El matching bipartito descompone la matriz de minutos en quintetos de cinco jugadores distintos.

Solver: SciPy MILP (HiGHS), 30 s y tolerancia relativa 1%. Se verifica factibilidad del incumbente redondeado. Un resultado infactible puede ser consecuencia de datos faltantes, lesiones o presupuesto y no constituye error del solver. No se combinan soluciones de plantilla independientes como si fueran una única liga factible.
