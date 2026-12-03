import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import Settings

COMPOSE_FILE = Path(__file__).parents[2] / "docker-compose.yml"


def build_settings(api_key: str) -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://unused",
        api_key=api_key,
        asaas_api_key="$aact_hmlg_chave_falsa",
        asaas_webhook_token="t" * 32,
    )


def test_api_key_shorter_than_32_characters_is_rejected() -> None:
    with pytest.raises(ValidationError) as exc_info:
        build_settings("a" * 31)

    assert exc_info.value.errors()[0]["loc"] == ("api_key",)


def test_api_key_with_32_characters_is_accepted() -> None:
    assert build_settings("a" * 32).api_key.get_secret_value() == "a" * 32


def test_compose_publishes_ports_only_on_localhost() -> None:
    # Uma porta publicada sem IP ("5433:5432") fica aberta para qualquer aparelho da rede.
    mappings = re.findall(r'^\s*-\s*"([^"]+:\d+)"\s*$', COMPOSE_FILE.read_text(), re.MULTILINE)

    assert mappings, "nenhuma porta encontrada no docker-compose.yml"
    for mapping in mappings:
        assert mapping.startswith("127.0.0.1:"), mapping
