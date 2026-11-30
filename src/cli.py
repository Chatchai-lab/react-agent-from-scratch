"""Terminal-Interface für den Agenten.

Einzelfrage:   python -m src.cli "Wie viel ist 12*8 und was ist die Hauptstadt von Peru?"
Interaktiv:    python -m src.cli            (oder mit -i nach der ersten Frage weitermachen)
"""

import argparse
import sys

from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from src.agent import (
    ACTION,
    ANSWER,
    DEFAULT_MAX_ITERATIONS,
    ERROR,
    OBSERVATION,
    THOUGHT,
    WARNING,
    Agent,
    Step,
)
from src.errors import GeminiAPIError

MAX_OBSERVATION_CHARS = 600
EXIT_WORDS = {"exit", "quit", "q", ":q"}

# Farben und Beschriftung pro Schritt-Art
STYLES = {
    THOUGHT: ("💭 Thought    ", "magenta"),
    ACTION: ("🔧 Action     ", "yellow"),
    OBSERVATION: ("👁  Observation", "cyan"),
    ERROR: ("⚠  Hinweis    ", "red"),
    WARNING: ("⚠  Warnung    ", "yellow"),
}


def format_args(args: dict | None) -> str:
    """{'expression': '12*8'} -> expression='12*8' (kein rohes JSON in der Ausgabe)."""
    return ", ".join(f"{key}={value!r}" for key, value in (args or {}).items())


def shorten(text: str, limit: int = MAX_OBSERVATION_CHARS) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    return f"{text[:limit].rstrip()} … (+{len(text) - limit} Zeichen)"


def render_step(console: Console, step: Step) -> None:
    """Zeigt einen Schritt an. Text-Objekte statt Markup-Strings: Klammern wie [red] in
    Tool-Ergebnissen werden so nicht versehentlich als Formatierung gelesen."""
    if step.kind == ANSWER:
        console.print(Panel(Text(step.text), title="Antwort", border_style="green"))
        return

    label, color = STYLES[step.kind]
    if step.kind == ACTION:
        body = f"{step.tool_name}({format_args(step.tool_args)})"
    elif step.kind == OBSERVATION:
        body = shorten(step.text)
    else:
        body = step.text
    console.print(Text.assemble((label + "  ", f"bold {color}"), (body, color)))


def build_agent(console: Console, max_iterations: int) -> Agent | None:
    """Erzeugt den Agenten. Der Client wird erst hier importiert, damit --help und Tests
    auch ohne API-Key funktionieren."""
    try:
        from src.client import GeminiClient
    except RuntimeError as e:  # src.config meldet einen fehlenden GEMINI_API_KEY
        console.print(Text(str(e), style="bold red"))
        return None
    from src.tools import registry

    return Agent(
        GeminiClient(),
        registry,
        max_iterations=max_iterations,
        on_step=lambda step: render_step(console, step),
    )


def ask(agent: Agent, console: Console, question: str) -> bool:
    """Stellt eine Frage. True, wenn eine Antwort kam, False bei Fehler oder Abbruch."""
    try:
        return agent.run(question).finished
    except KeyboardInterrupt:
        console.print(Text("\nAbgebrochen.", style="yellow"))
        return False
    except GeminiAPIError as e:
        console.print(Text(f"API-Fehler: {e}", style="bold red"))
        return False
    except Exception as e:  # letzte Absicherung: nie einen Stacktrace zeigen
        console.print(Text(f"Unerwarteter Fehler ({type(e).__name__}): {e}", style="bold red"))
        return False


def interactive_loop(agent: Agent, console: Console) -> None:
    console.print(Text("Interaktiver Modus: Der Agent merkt sich die Unterhaltung. "
                       "Beenden mit 'exit' oder Strg+C.", style="dim"))
    while True:
        try:
            question = console.input("[bold blue]Frage>[/] ").strip()
        except (KeyboardInterrupt, EOFError):
            console.print(Text("\nTschüss!", style="dim"))
            return
        if question.lower() in EXIT_WORDS:
            console.print(Text("Tschüss!", style="dim"))
            return
        if question:
            ask(agent, console, question)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.cli", description="ReAct-Agent im Terminal")
    parser.add_argument("question", nargs="*", help="Frage an den Agenten (ohne Angabe: interaktiver Modus)")
    parser.add_argument("-i", "--interactive", action="store_true",
                        help="nach der ersten Frage im interaktiven Modus weitermachen")
    parser.add_argument("--max-steps", type=int, default=DEFAULT_MAX_ITERATIONS,
                        help=f"maximale Schleifen-Durchläufe (Standard {DEFAULT_MAX_ITERATIONS})")
    args = parser.parse_args(argv)

    console = Console()
    agent = build_agent(console, args.max_steps)
    if agent is None:
        return 1

    question = " ".join(args.question).strip()
    if question:
        console.print(Panel(Text(question), title="Frage", border_style="blue"))
        if not ask(agent, console, question) and not args.interactive:
            return 1
        if args.interactive:
            interactive_loop(agent, console)
    else:
        interactive_loop(agent, console)
    return 0


if __name__ == "__main__":
    sys.exit(main())
