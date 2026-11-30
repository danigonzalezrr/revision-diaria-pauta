---
name: revision-diaria-pauta
description: Revisión diaria de pauta de Google Ads y Meta Ads contra GA4 para un cliente de e-commerce. Úsala cuando haya exports nuevos del día, cuando pidan pacing, proyección de ventas, si una campaña "está vendiendo más", o una alerta para Slack.
---

# Revisión diaria de pauta (Google Ads + Meta Ads vs GA4)

## Principios (no negociables)

1. **Los números salen del código, no del modelo.** Ejecuta `revisar.py` y trabaja solo con `revision.json`. No calcules cifras de memoria ni "a ojo". Si necesitas una cifra que el JSON no tiene, calcúlala con código sobre los CSV y muestra el cálculo.
2. **GA4 es la fuente oficial de ventas.** Las conversiones de plataforma solo explican lo que pasa dentro de cada plataforma. Antes de usar una cifra de plataforma, mira si su alerta `cuadre_<plataforma>` está activa: si lo está, esa plataforma no cuadra con GA4 y sus conversiones no sirven para decidir presupuesto.
3. **No inventes efectos.** No proyectes el efecto de un evento comercial (Black Friday, CyberDay) sin el archivo del año anterior. Si falta, pídelo con el rango de fechas que indica la alerta `anio_anterior` y no propongas un reparto del saldo entre los días previos y el evento: sin ese dato el sistema tampoco lo hace (`reparto_evento.origen_peso` = "sin datos"). Lo que no se sabe se deja como nota de qué revisar, nunca como cifra.
4. **Compara siempre con el año anterior** cuando exista el archivo `archivo_anio_anterior` de la configuración, y compara el mismo evento, no las mismas fechas: un evento cae en fechas de calendario distintas cada año. Responde cuánto subió, qué día partió el alza (adelanto), qué pasó la semana previa y si siguió después.
5. **Nombra la fecha de corte** en todo lo que escribas ("datos al 20/11").
6. **Formato:** español neutro, montos en CLP con punto de miles ($6.510.864), decimales con coma. Sin punto medio como separador y sin rayas largas como incisos.

## Pasos

1. Deja los exports del día en `datos/<cliente>/` con los nombres que indica `config/<cliente>.yaml` (sección `archivos`).
2. Ejecuta:
   ```bash
   python revisar.py --config config/<cliente>.yaml
   ```
   Códigos de salida: 0 sin alertas críticas, 1 con alertas críticas, 2 la revisión no pudo correr (falta un archivo o una columna; el motivo queda en `salidas/_no_corrio/slack.txt`). Si es 2, no hay cifras: dilo y no las reconstruyas a mano.
3. Lee `salidas/<fecha>/revision.json`. Revisa primero las alertas cuyo id empieza con `calidad_`: si son críticas o altas, las cifras están condicionadas y debes decirlo antes de cualquier conclusión.
4. Mira `novedades` (qué alertas son nuevas y cuáles se resolvieron desde la revisión anterior) y `dias_activa` de cada alerta: lo nuevo va primero.
5. Ordena tu respuesta por impacto: lo crítico primero (datos, pacing, cambios de gasto sin retorno en GA4, plataforma que no cuadra con GA4), después lo alto.
6. Para cada hallazgo entrega: qué pasó, cifra y fechas, archivo de origen y acción concreta (con monto o fecha).
7. Para mostrar la revisión a una persona, usa `reporte.html`. Para enviar a Slack: `python revisar.py --config ... --enviar` con `SLACK_WEBHOOK_URL` definida.
8. Si el equipo te dice que un cambio de presupuesto fue planificado, propón la línea para `cambios_registrados` en la configuración (campaña, fecha, nota); no cambies umbrales para silenciar una alerta.

## Cómo responder preguntas típicas

- **"La plataforma X dice que la campaña Y vende el doble, ¿subimos presupuesto?"** Busca `cuadre_<plataforma>`, `campana_mayor_ga4_<campaña>` y `cambio_nivel_<campaña>`, y responde en dos niveles. Primero, la plataforma: ventas de GA4 antes y después del cambio y costo por venta adicional. Segundo, dentro de la plataforma, con las cifras de `cambio_nivel_`: `ventas_propias_extra` y `costo_venta_adicional_propia` (lo que ganó esa campaña por sí sola), `ga4_minimo_campana` contra `reportadas_campana` (cuántas de sus compras respalda GA4) y `campana_que_cae` (si otra campaña perdió ventas en el mismo período). El total de la plataforma puede no moverse porque una campaña sube y otra cae: en ese caso no recomiendes recortar la que vende, ni subirle con cifras de una plataforma que no cuadra. Si `cuadre_` trae `foco_doble_conteo`, dilo: la plataforma está contando dos veces las compras de esa campaña.
- **"¿Vamos a llegar al objetivo?"** Usa `metricas.ventas.proyecciones` y `ventas_faltantes` / `cpa_maximo_para_objetivo`. Da un rango respetando presupuesto, no un número único, y explicita los supuestos.
- **"¿Cuánto podemos gastar por día?"** Usa `pacing.total.diario_permitido` y, si hay evento, `reparto_evento`.

## Cómo sumar un cliente

Copia `config/raiz_capilar.yaml`, cambia presupuesto, objetivo, fuentes pagadas de GA4, términos de marca, patrones de campañas, eventos y carpeta de datos. Ajusta umbrales solo si hay una razón explicada en el mismo archivo.

## Reglas que evalúa el motor

| Regla (prefijo del id) | Qué detecta |
|---|---|
| calidad_datos_atrasados, calidad_archivo_atrasado | Los datos no llegan hasta ayer, o un archivo termina antes que los otros |
| calidad_filas_repetidas_eliminadas, calidad_filas_en_conflicto | Filas idénticas repetidas (se eliminan) o filas que chocan con valores distintos (crítica) |
| calidad_dias_faltantes, calidad_fechas_invalidas, calidad_numeros_invalidos, calidad_filas_imposibles | Huecos y valores que dejan los totales incompletos o no confiables |
| calidad_formato_de_fecha_distinto | Fechas dd/mm/aaaa convertidas automáticamente |
| calidad_aparece_a_mitad_de_periodo, calidad_deja_de_aparecer | Campañas o fuentes nuevas, renombradas o que desaparecen del export |
| calidad_fuente_configurada_ausente, calidad_fuente_de_pago_sin_clasificar | GA4 no trae la fuente configurada, o trae una fuente de pago que nadie clasificó |
| calidad_reportes_no_cuadran | Un reporte sin fecha no cuadra con el diario |
| pacing | Gasto vs ritmo lineal, fecha en que se agota (antes o durante un evento), presupuesto sobrepasado, subejecución, diario permitido y reparto con evento |
| salto_, cambio_nivel_ | Subida de gasto de una campaña: aviso inmediato y, desde el tercer día, qué pasó con las ventas GA4 de su plataforma y, dentro de ella, campaña por campaña. Tres resultados: con retorno; la campaña sí vendió pero otra cayó (no recortarla); sin más ventas (volver al nivel previo) |
| caida_gasto_, sin_gasto_ | Caída sostenida del gasto o campaña en $0 |
| cuadre_, campana_mayor_ga4_ | Plataforma que reporta más ventas que GA4, la campaña donde se concentra el exceso, el mínimo que respalda GA4 y si el patrón es de conteo doble; campaña que sola supera a toda su plataforma en GA4 |
| medicion_, sin_compras_ga4 | Caída de sesiones GA4 por clic (UTM rotas); GA4 sin compras en todo el sitio (evento de compra caído) |
| cpa, proyeccion | Costo por venta GA4 vs objetivo; escenarios de cierre; ventas faltantes y costo máximo por venta |
| cpa_campana_ | Campañas con costo por venta de plataforma sobre 2 veces el objetivo (avisa si esa plataforma no cuadra con GA4) |
| fatiga_ | Prospección con frecuencia alta y tasa de clics en caída |
| terminos_ | Términos de búsqueda con gasto sin conversiones |
| marca_en_pmax | PMax capturando búsquedas de marca y caída de Search de marca |
| ticket | Ticket real vs plan |
| demanda | Caída de conversión de todo el sitio, incluidas fuentes sin pauta (posible espera de evento) |
| anio_anterior | Fechas del evento y del mismo evento del año anterior. Sin archivo: qué exportar, sin proyectar ni repartir. Con archivo: alza, día en que partió (adelanto), semana previa, término y reparto del saldo |
| evento_demanda, evento_sin_alza | Desde 5 días antes del evento, con datos de este año: el evento ya se nota en el sitio (también antes de su primer día) o empezó y la conversión no sube |

Un cambio anotado en `cambios_registrados` baja su alerta a nivel info con la nota del equipo.
