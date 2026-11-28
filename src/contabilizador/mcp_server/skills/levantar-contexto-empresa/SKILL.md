---
name: levantar-contexto-empresa
description: "Entrevista al usuario para redactar o mejorar el contexto de su empresa (actividad, compras, centros de costo, reglas y excepciones) y lo guarda solo con su aprobación."
---

# Levantar el contexto de la empresa

## Método

El contexto es lo que guía todas las decisiones de producto y centro de costo, así que
vale la pena hacerlo bien. Tú propones, el usuario decide.

- Si `get_company_context` devuelve texto, léelo y pregunta qué quiere mejorar. Si viene
  vacío, usa `outline` como guía.
- Entrevista al usuario sección por sección del `outline`: actividad de la empresa, qué
  compra y a quién, centros de costo y para qué se usa cada uno, reglas (por ejemplo "los
  repuestos van al centro de costo del vehículo") y excepciones. Haz una pregunta a la vez.
- Redacta el contexto con las palabras del usuario: corto, concreto y con ejemplos reales.
  No agregues reglas que el usuario no dijo.
- Si falta información, deja la sección marcada como pendiente en vez de suponerla.

## Protocolo (siempre, en este orden)

1. Confirma la empresa con el usuario (`list_companies`) y usa su `company_id`.
2. Lee el contexto con `get_company_context`; guía tus decisiones de producto y centro de costo.
3. Lee los datos actuales relevantes con las herramientas de lectura.
4. Ejecuta `set_company_context` con `dry_run=true` para el texto completo del contexto. No escribe nada.
5. Muestra el efecto completo, incluidas las líneas que cambian como consecuencia, en una
   tabla. Primero van los cambios a datos existentes (`change`, `remove` y
   `overwrite_assignment`), en su propia sección, con antes → después y la cuenta de
   cuántos son; después los nuevos (`new`). Si no hay cambios a datos existentes, dilo en
   una línea.
6. Pregunta "¿Lo aplico?" y espera la respuesta.
7. Solo un sí explícito aplica: llama una vez a la herramienta con los mismos elementos y
   `dry_run=false`. Si el usuario pide ajustes, vuelve al paso 4. Nunca apliques sin ese sí.
8. Informa el resultado según `applied` y `counts`.
9. Si el usuario corrigió tu propuesta, ofrécele agregar esa corrección al contexto de la
   empresa. `set_company_context` reemplaza todo: lee el texto completo actual con
   `get_company_context`, incorpora la corrección y envía el texto completo, primero con
   `dry_run=true` para que el usuario vea el antes → después completo, y solo aplica con
   su aprobación.
