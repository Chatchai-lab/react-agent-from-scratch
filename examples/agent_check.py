"""Manueller Check der ReAct-Schleife mit dem echten Gemini (braucht GEMINI_API_KEY in .env).

Aufruf: python -m examples.agent_check
"""

from src.agent import Agent
from src.client import GeminiClient
from src.tools import registry

agent = Agent(GeminiClient(), registry, on_step=lambda step: print(f"[{step.kind}] {step.tool_name or ''} {step.tool_args or ''} {step.text}"))
result = agent.run("Was ist 15% von 240 und wer hat den Eiffelturm gebaut?")
print("\nAntwort:", result.answer)
print(f"Schritte: {len(result.steps)}, Runden: {result.iterations}, fertig: {result.finished}")
