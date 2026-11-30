# mcp-server — MCP server with skills for AI-assisted configuration

Objective: let Claude Desktop / Claude Code configure suppliers, catalog and invoice line mapping through a bundled MCP server with skills, with user approval. Branch `feat/mcp`. Delivery strategy: ask-on-risk. Test runner: `uv run pytest` (+ ruff, pyright).
Design: `docs/superpowers/specs/2026-11-27-mcp-server-design.md`. Plan (task detail): `docs/superpowers/plans/2026-11-28-mcp-server.md`.

## Specs

- S1. "necesito crear un servidor MCP para automatizar con IA la configuración de los proveedores, productos, etc." — local stdio server ("Vamos con la 1").
- S2. "que se tenga una pantalla con la posibilidad de conectarse, que se verifique esa conexión" — Asistente IA page: connect Claude Desktop / Claude Code, verify without tokens.
- S3. "que ese MCP se acople a lo ultimo que saco anthropic frente a los MCP, y es poder tener skills dentro del propio servidor MCP" — official MCP Skills extension via FastMCP ("Vamos con la 1").
- S4. "la skill tambien especifique que la herramienta puede proponer pero que el usuario le tiene que dar el visto bueno. Pero como tal si debe tener la posibilidad de hacer el 1 y el 2" — write master data and invoice line mapping, only after approval in the conversation; dry run first.
- S5. "El criterio que debería de recibir el MCP es como hacer las cosas, el contexto de la empresa es relevante para la decision de las cuentas" — skills carry the method; per-company AI context drives decisions.
- S6. "Vamos con la 1, texto libre con guía" — company AI context is free text with a suggested outline, editable in the app and via MCP with approval.
- S7. "2" (to: "Todo permitido con visto bueno") — the assistant may replace, rename and overwrite existing data and assignments, always shown before → after.
- S8. "1" (to: "Marca 'IA' en las líneas") — lines mapped by the assistant carry an "IA" mark in Facturas; export preview shows a non-blocking count; a manual edit clears it.

## Tasks

| ID | Specs | Route | Status | Commit |
| - | - | - | - | - |
| T1 composition root out of ui | S1 | delegated (subagent-driven, user choice) | done (review clean) | e399c15 |
| T2 one unit of work + busy timeout | S4 | delegated | done (review clean) | f1863f5 |
| T3 schema 0003 (ai_context, origin) | S6, S8 | delegated | done (review clean) | fa388d4 |
| T4 use cases stamp origin + SetCompanyContext | S6, S8 | delegated | done (review clean) | ae35bb4 |
| T5 effective mapping by_assistant + export count | S8 | delegated | done (review clean) | 565f3d3 |
| T6 mcp server + read tools + heartbeat | S1, S2 | delegated | done (review clean) | 10bfb6b |
| T7 write tools, dry run, effects | S4, S7 | delegated | done (review clean after 1 fix round) | 9441aed, df7f8e0 |
| T8 skills | S3, S4, S5 | delegated | done (review clean after 1 fix round) | 3c90f90, 428b8cf |
| T9 client connectors + verification | S2 | delegated | done (review clean after 1 fix round) | 24045b7, 2e51d2a |
| T10 Asistente IA page | S2 | delegated | done (review clean) | 6fb9ea5 |
| T11 Empresa AI context editor | S6 | delegated | done (review clean) | 0a2d954 |
| T12 IA mark in Facturas + export | S8 | delegated | done (review clean after 1 fix round) | de0def8, 9d6c80c |
| T13 reload on activation/show | S4 | delegated | done (review clean) | 03da3b1 |

Route evidence: the user chose subagent-driven execution on 2026-11-28 ("Vamonos por subagentes"); each task gets a fresh implementer and a task reviewer, then a whole-branch review.

## Log

- L1 (2026-11-27): "Claude, necesito crear un servidor MCP para automatizar con IA la configuración de los proveedores, productos, etc. La idea es que se tenga una pantalla con la posibilidad de conectarse, que se verifique esa conexión y que adicionalmente que ese MCP se acople a lo ultimo que saco anthropic frente a los MCP, y es poder tener skills dentro del propio servidor MCP"
- L2 (2026-11-27): "Vamos con la 1" (stdio local server).
- L3 (2026-11-27): "La idea es que la skill tambien especifique que la herramienta puede proponer pero que el usuario le tiene que dar el visto bueno. Pero como tal si debe tener la posibilidad de hacer el 1 y el 2"
- L4 (2026-11-27): "El criterio que debería de recibir el MCP es como hacer las cosas, el contexto de la empresa es relevante para la decision de las cuentas"
- L5 (2026-11-27): "Vamos con la 1, texto libre con guía"
- L6 (2026-11-27): "Vamos con la 1" (FastMCP 4.2.6).
- L7 (2026-11-28): "2" (overwrite rules: everything allowed with approval).
- L8 (2026-11-28): "1" (IA mark on lines).
- L9 (2026-11-28): "Aprobado" (design doc approved).
- L10 (2026-11-28): "Vamonos por subagentes" (execution method).
- L11 (2026-11-28): plan written; pre-flight scan clean apart from rulings R1-R3 (see .superpowers/sdd ledger). Next: T1.
- L12 (2026-11-29): RDD consent answered "Revisar este cambio" (granted); START failed with lens_context_budget_exceeded (accumulated slice too large, no authority created).
- L13 (2026-11-29): "Seguir sin RDD (Recomendado)" — ran `gentle-ai review mode disable --scope clone`; per-task SDD reviews + final whole-branch review remain the verification.
- L14 (2026-11-29): all 13 tasks complete with per-task reviews; final whole-branch review dispatched (opus) over c03fd77..03da3b1.
- L15 (2026-11-29): final whole-branch review "With fixes" → one fix wave f70fdc9..259bb78 (C1 IA origin on cost-center edits, I1 heartbeat, I2/I5 refresh on app return + export sheet, I4 outdated Desktop entry, I6/M9 skills approval gate, M1-M4, T9 tests, R20); scoped re-review: all addressed. Spec §8 updated for R15/R19.
- L16 (2026-11-29): controller rulings made during execution (cost if wrong in brackets):
  R1 call_tool unwraps {"result": x} [test helper tweak]; R2 OSError in chain = server did not start [one check mislabeled]; R3 no AI commit trailers [none, user rule];
  R4 no per-task RDD escalation [native review later]; R5 framework validation errors may stay English [translating middleware later];
  R6 cost-center rename = change, not overwrite_assignment [rule flip]; R7 locked DB → Spanish ToolError [one message]; R8 SERVER_NAME in identity.py + lazy verify import [trivial];
  R9 Desktop config keeps mode and writes through symlinks [small]; R10 RDD after T9 fixes [none]; R11 Windows config path prefers existing file (MSIX file > APPDATA file > MSIX dir > APPDATA) [reorder after real-machine check];
  R12 typed CLI errors, stdin closed [trivial]; R13 verifier None lazy default + _Unset sentinel accepted [signature tidy-up]; R14 "Cafetería" fully visible next to IA at 1280 px, PRODUCT floor 100 [layout tweak];
  R15 cost-center-only edit keeps ASSISTANT origin when product came from the assistant [rule flip]; R16 refresh on ApplicationActive, export preview re-runs, never auto-export [switch trigger back];
  R17 heartbeat on first tool call, verify client ignored, CLI check on first load/connect only [runner contention]; R18 Desktop "Desactualizado: vuelve a conectar", absolute data dir [Claude Code stale entries still "Configurado"];
  R19 cost-center renames carry no IA mark (known gap; dry run lists them) [add origin to cost centers later]; R20 pending Exportar dropped on return [one extra click];
  R21 accepted residuals: exact Desktop entry compare, editor not hard-capped, "Papelería" elides by 2 px, CLI availability rechecked only on Claude Code connect/disconnect [polish];
  R22 parked: Exportar clicked while the refreshed preview is in flight uses the pre-refresh preview [~1 s window; follow-up: disable Exportar during refresh-started preview].
- L17 (2026-11-29): "Crea también un .md en docs que muestre lo mismo" — docs/manual-asistente-ia.md + docs/images/asistente-ia (6917fc7).
- L18 (2026-11-29): "Realicemos PR de esos cambios" — chain question answered "Un solo PR (Recomendado)" (size exception: ~7.1k authored lines, single commits over 400). Suite on 6917fc7: 1615 passed, ruff clean, pyright 0 errors. PR #1 feat/mcp → main holds a85a333..HEAD.
