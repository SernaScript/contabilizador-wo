# MCP server with skills for AI-assisted configuration — design

Date: 2026-11-27 · Branch: `feat/mcp` · Status: draft for approval

## Intent

Contabilizador WO turns DIAN purchase XML into the World Office import workbook. Before a
batch can be exported, someone has to configure each new supplier (allowed products and
default), keep the catalog (products, cost centers) up to date, and assign a product and a
cost center to every invoice line. That work is repetitive and depends on knowing the
company: what it does, what it usually buys, and how it uses its cost centers.

The goal is to let an AI assistant (Claude Desktop or Claude Code) do that configuration
through an MCP server bundled with the app. The server publishes **skills** (the official
MCP Skills extension) that teach the assistant *how* to do each job. A per-company
**context** text tells it *what is right for this company*. The human stays in control: the
assistant always proposes first and applies only after the user says yes.

Success looks like this: the user imports a month of invoices, opens Claude, says "configura
los proveedores nuevos y asigna las facturas pendientes", reviews one proposal table per
step, answers "sí", and finds everything ready to export when they go back to the app.

## Goals

- A local MCP server (stdio) that exposes the existing use cases for suppliers, products,
  cost centers and invoice line mapping. It can read, create and update. It cannot delete.
- Skills served through the official extension `io.modelcontextprotocol/skills` (SEP-2640,
  Final). They describe the method for each workflow, including the rule "propose, wait for
  the user's approval, then apply".
- A per-company free-text **AI context** (with a suggested outline), editable in the app and
  readable and updatable (with approval) by the assistant.
- An **Asistente IA** screen in the app. It connects the server to Claude Desktop and/or
  Claude Code, and verifies the connection without spending tokens.
- Invoice lines whose mapping came from the assistant carry an **"IA" mark** in the app
  until the user edits them by hand, and the export preview counts them.

## Non-goals

- No chat inside the app and no Claude API key. The user's own Claude client is the host.
- No HTTP/remote transport, and no claude.ai web connector.
- No delete operations exposed to the assistant.
- No export, batch voiding or invoice import through MCP. Those stay in the app.
- No structured rule engine for the company context (rejected, see Approaches).

## Anti-goals (failure even if it technically works)

- The assistant writes data the user did not approve.
- An AI mistake reaches the World Office workbook unnoticed.
- Connecting the server breaks the user's existing Claude Desktop configuration (other MCP
  servers, preferences).
- The app shows stale data after the assistant changed something, and the user acts on it.

## Constraints

- Desktop app, macOS and Windows, Python 3.12, PySide6, SQLite in the per-user data dir
  (`platformdirs`; `CONTABILIZADOR_DATA_DIR` overrides it). Run with `uv run contabilizador`.
  An installer is planned but does not exist yet.
- Hexagonal layout per module (`domain` / `application` / `infrastructure`). The composition
  root currently lives in `src/contabilizador/ui/composition.py`, inside the Qt package.
- `build_services(db_path)` runs migrations and wires every use case. Use cases already
  exist for everything the assistant needs (`ConfigureSupplier`, `SaveProduct`,
  `SaveCostCenter`, `ListPendingDocuments`, `AssignLineMapping(remember=...)`, …).
- The app and the MCP server will write to the same SQLite file at the same time.
- Skills client support is still beta. Per the ext-skills implementations list, Claude and
  Claude Code are beta hosts. A client might not load skills at all.
- MCP elicitation (server-forced confirmation) works in Claude Code but not in Claude
  Desktop, where hangs have been reported. It cannot be the approval mechanism.

## Approaches considered

### How the assistant connects

1. **Local stdio server launched by Claude Desktop / Claude Code (chosen).** No API cost,
   data never leaves the machine, and the user keeps the Claude subscription they already
   have.
2. Streamable HTTP on localhost with a token. Works with any client, but adds a port, auth
   and firewall concerns for no benefit when the database is local.
3. An in-app agent on the Claude API. Full control, but pay-per-use and a chat UI to build,
   and the MCP server becomes incidental.

### What the assistant may change

The user chose **both** master data (suppliers, products, cost centers; create/update) **and**
invoice line mapping (product + cost center per line). There are no deletes. Approval
happens in the conversation, as the skills instruct, not in an in-app approval inbox.

**Changing existing data (user decision, builder check).** The existing use cases replace
rather than add: `ConfigureSupplier` replaces the whole allowed-product list, `SaveProduct`
and `SaveCostCenter` overwrite by code (and a cost center is exported by name, so a rename
changes the workbook), and assigning a line overwrites an earlier assignment. Two rules were
considered:

1. Add only. Changes to existing data only when the user asks for them explicitly. Manual
   assignments are never touched unless the user names those lines.
2. **Everything allowed with approval (chosen).** The assistant may replace product lists,
   rename products and cost centers, and overwrite existing line assignments, as long as the
   proposal shows each of those changes as before → after and the user approves it.

The accepted cost of option 2 is that a quick "sí" over a long table can overwrite the user's
own work. The dry-run classification and the proposal layout below (§3, §4) keep those
changes visible.

### Marking what the assistant changed (user decision, builder check)

1. **"IA" mark on invoice lines (chosen).** Lines whose mapping came from the assistant
   show an "IA" pill in Facturas. The export preview shows a non-blocking notice "N líneas
   asignadas por la IA". A manual edit in the app clears the mark. This is a second safety
   net before the workbook, made necessary by the overwrite decision above.
2. No mark: the approval in the chat is the only control. Less to build.
3. Mark plus mandatory review before export. Safest, but it adds a step every month and
   works against the success criterion "everything ready to export".

### Company context format

1. **Free text with a suggested outline (chosen).** The model reads prose well, and any
   criterion fits without schema changes.
2. Structured fields (CIIU, sector) plus a "description contains X → product Y" rule table.
   More predictable, but every new kind of criterion means a model and UI change.

### Server implementation

1. **FastMCP 4.2.6 on the official `mcp` 2.3 SDK (chosen).** Verified in the published
   wheel `fastmcp-slim` 4.2.6: `fastmcp.skills.provider.SkillsDirectoryProvider` serves a
   folder of `SKILL.md` skills per the extension, with manifests and digests. Its client has
   `list_skills()`, which the Verify button reuses. Cost: skills support is beta, plus one
   dependency.
2. Official `mcp` only, implementing `skills/list` / `skills/get` by hand. The SDK has the
   extension merged but not released, so this means more custom code that can drift from
   the spec.
3. Skills as plain resources/prompts. Works in every client today, but it is not the
   extension the user asked for: no discovery, no integrity checks.

## Design (decided)

### 1. Composition root out of the UI

Move `ui/composition.py` to `src/contabilizador/composition.py`, unchanged in behavior, so
the MCP server can build `Services` without importing Qt. The UI imports it from the new
location. The MCP server reuses `build_services(db_path)` as is.

### 2. Company AI context

- `Company` gains `ai_context: str = ""`. A new Alembic migration (0003) adds
  `ai_context TEXT NOT NULL DEFAULT ''` to the companies table. The same migration adds the
  origin columns of §8.
- A new use case `SetCompanyContext(company_id, text)` writes it. `UpdateCompany` keeps its
  current signature, so the existing company form is not affected.
- The **Empresa** page gets a "Contexto para la IA" section: a multi-line editor whose
  placeholder is the suggested outline, plus its own save action.
- Suggested outline (Spanish, shown as placeholder and returned by the MCP tool when the
  context is empty):
  - Actividad de la empresa
  - Qué compra habitualmente y a quién
  - Cómo usa los centros de costo
  - Reglas para elegir producto (ejemplos reales)
  - Excepciones y casos especiales

### 3. MCP server

Package `src/contabilizador/mcp_server/`, entry `python -m contabilizador.mcp_server` and
a `contabilizador-mcp` script in `pyproject.toml`. It is not named `mcp`, to avoid
confusion with the SDK package.

- Built with FastMCP. It resolves the DB path exactly like the app (`default_database_path()`
  honoring `CONTABILIZADOR_DATA_DIR`) and calls `build_services`.
- **Server `instructions`** (sent at initialize, used by clients as system context) repeat the
  core rules, so a client that does not load skills still gets them: confirm the company
  first, read its context, never write without an explicit yes to a shown proposal, never
  invent catalog codes.
- **On the first tool call** (`tools/call`) of each process, the server records the client
  name/version (`clientInfo`) and a UTC timestamp in `mcp_status.json` in the data dir.
  That file is what lets the app show a real "last connection" (see §5). Listings and
  health checks (`claude mcp get`) never record one, and neither does the app's own
  verification, which connects as `contabilizador-wo-verify` (ruling R17).

**Read tools** (`readOnlyHint: true`):

| Tool | Returns |
| - | - |
| `list_companies` | id, name |
| `get_company_context` | the AI context text, or the outline when empty |
| `list_products` / `list_cost_centers` | code, name |
| `list_supplier_configs` | nit, name, allowed product codes, default |
| `list_unconfigured_suppliers` | nit, name, and sample line descriptions from their pending documents |
| `list_pending_lines` | pending documents' lines with id, supplier, description, amounts and the current effective mapping (assigned > memory > supplier default), filterable by supplier and paginated |

**Write tools** (`readOnlyHint: false`, `destructiveHint: true`). The MCP spec defines
`destructiveHint: false` as "only additive updates". Since these tools may overwrite
existing data (see Approaches), they declare `true`. They take batches, so one approved
proposal is one call and one client permission prompt:

| Tool | Use case |
| - | - |
| `save_products(items)` | `SaveProduct` per item |
| `save_cost_centers(items)` | `SaveCostCenter` per item |
| `configure_suppliers(items)` | `ConfigureSupplier` per item |
| `assign_lines(items)` | `AssignLineMapping(..., remember=True)`. An approved AI choice counts as a manual choice and feeds the suggestion memory |
| `set_company_context(text)` | `SetCompanyContext` |

- Every tool takes `company_id`. Each write tool validates the whole batch first (domain
  errors, unknown product/cost center codes, line ids outside the company), and then writes
  it in one unit of work. If anything fails, nothing is written, and the error names the
  failing items.
- **Dry run (builder-check call).** Every write tool takes `dry_run: bool`. With
  `dry_run=true` it validates and returns the full effect without writing, including the
  knock-on changes the user would otherwise never see:
  - `assign_lines` with `remember=True` re-maps every unassigned pending line with the same
    memory key (supplier NIT plus normalized description).
  - `configure_suppliers` changes the default product of that supplier's unassigned lines.
  - Renaming a cost center changes the exported text of every line that uses it.

  The effect is returned as a before → after list per affected record and line. The skills
  require a dry run before every proposal, and the proposal shown to the user is built from
  its result, so the approval covers everything that will change.
- **Change kinds in the dry run (my call, follows the overwrite decision).** Every entry in
  the effect carries a kind: `new` (record or assignment that did not exist), `change`
  (an existing value replaced, e.g. a rename or a different product), `remove` (a product
  dropped from a supplier's allowed list) or `overwrite_assignment` (a line that already
  had an assignment gets a different one). The response also returns counts per kind, so
  the skill can lead with them.
- Write tool descriptions restate: "Only call after the user explicitly approved this exact
  proposal in the conversation."
- Tool names and parameters are English identifiers, matching the codebase. Descriptions
  and error messages are in Spanish.

### 4. Skills

Shipped inside the package at `src/contabilizador/mcp_server/skills/` (package data) and
served with `SkillsDirectoryProvider`. They are written in neutral Spanish. Each `SKILL.md`
has `name` (lowercase, hyphens, equal to its folder) and `description` frontmatter.

| Skill | Method it teaches |
| - | - |
| `levantar-contexto-empresa` | Interview the user section by section using the outline, draft the context, show it, save only on approval |
| `configurar-proveedores` | For each unconfigured supplier: read its sample lines and the company context, pick allowed products and a default from the existing catalog, present a table, apply on approval |
| `cargar-catalogo` | Propose missing products / cost centers when the catalog lacks something a supplier needs, never inventing World Office codes without the user supplying or confirming them |
| `asignar-lineas-facturas` | Review pending lines per supplier, propose product + cost center with a one-line reason each, flag low-confidence lines instead of guessing, apply on approval |

Common protocol, stated in every skill:

1. Confirm the company.
2. Read the context.
3. Read the current data.
4. Run the write tool with `dry_run=true`.
5. Present its full effect (including knock-on lines) as a table. Changes to existing data
   (`change`, `remove`, `overwrite_assignment`) come first, in their own section with
   before → after and a count, before the new items. When there are none, say so in one
   line.
6. Ask "¿Lo aplico?" and wait.
7. Only an explicit yes applies, through one batch call with the same items.
8. Report the result.
9. When the user corrected the proposal, offer to add the correction to the company
   context (again with approval).

### 5. Asistente IA page

A new sidebar entry, following the existing container/presentational pages and the
background task runner (`ui/tasks.py`). Texts go in a new `shared/strings/assistant.py`.

```
Asistente IA
┌──────────────────────────────────────────────────────┐
│ Claude Desktop   Configurado · última conexión hoy 9:40   [Quitar]   │
│ Claude Code      No configurado                           [Conectar] │
├──────────────────────────────────────────────────────┤
│ [Verificar conexión]                                  │
│  ✓ El servidor arranca                                │
│  ✓ Responde al protocolo MCP                          │
│  ✓ 12 herramientas · 4 skills publicadas              │
│  ✓ Base de datos accesible                            │
└──────────────────────────────────────────────────────┘
```

- **Server command** used everywhere: `sys.executable -m contabilizador.mcp_server`, with
  env `CONTABILIZADOR_DATA_DIR` set to the app's current data dir, so the server always
  opens the same database as the app.
- **Claude Desktop — Conectar / Quitar.** Read `claude_desktop_config.json` at the
  platform path. Back it up next to itself before the first write. Add or remove only
  `mcpServers["contabilizador-wo"]`, and preserve every other key. If the file is not valid
  JSON, stop and tell the user, without overwriting. After a change, tell the user to
  restart Claude Desktop.
- **Claude Code — Conectar / Quitar.** Run `claude mcp add --scope user contabilizador-wo …`
  / `claude mcp remove --scope user contabilizador-wo`. When `claude` is not on PATH, the
  row is disabled with a short hint.
- **Status per client.** "Configurado" / "No configurado" comes from the client's config. For
  Claude Desktop the stored entry (command, args, env) must also match the app's launch
  spec; otherwise the row shows "Desactualizado: vuelve a conectar" with Conectar enabled,
  which rewrites the entry under the same backup and atomic rules (ruling R18). Claude Code
  keeps the exists-check. The launch spec passes the data dir as an absolute path. The
  "última conexión" timestamp comes from `mcp_status.json` (§3) and proves the client
  actually launched the server.
- **Verificar conexión.** Spawn the server with the same command and env through FastMCP's
  stdio client, in the background with a timeout. Check, in order: the process starts,
  initialize succeeds, tools listed (count), skills listed through the extension (count),
  and `list_companies` answers (DB reachable). Each check is shown as pass/fail with its
  error. No model call, no tokens.

### 6. Shared database and fresh data

- Engine connect listener adds `PRAGMA busy_timeout=5000` next to the existing
  `foreign_keys=ON`, so a write that finds the file locked by the other process waits
  instead of failing. WAL is deliberately **not** enabled (builder-check call): it does not
  work on network shares, and `CONTABILIZADOR_DATA_DIR` / portable installs can point there.
  Write volume (one approved batch at a time) is low enough for the default rollback
  journal.
- The app reloads the current page when the user comes back from another application
  (`QGuiApplication.applicationStateChanged` to `ApplicationActive`; closing one of the
  app's own dialogs does not count), and each page reloads when shown. An open export sheet
  previews again at that moment and never exports by itself (ruling R16). This way the data
  reflects what the assistant changed while the user was in Claude.

### 7. Dependencies

Add `fastmcp>=4.2.6,<5` (it pulls `mcp>=2.3,<3`, requires Python ≥3.11).

### 8. "IA" mark on invoice lines

The export uses each line's effective mapping (assigned > memory > supplier default,
`exports/infrastructure/invoice_candidate_source.py`). So a line can reach the workbook
through any of the three, and the mark has to follow whichever one produced the mapping.

- **Rule (my call).** A line shows "IA" when its effective mapping comes from a record the
  assistant wrote: its own assignment, the memory entry it matched, or the default product
  of a supplier configuration the assistant set. This covers the knock-on lines from
  memory re-mapping and supplier defaults, which also reach the workbook.
- **Storage.** Migration 0003 adds an origin column (`user` / `assistant`, default `user`,
  so existing rows stay unmarked) to `invoice_lines` (assignment), `line_mapping_memory` and
  the supplier configuration table.
- **Writes.** `AssignLineMapping`, the memory `remember`, and `ConfigureSupplier` take a
  keyword `origin` that defaults to `user`, so every existing UI call keeps its behavior.
  The MCP write tools pass `assistant`. A later write from the app that sets or changes the
  product (even to the same value) stamps `user`, which clears the mark. A cost-center-only
  edit keeps `assistant` when the effective product came from an assistant record (ruling
  R15, final review): filling a missing cost center is not correcting the assistant's product,
  and those lines must stay marked until they reach the workbook. Clearing an assignment
  clears its origin. Known gap (ruling R19): renaming a cost center does not mark the lines
  that use it; the dry run lists every affected line as `change` before approval.
- **Read.** `MappingSuggestion` carries whether its source record was written by the
  assistant, so the Facturas screen and the export candidates read the same answer.
- **UI.** Facturas line rows show an "IA" pill next to the mapping. The export preview
  shows "N líneas asignadas por la IA" as an informational notice. It never blocks the
  export.

## Testing approach

- MCP tools: FastMCP's in-memory client against a server built on a temp database
  (`CONTABILIZADOR_DATA_DIR` in a `mktemp -d`). Assert outputs, persisted rows and
  all-or-nothing batches through the public tool interface.
- Skills: `list_skills()` returns the four skills with valid frontmatter, and every file is
  in the manifest.
- Claude Desktop config writer: temp config files covering missing file, existing other
  servers preserved, invalid JSON refused, remove leaves the rest intact, backup created.
- Claude Code connector: the `claude` subprocess is behind a port, tested with a fake.
- Page: pytest-qt tests for states (configured / not configured / verifying / check failed).
- "IA" mark: a line assigned through the MCP tool is marked, a line suggested from an
  assistant-written memory entry or supplier default is marked, a product edit in the app
  clears it while a cost-center-only edit keeps it, and existing rows stay unmarked after the
  migration. The export preview count
  matches the marked lines and does not block.
- Existing suite stays green after moving the composition root.

## Risk notes for implementation

- New dependency and a new console script (high-risk item 5: dependencies/delivery). This
  gets independent verification when implemented.
- Writing another application's config file (Claude Desktop): backup + preserve-keys +
  refuse-invalid-JSON are mandatory.
- Migration 0003 alters existing tables holding user data (high-risk item 1). It only adds
  columns with defaults. Test upgrade from a database at 0002 with data in it.

## Left to the builder

- Exact Claude Desktop config path on Windows, including the MSIX/Store install variant.
  Verify on a real machine.
- Exact `claude mcp add` flag syntax for env vars in the installed Claude Code version.
- Pagination size for `list_pending_lines`, and a maximum batch size per write tool, so
  proposals stay reviewable.
- Wording of the skills and of the server instructions, within the protocol above.
- Whether `assign_lines` also gets a document-level variant reusing `AssignDocumentMapping`.
- How the frozen installer will provide `sys.executable -m …` (revisit when the installer
  exists).
