"""Runs a write in one unit of work and reports its effects; a dry run rolls it back."""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from contabilizador.composition import Services
from contabilizador.mcp_server.effects import Effect, EffectKind, diff_snapshots, take_snapshot


@dataclass(frozen=True, slots=True)
class WriteResult:
    applied: bool
    counts: dict[EffectKind, int]
    effects: list[Effect]


class NestedBatchError(RuntimeError):
    """``run_batch`` was called inside an open unit of work. Its transaction would join
    that one, so a dry run's writes would be committed with it; nothing ran."""

    def __init__(self) -> None:
        super().__init__("run_batch must own its transaction; a unit of work is already open")


class _Rollback(Exception):  # noqa: N818 - no es un error: deshace el ensayo
    def __init__(self, effects: list[Effect]) -> None:
        super().__init__()
        self.effects = effects


def run_batch(
    services: Services, company_id: int, apply: Callable[[], None], *, dry_run: bool
) -> WriteResult:
    """``apply`` writes the whole batch; the after snapshot is read inside the same
    transaction, so a dry run sees its own pending writes and then discards them.

    Any exception (``apply`` turns use-case errors into the batch ``ToolError``) rolls
    the transaction back before propagating: nothing persists.

    Raises:
        NestedBatchError: a unit of work is already open. Nothing runs.
    """
    if services.unit_of_work.in_transaction:
        raise NestedBatchError
    before = take_snapshot(services, company_id)
    try:
        with services.unit_of_work.transaction():
            apply()
            effects = diff_snapshots(before, take_snapshot(services, company_id))
            if dry_run:
                raise _Rollback(effects)
    except _Rollback as rollback:
        effects = rollback.effects
    counts: Counter[EffectKind] = Counter(effect.kind for effect in effects)
    return WriteResult(applied=not dry_run, counts=dict(counts), effects=effects)
