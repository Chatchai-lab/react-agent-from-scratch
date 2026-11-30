from unittest.mock import patch

import httpx
import pytest
from google.genai import errors

from src.client import GeminiClient
from src.errors import GeminiAPIError


class FakeAPIError(errors.APIError):
    """APIError ohne den SDK-Konstruktor, damit der Test nicht von dessen Signatur abhängt."""

    def __init__(self, code: int, message: str = "fehler"):
        Exception.__init__(self, message)
        self.code = code
        self.message = message


@pytest.fixture
def client_and_calls():
    sleeps = []
    with patch("src.client.genai.Client") as mock_genai_client:
        generate = mock_genai_client.return_value.models.generate_content
        client = GeminiClient(api_key="test", sleep=sleeps.append)
        yield client, generate, sleeps


def test_returns_response_without_retry(client_and_calls):
    client, generate, sleeps = client_and_calls
    generate.return_value = "antwort"
    assert client.send_message("hallo") == "antwort"
    assert generate.call_count == 1
    assert sleeps == []


def test_rate_limit_is_retried_with_backoff(client_and_calls):
    client, generate, sleeps = client_and_calls
    generate.side_effect = [FakeAPIError(429), FakeAPIError(429), "antwort"]
    assert client.send_message("hallo") == "antwort"
    assert generate.call_count == 3
    assert sleeps == [1.0, 2.0]


def test_gives_up_after_three_attempts_with_clear_message(client_and_calls):
    client, generate, sleeps = client_and_calls
    generate.side_effect = FakeAPIError(429)
    with pytest.raises(GeminiAPIError, match="Rate Limit"):
        client.send_message("hallo")
    assert generate.call_count == 3


def test_invalid_api_key_is_not_retried(client_and_calls):
    client, generate, sleeps = client_and_calls
    generate.side_effect = FakeAPIError(400, "API key not valid. Please pass a valid API key.")
    with pytest.raises(GeminiAPIError, match="GEMINI_API_KEY"):
        client.send_message("hallo")
    assert generate.call_count == 1
    assert sleeps == []


def test_network_error_is_retried(client_and_calls):
    client, generate, sleeps = client_and_calls
    generate.side_effect = [httpx.ConnectError("kein Netz"), "antwort"]
    assert client.send_message("hallo") == "antwort"
    assert sleeps == [1.0]


def test_persistent_network_error_gives_clear_message(client_and_calls):
    client, generate, sleeps = client_and_calls
    generate.side_effect = httpx.ConnectError("kein Netz")
    with pytest.raises(GeminiAPIError, match="Netzwerkfehler"):
        client.send_message("hallo")
