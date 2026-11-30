# Beispiellauf

> **Hinweis:** Dieser Lauf zeigt den Ablauf und das Ausgabeformat. Das Modell ist hier ein **gescripteter Test-Client** und die Websuche eine Attrappe (kein Netzwerk). Der Taschenrechner und die Terminal-Ausgabe sind der echte Code. Einen Lauf mit echtem Gemini erzeugst du mit:
>
> ```bash
> python -m src.cli "Was ist 15% von 240 und wer hat den Eiffelturm gebaut?"
> ```
>
> und kannst ihn hier statt des Beispiels einfügen.

## Frage mit zwei Tools

```text
╭─────────────────────────────────────── Frage ────────────────────────────────────────╮
│ Was ist 15% von 240 und wer hat den Eiffelturm gebaut?                               │
╰──────────────────────────────────────────────────────────────────────────────────────╯
💭 Thought      Die Frage hat zwei Teile. Zuerst rechne ich 15% von 240.
🔧 Action       calculator(expression='0.15 * 240')
👁  Observation  36
💭 Thought      Jetzt suche ich, wer den Eiffelturm gebaut hat.
🔧 Action       web_search(query='Eiffelturm Erbauer')
👁  Observation  1. Eiffelturm – Wikipedia
   Der Eiffelturm wurde 1887 bis 1889 nach Plänen der Ingenieure Maurice Koechlin und 
Émile Nouguier von der Firma Gustave Eiffel für die Weltausstellung 1889 gebaut.
   https://de.wikipedia.org/wiki/Eiffelturm
╭────────────────────────────────────── Antwort ───────────────────────────────────────╮
│ 15% von 240 sind 36. Der Eiffelturm wurde 1887 bis 1889 von der Firma von Gustave    │
│ Eiffel gebaut, nach Plänen der Ingenieure Maurice Koechlin und Émile Nouguier.       │
╰──────────────────────────────────────────────────────────────────────────────────────╯
```

## Wie man das liest

1. **Thought** ist der Text, den das Modell zusammen mit einem Tool-Aufruf liefert: sein Plan für den nächsten Schritt.
2. **Action** ist der Tool-Aufruf, den das Modell vorschlägt. Ausgeführt wird er vom eigenen Code (`src/agent.py`).
3. **Observation** ist das Tool-Ergebnis. Es geht als `function_response` zurück an das Modell.
4. Die Schleife läuft, bis das Modell **ohne** weiteren Tool-Aufruf antwortet. Das ist die **Antwort**.

Hier waren es 3 Runden und damit 3 API-Aufrufe: zwei mit Tool-Aufruf, einer mit der finalen Antwort.
