from contabilizador.invoices.domain.mapping import LineMapping
from contabilizador.shared.origin import ChangeOrigin


def test_line_mapping_equality_ignores_origin() -> None:
    assert LineMapping("P1", "C1") == LineMapping("P1", "C1", origin=ChangeOrigin.ASSISTANT)
    assert hash(LineMapping("P1", "C1")) == hash(
        LineMapping("P1", "C1", origin=ChangeOrigin.ASSISTANT)
    )


def test_line_mapping_defaults_to_user_origin() -> None:
    assert LineMapping("P1", None).origin is ChangeOrigin.USER
