# Revisión diaria de pauta (Google Ads + Meta Ads vs GA4)

Sistema que revisa todos los días los exports de Google Ads, Meta Ads y GA4 de un cliente, detecta lo que se sale de rango y avisa por Slack. Fue construido para el caso Raíz Capilar (noviembre 2026), pero nada del caso está fijo en el código: todo lo específico del cliente vive en `config/<cliente>.yaml`.

**División del trabajo:** las cifras y las reglas están en código (deterministas y con tests). La IA se usa para redactar a partir del resultado, nunca para calcular. Así, cada número de un mensaje se puede rastrear hasta una fila de un CSV.

## Uso rápido

```bash
pip install -r requirements.txt
python revisar.py --config config/raiz_capilar.yaml --hoy 2026-11-21     # revisión del día (el caso transcurre el 21/11)
python revisar.py --config config/raiz_capilar.yaml --hasta 2026-11-09   # cómo se habría visto la revisión ese día
python demo_fallas.py columna                                            # inyecta una falla en una copia de los datos y muestra la respuesta
pytest -q                                                                # 53 tests: cifras recalculadas y escenarios inyectados
```

`--hoy` es la fecha en que se corre la revisión; si se omite, usa la fecha del sistema y avisa cuando los datos no llegan hasta ayer (con los datos del caso, que terminan el 20/11, eso es justamente lo que pasa si se corre sin `--hoy`).

## Qué hace cada pieza

| Pieza | Función | Qué pasa si falla |
|---|---|---|
| Google Ads, Meta Ads | Fuente de gasto, clics y conversiones por campaña. Explican qué pasa dentro de cada plataforma | Archivo o columna faltante: la revisión no corre y avisa por Slack con el motivo |
| GA4 | Fuente oficial de ventas. Todo lo que dice una plataforma se cuadra contra GA4 antes de creerlo | Igual; además se vigila que GA4 siga midiendo (UTM, evento de compra, fuentes) |
| `config/<cliente>.yaml` | Presupuesto, objetivo, fuentes pagadas, eventos, umbrales y cambios planificados | Vive en git: cada cambio queda con autor y fecha |
| `revisar.py` + `revision/` | Motor: controles de datos, métricas, reglas y salidas | Los tests corren antes de cada envío; si un cálculo cambió, no se envía ninguna cifra |
| GitHub Actions | Ejecuta la revisión todos los días a las 09:00 y guarda el historial | Si el flujo falla por cualquier motivo, un paso de respaldo avisa por Slack |
| Slack | Notificación diaria (siempre llega, también cuando no hay alertas) | Si Slack no responde, la ejecución queda marcada como fallida en GitHub |
| `reporte.html`, `revision.md` | Visualización: indicadores, gráficos, tablas y todas las alertas | Se generan en cada corrida y quedan guardados por fecha |
| Claude (`skill/`) | Redacta correos y resúmenes a partir de `revision.json` y responde preguntas | No calcula: si una cifra no está en el JSON, la pide |

## Dónde se ve y dónde se avisa

**Se avisa en Slack**, todos los días, por webhook (`SLACK_WEBHOOK_URL`). El mensaje trae el resumen, qué es nuevo y qué se resolvió desde la revisión anterior, las alertas críticas con cifras y acción, y el resto en una línea cada una, con su antigüedad ("nueva hoy", "día 3"). Hay tres mensajes posibles y ninguno es el silencio:

1. Revisión con alertas.
2. Revisión sin alertas ("Sin alertas hoy. La revisión corrió completa").
3. "La revisión diaria NO se pudo completar", con el motivo y qué hacer.

**Se ve en tres lugares**, todos generados en `salidas/<fecha de corte>/`:

| Archivo | Para qué |
|---|---|
| `reporte.html` | Reporte visual autocontenido: indicadores, gasto acumulado contra el plan, ventas según cada plataforma contra GA4 (con detalle al pasar el cursor) y todas las alertas. Se abre en cualquier navegador |
| `revision.md` | El mismo contenido en texto. GitHub lo muestra en la página de cada ejecución y en el historial del repositorio |
| `revision.json` | Métricas y alertas completas, para otro sistema o para Claude |
| `slack.json`, `slack.txt`, `slack_preview.html` | El mensaje de Slack en formato Block Kit, en texto y en vista previa |

El mensaje de Slack enlaza al reporte de la ejecución (`REPORTE_URL`). El historial queda en el repositorio: una carpeta por día.

## Qué pasa si algo cambia

| Cambio | Qué hace el sistema |
|---|---|
| Llega un día nuevo de datos | Se revisa completo. Cada alerta dice si es nueva hoy o hace cuántos días está activa, y se listan las resueltas |
| Sube o baja el gasto de una campaña | Aviso el mismo día (salto). Desde el tercer día mide qué pasó con las ventas de GA4, en dos niveles: el total de la plataforma y, dentro de ella, campaña por campaña (qué ganó la que subió y qué perdieron las demás). Si la campaña sí vendió y el total no subió porque otra cayó, lo dice y no recomienda recortarla |
| El cambio fue planificado | Se anota en `cambios_registrados` de la configuración (campaña, fecha, nota). Aparece como "cambio registrado" y no como alerta. Lo que no está anotado, se alerta |
| Se pausa o desaparece una campaña | "No registra gasto desde..." o "deja de aparecer" |
| Aparece una campaña nueva o renombrada | "Campaña o fuente nueva", sin confundirla con días faltantes |
| Aparece una fuente de pago nueva en GA4 (por ejemplo `instagram / paid`) | Aviso: sus compras no se están contando como ventas pagadas |
| La fuente configurada ya no existe en GA4 (UTM cambiada) | Crítica: las ventas de esa plataforma se estarían contando como 0 |
| Se rompen las UTM | Crítica: caen las sesiones de GA4 por clic |
| Se cae el evento de compra | Crítica: GA4 sin compras en todo el sitio por 2 días |
| Una plataforma empieza a contar de más | Crítica o alta: cuadre contra GA4. Nombra la campaña donde se concentra el exceso, cuántas de sus compras respalda GA4 como mínimo y si el patrón es el de una compra contada dos veces |
| Se acerca o empieza un evento comercial | Dice las fechas oficiales y las del mismo evento del año anterior. Con el GA4 del año anterior calcula cuánto subieron las ventas, qué día partió el alza (adelanto), qué pasó la semana previa y cómo repartir el saldo; sin ese archivo dice qué hay que exportar y no propone ningún reparto. Desde 5 días antes vigila este año: avisa si el evento ya se nota en el sitio (también si es antes del primer día) o si empezó y la conversión no sube |
| El export no llega, llega atrasado o llega a medias | "Los datos no están al día", "un archivo llega atrasado", "faltan días" |
| El export cambia de formato | Fechas dd/mm/aaaa: se convierten y se avisa. Columna o archivo faltante: no corre y avisa por Slack |
| Filas repetidas en el export | Las idénticas se eliminan y se avisa. Las que chocan con valores distintos son críticas |
| Cambia el presupuesto o el objetivo | Se edita la configuración; queda en el historial de git. Presupuesto sobrepasado o subejecución tienen su propia alerta |
| Cambia el código | Los tests corren antes de cada envío; si fallan, no sale ninguna cifra y llega el aviso de respaldo |

Cada fila tiene un test en `tests/test_fallas_inyectadas.py` que inyecta la falla en una copia de los datos y exige la alerta (salvo la última, que es una propiedad del flujo programado).

## Qué no puede ver (límites)

El sistema ve lo que está en los exports. No ve, y por lo tanto no ataja:

- Problemas del sitio que no dejan huella en GA4 el mismo día (quiebre de stock, precio mal cargado, página lenta). Los nota indirectamente si cae la conversión.
- Calidad de los anuncios, rechazos de políticas o cambios de la competencia, salvo por su efecto en gasto, clics o ventas.
- Cambios de configuración dentro de las cuentas (ventana de atribución, exclusiones). Ve el efecto, no la causa: por eso las alertas piden revisar el historial de cambios.
- Las ventas exactas por campaña en GA4, porque el export de GA4 llega por fuente y no por campaña. Cuando la plataforma cuadra con GA4 usa sus conversiones por campaña; cuando no cuadra, entrega una cota inferior (ventas GA4 de la plataforma menos lo que reportan las demás campañas). Con `utm_campaign` en los anuncios y un export de GA4 por campaña, la cota deja de ser necesaria.
- Los reportes sin fecha (términos de búsqueda, insights de PMax) no se pueden ubicar en el tiempo; con una fecha de corte pasada se omiten.
- El efecto de un evento comercial sin datos del año anterior: lo pide en vez de estimarlo. Tampoco sabe si la tienda tendrá oferta ni desde cuándo: eso lo confirma el cliente.
- Cada configuración cubre un período (un mes). Al cambiar de mes se copia la configuración con el nuevo presupuesto.

## Automatización

`.github/workflows/revision_diaria.yml`: instala, corre los tests, ejecuta la revisión con la fecha de Chile, avisa por Slack, muestra el reporte en la página de la ejecución, guarda el historial y, si algo falla en cualquier paso, envía un aviso de respaldo. La carga diaria de los exports a `datos/<cliente>/` se conecta con la fuente que use la agencia (API de Google Ads, Meta, GA4 o BigQuery); este repositorio no se conecta a cuentas reales. También se puede llamar desde n8n u otro orquestador.

Códigos de salida de `revisar.py`: 0 sin alertas críticas, 1 con alertas críticas, 2 la revisión no pudo correr.

## Uso con Claude

`skill/SKILL.md` le indica a Claude cómo correr la revisión, leer el JSON y responder preguntas del cliente sin inventar cifras. `skill/prompt_narrativa.md` convierte el JSON en un correo al cliente o un resumen para el equipo.

## Estructura

```
revisar.py                  CLI, historial de alertas y aviso si no puede correr
demo_fallas.py              demostración: columna, fuente, duplicados, pausa, utm, compras, atraso
revision/datos.py           carga y controles de calidad de datos
revision/analisis.py        métricas y reglas
revision/salidas.py         JSON, Markdown y Slack
revision/reporte.py         reporte visual en HTML
config/raiz_capilar.yaml    todo lo específico del cliente, umbrales y cambios registrados
datos/raiz_capilar/         exports del caso (01 al 20/11/2026)
tests/                      cifras recalculadas por otro camino y fallas inyectadas
skill/                      skill y prompt para Claude
caso_raiz_capilar/          análisis del caso, auditoría independiente y cifras de los documentos
salidas/2026-11-20/         ejemplo de salida con los datos del caso
```
