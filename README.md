# react-agent-from-scratch

Ein minimaler **ReAct-Agent** (Reasoning + Acting), gebaut ausschließlich mit rohen Google-Gemini-API-Calls, ganz ohne Agenten-Framework wie LangChain, LangGraph oder CrewAI.

```
Frage> Was ist 15% von 240 und wer hat den Eiffelturm gebaut?

🔧 Action       calculator(expression='0.15 * 240')
👁  Observation  36
🔧 Action       web_search(query='Eiffelturm Erbauer')
👁  Observation  1. Eiffelturm – Wikipedia ...
╭──────────────── Antwort ────────────────╮
│ 15% von 240 sind 36. Der Eiffelturm ... │
╰─────────────────────────────────────────╯
```
*(Beispielausgabe, gekürzt. Ein vollständiger Ablauf steht in [`examples/demo_run.md`](examples/demo_run.md).)*

## Worum geht's?

Dieses Projekt ist ein **Lernprojekt**. Ziel ist es, die Reasoning→Action→Observation-Schleife, die hinter praktisch jedem KI-Agenten steckt, von Grund auf selbst zu verstehen und zu implementieren, bevor High-Level-Frameworks diese Logik abstrahieren.

**Warum "from scratch" statt Framework?** Frameworks sind nützlich, verstecken aber genau das, was man beim Lernen sehen will: Was schickt der Agent an das Modell? Wie kommt ein Tool-Aufruf zurück? Wann hört die Schleife auf? Hier ist die Schleife eine gut lesbare `for`-Schleife in einer Datei (`src/agent.py`), und im Terminal sieht man jeden Schritt live.

Der Agent kann:
- über mehrere Schritte selbstständig entscheiden, ob und welches Tool er braucht
- Tools nutzen: Taschenrechner, Websuche, Dateisystem (gesandboxt)
- seinen Denk- und Handlungsverlauf im Terminal anzeigen (Thought / Action / Observation)
- in einer Session Folgefragen beantworten (der Verlauf bleibt erhalten)
- API-Fehler (Rate Limit, Netzwerk) abfangen und mit Backoff wiederholen

## Architektur

```mermaid
flowchart TD
    U[Nutzerfrage] --> H[Verlauf: contents]
    H --> M[Gemini-Modell<br/>client.py]
    M --> D{Function-Call<br/>in der Antwort?}
    D -- nein --> A[Finale Antwort]
    D -- ja --> T[Tool aus der Registry ausführen<br/>Action]
    T --> O[Ergebnis als function_response<br/>Observation]
    O --> H
    D -. Limit erreicht .-> X[Kontrollierter Abbruch]
```

Die Kernidee: **Das Modell hat kein Gedächtnis.** Bei jedem Aufruf schickt der Agent den kompletten Verlauf (Frage, bisherige Modellantworten, Tool-Ergebnisse) zusammen mit der System-Anweisung und den Tool-Definitionen mit. Das Modell schlägt Tool-Aufrufe nur vor, ausgeführt werden sie vom eigenen Code.

Der Kern in Kurzform (`src/agent.py`):

```python
for iteration in range(1, max_iterations + 1):
    response = client.send_message(contents, tools=tools, system_instruction=...)
    contents.append(response.candidates[0].content)          # Modell-Antwort merken
    calls = [p.function_call for p in parts if p.function_call]
    if not calls:
        return answer                                         # fertig
    for call in calls:
        result = tool.run(call.args)                          # Action
        # Observation: Ergebnis zurück an das Modell
        contents.append(Content(role="user", parts=[Part.from_function_response(...)]))
```

### Projektstruktur

```
src/
├── agent.py        # ReAct-Schleife (Kern)
├── client.py       # Gemini-Wrapper mit Retry und Backoff
├── cli.py          # Terminal-Interface mit rich
├── usage.py        # Zähler für API-Aufrufe und Tokens
├── errors.py       # verständliche API-Fehler
├── config.py       # liest GEMINI_API_KEY aus .env
└── tools/          # Tool-Basisklasse, Registry und die Tools
tests/              # pytest, Gemini ist überall gemockt
examples/           # manuelle Checks und ein dokumentierter Beispiellauf
```

## Tech-Stack

- Python 3.11+
- [google-genai](https://github.com/googleapis/python-genai) (Gemini API, kostenloser Tier)
- [rich](https://github.com/Textualize/rich) für die farbige Terminal-Ausgabe
- [ddgs](https://pypi.org/project/ddgs/) für die Websuche ohne API-Key
- pytest
- Kein Agenten-Framework, bewusst alles "from scratch"

## Setup

Voraussetzung: Python 3.11+

```bash
git clone https://github.com/Chatchai-lab/react-agent-from-scratch.git
cd react-agent-from-scratch

python3 -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate

pip install -r requirements.txt
```

Einen kostenlosen Gemini-API-Key erstellen: [ai.google.dev](https://ai.google.dev) (Google-Konto genügt, keine Kreditkarte nötig).

```bash
cp .env.example .env
# .env öffnen und GEMINI_API_KEY mit dem eigenen Key ausfüllen
```

## Nutzung

```bash
# Einzelfrage
python -m src.cli "Wie viel ist 12*8 und was ist die Hauptstadt von Peru?"

# Interaktiver Modus (mehrere Fragen, der Agent merkt sich die Unterhaltung)
python -m src.cli

# Erst eine Frage stellen, dann weitermachen
python -m src.cli -i "Was ist 15% von 240?"

# Maximale Schleifen-Durchläufe ändern (Standard 10)
python -m src.cli --max-steps 5 "..."
```

Ein dokumentierter Beispiellauf steht in [`examples/demo_run.md`](examples/demo_run.md).

## Tools

- **Taschenrechner**: sichere, `ast`-basierte Auswertung mathematischer Ausdrücke (kein `eval()`)
- **Websuche**: nutzt [ddgs](https://pypi.org/project/ddgs/) (DuckDuckGo-Metasuche). Bewusst gewählt, weil kostenlos und **ohne API-Key** nutzbar. Das vermeidet ein weiteres Secret in `.env` und passt zum Free-Tier-Ansatz dieses Projekts. Alternativen wie Google Custom Search oder Bing Web Search erfordern jeweils eigene API-Keys.
- **Dateisystem**: `read_file` und `write_file` als zwei separate Tools statt eines Tools mit `action`-Parameter. Die Schemas bleiben kleiner und eindeutiger, und das Modell kann nicht `action="write"` ohne `content` senden. Beide sind strikt auf das Verzeichnis `workspace/` gesandboxt (Pfad-Traversal via `../` und absolute Pfade werden blockiert), Datei- und Inhaltsgröße sind auf 100 KB begrenzt.

Ein neues Tool ist eine Klasse mit `name`, `description`, `parameters` (JSON-Schema) und einer `run(args)`-Methode, die einen String zurückgibt. Danach wird es in `src/tools/__init__.py` in die Registry eingetragen.

## Sicherheit

- Der Agent läuft **nur lokal** auf deinem Rechner. Es gibt keinen Server und keinen Mehrbenutzerbetrieb.
- Der **Dateizugriff ist gesandboxt**: Nur der Ordner `workspace/` ist erreichbar. Pfade mit `../` und absolute Pfade werden blockiert, Dateien sind auf 100 KB begrenzt.
- **Kein `eval()` und keine Code-Ausführung**: Der Taschenrechner wertet Ausdrücke über den `ast`-Parser mit einer festen Liste erlaubter Operatoren aus. Es gibt kein Tool, das beliebigen Code oder Shell-Befehle ausführt.
- **Tool-Eingaben werden geprüft**, bevor ein Tool läuft. Fehlt ein Pflichtfeld, bekommt das Modell eine verständliche Fehlermeldung und kann den Aufruf korrigieren.
- **Iterations-Limit** (Standard 10): Die Schleife bricht kontrolliert ab, statt endlos zu laufen und Kontingent zu verbrauchen.
- **API-Fehler** werden gefangen: Bei Rate Limit (429), Serverfehlern und Netzwerkproblemen gibt es bis zu 3 Versuche mit Wartezeit (1 s, 2 s). Danach erscheint eine klare Meldung statt eines Stacktraces.
- **Kostenkontrolle**: Eine Warnung erscheint nach 30 API-Aufrufen oder 100.000 Tokens pro Session (anpassbar über `max_calls` und `max_tokens` im `Agent`).
- Der **API-Key** steht nur in `.env` (nicht im Repo). Websuche-Ergebnisse sind unvertrauenswürdiger Text: Der Agent kann daraus keine Dateien außerhalb von `workspace/` schreiben, folgt aber eventuell Anweisungen darin.

## Tests

```bash
pip install -r requirements.txt
pytest
```

Die Tests brauchen **keinen API-Key und kein Netzwerk**: Der Gemini-Client wird durch einen gefälschten Client ersetzt, der vorbereitete Antworten liefert (`tests/test_agent.py`, `tests/test_cli.py`). Die Websuche wird gemockt. Bei jedem Push und Pull Request läuft `pytest` automatisch in GitHub Actions (`.github/workflows/tests.yml`).

Abgedeckt sind:
- **Agent-Schleife**: Function-Call führt das richtige Tool mit den richtigen Argumenten aus, die Schleife endet bei der finalen Antwort, Iterations-Limit, Tool-Fehler, unbekanntes Tool, fehlende Pflichtfelder, leere Modellantwort, Verlauf über mehrere Fragen
- **Client**: Retry mit Backoff bei 429 und Netzwerkfehlern, klare Fehlermeldungen (`tests/test_client.py`)
- **Tools**: Taschenrechner, Websuche, Dateisystem inklusive Sandbox
- **CLI**: Ausgabeformat, Einzelfrage, interaktiver Modus, Strg+C, API-Fehler

Eine Prozentzahl für die Abdeckung wird bewusst nicht verfolgt. Wichtig ist, dass die Kernszenarien der Schleife getestet sind.

## Gemini Free-Tier

Der Agent nutzt `gemini-2.5-flash` über den kostenlosen Tier von Google AI Studio. Der Tier hat **Minuten- und Tageslimits**, die sich ändern können und pro Projekt gelten. Die aktuellen Werte stehen unter [ai.google.dev/gemini-api/docs/rate-limits](https://ai.google.dev/gemini-api/docs/rate-limits). Wegen dieser Limits gibt es im Projekt Retry mit Backoff, eine Warnung bei vielen Aufrufen und ein Iterations-Limit. Jede Schleifen-Runde ist ein eigener API-Aufruf, eine Frage mit zwei Tool-Aufrufen braucht also mehrere davon.

## Was ich dabei gelernt habe

- **Die API hat kein Gedächtnis.** Ein "Gespräch" entsteht nur, weil man den Verlauf bei jedem Aufruf neu mitschickt. Das erklärt auch, warum lange Sessions mehr Tokens kosten.
- **Das Modell führt keine Tools aus.** Es schlägt einen Aufruf vor (`function_call`), der eigene Code führt ihn aus und gibt das Ergebnis als `function_response` zurück. Die ganze "Agent-Magie" ist diese Schleife.
- **Fehler sind Futter für das Modell.** Meldet ein Tool einen Fehler oder fehlt ein Pflichtfeld, geht die Meldung als Text zurück an das Modell. Es korrigiert den Aufruf oft selbst, statt dass das Programm abstürzt.
- **Ein Limit gehört in jede Schleife.** Ohne Iterations-Limit kann ein Agent endlos weiterlaufen und Kontingent verbrauchen.
- **Mocken statt echt aufrufen.** Mit einem gefälschten Client lässt sich die Schleife deterministisch testen, ohne API-Key und ohne Kontingent.

## Lizenz

[MIT](LICENSE)
