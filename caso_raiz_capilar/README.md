# Análisis del caso Raíz Capilar (trazabilidad)

Se ejecutan desde la raíz del repositorio, por ejemplo `python caso_raiz_capilar/07_auditoria_independiente.py`.

| Script | Qué hace |
|---|---|
| 01_calidad_datos.py | Duplicados, vacíos, fechas, coherencia de frecuencia (impresiones / alcance), tickets |
| 02_totales_y_cuadre.py | Totales, pacing y cuadre plataforma vs GA4 por período |
| 03_quiebres_y_pacing.py | Fechas de cambio de gasto, costo por venta adicional, días hasta agotar presupuesto |
| 04_senal_pre_black.py | Conversión semanal por fuente (señal de espera del Black Friday) |
| 05_barrido_anomalias.py | Segunda pasada: filas imposibles, días con más compras en Meta que en todo el sitio, saltos de gasto |
| 06_cifras_documentos.py | Genera `cifras_documentos.json`: todas las cifras del diagnóstico, el correo y la presentación (motor + CSV) |
| 07_auditoria_independiente.py | Recalcula esas cifras sin usar el motor ni pandas (módulo csv y aritmética) y las compara: 315 cifras, 0 diferencias |
| 08_descomposicion_por_campana.py | Qué pasó dentro de cada plataforma cuando subió el gasto: conversiones por campaña en Google, cota de ventas GA4 por campaña en Meta, patrón de conteo doble, demanda de marca y prueba adversa (qué pasa si Advantage+ le quitó ventas a Prospección) |

`plan.json` contiene los topes diarios por campaña: `etapa1` es el plan base (vale los 10 días) y `etapa2` son los topes con la reserva del evento (propuesta, no dato). El script 06 comprueba que el plan cabe en el saldo de cada plataforma y proyecta las ventas solo con ritmos ya observados (días en que la plataforma cuadraba con GA4 y gasto igual o menor al tope del plan); lo que no tiene dato no se cuenta. Los scripts 01 a 05 son exploratorios, en el orden en que se corrieron.
