# Asistente IA: manual de configuración con Claude Desktop y Claude Code

Este manual explica cómo conectar Claude a Contabilizador WO, cómo comprobar que la conexión funciona, cómo preparar el contexto de tu empresa y cómo revisar lo que el asistente propone y aplica.

Versión 1.0 · Noviembre de 2026

## Contenido

1. [Qué es el Asistente IA](#1-qué-es-el-asistente-ia)
2. [Antes de empezar](#2-antes-de-empezar)
3. [Abrir la pantalla Asistente IA](#3-abrir-la-pantalla-asistente-ia)
4. [Conectar Claude Desktop](#4-conectar-claude-desktop)
5. [Conectar Claude Code](#5-conectar-claude-code)
6. [Verificar la conexión](#6-verificar-la-conexión)
7. [Escribir el contexto de tu empresa](#7-escribir-el-contexto-de-tu-empresa)
8. [Trabajar con Claude: propuesta y aprobación](#8-trabajar-con-claude-propuesta-y-aprobación)
9. [La marca «IA» en Facturas y en la exportación](#9-la-marca-ia-en-facturas-y-en-la-exportación)
10. [Solución de problemas](#10-solución-de-problemas)
11. [Privacidad y buenas prácticas](#11-privacidad-y-buenas-prácticas)
12. [Anexo. Herramientas del servidor](#anexo-herramientas-del-servidor)

## 1. Qué es el Asistente IA

El Asistente IA permite que Claude te ayude a configurar Contabilizador WO: crear productos y centros de costo, configurar proveedores y asignar producto y centro de costo a las líneas de las facturas pendientes.

La conexión usa un servidor MCP (Model Context Protocol) incluido en la aplicación. El servidor corre en tu propio equipo y usa la misma base de datos que la app. Claude lo inicia cuando lo necesita, así que no tienes que dejar nada abierto ni instalar nada adicional.

- **Claude propone, tú decides.** Antes de escribir, Claude muestra una simulación con cada cambio (antes → después) y espera tu aprobación explícita.
- **Todo o nada.** Un lote aprobado se aplica completo o no se aplica.
- **El contexto de tu empresa guía las decisiones.** Claude lee lo que escribes en **Empresa › Contexto para la IA** para elegir productos y centros de costo.
- **Trazabilidad.** Las líneas asignadas por la IA llevan la marca **IA** en Facturas y la exportación te avisa cuántas hay.

## 2. Antes de empezar

- Contabilizador WO instalado, con al menos una empresa creada.
- Una cuenta de Claude.
- Al menos uno de estos clientes: **Claude Desktop** (macOS o Windows) o **Claude Code** (el comando `claude` instalado en tu equipo).

> [!IMPORTANT]
> Si instalas Claude Code mientras Contabilizador WO está abierto, cierra la aplicación y vuelve a abrirla para que detecte el comando `claude`.

## 3. Abrir la pantalla Asistente IA

En la barra lateral, haz clic en **Asistente IA** (atajo **⌘6** en macOS, **Ctrl+6** en Windows). La pantalla tiene tres partes:

- Una tarjeta por cliente (**Claude Desktop** y **Claude Code**) con su estado y el botón **Conectar** o **Quitar**.
- El botón **Verificar conexión**, que prueba el servidor sin gastar tokens.
- La línea de **Última conexión**, que muestra qué cliente usó el servidor por última vez.

![Pantalla Asistente IA antes de conectar cualquier cliente](images/asistente-ia/01-asistente-inicial.png)

*Figura 1. Pantalla Asistente IA antes de conectar cualquier cliente.*

| Estado de la tarjeta | Qué significa |
| --- | --- |
| No configurado | Ese cliente todavía no sabe cómo iniciar el servidor. |
| Configurado | El cliente ya tiene la entrada `contabilizador-wo` y puede usar el servidor. |
| Desactualizado: vuelve a conectar | La entrada de Claude Desktop apunta a otra instalación (la app se movió o se reinstaló). Haz clic en **Conectar** otra vez. |

## 4. Conectar Claude Desktop

1. En la tarjeta **Claude Desktop**, haz clic en **Conectar**.
2. La tarjeta cambia a **Configurado** y aparece el aviso «Listo. Reinicia Claude Desktop para que tome el cambio.».
3. Cierra Claude Desktop por completo (en macOS, menú **Claude › Salir** o **⌘Q**; en Windows, ciérralo también desde la bandeja del sistema) y vuelve a abrirlo.
4. Abre una conversación nueva y revisa el menú de herramientas o conectores: debe aparecer **contabilizador-wo**.

![Claude Desktop conectado: la tarjeta muestra Configurado y el botón Quitar](images/asistente-ia/02-desktop-conectado.png)

*Figura 2. Claude Desktop conectado: la tarjeta muestra Configurado y el botón Quitar.*

> [!NOTE]
> **Qué hace la app con tu configuración de Claude Desktop**
>
> - Agrega una entrada llamada `contabilizador-wo` al archivo `claude_desktop_config.json` y no toca los demás servidores que tengas.
> - Antes del primer cambio guarda una copia del archivo original, en la misma carpeta, con el nombre `claude_desktop_config.json.contabilizador-backup`.
> - Si el archivo no es JSON válido, no lo modifica y muestra «No pudimos leer la configuración de Claude Desktop».

Ubicación del archivo de configuración:

| Sistema | Ruta |
| --- | --- |
| macOS | `~/Library/Application Support/Claude/claude_desktop_config.json` |
| Windows (instalador clásico) | `%APPDATA%\Claude\claude_desktop_config.json` |
| Windows (Microsoft Store) | `%LOCALAPPDATA%\Packages\Claude_…\LocalCache\Roaming\Claude\claude_desktop_config.json` |

En Windows, si el archivo ya existe en alguna de las dos ubicaciones, la app usa esa.

Para desconectar Claude Desktop, haz clic en **Quitar** y reinicia Claude Desktop.

## 5. Conectar Claude Code

1. Comprueba que Claude Code esté instalado: en una terminal, ejecuta `claude --version`.
2. En la tarjeta **Claude Code**, haz clic en **Conectar**. La app ejecuta por ti el registro del servidor con alcance de usuario, así queda disponible en todos tus proyectos.
3. Aparece el aviso «Listo. Claude Code ya puede usar el servidor.» y la tarjeta muestra **Configurado**.
4. Abre una sesión nueva de Claude Code (las sesiones que ya estaban abiertas no ven el servidor nuevo) y escribe `/mcp` para confirmar que **contabilizador-wo** aparece conectado.

El comando que la app ejecuta es equivalente a este (no necesitas escribirlo):

```sh
claude mcp add --scope user contabilizador-wo \
  -e CONTABILIZADOR_DATA_DIR=<carpeta de datos> \
  -- <python> -m contabilizador.mcp_server
```

![Claude Desktop y Claude Code conectados](images/asistente-ia/03-code-conectado.png)

*Figura 3. Claude Desktop y Claude Code conectados.*

Si la tarjeta dice «No encontramos el comando claude. Instala Claude Code y vuelve a abrir esta página.», instala Claude Code y reinicia Contabilizador WO. Para desconectar, haz clic en **Quitar**.

## 6. Verificar la conexión

Haz clic en **Verificar conexión**. La app inicia el servidor igual que lo haría Claude y muestra cinco comprobaciones. No llama a ningún modelo, así que no consume tokens.

![Verificación completa: las cinco comprobaciones en verde](images/asistente-ia/04-verificacion.png)

*Figura 4. Verificación completa: las cinco comprobaciones en verde.*

| Comprobación | Qué confirma | Si falla |
| --- | --- | --- |
| El servidor arranca | La app pudo iniciar el servidor con el mismo comando que usa Claude. | Haz clic en **Conectar** otra vez. Si moviste o reinstalaste la app, la configuración apuntaba a la ubicación anterior. |
| Responde al protocolo MCP | El servidor contesta como un servidor MCP válido. | Cierra y vuelve a abrir la app e intenta de nuevo. |
| Herramientas publicadas | Cuántas herramientas ofrece: 12 (7 de lectura y 5 de escritura). | Reinstala la app: la instalación puede estar incompleta. |
| Skills publicadas | Cuántas skills (guías de trabajo para Claude) ofrece: 4. | Igual que el caso anterior. |
| Base de datos accesible | El servidor abrió la misma base de datos que la app y cuenta las empresas. | Espera a que la app termine lo que esté guardando y verifica de nuevo. |

Si una comprobación falla, las siguientes aparecen como «No se ejecutó».

### Última conexión

Debajo de la verificación aparece **Última conexión**: el nombre y la versión del cliente, y la hora de su primera llamada a una herramienta. Sirve para confirmar que Claude de verdad está usando el servidor. **Verificar conexión** no cuenta como conexión. Mientras ningún cliente lo haya usado, verás «Ningún cliente se ha conectado todavía.».

![Verificación y última conexión registrada por Claude Code](images/asistente-ia/05-ultima-conexion.png)

*Figura 5. Verificación y última conexión registrada por Claude Code.*

## 7. Escribir el contexto de tu empresa

Claude usa este texto para decidir productos y centros de costo. Cuanto más concreto sea, mejores serán sus propuestas.

1. Ve a **Empresa** (atajo **⌘5** en macOS, **Ctrl+5** en Windows).
2. Baja hasta la sección **Contexto para la IA**.
3. Completa la guía que trae el campo. Puedes cambiarla o agregar secciones.
4. Haz clic en **Guardar contexto**. Verás el aviso «Contexto guardado».

![Contexto para la IA en la pantalla Empresa, ya guardado](images/asistente-ia/06-contexto-empresa.png)

*Figura 6. Contexto para la IA en la pantalla Empresa, ya guardado.*

| Sección de la guía | Qué escribir | Ejemplo |
| --- | --- | --- |
| Actividad de la empresa | A qué se dedica la empresa. | Desarrollo de software a la medida para clientes corporativos. |
| Qué compra habitualmente y a quién | Compras frecuentes y sus proveedores. | Papelería y tóner a Papelería La Estrella. |
| Cómo usa los centros de costo | Qué va a cada centro de costo. | CC-TI para equipos y licencias; CC-ADM para cafetería y gastos generales. |
| Reglas para elegir producto (ejemplos reales) | Descripciones reales de facturas y el producto correcto. | «TONER HP 105A» va a P-TONER, no a papelería. |
| Excepciones y casos especiales | Lo que no sigue la regla general. | Si una línea no encaja con ninguna regla, márcala como dudosa. |

> [!TIP]
> - El límite es de 20.000 caracteres.
> - Si no sabes por dónde empezar, pídele a Claude «Ayúdame a redactar el contexto de mi empresa». Te hará preguntas y te mostrará el texto propuesto; solo se guarda si lo apruebas.
> - Cuando corrijas una propuesta, Claude te ofrecerá agregar esa corrección al contexto para que no se repita.

## 8. Trabajar con Claude: propuesta y aprobación

### 8.1 Qué le puedes pedir

El servidor incluye cuatro skills: guías que le dicen a Claude cómo hacer cada tarea en esta app. Normalmente basta con pedir la tarea con tus palabras.

| Skill | Para qué sirve | Ejemplo de pedido |
| --- | --- | --- |
| `configurar-proveedores` | Configura proveedores nuevos o existentes: productos permitidos y producto por defecto, según el contexto de la empresa. | «Configura los proveedores nuevos.» |
| `cargar-catalogo` | Propone productos y centros de costo que faltan en el catálogo, sin inventar códigos de World Office. | «Revisa qué productos faltan en el catálogo.» |
| `asignar-lineas-facturas` | Asigna producto y centro de costo a las líneas pendientes y marca las dudosas. | «Asigna producto y centro de costo a las líneas pendientes.» |
| `levantar-contexto-empresa` | Te entrevista para redactar o mejorar el contexto de la empresa. | «Ayúdame a redactar el contexto de mi empresa.» |

El soporte de skills en los clientes de Claude todavía está en beta. Si tu cliente no las carga, el servidor igual le entrega a Claude las reglas básicas: confirmar la empresa, leer su contexto, no inventar códigos y no escribir sin tu aprobación.

### 8.2 Cómo se aprueba un cambio

1. Claude confirma contigo la empresa y lee su contexto y los datos actuales.
2. Hace una **simulación**: la herramienta calcula el efecto sin escribir nada.
3. Te muestra una tabla con cada cambio. Primero los cambios a datos existentes, con antes → después; después lo nuevo.
4. Te pregunta «¿Lo aplico?» y espera tu respuesta.
5. Solo un **sí** explícito aplica la propuesta. Si pides ajustes («sí, menos la 3»), Claude vuelve a simular y te muestra la nueva propuesta.
6. Al terminar, Claude te informa qué se aplicó. Si algo fue distinto de lo simulado, te lo dice.

Ejemplo real de una simulación de asignación de líneas, tal como la calcula el servidor:

| Línea | Antes | Después |
| --- | --- | --- |
| FEV-1003 · PORTATIL 14 PULGADAS | producto P-PAPEL, centro de costo CC-TI (Tecnología) | producto P-EQUIPO, centro de costo CC-TI (Tecnología) |
| FEV-1003 · CAFE MOLIDO 500G | producto P-PAPEL, centro de costo CC-TI (Tecnología) | producto P-ALIM, centro de costo CC-ADM (Administración) |
| FEV-1010 · TONER HP 105A | producto P-PAPEL, centro de costo CC-OPE (Operaciones) | producto P-TONER, centro de costo CC-OPE (Operaciones) |

Tipos de cambio que puede mostrar una propuesta:

- **Nuevo**: algo que no existía (un producto, un centro de costo, la configuración de un proveedor).
- **Cambio**: modifica un dato existente, por ejemplo el nombre de un producto o el producto por defecto de un proveedor.
- **Quita**: elimina algo existente, por ejemplo un producto permitido de un proveedor.
- **Reemplaza una asignación**: cambia el producto o centro de costo que una línea ya tenía, como en el ejemplo.

> [!WARNING]
> **Cambios en cadena.** Un cambio puede afectar líneas que no mencionaste: por ejemplo, cambiar el producto por defecto de un proveedor cambia todas sus líneas que lo usaban. La simulación las lista todas, así que revísala completa antes de aprobar.

Los cambios aplicados aparecen en Contabilizador WO cuando vuelves a la aplicación: la app recarga los datos al activarse.

## 9. La marca «IA» en Facturas y en la exportación

En **Facturas**, una línea cuyo producto eligió el asistente (directamente, por la memoria de líneas o como producto por defecto de un proveedor que configuró) muestra la marca **IA** junto al producto. Al pasar el mouse sobre la marca verás: «Asignado por la IA. Si lo cambias a mano, la marca desaparece.».

![Líneas con la marca IA en Facturas](images/asistente-ia/07-facturas-ia.png)

*Figura 7. Líneas con la marca IA en Facturas.*

- Si eliges el producto tú mismo (aunque sea el mismo), la marca desaparece.
- Si solo cambias el centro de costo, la marca se mantiene, porque el producto sigue siendo el que eligió la IA.

Antes de exportar, la ventana **Exportar a World Office** indica cuántas líneas asignó la IA. El aviso es informativo: no bloquea la exportación, pero es un buen momento para revisarlas.

![La exportación avisa cuántas líneas asignó la IA](images/asistente-ia/08-exportar-ia.png)

*Figura 8. La exportación avisa cuántas líneas asignó la IA.*

## 10. Solución de problemas

| Lo que ves | Causa probable | Qué hacer |
| --- | --- | --- |
| Desactualizado: vuelve a conectar | Moviste, actualizaste o reinstalaste la app y Claude Desktop apunta a la ubicación anterior. | Haz clic en **Conectar** y reinicia Claude Desktop. Si usas Claude Code, haz clic en **Quitar** y luego en **Conectar**. |
| No encontramos el comando claude… | Claude Code no está instalado o no está en el `PATH`. | Instala Claude Code y reinicia Contabilizador WO. |
| No pudimos leer la configuración de Claude Desktop | `claude_desktop_config.json` no es JSON válido. | Corrige el archivo o restaura la copia `.contabilizador-backup` y vuelve a conectar. La app no lo modificó. |
| Claude Code no aceptó el cambio | El comando `claude` devolvió un error; el detalle aparece en el mensaje. | Revisa el detalle, corrige y vuelve a hacer clic en **Conectar**. |
| Claude no muestra las herramientas | Claude Desktop no se reinició, o la sesión de Claude Code ya estaba abierta. | Cierra Claude por completo y ábrelo de nuevo. Luego usa **Verificar conexión**. |
| «La base de datos está ocupada por la aplicación…» | La app estaba guardando al mismo tiempo que Claude. | No se aplicó ningún cambio. Pídele a Claude que lo intente de nuevo en unos segundos. |
| La app no muestra un cambio que Claude dice haber aplicado | La pantalla todavía no se recargó. | Cambia a otra aplicación y vuelve, o cambia de pantalla. |

## 11. Privacidad y buenas prácticas

- El servidor corre en tu equipo y lee la base de datos local. Lo que Claude consulta con las herramientas pasa a la conversación con Claude, igual que cualquier texto que le escribas.
- Revisa siempre la tabla de la simulación antes de responder «sí». Un sí aprueba solo la propuesta que acabas de ver, no las siguientes.
- Usa la marca **IA** en Facturas para revisar lo asignado antes de exportar.
- Mantén el contexto de la empresa al día: cuando cambie la forma de usar los centros de costo o aparezcan proveedores nuevos, actualízalo.
- Cada vez que muevas, actualices o reinstales la app, abre **Asistente IA**: en Claude Desktop haz clic en **Conectar** si ves «Desactualizado»; en Claude Code haz clic en **Quitar** y luego en **Conectar** (Claude Code sigue mostrando «Configurado» aunque apunte a la instalación anterior). Termina con **Verificar conexión**.

## Anexo. Herramientas del servidor

Claude usa estas herramientas; no necesitas llamarlas tú. Las de escritura siempre se ejecutan primero en modo simulación.

| Herramienta | Tipo | Qué hace |
| --- | --- | --- |
| `list_companies` | Lectura | Lista las empresas. |
| `get_company_context` | Lectura | Lee el contexto para la IA de una empresa. |
| `list_products` | Lectura | Lista los productos del catálogo. |
| `list_cost_centers` | Lectura | Lista los centros de costo. |
| `list_supplier_configs` | Lectura | Lista los proveedores configurados. |
| `list_unconfigured_suppliers` | Lectura | Lista los proveedores con facturas que aún no están configurados. |
| `list_pending_lines` | Lectura | Lista las líneas de facturas pendientes con su asignación actual. |
| `save_products` | Escritura | Crea o modifica productos. |
| `save_cost_centers` | Escritura | Crea o modifica centros de costo. |
| `configure_suppliers` | Escritura | Configura productos permitidos y producto por defecto de proveedores. |
| `assign_lines` | Escritura | Asigna producto y centro de costo a líneas de facturas. |
| `set_company_context` | Escritura | Reemplaza el contexto para la IA de la empresa. |
