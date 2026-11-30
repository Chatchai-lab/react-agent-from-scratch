"""Tests der ReAct-Schleife mit gefälschtem Client: kein Netzwerk, kein API-Key, kein Kontingent."""

from types import SimpleNamespace

import pytest
from google.genai import types

from src.agent import ACTION, ANSWER, ERROR, OBSERVATION, THOUGHT, WARNING, Agent
from src.errors import GeminiAPIError
from src.tools.base import Tool, ToolRegistry
from src.tools.calculator import calculator


# --- Hilfen: Antworten bauen wie das echte SDK sie liefert ---------------------------------

def make_response(parts, total_tokens=10):
    content = types.Content(role="model", parts=parts)
    return SimpleNamespace(
        candidates=[SimpleNamespace(content=content)],
        usage_metadata=SimpleNamespace(total_token_count=total_tokens),
    )


def text_part(text):
    return types.Part(text=text)


def call_part(name, args):
    return types.Part(function_call=types.FunctionCall(name=name, args=args))


class FakeClient:
    """Liefert vorbereitete Antworten der Reihe nach und merkt sich, was der Agent geschickt hat."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.sent_contents = []  # Verlauf zum Zeitpunkt jedes Aufrufs

    def send_message(self, contents, tools=None, system_instruction=None):
        self.sent_contents.append(list(contents))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class RecordingTool(Tool):
    """Tool, das Aufrufe mitschreibt (Ersatz für die Websuche, ohne Netzwerk)."""

    name = "web_search"
    description = "fake search"
    parameters = {
        "type": "object",
        "properties": {"query": {"type": "string"}},
        "required": ["query"],
    }

    def __init__(self, result="Gustave Eiffel"):
        self.result = result
        self.calls = []

    def run(self, args):
        self.calls.append(args)
        return self.result


class BrokenTool(Tool):
    name = "broken"
    description = "wirft immer"
    parameters = {"type": "object", "properties": {}}

    def run(self, args):
        raise RuntimeError("kaputt")


def kinds(result):
    return [step.kind for step in result.steps]


# --- Kernszenarien aus dem Issue ---------------------------------------------------------------

def test_function_call_runs_correct_tool_with_correct_args_and_returns_answer():
    search = RecordingTool()
    client = FakeClient([
        make_response([call_part("web_search", {"query": "Eiffelturm Erbauer"})]),
        make_response([text_part("Gustave Eiffel.")]),
    ])
    agent = Agent(client, ToolRegistry([search]))

    result = agent.run("Wer hat den Eiffelturm gebaut?")

    assert search.calls == [{"query": "Eiffelturm Erbauer"}]
    assert kinds(result) == [ACTION, OBSERVATION, ANSWER]
    assert result.answer == "Gustave Eiffel."
    assert result.finished is True
    assert result.iterations == 2


def test_tool_result_is_sent_back_as_function_response():
    client = FakeClient([
        make_response([call_part("calculator", {"expression": "0.15 * 240"})]),
        make_response([text_part("36")]),
    ])
    Agent(client, ToolRegistry([calculator])).run("15% von 240?")

    last_turn = client.sent_contents[1][-1]  # zweiter API-Aufruf: letzter Eintrag im Verlauf
    assert last_turn.role == "user"
    response = last_turn.parts[0].function_response
    assert response.name == "calculator"
    assert response.response == {"result": "36"}


def test_agent_uses_several_tools_for_one_question():
    search = RecordingTool()
    client = FakeClient([
        make_response([text_part("Erst rechnen."), call_part("calculator", {"expression": "0.15 * 240"})]),
        make_response([call_part("web_search", {"query": "Eiffelturm"})]),
        make_response([text_part("36, Gustave Eiffel.")]),
    ])
    result = Agent(client, ToolRegistry([calculator, search])).run("Frage mit zwei Teilen")

    assert kinds(result) == [THOUGHT, ACTION, OBSERVATION, ACTION, OBSERVATION, ANSWER]
    assert [s.tool_name for s in result.steps if s.kind == ACTION] == ["calculator", "web_search"]
    assert result.steps[2].text == "36"  # echte Calculator-Observation


def test_loop_stops_at_final_answer_without_extra_call():
    client = FakeClient([make_response([text_part("Hallo!")])])
    result = Agent(client, ToolRegistry([calculator])).run("Hi")

    assert len(client.sent_contents) == 1
    assert result.iterations == 1
    assert kinds(result) == [ANSWER]


def test_iteration_limit_aborts_in_controlled_way():
    endless = [make_response([call_part("calculator", {"expression": "1+1"})]) for _ in range(10)]
    client = FakeClient(endless)
    agent = Agent(client, ToolRegistry([calculator]), max_iterations=3)

    result = agent.run("Endlosschleife")

    assert result.finished is False
    assert result.iterations == 3
    assert "Abbruch" in result.answer
    assert kinds(result)[-1] == ERROR
    assert len(client.sent_contents) == 3  # genau das Limit, nicht mehr
    assert agent.contents == []  # Verlauf der abgebrochenen Frage wird zurückgerollt


def test_tool_error_is_passed_to_model_and_agent_continues():
    client = FakeClient([
        make_response([call_part("broken", {})]),
        make_response([text_part("Das Tool hat nicht funktioniert.")]),
    ])
    result = Agent(client, ToolRegistry([BrokenTool()])).run("Nutze das kaputte Tool")

    observation = next(s for s in result.steps if s.kind == OBSERVATION)
    assert observation.text.startswith("Fehler")
    assert "kaputt" in observation.text
    assert result.finished is True


# --- weitere Randfälle --------------------------------------------------------------------------

def test_unknown_tool_returns_error_with_available_tools():
    client = FakeClient([
        make_response([call_part("gibt_es_nicht", {})]),
        make_response([text_part("ok")]),
    ])
    result = Agent(client, ToolRegistry([calculator])).run("x")

    observation = next(s for s in result.steps if s.kind == OBSERVATION)
    assert "Unbekanntes Tool" in observation.text
    assert "calculator" in observation.text


def test_missing_required_field_is_reported_before_tool_runs():
    search = RecordingTool()
    client = FakeClient([
        make_response([call_part("web_search", {})]),
        make_response([text_part("ok")]),
    ])
    result = Agent(client, ToolRegistry([search])).run("x")

    assert search.calls == []  # run() wurde nie aufgerufen
    observation = next(s for s in result.steps if s.kind == OBSERVATION)
    assert "Pflichtfelder" in observation.text
    assert "query" in observation.text


def test_empty_response_is_handled():
    client = FakeClient([SimpleNamespace(candidates=[], usage_metadata=None)])
    agent = Agent(client, ToolRegistry([calculator]))

    result = agent.run("x")

    assert result.finished is False
    assert "keine Antwort" in result.answer
    assert agent.contents == []


def test_history_is_kept_between_questions():
    client = FakeClient([
        make_response([text_part("Antwort 1")]),
        make_response([text_part("Antwort 2")]),
    ])
    agent = Agent(client, ToolRegistry([calculator]))

    agent.run("Frage 1")
    agent.run("Frage 2")

    second_call = client.sent_contents[1]
    assert [c.role for c in second_call] == ["user", "model", "user"]
    assert second_call[0].parts[0].text == "Frage 1"


def test_api_error_propagates_and_history_is_rolled_back():
    client = FakeClient([GeminiAPIError("Rate Limit")])
    agent = Agent(client, ToolRegistry([calculator]))

    with pytest.raises(GeminiAPIError):
        agent.run("x")

    assert agent.contents == []


def test_usage_warning_is_emitted_once():
    client = FakeClient([
        make_response([call_part("calculator", {"expression": "1+1"})]),
        make_response([call_part("calculator", {"expression": "1+1"})]),
        make_response([text_part("fertig")]),
    ])
    result = Agent(client, ToolRegistry([calculator]), max_calls=2).run("x")

    assert kinds(result).count(WARNING) == 1


def test_on_step_receives_every_step_live():
    seen = []
    client = FakeClient([
        make_response([call_part("calculator", {"expression": "2*3"})]),
        make_response([text_part("6")]),
    ])
    result = Agent(client, ToolRegistry([calculator]), on_step=seen.append).run("x")

    assert seen == result.steps
