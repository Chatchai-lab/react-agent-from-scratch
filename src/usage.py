"""Zählt API-Aufrufe und Tokens einer Session und warnt bei Überschreitung.

Der kostenlose Gemini-Tier hat Minuten- und Tageslimits. Wichtig: Bei jedem Aufruf schicken wir
den ganzen Verlauf mit, deshalb wachsen die Tokens pro Aufruf mit jeder Runde.
"""

from dataclasses import dataclass, field

DEFAULT_MAX_CALLS = 30
DEFAULT_MAX_TOKENS = 100_000


@dataclass
class UsageTracker:
    max_calls: int = DEFAULT_MAX_CALLS
    max_tokens: int = DEFAULT_MAX_TOKENS
    calls: int = 0
    tokens: int = 0
    _warned: set = field(default_factory=set)

    def record(self, response) -> list[str]:
        """Verbucht einen Aufruf und gibt neue Warnungen zurück (jede Warnung nur einmal)."""
        self.calls += 1
        metadata = getattr(response, "usage_metadata", None)
        total = getattr(metadata, "total_token_count", None)
        if isinstance(total, int):
            self.tokens += total

        warnings = []
        if self.calls >= self.max_calls and "calls" not in self._warned:
            self._warned.add("calls")
            warnings.append(
                f"{self.calls} API-Aufrufe in dieser Session (Warnschwelle {self.max_calls}). "
                "Das Tageskontingent des Free-Tiers ist begrenzt."
            )
        if self.tokens >= self.max_tokens and "tokens" not in self._warned:
            self._warned.add("tokens")
            warnings.append(
                f"{self.tokens} Tokens in dieser Session (Warnschwelle {self.max_tokens}). "
                "Lange Verläufe kosten bei jedem Aufruf mehr."
            )
        return warnings
