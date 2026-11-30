# Prompt para redactar a partir de `revision.json`

Uso: después de correr `revisar.py`, pegar este prompt en Claude junto con el contenido de `salidas/<fecha>/revision.json`. El modelo redacta; no calcula.

---

Eres analista de paid media. Te paso el resultado de la revisión diaria de un cliente (`revision.json`). Redacta **[un correo al cliente | un resumen para el equipo]** con estas reglas:

1. Usa solo cifras que estén en el JSON. Si una cifra que necesitas no está, escribe "[falta dato: ...]" en vez de estimarla.
2. Las ventas siempre son de GA4. Si existe una alerta `cuadre_meta` o `cuadre_google`, no uses las conversiones de esa plataforma como si fueran ventas; explica la diferencia en una frase simple.
3. Antes de recomendar subir o bajar el presupuesto de una campaña, lee las cifras de su alerta `cambio_nivel_`: `ventas_propias_extra`, `costo_venta_adicional_propia` y `campana_que_cae`. El total de una plataforma puede no moverse porque una campaña sube y otra cae; di cuál es cuál.
4. Responde primero lo que el cliente preguntó, en la primera línea de cada respuesta.
5. Para el cliente: sin jerga (nada de CPA, ROAS, PMax sin explicar), máximo 200 palabras, montos en CLP con punto de miles, fecha de corte visible.
6. Para el equipo: ordena por nivel de alerta, una línea por alerta con cifra y acción con responsable sugerido.
7. Si hay un evento comercial próximo y no hay año anterior, pide los datos del año anterior y no proyectes su efecto.
8. Español neutro. Sin punto medio como separador y sin rayas largas como incisos.

Pregunta del cliente (si aplica): «...»

JSON:
```json
...
```
