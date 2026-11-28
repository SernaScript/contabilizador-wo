# MCP Server with Skills — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Bundle a local stdio MCP server with Contabilizador WO. An AI assistant (Claude Desktop / Claude Code) uses it to configure suppliers, catalog and invoice line mapping. Each change is proposed first and applied only after the user approves it. The server publishes MCP skills. A new in-app page connects the assistant and verifies the connection.

**Architecture:**
- The composition root moves out of `ui/` so a Qt-free process can build `Services`.
- A new `contabilizador.mcp_server` package (FastMCP adapter) exposes the existing use cases as batch tools. Each tool supports a dry run, and every write runs inside one unit of work.
- An origin column (`user` / `assistant`) travels with line assignments, mapping memory and supplier configs. The effective mapping uses it to tell Facturas and the export preview which lines came from the assistant.

**Tech Stack:** Python 3.12, FastMCP 4.2.6 (`mcp` 2.3), SQLAlchemy 2 + Alembic on SQLite, PySide6 + pytest-qt, uv.

**Spec:** `docs/superpowers/specs/2026-11-27-mcp-server-design.md` (approved 2026-11-28). Read it before any task; this plan argues from it.

## Global Constraints

- `requires-python = ">=3.12"` stays. New dependency, exactly: `fastmcp>=4.2.6,<5`.
- Server name in every client config: `contabilizador-wo`. Server command: `sys.executable -m contabilizador.mcp_server`, with env `CONTABILIZADOR_DATA_DIR` set to the app's data dir.
- Tool names and parameters are English identifiers. Tool descriptions, server instructions, tool error messages and skills are in **neutral Spanish** (tú, no voseo). App UI copy is Spanish, in the existing register (tú), and goes in `shared/strings/*.py` as module constants.
- Code identifiers are English. Comments follow the codebase: Spanish, short, explaining why.
- The MCP server process must never write to stdout except MCP protocol frames. Logs go to stderr, and the banner is off.
- No delete operations, export, batch voiding or invoice import are exposed through MCP.
- Every write tool takes `company_id` and `dry_run: bool`. Each validates the whole batch before writing anything, then writes inside one unit of work. A batch is all or nothing.
- Commits are Conventional Commits with **no AI attribution trailers** (user rule). Every task ends green on `uv run pytest`, `uv run ruff check`, `uv run ruff format --check` and `uv run pyright`.
- Tests that need a database use a temp dir (`tmp_path`). They never touch the real data dir. Tests that spawn the server set `CONTABILIZADOR_DATA_DIR` to a temp dir.

## Review Focus

1. **Stray stdout output from the server process** (Alembic logging, FastMCP banner, a `print`) corrupts the stdio protocol. Expected: a freshly spawned server on an empty data dir completes the handshake. Pinned by `test_verification_passes_against_the_real_server` (Task 9).
2. **Duplicate items in one batch** (same product code twice, same line id twice, same NIT twice). Expected: the batch is rejected, the error names both item numbers, and nothing is written. Pinned by `test_duplicate_items_in_a_batch_are_rejected` (Task 7).
3. **Unknown `company_id`** passed to any tool. Expected: the Spanish tool error `La empresa 999 no existe.`, never a traceback or a generic error. Pinned by `test_unknown_company_is_a_spanish_tool_error` (Task 6) and `test_write_tools_reject_unknown_company` (Task 7).
4. **Claude Desktop config with a UTF-8 BOM, or with `mcpServers` that is not an object.** Expected: a BOM is accepted. A non-object `mcpServers` is refused without writing. Pinned by `test_connect_accepts_a_bom` and `test_connect_refuses_non_object_mcp_servers` (Task 9).
5. **Data dir path with spaces and accents** (e.g. a Windows user `José Pérez`). Expected: the config entry and CLI args round-trip it exactly, and the spawned server opens that database. Pinned by `test_paths_with_spaces_and_accents_round_trip` and by Task 9's real-server test, which runs in such a dir.

## Decisions this plan adds to the spec (builder calls)

- `origin` lives as a field on `LineMapping` and `SupplierConfig` (`field(compare=False)`). The spec put a keyword on `remember`; this keeps the ports unchanged, and equality ignores origin. Use cases still take a keyword `origin` and stamp it.
- `Services` gains `db_path: Path` and `unit_of_work: SqlAlchemyUnitOfWork`.
- The company, catalog and supplier repositories move to `read_session` / `write_session`, so they join the unit of work. Without this, batches cannot be all or nothing.
- "Última conexión" is one line on the page (client name + time), not one per row. The `clientInfo.name` that each host reports is unverified, so it cannot be matched to a row.
- Max 200 items per write batch (`MAX_BATCH_ITEMS`). `list_pending_lines` defaults to `limit=100`, max 200.

---

### Task 1: Composition root outside the UI package

**Files:**
- Move: `src/contabilizador/ui/composition.py` → `src/contabilizador/composition.py` (`git mv`)
- Modify: every importer of `contabilizador.ui.composition`: 10 in `src/`, 18 in `tests/` (list with `rg -l "contabilizador.ui.composition" src tests`)
- Move: `tests/ui/test_composition.py` → `tests/test_composition.py`

**Interfaces:**
- Produces: `contabilizador.composition.Services` (same fields, plus `db_path: Path` as the first field after `engine`) and `contabilizador.composition.build_services(db_path: Path) -> Services`. There is no re-export shim at the old path.

- [ ] **Step 1: Write the failing tests** in `tests/test_composition.py`

```python
def test_composition_does_not_import_qt():
    out = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, contabilizador.composition; print('PySide6' in sys.modules)",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert out == "False"


def test_build_services_exposes_db_path(tmp_path):
    services = build_services(tmp_path / "app.db")
    try:
        assert services.db_path == tmp_path / "app.db"
    finally:
        services.close()
```

- [ ] **Step 2: Run** `uv run pytest tests/test_composition.py -v`. Expected: FAIL with `ModuleNotFoundError: contabilizador.composition`.
- [ ] **Step 3: Move the module, add `db_path`, update the importers.** Use `git mv`, then `sd 'contabilizador\.ui\.composition' 'contabilizador.composition'` over the importer list. Set `db_path=db_path` in `build_services`.
- [ ] **Step 4: Run** `uv run pytest`. Expected: whole suite PASS.
- [ ] **Step 5: Commit** `refactor: move the composition root out of the ui package`

---

### Task 2: One unit of work across modules, and a busy timeout

**Files:**
- Modify: `src/contabilizador/shared/db.py:33-44` (add `PRAGMA busy_timeout=5000` in the connect listener next to `foreign_keys=ON`; rename the listener to `_configure_connection`)
- Modify: `src/contabilizador/companies/infrastructure/repository.py`, `src/contabilizador/catalog/infrastructure/repository.py`, `src/contabilizador/suppliers/infrastructure/repository.py`. Every method uses `read_session(self._session_factory)` / `write_session(self._session_factory)` instead of opening a session and calling `commit()`.
- Modify: `src/contabilizador/composition.py` (expose the `unit_of_work` it already builds)
- Test: `tests/shared/test_unit_of_work_spans_modules.py`

**Interfaces:**
- Consumes: `build_services` (Task 1).
- Produces: `Services.unit_of_work: SqlAlchemyUnitOfWork`. Inside `services.unit_of_work.transaction()`, writes from companies, catalog, suppliers and invoices are atomic, and reads see the pending writes.

- [ ] **Step 1: Write the failing tests**

```python
def test_rollback_discards_company_catalog_and_supplier_writes(services):
    cid = services.create_company.execute("ACME", "1").id
    with pytest.raises(RuntimeError):
        with services.unit_of_work.transaction():
            services.save_product.execute(cid, "P1", "Papel")
            services.configure_supplier.execute(cid, "900", "Prov", ["P1"], "P1")
            services.update_company.execute(cid, name="OTRA")
            raise RuntimeError("boom")
    assert services.list_products.execute(cid) == []
    assert services.list_supplier_configs.execute(cid) == []
    assert services.companies.get(cid).name == "ACME"


def test_reads_inside_a_transaction_see_its_writes(services):
    cid = services.create_company.execute("ACME", "1").id
    with services.unit_of_work.transaction():
        services.save_product.execute(cid, "P1", "Papel")
        assert [p.code for p in services.list_products.execute(cid)] == ["P1"]


def test_connections_wait_for_a_locked_database(services):
    with services.engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA busy_timeout").scalar() == 5000
```

(The `services(tmp_path)` fixture builds `build_services(tmp_path / "app.db")` and closes it afterwards.)

- [ ] **Step 2: Run** `uv run pytest tests/shared/test_unit_of_work_spans_modules.py -v`. Expected: FAIL. Products and configs are committed despite the rollback, and `busy_timeout` is 0.
- [ ] **Step 3: Implement.** Outside a unit of work, `write_session` falls back to `session_factory.begin()`, so the app keeps its behavior. In the supplier repo, `products.clear()` + `flush()` + re-add stays as it is, inside the joined session.
- [ ] **Step 4: Run** `uv run pytest`. Expected: whole suite PASS, including `tests/companies`, `tests/catalog`, `tests/suppliers`, and the catalog Excel import tests.
- [ ] **Step 5: Commit** `refactor(shared): let every repository join the unit of work`

Risk: item 4 (concurrency, two processes on one SQLite file) and item 3 (shared persistence helpers). This task gets the independent verifier.

---

### Task 3: Schema 0003 — company AI context and change origin

**Files:**
- Create: `src/contabilizador/shared/origin.py`
- Create: `src/contabilizador/shared/migrations/versions/0003_ai_context_and_origin.py`
- Modify: `companies/domain/company.py`, `companies/infrastructure/orm.py`, `companies/infrastructure/repository.py`
- Modify: `invoices/domain/mapping.py`, `invoices/infrastructure/orm.py`, `invoices/infrastructure/sqlalchemy_invoice_repository.py`, `invoices/infrastructure/sqlalchemy_mapping_memory_repository.py`
- Modify: `suppliers/domain/supplier_config.py`, `suppliers/infrastructure/orm.py`, `suppliers/infrastructure/repository.py`
- Test: `tests/shared/test_migrations.py`, `tests/invoices/domain/test_mapping.py` (create if missing), and the existing repository test files of the three modules

**Interfaces:**
- Produces:
  - `class ChangeOrigin(StrEnum): USER = "user"; ASSISTANT = "assistant"` in `contabilizador.shared.origin`
  - `Company.ai_context: str = ""` (last field)
  - `LineMapping.origin: ChangeOrigin = field(default=ChangeOrigin.USER, compare=False)`
  - `SupplierConfig.origin: ChangeOrigin = field(default=ChangeOrigin.USER, compare=False)`
  - Repositories persist and return these values: `assign_line` writes `mapping.origin` (or `user` when the mapping is `None`); `remember` writes `mapping.origin`; `get`/`get_many`/stored lines return mappings carrying their origin.
- Columns, all `NOT NULL` with server defaults, and the ORM declares the same `server_default`:
  - `companies.ai_context TEXT DEFAULT ''`
  - `invoice_lines.mapping_origin VARCHAR(20) DEFAULT 'user'`
  - `line_mapping_memory.origin VARCHAR(20) DEFAULT 'user'`
  - `supplier_configs.origin VARCHAR(20) DEFAULT 'user'`
- Migration: `revision = "0003_ai_context_and_origin"`, `down_revision = "0002_initial_schema"`. Use `op.batch_alter_table(...).add_column(...)`. `downgrade` drops the four columns.

- [ ] **Step 1: Write the failing tests**

```python
# tests/shared/test_migrations.py
def test_upgrade_from_0002_keeps_rows_and_fills_defaults(tmp_path):
    db = tmp_path / "old.db"
    command.upgrade(alembic_config(db), "0002_initial_schema")
    # insert with sqlite3 one company, one supplier_config (+1 supplier_products row),
    # one invoice with one invoice_lines row (product_code 'P1'), one line_mapping_memory row
    upgrade_to_head(db)
    rows = sqlite3.connect(db).execute(
        "select c.ai_context, s.origin, l.mapping_origin, m.origin, l.product_code "
        "from companies c, supplier_configs s, invoice_lines l, line_mapping_memory m").fetchall()
    assert rows == [("", "user", "user", "user", "P1")]

# tests/invoices/domain/test_mapping.py
def test_line_mapping_equality_ignores_origin():
    assert LineMapping("P1", "C1") == LineMapping("P1", "C1", origin=ChangeOrigin.ASSISTANT)

# repository round trips (one per module test file)
def test_remember_keeps_the_origin(...):   # memory.get(key).origin is ChangeOrigin.ASSISTANT
def test_assign_line_keeps_the_origin(...):  # stored line .assigned.origin is ASSISTANT; after assign_line(id, None) and a new user assignment, origin is USER
def test_save_keeps_the_origin(...):       # suppliers.get(cid, nit).origin is ASSISTANT
def test_save_keeps_the_ai_context(...):   # companies.get(cid).ai_context == "Compra papel"
```

- [ ] **Step 2: Run** `uv run pytest tests/shared/test_migrations.py tests/invoices tests/suppliers tests/companies -v`. Expected: the new tests FAIL (no revision 0003, no attribute `origin`).
- [ ] **Step 3: Implement** the enum, domain fields, ORM columns, repository mapping, and migration 0003.
- [ ] **Step 4: Run** `uv run pytest`. Expected: PASS, including `test_migrated_schema_matches_orm_metadata` and `test_upgrade_to_head_is_idempotent`.
- [ ] **Step 5: Commit** `feat(shared): persist company ai context and change origin`

Risk: item 1 (migration on tables holding user data). This task gets its own commit and the independent verifier.

---

### Task 4: Use cases stamp origin and save the company context

**Files:**
- Modify: `companies/application/use_cases.py` (add `SetCompanyContext`)
- Modify: `suppliers/application/use_cases.py` (`ConfigureSupplier.execute`)
- Modify: `invoices/application/assign_line_mapping.py`, `invoices/application/assign_document_mapping.py`
- Modify: `src/contabilizador/composition.py` (wire `set_company_context`)
- Modify: `src/contabilizador/shared/strings/companies.py` (add the outline)
- Test: `tests/companies/application/test_use_cases.py`, `tests/suppliers/application/test_use_cases.py`, `tests/invoices/application/test_assign_line_mapping.py`, `tests/invoices/application/test_assign_document_mapping.py`

**Interfaces:**
- Consumes: Task 3 fields.
- Produces:
  - `SetCompanyContext(companies: CompanyRepository).execute(self, company_id: int, text: str) -> Company`. Stores `text.strip()`. Raises `LookupError` when the company is missing, and `ValueError("ai context too long")` above `MAX_AI_CONTEXT_CHARS = 20_000`.
  - `Services.set_company_context: SetCompanyContext`
  - `ConfigureSupplier.execute(..., *, origin: ChangeOrigin = ChangeOrigin.USER) -> SupplierConfig`
  - `AssignLineMapping.execute(company_id, assignments, *, remember: bool = True, origin: ChangeOrigin = ChangeOrigin.USER) -> None`. Stamps `replace(mapping, origin=origin)` on both the line and the memory entry.
  - `AssignDocumentMapping.execute(...)` and `.execute_lines(...)` gain the same keyword `origin`, stamped on the merged mapping.
  - `strings.COMPANY_AI_CONTEXT_OUTLINE`, exactly:

```python
COMPANY_AI_CONTEXT_OUTLINE = (
    "Actividad de la empresa:\n\n"
    "Qué compra habitualmente y a quién:\n\n"
    "Cómo usa los centros de costo:\n\n"
    "Reglas para elegir producto (ejemplos reales):\n\n"
    "Excepciones y casos especiales:\n"
)
```

- [ ] **Step 1: Write the failing tests**

```python
def test_set_company_context_saves_text_and_keeps_other_fields(...):
    # after execute(cid, "  Compra papel  "): ai_context == "Compra papel", name/warehouse unchanged
def test_set_company_context_rejects_unknown_company(...):   # pytest.raises(LookupError)
def test_configure_supplier_records_the_origin(...):
    # execute(..., origin=ChangeOrigin.ASSISTANT) -> get().origin is ASSISTANT
    # a second execute(...) without origin -> USER
def test_assign_line_mapping_stamps_origin_on_line_and_memory(...):   # fakes: both ASSISTANT
def test_manual_assignment_resets_origin_to_user(...):               # assistant first, then default call -> USER
def test_assign_document_mapping_stamps_origin(...):
```

- [ ] **Step 2: Run** the four test files. Expected: FAIL (`unexpected keyword argument 'origin'`, `SetCompanyContext` undefined).
- [ ] **Step 3: Implement.** Existing callers keep passing positionals, so the UI is unchanged.
- [ ] **Step 4: Run** `uv run pytest`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: record who made each mapping and supplier change`

---

### Task 5: Effective mapping knows when the assistant produced it

**Files:**
- Modify: `invoices/domain/suggestion.py`, `invoices/application/suggestions.py:19-27`
- Modify: `exports/application/ports.py:63-76` (`ExportCandidate`), `exports/infrastructure/invoice_candidate_source.py`, `exports/application/preview_export.py`
- Test: `tests/invoices/domain/test_suggestion.py`, `tests/exports/infrastructure/test_invoice_candidate_source.py`, `tests/exports/application/test_preview_export.py`

**Interfaces:**
- Consumes: `LineMapping.origin`, `SupplierConfig.origin` (Task 3).
- Produces:
  - `MappingSuggestion.by_assistant: bool = False`
  - `suggest_mapping(*, assigned, remembered, supplier_default_product, supplier_default_origin: ChangeOrigin = ChangeOrigin.USER) -> MappingSuggestion`. Rule: `by_assistant` is true when any record that contributed to the mapping has origin `ASSISTANT`:
    - an assignment with a product contributes the assignment;
    - a cost-center-only assignment contributes the assignment plus whichever of memory or default supplied the product;
    - `MEMORY` contributes the memory entry;
    - `SUPPLIER_DEFAULT` contributes the supplier config;
    - `NONE` → false.
  - `suggest_for_line` passes `config.origin` when there is a config.
  - `ExportCandidate.assistant_line_count: int = 0`, filled by the candidate source.
  - `ExportPreview.assistant_lines: int = 0`, added as the last field (positional constructions keep working). It is the sum over candidates whose cufe is in `exportable_cufes`.

- [ ] **Step 1: Write the failing tests**

```python
def test_assistant_assignment_is_marked():
    s = suggest_mapping(
        assigned=LineMapping("P1", "C1", origin=ChangeOrigin.ASSISTANT),
        remembered=None,
        supplier_default_product=None,
    )
    assert s.source is MappingSource.ASSIGNED and s.by_assistant


def test_assistant_memory_is_marked(): ...  # source MEMORY, by_assistant True
def test_assistant_supplier_default_is_marked(): ...  # supplier_default_origin=ASSISTANT -> True
def test_cost_center_only_assignment_with_assistant_memory_is_marked(): ...
def test_user_records_are_not_marked(): ...  # every source with USER -> False
def test_candidate_counts_assistant_lines(): ...  # 2 of 3 lines -> assistant_line_count == 2
def test_preview_counts_assistant_lines_of_exportable_documents_only(): ...
```

- [ ] **Step 2: Run** the three test files. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `uv run pytest`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(invoices): flag effective mappings produced by the assistant`

---

### Task 6: MCP server package, read tools and connection heartbeat

**Files:**
- Modify: `pyproject.toml`. Run `uv add "fastmcp>=4.2.6,<5"`, and add `[project.scripts] contabilizador-mcp = "contabilizador.mcp_server.__main__:main"`.
- Create in `src/contabilizador/mcp_server/`:
  - `__init__.py` (docstring only, so importing `status` never pulls in FastMCP)
  - `__main__.py`
  - `server.py`
  - `texts.py`
  - `schemas.py`
  - `read_tools.py`
  - `errors.py`
  - `status.py` (stdlib only)
  - `heartbeat.py`
- Test: `tests/mcp_server/conftest.py`, `tests/mcp_server/support.py`, `tests/mcp_server/test_read_tools.py`, `tests/mcp_server/test_status.py`

**Interfaces:**
- Consumes: `Services` (Tasks 1-5), `strings.COMPANY_AI_CONTEXT_OUTLINE`, `MappingSuggestion.by_assistant`.
- Produces:
  - `server.SERVER_NAME = "contabilizador-wo"`; `build_server(services: Services, *, status_path: Path) -> FastMCP`. Uses `FastMCP(SERVER_NAME, instructions=texts.INSTRUCTIONS, mask_error_details=True, middleware=[HeartbeatMiddleware(status_path)])`.
  - `__main__.main() -> None`:
    1. Configure logging to stderr.
    2. Build `services = build_services(default_database_path())`.
    3. Call `build_server(services, status_path=user_data_dir() / STATUS_FILENAME).run(transport="stdio", show_banner=False)`.
    4. Call `services.close()` in a `finally` block.
  - `status.STATUS_FILENAME = "mcp_status.json"`. `ConnectionStatus(client_name: str, client_version: str, connected_at: datetime)`, frozen. `write_status(path: Path, status: ConnectionStatus) -> None` writes to a temp file and then replaces. `read_status(path: Path) -> ConnectionStatus | None` returns `None` when the file is missing or invalid.
  - `heartbeat.HeartbeatMiddleware(path: Path, *, clock: Callable[[], datetime] = utc_now)`, a subclass of `fastmcp.server.middleware.middleware.Middleware`. It overrides `on_request`, reads `context.fastmcp_context.session.client_params.client_info` when available, and writes once per process. `OSError` is swallowed: a request never fails because of the heartbeat.
  - `errors.require_company(services: Services, company_id: int) -> Company` raises `ToolError("La empresa {company_id} no existe.")`.
  - Read tools, all with `annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)` (import `ToolAnnotations` from `mcp_types`, `ToolError` from `fastmcp.exceptions`). Outputs are pydantic models in `schemas.py`, with decimals as `str`:

| Tool | Params | Returns |
| - | - | - |
| `list_companies` | — | `list[CompanyOut(id, name)]` |
| `get_company_context` | `company_id` | `ContextOut(text, outline)`. `outline` is always `COMPANY_AI_CONTEXT_OUTLINE` |
| `list_products` / `list_cost_centers` | `company_id` | `list[CodeNameOut(code, name)]` |
| `list_supplier_configs` | `company_id` | `list[SupplierConfigOut(nit, name, product_codes, default_product_code)]` |
| `list_unconfigured_suppliers` | `company_id` | `list[UnconfiguredSupplierOut(nit, name, sample_descriptions)]`, at most 5 distinct descriptions, from `services.list_pending.execute(...)` |
| `list_pending_lines` | `company_id, supplier_nit: str \| None = None, only_unmapped: bool = False, offset: int = 0, limit: int = 100` (max 200) | `PendingLinesPage(items, total, offset, limit)`. Each item is `PendingLineOut(line_id, document, supplier_nit, supplier_name, issue_date, description, quantity, line_total, tax_percent, product_code, cost_center_code, source, by_assistant)` |

  - `texts.INSTRUCTIONS` states these rules:
    - confirm the company first;
    - read its context with `get_company_context`;
    - load the matching skill when the client supports skills;
    - never call a write tool before running it with `dry_run=true`, showing the full effect and getting an explicit yes;
    - never invent product or cost center codes.

    It must contain these two sentences exactly: `Nunca escribas datos sin un sí explícito del usuario a una propuesta que le mostraste.` and `Nunca inventes códigos de producto ni de centro de costo.`
- `tests/mcp_server/support.py`:
  - `call_tool(server, name, args) -> Any` runs `asyncio.run` over `Client(server)` and returns `.structured_content`. A `ToolError` propagates.
  - `tool_annotations(server) -> dict[str, ToolAnnotations]`.
  - Seed helpers reuse the import pattern of `tests/invoices/infrastructure/test_import_integration.py:63`, with `xml_fixtures_dir`.

- [ ] **Step 1: Write the failing tests**

```python
READ_TOOLS = {"list_companies", "get_company_context", "list_products", "list_cost_centers",
              "list_supplier_configs", "list_unconfigured_suppliers", "list_pending_lines"}

def test_read_tools_are_published_with_read_only_hints(server):
    ann = tool_annotations(server)
    assert READ_TOOLS <= ann.keys()
    assert all(ann[n].read_only_hint for n in READ_TOOLS)

def test_list_companies_returns_id_and_name(server, company_id): ...
def test_get_company_context_returns_outline_when_empty(server, company_id):
    out = call_tool(server, "get_company_context", {"company_id": company_id})
    assert out == {"text": "", "outline": strings.COMPANY_AI_CONTEXT_OUTLINE}
def test_unknown_company_is_a_spanish_tool_error(server):
    with pytest.raises(ToolError, match="La empresa 999 no existe."):
        call_tool(server, "list_products", {"company_id": 999})
def test_list_pending_lines_paginates_and_filters_by_supplier(server, seeded): ...
def test_list_unconfigured_suppliers_includes_sample_descriptions(server, seeded): ...
def test_instructions_state_the_core_rules(server): ...   # both exact sentences in server.instructions

@pytest.mark.parametrize("mode", ["legacy", "auto"])
def test_heartbeat_records_client_info(server_and_status_path, mode):
    # Client(server, mode=mode, client_info=Implementation(name="test-client", version="1.2"))
    # after list_tools: read_status(path).client_name == "test-client", client_version == "1.2"

def test_read_status_returns_none_for_missing_or_invalid_file(tmp_path): ...
def test_status_round_trip(tmp_path): ...
```

- [ ] **Step 2: Run** `uv run pytest tests/mcp_server -v`. Expected: FAIL (`ModuleNotFoundError: contabilizador.mcp_server`).
- [ ] **Step 3: Implement.** If the `auto` heartbeat case finds `client_params` is `None`, read `clientInfo` from the request `_meta` envelope (see `mcp/server/connection.py:263-293` in mcp 2.3.0). Keep both parametrized cases.
- [ ] **Step 4: Run** `uv run pytest`. Then run `uv run contabilizador-mcp < /dev/null`. Expected: tests PASS, and the process exits cleanly with nothing on stdout.
- [ ] **Step 5: Commit** `feat(mcp): add the mcp server with read tools and connection heartbeat`

Risk: item 5 (new dependency and console script). This task gets its own commit and the independent verifier.

---

### Task 7: Write tools with dry run, effects and all-or-nothing batches

**Files:**
- Create: `src/contabilizador/mcp_server/effects.py`, `batch.py`, `validation.py`, `write_tools.py`
- Modify: `src/contabilizador/mcp_server/server.py` (register the write tools), `schemas.py`, `texts.py`
- Test: `tests/mcp_server/test_effects.py`, `tests/mcp_server/test_write_tools.py`

**Interfaces:**
- Consumes: `services.unit_of_work` (Task 2), `origin` keywords (Task 4), `by_assistant` (Task 5), `require_company` (Task 6).
- Produces:
  - `effects.EffectKind = Literal["new", "change", "remove", "overwrite_assignment"]`.
  - `effects.Effect(kind, target, key: str, label: str, before: str | None, after: str | None)`, frozen. `target` is one of `"product" | "cost_center" | "supplier" | "supplier_product" | "line" | "company_context"`.
  - `effects.Snapshot`, frozen. Its fields:
    - `products: dict[str, str]`
    - `cost_centers: dict[str, str]`
    - `suppliers: dict[str, SupplierConfig]`
    - `lines: dict[int, LineState]`
    - `ai_context: str`

    `LineState(product_code: str | None, cost_center_code: str | None, cost_center_name: str, assigned: bool, label: str)`.
  - `effects.take_snapshot(services: Services, company_id: int) -> Snapshot`. Lines are every line of `services.list_pending.execute(company_id)` with its effective mapping.
  - `effects.diff_snapshots(before: Snapshot, after: Snapshot) -> list[Effect]`. The rules:
    - Products and cost centers: absent before → `new`; name differs → `change`.
    - Suppliers: absent before → `new`; name or default differs → `change`; each product code dropped from the list → `remove` with key `"{nit}/{code}"`; each code added to an existing config → `new`, same key.
    - Lines: compare `(product_code, cost_center_code, cost_center_name)`. No mapping before → `new`. Before was assigned and differs → `overwrite_assignment`. Otherwise → `change`.
    - Context: `""` → text is `new`; any other difference → `change`.
  - `batch.WriteResult(applied: bool, counts: dict[EffectKind, int], effects: list[Effect])`.
  - `batch.run_batch(services: Services, company_id: int, apply: Callable[[], None], *, dry_run: bool) -> WriteResult`. It takes the snapshot before, opens `services.unit_of_work.transaction()`, runs `apply()`, and takes the snapshot after inside that same transaction. With `dry_run`, it raises a private `_Rollback` that is caught outside the transaction, so nothing persists. `counts` holds only the kinds present.
  - `validation.MAX_BATCH_ITEMS = 200`. `validation.ItemError(number: int, key: str, message: str)`, where `number` is 1-based. There is one `validate_<tool>(services, company_id, items) -> list[ItemError]` per write tool, and `raise_if_invalid(errors)` raises a `ToolError` with this text:

```
No se aplicó ningún cambio. Elementos con problemas:
- #2 (P01): el producto no existe en el catálogo.
```

  - The checks:
    - Every tool: a non-empty batch of at most 200 items, and no duplicate key in the batch (the error lists every repeated number).
    - Products and cost centers: non-blank code and name.
    - Suppliers: the NIT is all digits, at least one product, the default is in the list, and every code exists in the catalog.
    - Lines: the line exists in the company, its document is editable, the product exists, and the cost center exists when one is given.
  - Write tools, all with `annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=False)`. Each takes `company_id: int` and `dry_run: bool`, and returns `WriteResultOut`:

| Tool | Items | Applies |
| - | - | - |
| `save_products` | `list[ProductItem(code, name)]` | `services.save_product.execute` per item |
| `save_cost_centers` | `list[CostCenterItem(code, name)]` | `services.save_cost_center.execute` |
| `configure_suppliers` | `list[SupplierItem(nit, name, product_codes, default_product_code)]` | `services.configure_supplier.execute(..., origin=ChangeOrigin.ASSISTANT)` |
| `assign_lines` | `list[LineItem(line_id, product_code, cost_center_code: str \| None = None)]` | one `services.assign_mapping.execute(company_id, [...], remember=True, origin=ChangeOrigin.ASSISTANT)` |
| `set_company_context` | `text: str` (no items) | `services.set_company_context.execute` |

  - Every write tool description ends with exactly: `Solo llámala después de que el usuario aprobó explícitamente esta propuesta exacta en la conversación. Antes, ejecútala con dry_run=true y muestra el efecto completo.`

- [ ] **Step 1: Write the failing tests**

```python
WRITE_TOOLS = {"save_products", "save_cost_centers", "configure_suppliers", "assign_lines", "set_company_context"}

def test_write_tools_are_published_with_destructive_hints(server): ...
def test_write_tool_descriptions_require_approval(server): ...   # exact sentence in every description
def test_dry_run_reports_effect_and_writes_nothing(server, services, company_id):
    out = call_tool(server, "save_products", {"company_id": company_id, "dry_run": True,
                                              "items": [{"code": "P1", "name": "Papel"}]})
    assert out["applied"] is False and out["counts"] == {"new": 1}
    assert out["effects"] == [{"kind": "new", "target": "product", "key": "P1",
                               "label": "Papel", "before": None, "after": "Papel"}]
    assert services.list_products.execute(company_id) == []
def test_apply_writes_and_reports_the_same_effect(...): ...
def test_invalid_item_rejects_whole_batch(...):        # 2nd item blank name -> ToolError matches "#2"; nothing saved
def test_duplicate_items_in_a_batch_are_rejected(...): # P1 twice -> message names "#1" and "#2"; same for line ids and NITs
def test_write_tools_reject_unknown_company(...):      # "La empresa 999 no existe."
def test_empty_and_oversized_batches_are_rejected(...):
def test_configure_suppliers_rejects_unknown_product_codes(...):
def test_configure_suppliers_reports_removed_products_and_default_knock_on_lines(...):
    # existing config [P1, P2] default P1 -> new [P2] default P2:
    # effects include remove "900/P1", change supplier, and change on its unassigned lines
def test_assign_lines_reports_memory_knock_on_lines(...):
    # two pending lines with the same supplier + description; assigning one lists both lines
def test_assign_lines_overwriting_an_assignment_is_flagged(...):  # kind "overwrite_assignment"
def test_assign_lines_marks_lines_as_assistant(...):   # list_pending_lines -> by_assistant True for both
def test_assign_lines_rejects_exported_document_lines(...):
    # services.invoices.set_status(cid, [cufe], InvoiceStatus.EXPORTED) first; ToolError, nothing written
def test_renaming_a_cost_center_lists_lines_that_use_it(...):
def test_set_company_context_dry_run_and_apply(...):
```

Plus pure tests in `test_effects.py`, one per `diff_snapshots` rule above, built from hand-made `Snapshot`s.

- [ ] **Step 2: Run** `uv run pytest tests/mcp_server -v`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.** Validation runs before `run_batch`. A use-case exception raised inside `apply()` (for example a domain `ValueError`) is converted to the same Spanish `ToolError`, and the transaction rolls back.
- [ ] **Step 4: Run** `uv run pytest`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(mcp): add batch write tools with dry run and before-after effects`

Risk: item 1 (writes to user data). Item 4 (one transaction over several repositories).

---

### Task 8: Skills served through the MCP Skills extension

**Files:**
- Create: `src/contabilizador/mcp_server/skills/levantar-contexto-empresa/SKILL.md`, `configurar-proveedores/SKILL.md`, `cargar-catalogo/SKILL.md`, `asignar-lineas-facturas/SKILL.md`
- Modify: `src/contabilizador/mcp_server/server.py`. Add `SKILLS_DIR = Path(__file__).parent / "skills"` and `mcp.add_provider(SkillsDirectoryProvider(SKILLS_DIR))` (import from `fastmcp.skills.provider`).
- Test: `tests/mcp_server/test_skills.py`

**Interfaces:**
- Consumes: the tool names from Tasks 6-7.
- Produces: four skills with this frontmatter. `name` equals the folder. Descriptions, exactly:
  - `levantar-contexto-empresa`: "Entrevista al usuario para redactar o mejorar el contexto de su empresa (actividad, compras, centros de costo, reglas y excepciones) y lo guarda solo con su aprobación."
  - `configurar-proveedores`: "Configura proveedores nuevos o existentes: elige productos permitidos y producto por defecto del catálogo según el contexto de la empresa, con propuesta previa y aprobación."
  - `cargar-catalogo`: "Propone productos y centros de costo que faltan en el catálogo, sin inventar códigos de World Office, y los guarda solo con aprobación."
  - `asignar-lineas-facturas`: "Asigna producto y centro de costo a las líneas de facturas pendientes según el contexto de la empresa, marcando las dudosas, con propuesta previa y aprobación."
- Body: the method from spec §4 for that skill, plus the common protocol from spec §4 numbered 1-9. Step 5 must include the rule that changes to existing data come first. The body uses the tool names literally and contains `dry_run=true` and `¿Lo aplico?`. Exact wording is the builder's call within the protocol.

- [ ] **Step 1: Write the failing tests**

```python
SKILLS = {"levantar-contexto-empresa", "configurar-proveedores", "cargar-catalogo", "asignar-lineas-facturas"}

def test_four_skills_are_published(server):
    # asyncio.run over Client(server, extensions=[SkillsClientExtension()]).list_skills()
    assert {s.frontmatter.name for s in skills} == SKILLS     # adapt attribute to MCPSkill.frontmatter
def test_every_skill_states_the_approval_protocol():
    for name in SKILLS:
        body = (SKILLS_DIR / name / "SKILL.md").read_text(encoding="utf-8")
        assert "dry_run=true" in body and "¿Lo aplico?" in body
def test_skill_files_pass_integrity_checks(server):  # read_skill(uri) for each does not raise
```

- [ ] **Step 2: Run** `uv run pytest tests/mcp_server/test_skills.py -v`. Expected: FAIL.
- [ ] **Step 3: Write the four `SKILL.md` files and register the provider.**
- [ ] **Step 4: Run** `uv run pytest`, then `uv build --wheel -o "$(mktemp -d)"`, and list the wheel with `unzip -l <wheel> | rg SKILL.md`. Expected: tests PASS and 4 `SKILL.md` entries in the wheel.
- [ ] **Step 5: Commit** `feat(mcp): publish configuration skills through the skills extension`

---

### Task 9: Client connectors and connection verification

**Files:**
- Create in `src/contabilizador/mcp_server/clients/`: `__init__.py`, `launch.py`, `desktop_config.py`, `claude_code.py`, `verify.py`
- Test: `tests/mcp_server/clients/test_desktop_config.py`, `test_claude_code.py`, `test_verify.py`

**Interfaces:**
- Consumes: `SERVER_NAME`, the full server (Tasks 6-8).
- Produces:
  - `launch.LaunchSpec(command: str, args: tuple[str, ...], env: Mapping[str, str])`, frozen. `launch.server_launch_spec(data_dir: Path) -> LaunchSpec` returns `(sys.executable, ("-m", "contabilizador.mcp_server"), {"CONTABILIZADOR_DATA_DIR": str(data_dir)})`.
  - `desktop_config.desktop_config_path(*, platform: str = sys.platform, home: Path | None = None, env: Mapping[str, str] = os.environ) -> Path | None`:
    - darwin → `~/Library/Application Support/Claude/claude_desktop_config.json`
    - win32 → `%APPDATA%\Claude\claude_desktop_config.json`, unless a directory matching `%LOCALAPPDATA%\Packages\Claude_*\LocalCache\Roaming\Claude` exists (MSIX); then the file inside it.
    - other platforms → `None`.
    - Verify the Windows variants on a real machine before release (spec, left to builder).
  - `desktop_config.InvalidDesktopConfigError(Exception)` with `.path`.
  - `desktop_config.is_configured(path: Path) -> bool`.
  - `desktop_config.connect(path: Path, spec: LaunchSpec) -> None`:
    - Reads the file with `utf-8-sig`. A missing file counts as `{}`.
    - Refuses, raising `InvalidDesktopConfigError` and writing nothing, when the JSON is invalid, the root is not an object, or `mcpServers` is not an object.
    - Copies the original to `<file>.contabilizador-backup` once, only if the original exists and no backup exists yet.
    - Sets `mcpServers["contabilizador-wo"] = {"command", "args", "env"}`.
    - Writes UTF-8 with `indent=2` and `ensure_ascii=False`, through a temp file and replace.
  - `desktop_config.disconnect(path: Path) -> None` removes only that key. A missing file is a no-op.
  - `claude_code.ClaudeCodeError(Exception)` with `.stderr`.
  - `claude_code.ClaudeCodeConnector(*, which: Callable[[str], str | None] = shutil.which, run: Callable[[list[str]], subprocess.CompletedProcess[str]] = _run)`. `_run` uses `capture_output=True, text=True, timeout=30`. Methods:
    - `available() -> bool`
    - `is_configured() -> bool`: `[claude, "mcp", "get", "contabilizador-wo"]` exits with 0. Confirm with `claude mcp get --help` while implementing.
    - `connect(spec) -> None`: `[claude, "mcp", "add", "--scope", "user", "contabilizador-wo", "-e", "CONTABILIZADOR_DATA_DIR=<dir>", "--", spec.command, *spec.args]`. The name goes before `-e` because `-e` takes several values.
    - `disconnect() -> None`: `[claude, "mcp", "remove", "--scope", "user", "contabilizador-wo"]`.
    - `claude` is the path returned by `which("claude")`. A non-zero exit raises `ClaudeCodeError`.
  - `verify.CheckName(StrEnum)`, in this order: `STARTS, PROTOCOL, TOOLS, SKILLS, DATABASE`.
  - `verify.CheckStatus(StrEnum)`: `OK, FAILED, SKIPPED`.
  - `verify.CheckResult(name, status, detail: str)`.
  - `verify.VerifyReport(checks: tuple[CheckResult, ...])` with property `ok`.
  - `verify.verify_server(spec: LaunchSpec, *, timeout: float = 20.0) -> VerifyReport` (async). It uses `Client(StdioTransport(spec.command, list(spec.args), env=dict(spec.env)), timeout=timeout, extensions=[SkillsClientExtension()])`.
    - An `OSError` while connecting → `STARTS` failed.
    - Any other connection error → `STARTS` ok, `PROTOCOL` failed.
    - Every check after the first failure → `SKIPPED`.
    - Details: tools `"12 herramientas"`, skills `"4 skills"`, database → the number of companies.
    - No model call.
  - `verify.run_verification(spec, *, timeout=20.0) -> VerifyReport` = `asyncio.run(verify_server(...))`.

- [ ] **Step 1: Write the failing tests**

```python
def test_connect_creates_missing_file(tmp_path): ...
def test_connect_preserves_other_servers_and_keys(tmp_path):
    # {"mcpServers": {"other": {...}}, "theme": "dark"} -> both kept, contabilizador-wo added
def test_connect_refuses_invalid_json_without_writing(tmp_path): ...   # bytes unchanged, no backup
def test_connect_refuses_non_object_mcp_servers(tmp_path): ...         # {"mcpServers": []}
def test_connect_accepts_a_bom(tmp_path): ...
def test_connect_backs_up_once(tmp_path): ...
def test_disconnect_leaves_the_rest_intact(tmp_path): ...
def test_paths_with_spaces_and_accents_round_trip(tmp_path):
    spec = server_launch_spec(tmp_path / "Contabilidad José Pérez")
    connect(cfg, spec)
    assert json.loads(cfg.read_text("utf-8"))["mcpServers"]["contabilizador-wo"]["env"] == {
        "CONTABILIZADOR_DATA_DIR": str(tmp_path / "Contabilidad José Pérez")}
def test_desktop_config_path_per_platform(tmp_path): ...   # darwin, win32, win32 MSIX, linux -> None

def test_connect_runs_claude_mcp_add_with_user_scope_and_env(): ...   # fake run records the exact list
def test_unavailable_when_claude_not_on_path(): ...
def test_failure_raises_with_stderr(): ...

def test_verification_passes_against_the_real_server(tmp_path):
    data = tmp_path / "Contabilidad José Pérez"
    report = run_verification(server_launch_spec(data))
    assert [c.status for c in report.checks] == [CheckStatus.OK] * 5
    assert report.checks[2].detail == "12 herramientas" and report.checks[3].detail == "4 skills"
    assert (data / "contabilizador.db").exists()
def test_verification_reports_a_server_that_does_not_start(tmp_path):
    report = run_verification(LaunchSpec("/nonexistent/python", ("-m", "x"), {}))
    assert report.checks[0].status is CheckStatus.FAILED
    assert {c.status for c in report.checks[1:]} == {CheckStatus.SKIPPED}
```

- [ ] **Step 2: Run** `uv run pytest tests/mcp_server/clients -v`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `uv run pytest`. Expected: PASS. The real-server test also proves Review Focus 1.
- [ ] **Step 5: Commit** `feat(mcp): connect claude desktop and claude code and verify the server`

Risk: item 2 (writes another application's config file). Item 5 (spawns a subprocess). This task gets the independent verifier.

---

### Task 10: Asistente IA page

**Files:**
- Create: `src/contabilizador/ui/pages/assistant/__init__.py`, `container.py`, `view.py`, `model.py`; `src/contabilizador/shared/strings/assistant.py`; `src/contabilizador/ui/assets/icons/sparkles.svg` (Lucide, ISC, if missing)
- Modify:
  - `shared/strings/__init__.py` (re-export `assistant`)
  - `shared/strings/common.py` (`NAV_ASSISTANT = "Asistente IA"`)
  - `ui/actions.py` (append `"assistant"` to `PAGE_ORDER` after `"company"`; `_NAV_LABELS`)
  - `ui/icons.py` (`"assistant": "sparkles"`)
  - `ui/main_window.py` (`_NAV_ITEMS`, `_build_pages`: `self._pages["assistant"] = AssistantContainer(services, runner, presenter, toasts)`)
  - `ui/errors.py` (`register_defaults`: formatters for `InvalidDesktopConfigError` and `ClaudeCodeError`)
  - `tests/ui/pages/test_page_contract.py` (add the page)
- Test: `tests/ui/pages/assistant/conftest.py`, `test_assistant_container.py`, `test_assistant_model.py`; `tests/ui/test_main_window.py`

**Interfaces:**
- Consumes: Task 9 connectors, `read_status`, `STATUS_FILENAME`, `services.db_path`.
- Produces:
  - `AssistantContainer(services, runner, presenter, toasts, parent=None, *, desktop_config_path: Path | None = <desktop_config_path()>, claude_code: ClaudeCodeConnector | None = None, verifier: Callable[[LaunchSpec], VerifyReport] = run_verification)`. It has the page contract signals and `set_company` (stores only), `refresh()`. Defaults:
    - launch spec = `server_launch_spec(services.db_path.parent)`
    - status path = `services.db_path.parent / STATUS_FILENAME`
  - `model.ClientRowState(available: bool, configured: bool, hint: str)`.
  - `model.AssistantState(desktop: ClientRowState, code: ClientRowState, last_connection: str, checks: tuple[CheckResult, ...] | None, verifying: bool)`.
  - `model.format_last_connection(status: ConnectionStatus | None, now: datetime) -> str` returns:
    - `ASSISTANT_NEVER_CONNECTED` when `None`
    - `"Última conexión: {client_name} {client_version} · hoy 9:40"` / `"· ayer 18:05"` / `"· 27/11/2026 9:40"`, in local time.
  - `AssistantView` with `set_state(state)` and signals `connect_desktop`, `disconnect_desktop`, `connect_code`, `disconnect_code`, `verify_requested`.
  - Every config and CLI call and the verification run through `runner.submit`, never on the UI thread.
  - Strings (in `shared/strings/assistant.py`):

```python
ASSISTANT_PAGE_TITLE = "Asistente IA"
ASSISTANT_PAGE_SUBTITLE = (
    "Conecta Claude para que configure proveedores, catálogo y facturas con tu visto bueno."
)
ASSISTANT_DESKTOP = "Claude Desktop"
ASSISTANT_CODE = "Claude Code"
ASSISTANT_CONFIGURED = "Configurado"
ASSISTANT_NOT_CONFIGURED = "No configurado"
ASSISTANT_CONNECT = "Conectar"
ASSISTANT_DISCONNECT = "Quitar"
ASSISTANT_DESKTOP_MISSING = "Claude Desktop no está disponible en este sistema."
ASSISTANT_CODE_MISSING = (
    "No encontramos el comando claude. Instala Claude Code y vuelve a abrir esta página."
)
ASSISTANT_RESTART_DESKTOP = "Listo. Reinicia Claude Desktop para que tome el cambio."
ASSISTANT_CODE_CONNECTED = "Listo. Claude Code ya puede usar el servidor."
ASSISTANT_VERIFY = "Verificar conexión"
ASSISTANT_CHECK_LABELS = {  # keyed by CheckName value
    "starts": "El servidor arranca",
    "protocol": "Responde al protocolo MCP",
    "tools": "Herramientas publicadas",
    "skills": "Skills publicadas",
    "database": "Base de datos accesible",
}
ASSISTANT_CHECK_SKIPPED = "No se ejecutó"
ASSISTANT_NEVER_CONNECTED = "Ningún cliente se ha conectado todavía."
ASSISTANT_INVALID_DESKTOP_CONFIG_TITLE = "No pudimos leer la configuración de Claude Desktop"
ASSISTANT_INVALID_DESKTOP_CONFIG_MESSAGE = (
    "El archivo no es JSON válido. No lo modificamos; revísalo o restáuralo y vuelve a intentar."
)
ASSISTANT_CLAUDE_CODE_FAILED_TITLE = "Claude Code no aceptó el cambio"
```

- [ ] **Step 1: Write the failing tests**

```python
def test_refresh_shows_configured_state_per_client(...):   # desktop configured, code not -> state rows
def test_connect_desktop_writes_config_and_asks_to_restart(...):
    # config file has contabilizador-wo; toast == strings.ASSISTANT_RESTART_DESKTOP
def test_invalid_desktop_config_is_reported_and_not_overwritten(...):  # presenter got InvalidDesktopConfigError; bytes unchanged
def test_claude_code_row_disabled_when_cli_missing(...):    # available False, hint == ASSISTANT_CODE_MISSING
def test_connect_code_runs_the_connector(...):              # fake connector called with the launch spec
def test_verify_shows_each_check(...):                      # fake verifier report -> view lists 5 rows in order
def test_last_connection_line_reads_status_file(...):
def test_format_last_connection_today_yesterday_and_older():
def test_sidebar_has_assistant_entry(qtbot):                # Shell: sidebar key "assistant", label "Asistente IA"
```

- [ ] **Step 2: Run** `uv run pytest tests/ui/pages/assistant tests/ui/pages/test_page_contract.py tests/ui/test_main_window.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement**, following the `ui/pages/company/` container-view pattern and its generation token for stale responses. In `README.md`, add an "Asistente IA" section covering three things: what it does, how to connect each client, and that every change needs the user's approval.
- [ ] **Step 4: Run** `uv run pytest`. Expected: PASS, including the shortcut tests updated for the new `PAGE_ORDER` entry (Ctrl+6).
- [ ] **Step 5: Commit** `feat(ui): add the asistente ia page`

---

### Task 11: "Contexto para la IA" on the Empresa page

**Files:**
- Modify: `src/contabilizador/ui/pages/company/view.py:105-123` (new section after the save bar), `container.py` (snapshot and save flow)
- Modify: `src/contabilizador/shared/strings/companies.py`
- Test: `tests/ui/pages/company/test_company_container.py`

**Interfaces:**
- Consumes: `services.set_company_context` and `strings.COMPANY_AI_CONTEXT_OUTLINE` (Task 4).
- Produces:
  - `CompanyView` gets `context_editor: QPlainTextEdit`, whose placeholder is the outline, and its own save button.
  - It gets the signal `context_save_requested = Signal(str)` and the methods `show_context(text: str)`, `is_context_dirty() -> bool` and `set_context_busy(busy: bool)`.
  - The context has its own dirty and busy state, separate from the form.
  - The container keeps unsaved context edits on `refresh()`, just as it keeps unsaved form edits.
- Strings:

```python
COMPANY_AI_CONTEXT_TITLE = "Contexto para la IA"
COMPANY_AI_CONTEXT_HINT = "Cuéntale al asistente cómo trabaja tu empresa. Lo usa para elegir productos y centros de costo."
COMPANY_AI_CONTEXT_SAVE = "Guardar contexto"
COMPANY_AI_CONTEXT_SAVED = "Contexto guardado"
```

- [ ] **Step 1: Write the failing tests**

```python
def test_set_company_shows_the_saved_context(...):
def test_context_editor_shows_outline_placeholder(...):   # placeholderText() == strings.COMPANY_AI_CONTEXT_OUTLINE
def test_saving_context_persists_and_emits_changed(...):  # companies.get(cid).ai_context; toast COMPANY_AI_CONTEXT_SAVED
def test_refresh_keeps_unsaved_context_edits(...):
def test_saving_the_form_does_not_touch_the_context(...):
```

- [ ] **Step 2: Run** `uv run pytest tests/ui/pages/company -v`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `uv run pytest`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(ui): edit the company ai context on the empresa page`

---

### Task 12: "IA" mark in Facturas and in the export preview

**Files:**
- Modify: `ui/pages/invoices/rows.py:97-141,225-240` (`LineRow.by_assistant`), `ui/pages/invoices/model.py:85-99,470-489` (new role), `ui/pages/invoices/delegates.py:63-73` (`CodeDelegate.paint`)
- Modify: `ui/pages/export/model.py:73-126` (`ExportSheetState.assistant_text`), `ui/pages/export/view.py:124-155,220` (muted label)
- Modify: `shared/strings/invoices.py`, `shared/strings/export.py`
- Test: `tests/ui/pages/invoices/test_rows.py`, `tests/ui/pages/invoices/test_model.py`, `tests/ui/pages/invoices/test_delegates.py`, `tests/ui/pages/export/test_export_model.py`, `tests/ui/pages/export/test_export_container.py`

**Interfaces:**
- Consumes: `PendingLine.suggestion.by_assistant` and `ExportPreview.assistant_lines` (Task 5).
- Produces:
  - `LineRow.by_assistant: bool = False`. `with_value` (an optimistic manual edit) sets it to `False`.
  - `Role.BY_ASSISTANT = Qt.ItemDataRole.UserRole + 13`. It returns the flag for line rows in the `PRODUCT` column.
  - `CodeDelegate.paint` draws `paint_type_badge(painter, rect, strings.INVOICES_ASSISTANT_BADGE, font)` at the right of the cell, before the chevron, when the flag is set. Hovering shows `strings.INVOICES_ASSISTANT_TOOLTIP` as the tooltip.
  - `ExportSheetState.assistant_text: str = ""`, from `strings.export_assistant_lines(n)`. It is empty when `n == 0`. It is shown as a `role="muted"` label under `skipped_label` and never disables the CTA.
- Strings:

```python
INVOICES_ASSISTANT_BADGE = "IA"
INVOICES_ASSISTANT_TOOLTIP = "Asignado por la IA. Si lo cambias a mano, la marca desaparece."


def export_assistant_lines(count: int) -> str:
    return "1 línea asignada por la IA" if count == 1 else f"{count} líneas asignadas por la IA"
```

- [ ] **Step 1: Write the failing tests**

```python
def test_line_row_carries_by_assistant(): ...
def test_optimistic_edit_clears_by_assistant(): ...
def test_model_exposes_by_assistant_role_on_line_rows(): ...   # True on PRODUCT for assistant line, None/False elsewhere
def test_code_delegate_paints_badge_for_assistant_lines(monkeypatch, qtbot): ...  # spy on paint_type_badge: called once with "IA"
def test_export_state_shows_assistant_lines_notice(): ...      # 3 -> "3 líneas asignadas por la IA"; 0 -> ""
def test_assistant_notice_does_not_block_export(...): ...      # CTA enabled with assistant_lines > 0
```

- [ ] **Step 2: Run** the listed test files. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `uv run pytest`, then re-render the screenshots with `uv run python scripts/render_screenshots.py` and look at the Facturas line rows. Expected: tests PASS, and the "IA" badge sits inside the product cell without clipping the code.
- [ ] **Step 5: Commit** `feat(ui): mark assistant-mapped lines in facturas and the export preview`

---

### Task 13: Fresh data after the assistant changes something

**Files:**
- Modify: `src/contabilizador/ui/main_window.py` (`changeEvent`, `_show_page`)
- Test: `tests/ui/test_main_window.py`

**Interfaces:**
- Consumes: each page's `refresh()`.
- Produces:
  - `MainWindow.changeEvent` refreshes the current page on `QEvent.Type.ActivationChange` while `isActiveWindow()` is true.
  - `_show_page(key)` calls `refresh()` on the page it shows when that page is a company page with a company set, or the assistant page.
  - Onboarding keeps its `_onboarding_stale` flow unchanged.

- [ ] **Step 1: Write the failing tests**

```python
def test_activating_the_window_refreshes_the_current_page(qtbot, monkeypatch):
    # Shell window on "suppliers"; spy on that page's refresh; monkeypatch window.isActiveWindow -> True
    # QApplication.sendEvent(window, QEvent(QEvent.Type.ActivationChange)) -> refresh called once
def test_showing_a_page_refreshes_it(qtbot, monkeypatch): ...   # navigate("catalogs") -> catalogs.refresh called
def test_data_written_by_another_process_appears_after_activation(qtbot, tmp_path):
    # a second build_services on the same db saves product "P9"; activation -> catalogs page lists P9
```

- [ ] **Step 2: Run** `uv run pytest tests/ui/test_main_window.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `uv run pytest`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(ui): reload pages when the window is activated or a page is shown`

---

## Final checks (after Task 13)

- [ ] `uv run pytest`, `uv run ruff check`, `uv run ruff format --check` and `uv run pyright` are all green.
- [ ] Manual smoke test:
  1. Run `uv run contabilizador` and open Asistente IA.
  2. Connect Claude Code and run Verificar conexión. All five checks should pass.
  3. In Claude Code, ask "lista las empresas" and then "configura los proveedores nuevos" (dry run only, answer "no").
  4. Confirm nothing changed in the app.
