import logging
import time

import httpx
from google import genai
from google.genai import errors, types

from src.config import GEMINI_API_KEY
from src.errors import GeminiAPIError

MODEL = "gemini-2.5-flash"

MAX_ATTEMPTS = 3
BASE_DELAY_SECONDS = 1.0  # Wartezeit vor Versuch 2, danach verdoppelt: 1s, 2s
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}  # Rate Limit und Serverprobleme sind meist vorübergehend

logger = logging.getLogger(__name__)


def describe_api_error(error: errors.APIError) -> str:
    code = error.code
    message = getattr(error, "message", None) or str(error)
    if code in (401, 403) or (code == 400 and "api key" in message.lower()):
        return f"Der API-Key wurde abgelehnt (Code {code}). Prüfe GEMINI_API_KEY in der .env-Datei."
    if code == 429:
        return (
            "Rate Limit erreicht (Code 429): Das Minuten- oder Tageslimit des kostenlosen Tiers ist "
            "ausgeschöpft. Warte etwas und versuche es erneut."
        )
    if code is not None and code >= 500:
        return f"Der Gemini-Server hat gerade ein Problem (Code {code}). Versuche es später erneut."
    return f"Die Anfrage wurde abgelehnt (Code {code}): {message}"


class GeminiClient:
    def __init__(self, api_key: str = GEMINI_API_KEY, model: str = MODEL, sleep=time.sleep):
        self.model = model
        self._client = genai.Client(api_key=api_key)
        self._sleep = sleep  # austauschbar, damit Tests nicht echt warten müssen

    def send_message(self, contents, tools=None, system_instruction=None):
        config = types.GenerateContentConfig(
            tools=tools,
            system_instruction=system_instruction,
        )
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                return self._client.models.generate_content(
                    model=self.model,
                    contents=contents,
                    config=config,
                )
            except errors.APIError as e:
                if e.code not in RETRYABLE_STATUS_CODES or attempt == MAX_ATTEMPTS:
                    raise GeminiAPIError(describe_api_error(e)) from e
                self._wait_before_retry(attempt, f"API-Fehler {e.code}")
            except (httpx.TransportError, ConnectionError, TimeoutError) as e:
                if attempt == MAX_ATTEMPTS:
                    raise GeminiAPIError(
                        f"Netzwerkfehler beim Aufruf der Gemini-API ({type(e).__name__}). "
                        "Prüfe die Internetverbindung."
                    ) from e
                self._wait_before_retry(attempt, f"Netzwerkfehler {type(e).__name__}")

    def _wait_before_retry(self, attempt: int, reason: str) -> None:
        delay = BASE_DELAY_SECONDS * 2 ** (attempt - 1)
        logger.warning("%s, neuer Versuch in %.0f s (Versuch %d von %d)", reason, delay, attempt + 1, MAX_ATTEMPTS)
        self._sleep(delay)
