# Revisión diaria Raíz Capilar

Revisión del miércoles 02/12/2026 con datos al 20/11/2026 (día 20 de 30). Fuente oficial de ventas: GA4.

## Resumen

- Ventas pagadas (GA4): 127 de 150 (esperado a hoy: 100)
- Gasto: $6.510.864 de $8.000.000 (81,4% del presupuesto con 66,7% del mes)
- Costo por venta GA4: $68.700 últimos 7 días, $51.267 en el mes (objetivo $53.333)
- Cierre respetando presupuesto: 149 a 158 ventas. Sin tocar nada: 181 ventas y $10.240.308 de gasto

## Qué cambió desde la revisión anterior

- Nuevas desde la revisión con datos al 19/11 (2): Prospección | Broad: costo por venta muy sobre el objetivo; Baja la tasa de conversión de todo el sitio

## Pacing por plataforma

| Alcance | Presupuesto | Gastado | % presupuesto | Esperado a hoy | Desvío | Ritmo 7 días | Se agota | Cierre sin tocar | Diario permitido |
|---|---|---|---|---|---|---|---|---|---|
| Google | $4.400.000 | $3.624.914 | 82,4% | $2.933.333 | +23,6% | $200.476 | 24/11 | $5.629.678 | $77.509 |
| Meta | $3.600.000 | $2.885.950 | 80,2% | $2.400.000 | +20,2% | $172.468 | 25/11 | $4.610.630 | $71.405 |
| Total | $8.000.000 | $6.510.864 | 81,4% | $5.333.333 | +22,1% | $372.944 | 24/11 | $10.240.308 | $148.914 |

Black Friday cae en 4 de los días que quedan. No se propone un reparto del restante entre los días previos y el evento: falta el año anterior (ver la alerta).

## Proyección de ventas al cierre (GA4)

| Escenario | Gasto al cierre | Ventas | Supuesto |
|---|---|---|---|
| Sin tocar nada | $10.240.308 | 181 | Se mantiene el ritmo de los últimos 7 días en gasto y ventas |
| Presupuesto, CPA últimos 7 días | $8.000.000 | 149 | Se respeta el presupuesto y el CPA sigue como en los últimos 7 días ($68.700) |
| Presupuesto, CPA del mes | $8.000.000 | 156 | Se respeta el presupuesto y el CPA vuelve al promedio del mes ($51.267) |
| Presupuesto, CPA primeros 7 días | $8.000.000 | 158 | Se respeta el presupuesto y el CPA vuelve al de los primeros 7 días ($47.347) |

## Alertas (18)

### [Crítica] Datos: los datos no están al día

El último día con datos es el 20/11 y se esperaba hasta el 30/11 (10 días de atraso). Todo lo que sigue describe la situación a esa fecha, no la de hoy.

**Acción:** Revisar por qué no llegó el export de ayer antes de tomar decisiones con este mensaje.

_Archivo: todos_

### [Crítica] Pacing: gasto fuera de ritmo (hace más de 7 días)

Gastado $6.510.864 de $8.000.000 (81,4%) con el 66,7% del mes. Esperado a hoy: $5.333.333 (+22%). Al ritmo de los últimos 7 días ($372.944/día) el presupuesto se agota el 24/11, antes de Black Friday (27/11). Sin cambios, el mes cierra en $10.240.308 (+$2.240.308). Google: $3.624.914 de $4.400.000 (82,4%), +24% vs lo esperado; Meta: $2.885.950 de $3.600.000 (80,2%), +20% vs lo esperado.

**Acción:** Bajar a $148.914/día para cerrar en presupuesto. Para repartir ese saldo entre los días previos y Black Friday falta el año anterior: sin ese dato no se propone un reparto.

_Archivo: google_ads_diario.csv, meta_ads_diario.csv_

### [Crítica] PMax | Catálogo: más gasto desde el 09/11 sin más ventas en GA4 (hace más de 7 días)

Gasto diario $59.553 antes del 09/11 y $119.840 desde entonces (+101%): la campaña gastó $723.444 más que a su nivel previo en 12 días. A nivel de Google (GA4 no separa campañas) el gasto subió $657.927 y las ventas GA4 pasaron de 3,62 a 3,50 por día (-1,5 ventas), sin ventas adicionales en GA4. Dentro de Google: PMax | Catálogo pasó de 1,62 a 2,33 ventas por día (+8,5 ventas; dato de la plataforma, que cuadra con GA4), a $85.111 por venta adicional; en el mismo período Search | Marca perdió 10,5.

**Acción:** Volver PMax | Catálogo a su nivel previo (~$59.553/día) salvo que GA4 muestre retorno. Revisar si le está quitando ventas a Search | Marca.

_Archivo: google_ads_diario.csv, ga4_compras_por_fuente.csv_

### [Crítica] Meta reporta más ventas que GA4 (hace más de 7 días)

Últimos 7 días: 26 en plataforma vs 13 en GA4 (2,00x). Primeros 7 días: 1,00x. Desde el 12/11, la plataforma reporta más que GA4 todos los días. El exceso se concentra en Advantage+ | Shopping: reporta 36 compras desde el 12/11 y GA4 respalda al menos 15 (las 26 ventas GA4 de Meta menos las compras de las demás campañas). Todas sus cifras diarias desde esa fecha son pares y, contando la mitad (18), Meta vuelve a cuadrar con GA4: el patrón es el de una compra registrada dos veces. El 12/11 la plataforma reportó más compras (14) que las que GA4 registró ese día en TODO el sitio, sumando todas las fuentes (11). La comparación de un día puntual es indicativa (las plataformas fechan la compra el día del clic o la visualización); la prueba es la diferencia acumulada.

**Acción:** Decidir presupuesto con GA4, no con la plataforma. Revisar ventana de atribución, conversiones por visualización y si se cuentan clientes que ya compraban. En Advantage+ | Shopping, revisar primero si el evento de compra se registra dos veces (píxel y API de conversiones sin deduplicar, o evento duplicado).

_Archivo: meta_ads_diario.csv, ga4_compras_por_fuente.csv_

### [Alta] Advantage+ | Shopping: su gasto extra sí vendió, pero Prospección | Broad cayó y Meta no vende más en GA4 (hace más de 7 días)

Gasto diario $39.911 antes del 12/11 y $89.451 desde entonces (+124%): la campaña gastó $445.862 más que a su nivel previo en 9 días. A nivel de Meta (GA4 no separa campañas) el gasto subió $461.174 y las ventas GA4 pasaron de 2,73 a 2,89 por día (+1,5 ventas), costo por venta adicional $317.057. Dentro de Meta: Advantage+ | Shopping pasó de 0,64 a 1,67 ventas por día (+9,3 ventas; cota inferior: GA4 respalda al menos 15 de las 36 compras que reporta la campaña), a $48.083 por venta adicional; en el mismo período Prospección | Broad perdió 8,7.

**Acción:** No recortar Advantage+ | Shopping por el total de la plataforma: con la cota de GA4, su venta adicional cuesta $48.083. Revisar Prospección | Broad y financiar Advantage+ | Shopping con ese presupuesto, sin subir el total de Meta.

_Archivo: meta_ads_diario.csv, ga4_compras_por_fuente.csv_

### [Alta] Advantage+ | Shopping reporta más ventas que todo Meta en GA4 (día 6)

Ocurre en 6 días (campaña vs GA4 de toda la plataforma): 12/11 (12 vs 8), 14/11 (2 vs 1), 15/11 (8 vs 4), 16/11 (4 vs 1), 18/11 (2 vs 1), 20/11 (4 vs 3).

**Acción:** No usar las compras de esta campaña para decidir presupuesto hasta cuadrar la atribución.

_Archivo: meta_ads_diario.csv, ga4_compras_por_fuente.csv_

### [Alta] Costo por venta (GA4) sobre el objetivo (día 3)

Últimos 7 días: $68.700 por venta vs $53.333 objetivo (+29%). Mes: $51.267. Primeros 7 días: $47.347.

**Acción:** Mover presupuesto desde lo que no vende en GA4 hacia marca y retargeting.

_Archivo: ga4_compras_por_fuente.csv_

### [Alta] Proyección de ventas al cierre (GA4) (hace más de 7 días)

Van 127 ventas pagadas (esperado a hoy 100, objetivo 150). Sin tocar nada: ~181 ventas gastando $10.240.308. Respetando presupuesto: entre ~149 y ~158 (con el CPA de los últimos 7 días: ~149). Faltan 23 ventas con $1.489.136: el costo por venta no puede superar $64.745.

**Acción:** Usar el rango respetando presupuesto como compromiso; no proyectar efecto de eventos sin datos del año anterior.

_Archivo: ga4_compras_por_fuente.csv_

### [Alta] Search | Genéricas: costo por venta muy sobre el objetivo (hace más de 7 días)

Últimos 7 días: $521.245 gastados, 3 conversiones, $173.748 por venta (3,3x el objetivo). La plataforma cuadra con GA4, el dato es confiable.

**Acción:** Bajar su presupuesto y revisar los términos de búsqueda que gastan sin vender.

_Archivo: google_ads_diario.csv_

### [Alta] Prospección | Broad: costo por venta muy sobre el objetivo (nueva hoy)

Últimos 7 días: $494.797 gastados, 2 conversiones, $247.398 por venta (4,6x el objetivo). Ojo: dato de plataforma, que en esta plataforma no cuadra con GA4.

**Acción:** Bajar su presupuesto hasta renovar creatividades o audiencia.

_Archivo: meta_ads_diario.csv_

### [Alta] Prospección | Broad: audiencia saturada y anuncios desgastados (día 6)

Frecuencia 1,70 el 01/11 y 4,17 el 20/11; alcance diario 7.818 a 3.133; CTR 1,14% a 0,58%; CPM $5.174 a $5.195.

**Acción:** Renovar creatividades y ampliar o cambiar la audiencia; bajar presupuesto hasta que el CTR se recupere.

_Archivo: meta_ads_diario.csv_

### [Alta] Search | Genéricas: términos que gastan sin vender

4 términos sin conversiones suman $970.068 (66% del gasto de la campaña en el período): "shampoo" $587.920; "shampoo barato" $220.470; "shampoo para perros" $88.188; "como hacer shampoo casero" $73.490.

**Acción:** Agregar como negativas; dejar solo términos con intención de compra en concordancia exacta o de frase.

_Archivo: google_terminos_busqueda.csv_

### [Alta] PMax se está quedando con las búsquedas de la marca

25 de 41 conversiones de PMax (61%) y 2.510 de 3.555 clics de búsqueda vienen de categorías de marca. Search de marca: impresiones diarias 722 (primeros 7 días) a 284 (últimos 7), -61%; conversiones 12 a 4.

**Acción:** Excluir la marca en PMax (lista de exclusión de marca) y devolver presupuesto a Search de marca.

_Archivo: google_pmax_terminos_insights.csv, google_ads_diario.csv_

### [Media] Datos: un reporte no cuadra con el diario

Search | Genéricas: impresiones: términos 156.154 vs diario 134.470 (+16,1%); clics: términos 4.515 vs diario 4.278 (+5,5%). Un reporte de términos no puede superar el total de la campaña.

**Acción:** Revisar el export antes de usar esas cifras; las conclusiones se apoyan solo en lo que cuadra.

_Archivo: google_terminos_busqueda.csv_

### [Media] Search | Marca bajó su gasto desde el 12/11 (hace más de 7 días)

Gasto diario $15.869 antes del 12/11 y $7.339 desde entonces (-54%).

**Acción:** Si no fue una decisión, revisar presupuesto, pujas, anuncios rechazados o si otra campaña le está quitando impresiones.

_Archivo: google_ads_diario.csv_

### [Media] Ticket promedio real distinto al del plan (hace más de 7 días)

GA4 (medios pagados): $30.570 vs $35.000 del plan (-13%). Con 150 ventas se llegaría a $4.585.539 y no a $5.250.000. ROAS GA4: 0,60.

**Acción:** Informar al cliente; revisar si conviene empujar packs o productos de mayor valor.

_Archivo: ga4_compras_por_fuente.csv_

### [Media] Baja la tasa de conversión de todo el sitio (nueva hoy)

Tasa de conversión del sitio: 0,395% (7 días previos) a 0,256% (últimos 7), -35%. Fuentes sin pauta: 0,123% a 0,074%, con sesiones estables (1.735 y 1.741 por día). Muestra chica (9 compras sin pauta en 7 días): es una señal, no una prueba. Faltan 7 días para Black Friday: es consistente con clientes esperando el evento, pero es una hipótesis. Se confirma o se descarta con la misma semana del año anterior.

**Acción:** No empujar gasto de captación en días de baja demanda; guardar presupuesto para el evento y alimentar audiencias de retargeting.

_Archivo: ga4_compras_por_fuente.csv_

### [Media] Falta el año anterior para estimar Black Friday (hace más de 7 días)

Black Friday: del 27/11 al 30/11 (Cámara de Comercio de Santiago: de las 00:00 del viernes 27/11 a las 23:59 del lunes 30/11, sin adelanto oficial). El mismo evento del año anterior fue del 28/11/2025 al 01/12/2025: otras fechas de calendario, mismos días de la semana. Sin esos datos no se sabe cuánto suben las ventas de esta tienda en el evento, qué día parte el alza (si hay adelanto) ni si la baja de los días previos se repite cada año. Por eso no se proyecta el efecto del evento ni se propone un reparto del saldo entre los días previos y el evento.

**Acción:** Exportar de GA4 las compras por día y fuente del 07/11/2025 al 03/12/2025 y guardarlas como ga4_compras_por_fuente_anio_anterior.csv. Con ese archivo el sistema calcula el alza, el día en que parte y el reparto del saldo. Confirmar con el cliente si la tienda tendrá oferta y desde qué día.

_Archivo: ga4_compras_por_fuente_anio_anterior.csv_
