"""Texts the assistant reads: server instructions, tool descriptions and tool errors.

Neutral Spanish (tú); tool and parameter names stay as English identifiers.
"""

INSTRUCTIONS = (
    "Ayudas a configurar Contabilizador WO: proveedores, productos, centros de costo y el "
    "producto y centro de costo de cada línea de las facturas de compra pendientes.\n"
    "1. Confirma primero con el usuario en qué empresa vas a trabajar (list_companies).\n"
    "2. Lee el contexto de esa empresa con get_company_context antes de proponer cambios.\n"
    "3. Si tu cliente admite skills, carga la skill que corresponda a la tarea.\n"
    "4. Antes de usar una herramienta de escritura, ejecútala con dry_run=true, muestra al "
    "usuario el efecto completo y espera un sí explícito. "
    "Nunca escribas datos sin un sí explícito del usuario a una propuesta que le mostraste.\n"
    "5. Usa solo los códigos que devuelven list_products y list_cost_centers. "
    "Nunca inventes códigos de producto ni de centro de costo.\n"
)

COMPANY_NOT_FOUND = "La empresa {company_id} no existe."

LIST_COMPANIES = (
    "Lista las empresas de Contabilizador WO (id y nombre). Úsala para confirmar con el "
    "usuario en qué empresa vas a trabajar."
)
GET_COMPANY_CONTEXT = (
    "Devuelve el contexto que el usuario escribió sobre la empresa (text) y la guía de "
    "secciones sugerida (outline). Si text está vacío, propón completarlo siguiendo outline."
)
LIST_PRODUCTS = (
    "Lista los productos de World Office de la empresa (código y nombre). Son los únicos "
    "códigos de producto válidos."
)
LIST_COST_CENTERS = (
    "Lista los centros de costo de la empresa (código y nombre). Son los únicos códigos de "
    "centro de costo válidos."
)
LIST_SUPPLIER_CONFIGS = (
    "Lista los proveedores configurados en la empresa: NIT, nombre, productos permitidos y "
    "producto por defecto."
)
LIST_UNCONFIGURED_SUPPLIERS = (
    "Lista los proveedores de documentos pendientes que aún no están configurados, con hasta "
    "5 descripciones de línea de ejemplo. Sus documentos no se pueden exportar hasta "
    "configurarlos."
)
LIST_PENDING_LINES = (
    "Lista las líneas de los documentos pendientes de exportar con su producto y centro de "
    "costo efectivos (asignado > memoria > producto por defecto del proveedor). line_total es "
    "el valor de la línea antes de IVA y tax_percent el IVA en porcentaje. source dice "
    "de dónde sale el mapeo y by_assistant si lo hizo el asistente. supplier_nit filtra por "
    "proveedor; only_unmapped deja solo las líneas sin producto o sin centro de costo. "
    "Paginada con offset y limit (máximo 200); total cuenta todas las líneas del filtro."
)
