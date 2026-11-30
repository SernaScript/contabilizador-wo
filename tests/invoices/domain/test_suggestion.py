from contabilizador.invoices.domain.mapping import LineMapping
from contabilizador.invoices.domain.suggestion import MappingSource, suggest_mapping
from contabilizador.shared.origin import ChangeOrigin


def test_explicit_assignment_wins() -> None:
    assigned = LineMapping("P1", "CC1")
    result = suggest_mapping(
        assigned=assigned, remembered=LineMapping("P2", "CC2"), supplier_default_product="P3"
    )
    assert result.mapping == assigned
    assert result.source is MappingSource.ASSIGNED


def test_memory_beats_supplier_default() -> None:
    result = suggest_mapping(
        assigned=None, remembered=LineMapping("P2", "CC2"), supplier_default_product="P3"
    )
    assert result.mapping == LineMapping("P2", "CC2")
    assert result.source is MappingSource.MEMORY


def test_supplier_default_product_without_cost_center() -> None:
    result = suggest_mapping(assigned=None, remembered=None, supplier_default_product="P3")
    assert result.mapping == LineMapping("P3", None)
    assert result.source is MappingSource.SUPPLIER_DEFAULT


def test_no_suggestion() -> None:
    result = suggest_mapping(assigned=None, remembered=None, supplier_default_product=None)
    assert result.mapping is None
    assert result.source is MappingSource.NONE


def test_cost_center_only_assignment_keeps_supplier_default_product() -> None:
    result = suggest_mapping(
        assigned=LineMapping("", "CC1"), remembered=None, supplier_default_product="P3"
    )
    assert result.mapping == LineMapping("P3", "CC1")
    assert result.source is MappingSource.ASSIGNED


def test_cost_center_only_assignment_keeps_remembered_product() -> None:
    result = suggest_mapping(
        assigned=LineMapping("", "CC1"),
        remembered=LineMapping("P2", "CC2"),
        supplier_default_product="P3",
    )
    assert result.mapping == LineMapping("P2", "CC1")
    assert result.source is MappingSource.ASSIGNED


def test_cost_center_only_assignment_without_any_product_keeps_cost_center() -> None:
    result = suggest_mapping(
        assigned=LineMapping("", "CC1"), remembered=None, supplier_default_product=None
    )
    assert result.mapping == LineMapping("", "CC1")
    assert result.source is MappingSource.ASSIGNED


def test_assistant_assignment_is_marked() -> None:
    result = suggest_mapping(
        assigned=LineMapping("P1", "C1", origin=ChangeOrigin.ASSISTANT),
        remembered=None,
        supplier_default_product=None,
    )
    assert result.source is MappingSource.ASSIGNED
    assert result.by_assistant


def test_assistant_memory_is_marked() -> None:
    result = suggest_mapping(
        assigned=None,
        remembered=LineMapping("P2", "CC2", origin=ChangeOrigin.ASSISTANT),
        supplier_default_product=None,
    )
    assert result.source is MappingSource.MEMORY
    assert result.by_assistant


def test_assistant_supplier_default_is_marked() -> None:
    result = suggest_mapping(
        assigned=None,
        remembered=None,
        supplier_default_product="P3",
        supplier_default_origin=ChangeOrigin.ASSISTANT,
    )
    assert result.source is MappingSource.SUPPLIER_DEFAULT
    assert result.by_assistant


def test_cost_center_only_assignment_with_assistant_memory_is_marked() -> None:
    result = suggest_mapping(
        assigned=LineMapping("", "CC1"),
        remembered=LineMapping("P2", "CC2", origin=ChangeOrigin.ASSISTANT),
        supplier_default_product=None,
    )
    assert result.source is MappingSource.ASSIGNED
    assert result.by_assistant


def test_cost_center_only_assignment_with_assistant_default_is_marked() -> None:
    result = suggest_mapping(
        assigned=LineMapping("", "CC1"),
        remembered=None,
        supplier_default_product="P3",
        supplier_default_origin=ChangeOrigin.ASSISTANT,
    )
    assert result.by_assistant


def test_assistant_cost_center_only_assignment_is_marked() -> None:
    result = suggest_mapping(
        assigned=LineMapping("", "CC1", origin=ChangeOrigin.ASSISTANT),
        remembered=None,
        supplier_default_product="P3",
    )
    assert result.by_assistant


def test_unused_assistant_records_do_not_mark() -> None:
    # la memoria del asistente no cuenta si la asignacion del usuario ya trae producto
    result = suggest_mapping(
        assigned=LineMapping("P1", "C1"),
        remembered=LineMapping("P2", "CC2", origin=ChangeOrigin.ASSISTANT),
        supplier_default_product="P3",
        supplier_default_origin=ChangeOrigin.ASSISTANT,
    )
    assert not result.by_assistant


def test_user_records_are_not_marked() -> None:
    cases = [
        suggest_mapping(
            assigned=LineMapping("P1", "C1"), remembered=None, supplier_default_product=None
        ),
        suggest_mapping(
            assigned=None, remembered=LineMapping("P2", "CC2"), supplier_default_product=None
        ),
        suggest_mapping(assigned=None, remembered=None, supplier_default_product="P3"),
        suggest_mapping(
            assigned=LineMapping("", "CC1"), remembered=None, supplier_default_product="P3"
        ),
        suggest_mapping(assigned=None, remembered=None, supplier_default_product=None),
    ]
    assert not any(case.by_assistant for case in cases)
