import pytest

from app.domain.cpf import is_valid_cpf, mask_cpf, normalize_cpf


@pytest.mark.parametrize("cpf", ["52998224725", "11144477735"])
def test_valid_cpf(cpf: str) -> None:
    assert is_valid_cpf(cpf)


@pytest.mark.parametrize(
    "cpf",
    ["52998224724", "11111111111", "1234567890", "123456789012", "5299822472a", ""],
    ids=["digito-errado", "repetido", "curto", "longo", "letra", "vazio"],
)
def test_invalid_cpf(cpf: str) -> None:
    assert not is_valid_cpf(cpf)


def test_normalize_and_mask() -> None:
    assert normalize_cpf("529.982.247-25") == "52998224725"
    assert mask_cpf("52998224725") == "***.982.247-**"
