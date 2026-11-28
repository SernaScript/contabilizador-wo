---
name: cargar-catalogo
description: "Propone productos y centros de costo que faltan en el catálogo, sin inventar códigos de World Office, y los guarda solo con aprobación."
---

# Cargar catálogo de productos y centros de costo

## Método

- Compara lo que necesitan los proveedores y las líneas pendientes con `list_products` y
  `list_cost_centers`, y con el contexto de la empresa. Propón solo lo que falta.
- Nunca inventes códigos de World Office. El código lo da o lo confirma el usuario; si no
  lo tiene, pídeselo y no avances con ese elemento.
- Si propones renombrar un producto o centro de costo existente (mismo código, otro
  nombre), es un cambio: el nombre del centro de costo es lo que se exporta, así que
  renombrarlo cambia las líneas que lo usan. Muéstralo con su antes → después.
- Usa `save_products` para productos y `save_cost_centers` para centros de costo, cada uno
  con su propia propuesta y aprobación.

## Protocolo (siempre, en este orden)

1. Confirma la empresa con el usuario (`list_companies`) y usa su `company_id`.
2. Lee el contexto con `get_company_context`; guía tus decisiones de producto y centro de costo.
3. Lee los datos actuales relevantes con las herramientas de lectura.
4. Ejecuta `save_products` y `save_cost_centers` con `dry_run=true` para los productos o centros de costo (`items` con `code` y `name`). No escribe nada.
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
