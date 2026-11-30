import builtins
import io
from types import SimpleNamespace

from google.genai import types
from rich.console import Console

import src.cli as cli
from src.agent import ACTION, ANSWER, OBSERVATION, THOUGHT, Agent, Step
from src.errors import GeminiAPIError
from src.tools.calculator import calculator
from src.tools.base import ToolRegistry


def make_console():
    return Console(file=io.StringIO(), width=100, force_terminal=False, record=True)


def text_response(text):
    content = types.Content(role="model", parts=[types.Part(text=text)])
    return SimpleNamespace(candidates=[SimpleNamespace(content=content)], usage_metadata=None)


def tool_response(name, args):
    part = types.Part(function_call=types.FunctionCall(name=name, args=args))
    content = types.Content(role="model", parts=[part])
    return SimpleNamespace(candidates=[SimpleNamespace(content=content)], usage_metadata=None)


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)

    def send_message(self, contents, tools=None, system_instruction=None):
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def patch_agent(monkeypatch, responses):
    """Lässt die CLI einen Agenten mit gefälschtem Client bauen (kein API-Key nötig)."""

    def fake_build_agent(console, max_iterations):
        return Agent(
            FakeClient(responses),
            ToolRegistry([calculator]),
            max_iterations=max_iterations,
            on_step=lambda step: cli.render_step(console, step),
        )

    monkeypatch.setattr(cli, "build_agent", fake_build_agent)


def test_format_args_is_readable_not_json():
    assert cli.format_args({"expression": "12*8"}) == "expression='12*8'"
    assert cli.format_args(None) == ""


def test_shorten_cuts_long_text_and_says_how_much():
    assert cli.shorten("kurz") == "kurz"
    shortened = cli.shorten("a" * 700, limit=100)
    assert shortened.startswith("a" * 100)
    assert "+600 Zeichen" in shortened


def test_each_step_kind_has_its_own_label_and_color():
    console = make_console()
    cli.render_step(console, Step(THOUGHT, "ich überlege"))
    cli.render_step(console, Step(ACTION, tool_name="calculator", tool_args={"expression": "1+1"}))
    cli.render_step(console, Step(OBSERVATION, "2", tool_name="calculator"))
    cli.render_step(console, Step(ANSWER, "Das Ergebnis ist 2."))
    output = console.export_text()

    assert "Thought" in output and "ich überlege" in output
    assert "Action" in output and "calculator(expression='1+1')" in output
    assert "Observation" in output
    assert "Antwort" in output and "Das Ergebnis ist 2." in output


def test_square_brackets_in_tool_output_are_not_treated_as_markup():
    console = make_console()
    cli.render_step(console, Step(OBSERVATION, "Ergebnis [red]nicht rot[/red] [bold]", tool_name="x"))

    assert "[red]nicht rot[/red] [bold]" in console.export_text()


def test_single_question_prints_steps_and_returns_zero(monkeypatch, capsys):
    patch_agent(monkeypatch, [
        tool_response("calculator", {"expression": "12*8"}),
        text_response("12*8 ist 96."),
    ])

    exit_code = cli.main(["Wie viel ist 12*8?"])

    out = capsys.readouterr().out
    assert exit_code == 0
    assert "calculator(expression='12*8')" in out
    assert "96" in out


def test_interactive_mode_handles_two_questions_in_one_session(monkeypatch, capsys):
    patch_agent(monkeypatch, [text_response("Antwort eins"), text_response("Antwort zwei")])
    inputs = iter(["erste Frage", "", "zweite Frage", "exit"])
    monkeypatch.setattr(builtins, "input", lambda *args, **kwargs: next(inputs))

    exit_code = cli.main([])

    out = capsys.readouterr().out
    assert exit_code == 0
    assert "Antwort eins" in out and "Antwort zwei" in out


def test_ctrl_c_at_prompt_ends_session_cleanly(monkeypatch, capsys):
    patch_agent(monkeypatch, [])

    def raise_interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(builtins, "input", raise_interrupt)

    assert cli.main([]) == 0
    assert "Tschüss" in capsys.readouterr().out


def test_api_error_shows_clear_message_not_traceback(monkeypatch, capsys):
    patch_agent(monkeypatch, [GeminiAPIError("Rate Limit erreicht (Code 429)")])

    exit_code = cli.main(["Hallo"])

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "Rate Limit erreicht" in captured.out
    assert "Traceback" not in captured.out + captured.err
