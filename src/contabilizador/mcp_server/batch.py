"""Runs a write in one unit of work and reports its effects; a dry run rolls it back."""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from fastmcp.exceptions import ToolError

from contabilizador.composition import Services
from contabilizador.invoices.application.errors import DocumentNotEditableError
from contabilizador.mcp_server import texts
from contabilizador.mcp_server.effects import Effect, EffectKind, diff_snapshots, take_snapshot

# Errores de los casos de uso; la validacion previa los evita salvo que los datos cambien
_USE_CASE_ERRORS = (ValueError, LookupError, DocumentNotEditableError)


@dataclass(frozen=True, slots=True)
class WriteResult:
    applied: bool
    counts: dict[EffectKind, int]
    effects: list[Effect]


class _Rollback(Exception):  # noqa: N818 - no es un error: deshace el ensayo
    def __init__(self, effects: list[Effect]) -> None:
        super().__init__()
        self.effects = effects


def run_batch(
    services: Services, company_id: int, apply: Callable[[], None], *, dry_run: bool
) -> WriteResult:
    """``apply`` writes the whole batch; the after snapshot is read inside the same
    transaction, so a dry run sees its own pending writes and then discards them.

    Raises:
        ToolError: ``apply`` failed; the transaction was rolled back, nothing persists.
    """
    before = take_snapshot(services, company_id)
    try:
        with services.unit_of_work.transaction():
            apply()
            effects = diff_snapshots(before, take_snapshot(services, company_id))
            if dry_run:
                raise _Rollback(effects)
    except _Rollback as rollback:
        effects = rollback.effects
    except _USE_CASE_ERRORS as error:
        raise ToolError(texts.BATCH_NOT_APPLIED) from error
    counts: Counter[EffectKind] = Counter(effect.kind for effect in effects)
    return WriteResult(applied=not dry_run, counts=dict(counts), effects=effects)
