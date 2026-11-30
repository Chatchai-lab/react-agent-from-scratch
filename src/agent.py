"""Die ReAct-Schleife (Reasoning -> Action -> Observation), bewusst ohne Framework.

Das Modell hat kein Gedächtnis: Bei jedem API-Aufruf schicken wir den kompletten Verlauf
(`self.contents`) mit. Die Schleife sieht so aus:

    Frage in den Verlauf  ->  Modell fragen  ->  Antwort in den Verlauf
        -> enthält sie Function-Calls?  nein: fertig, das ist die finale Antwort
                                        ja:   Tool ausführen (Action), Ergebnis als
                                              function_response zurück in den Verlauf
                                              (Observation), wieder von vorn
"""

from dataclasses import dataclass, field
from typing import Callable

from google.genai import types

from src.usage import DEFAULT_MAX_CALLS, DEFAULT_MAX_TOKENS, UsageTracker

DEFAULT_MAX_ITERATIONS = 10

# Art eines Schritts im Verlaufs-Log
THOUGHT = "thought"
ACTION = "action"
OBSERVATION = "observation"
ANSWER = "answer"
ERROR = "error"
WARNING = "warning"

SYSTEM_INSTRUCTION = """Du bist ein Assistent, der Aufgaben Schritt für Schritt löst und dafür Tools benutzen kann.

Vorgehen:
1. Überlege, was du wissen oder berechnen musst, bevor du antwortest.
2. Rechne nie im Kopf. Nutze für jede Berechnung das Tool "calculator".
3. Nutze "web_search" für Fakten, die du nicht sicher weißt oder die sich ändern können.
4. Nutze "read_file" und "write_file" nur, wenn der Nutzer Dateien erwähnt. Pfade sind relativ zum Ordner "workspace".
5. Hat die Frage mehrere Teile, rufe die Tools nacheinander auf. Wiederhole keinen Aufruf mit denselben Argumenten.
6. Wenn du genug weißt, antworte direkt und knapp, ohne weiteren Tool-Aufruf. Antworte in der Sprache des Nutzers.

Meldet ein Tool einen Fehler, korrigiere den Aufruf oder erkläre dem Nutzer, was nicht geklappt hat."""


@dataclass
class Step:
    """Ein Eintrag im Verlaufs-Log, aus dem auch die CLI live liest."""

    kind: str
    text: str = ""
    tool_name: str | None = None
    tool_args: dict | None = None


@dataclass
class AgentResult:
    answer: str
    steps: list[Step] = field(default_factory=list)
    iterations: int = 0
    finished: bool = True  # False, wenn das Iterations-Limit oder ein Fehler abgebrochen hat


class Agent:
    def __init__(
        self,
        client,
        registry,
        max_iterations: int = DEFAULT_MAX_ITERATIONS,
        system_instruction: str = SYSTEM_INSTRUCTION,
        on_step: Callable[[Step], None] | None = None,
        max_calls: int = DEFAULT_MAX_CALLS,
        max_tokens: int = DEFAULT_MAX_TOKENS,
    ):
        self.client = client
        self.registry = registry
        self.max_iterations = max_iterations
        self.system_instruction = system_instruction
        self.on_step = on_step
        self.usage = UsageTracker(max_calls=max_calls, max_tokens=max_tokens)  # gilt für die ganze Session
        self.contents: list[types.Content] = []  # Konversationsverlauf, bleibt zwischen Fragen erhalten

    def reset(self) -> None:
        self.contents = []

    def run(self, question: str) -> AgentResult:
        steps: list[Step] = []

        def record(step: Step) -> None:
            steps.append(step)
            if self.on_step:
                self.on_step(step)

        start = len(self.contents)  # Stand vor dieser Frage, für das Zurückrollen bei Abbruch
        self.contents.append(types.Content(role="user", parts=[types.Part(text=question)]))
        tools = [self.registry.as_gemini_tool()]

        try:
            for iteration in range(1, self.max_iterations + 1):
                response = self.client.send_message(
                    self.contents, tools=tools, system_instruction=self.system_instruction
                )

                for warning in self.usage.record(response):
                    record(Step(WARNING, warning))

                content = self._model_content(response)
                if content is None:
                    message = self._describe_empty_response(response)
                    record(Step(ERROR, message))
                    del self.contents[start:]
                    return AgentResult(message, steps, iteration, finished=False)

                # Die Modell-Antwort unverändert in den Verlauf legen (auch interne Felder wie
                # Signaturen von Function-Calls bleiben so erhalten).
                self.contents.append(content)

                parts = content.parts or []
                function_calls = [p.function_call for p in parts if p.function_call]
                texts = [p.text for p in parts if p.text]

                if not function_calls:
                    answer = "\n".join(texts).strip()
                    record(Step(ANSWER, answer))
                    return AgentResult(answer, steps, iteration, finished=True)

                # Text, der zusammen mit einem Tool-Aufruf kommt, ist der "Thought".
                for text in texts:
                    record(Step(THOUGHT, text.strip()))

                response_parts = []
                for call in function_calls:
                    args = dict(call.args or {})
                    record(Step(ACTION, tool_name=call.name, tool_args=args))
                    observation = self._execute_tool(call.name, args)
                    record(Step(OBSERVATION, observation, tool_name=call.name))
                    response_parts.append(
                        types.Part.from_function_response(name=call.name, response={"result": observation})
                    )

                # Alle Ergebnisse dieser Runde gehören in EINEN Content-Eintrag.
                self.contents.append(types.Content(role="user", parts=response_parts))

            message = (
                f"Abbruch: Nach {self.max_iterations} Schritten gibt es noch keine finale Antwort. "
                "Stelle die Frage genauer oder erhöhe das Limit (max_iterations)."
            )
            record(Step(ERROR, message))
            del self.contents[start:]
            return AgentResult(message, steps, self.max_iterations, finished=False)
        except BaseException:
            # API-Fehler, Strg+C usw.: Verlauf nicht halb fertig liegen lassen.
            del self.contents[start:]
            raise

    def _execute_tool(self, name: str, args: dict) -> str:
        """Führt ein Tool aus. Fehler gehen als Text an das Modell zurück, damit es korrigieren kann."""
        if name not in self.registry.names():
            return f"Fehler: Unbekanntes Tool '{name}'. Verfügbar: {', '.join(self.registry.names())}."
        tool = self.registry.get(name)
        missing = tool.missing_args(args)
        if missing:
            return (
                f"Fehler: Für das Tool '{name}' fehlen Pflichtfelder: {', '.join(missing)}. "
                "Rufe es erneut mit allen Pflichtfeldern auf."
            )
        try:
            return str(tool.run(args))
        except Exception as e:
            return f"Fehler: Tool '{name}' ist mit {type(e).__name__} fehlgeschlagen: {e}"

    @staticmethod
    def _model_content(response):
        candidates = getattr(response, "candidates", None)
        if not candidates:
            return None
        return getattr(candidates[0], "content", None)

    @staticmethod
    def _describe_empty_response(response) -> str:
        candidates = getattr(response, "candidates", None)
        reason = getattr(candidates[0], "finish_reason", None) if candidates else None
        feedback = getattr(response, "prompt_feedback", None)
        details = f" (finish_reason: {reason})" if reason else ""
        if feedback and getattr(feedback, "block_reason", None):
            details = f" (blockiert: {feedback.block_reason})"
        return f"Das Modell hat keine Antwort geliefert{details}."
