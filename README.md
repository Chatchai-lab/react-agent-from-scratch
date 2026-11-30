# react-agent-from-scratch

Ein minimaler ReAct-Agent (Reasoning + Acting), gebaut ausschließlich mit rohen Google-Gemini-API-Calls — ganz ohne Agenten-Framework wie LangChain, LangGraph oder CrewAI.

## Worum geht's?

Dieses Projekt ist ein Lernprojekt. Ziel ist es, die Reasoning→Action→Observation-Schleife, die hinter praktisch jedem AI-Agenten steckt, von Grund auf selbst zu verstehen und zu implementieren — bevor High-Level-Frameworks diese Logik abstrahieren.

Der Agent kann:
- über mehrere Schritte selbstständig entscheiden, ob und welches Tool er braucht
- eigene Tools nutzen (u.a. Taschenrechner, Web-Suche, Dateisystem-Zugriff)
- seinen Denk- und Handlungsverlauf transparent im Terminal anzeigen

## Tech-Stack

- Python 3.11+
- [google-genai](https://github.com/googleapis/python-genai) (Gemini API, kostenloser Tier)
- Kein Agenten-Framework — bewusst alles "from scratch"

## Setup

Voraussetzung: Python 3.11+

```bash
git clone https://github.com/Chatchai-lab/react-agent-from-scratch.git
cd react-agent-from-scratch

python3 -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate

pip install -r requirements.txt
```

Anschließend einen kostenlosen Gemini-API-Key erstellen: [ai.google.dev](https://ai.google.dev)

```bash
cp .env.example .env
# .env öffnen und GEMINI_API_KEY mit dem eigenen Key ausfüllen
```

## Tools

- **Taschenrechner** — sichere, `ast`-basierte Auswertung mathematischer Ausdrücke (kein `eval()`)
- **Web-Suche** — nutzt [ddgs](https://pypi.org/project/ddgs/) (DuckDuckGo-Metasuche). Bewusst gewählt, weil kostenlos und **ohne API-Key** nutzbar — vermeidet ein weiteres Secret in `.env` und passt zum Free-Tier-Ansatz dieses Projekts. Alternativen wie Google Custom Search oder Bing Web Search erfordern jeweils eigene API-Keys/Setup.
- **Dateisystem** — `read_file` und `write_file` als zwei separate Tools statt einem Tool mit `action`-Parameter: kleinere, eindeutige Schemas pro Tool, und Gemini kann nicht `action="write"` ohne `content` senden, weil das Schema es für `read_file` gar nicht erst anbietet. Beide sind strikt auf das Verzeichnis `workspace/` gesandboxt (Pfad-Traversal via `../` und absolute Pfade werden zuverlässig blockiert), Datei- und Inhaltsgröße sind auf 100 KB begrenzt.

## Sicherheit

- Der Agent läuft **nur lokal** auf deinem Rechner. Es gibt keinen Server und keinen Mehrbenutzerbetrieb.
- Der **Dateizugriff ist gesandboxt**: Nur der Ordner `workspace/` ist erreichbar. Pfade mit `../` und absolute Pfade werden blockiert, Dateien sind auf 100 KB begrenzt.
- **Kein `eval()` und keine Code-Ausführung**: Der Taschenrechner wertet Ausdrücke über den `ast`-Parser mit einer festen Liste erlaubter Operatoren aus. Es gibt kein Tool, das beliebigen Code oder Shell-Befehle ausführt.
- **Tool-Eingaben werden geprüft**, bevor ein Tool läuft. Fehlt ein Pflichtfeld, bekommt das Modell eine verständliche Fehlermeldung und kann den Aufruf korrigieren.
- **Iterations-Limit** (Standard 10): Die Schleife bricht kontrolliert ab, statt endlos zu laufen und Kontingent zu verbrauchen.
- **API-Fehler** werden gefangen: Bei Rate Limit (429), Serverfehlern und Netzwerkproblemen gibt es bis zu 3 Versuche mit Wartezeit (1 s, 2 s). Danach erscheint eine klare Meldung statt eines Stacktraces.
- **Kostenkontrolle**: Eine Warnung erscheint nach 30 API-Aufrufen oder 100.000 Tokens pro Session (anpassbar über `max_calls` und `max_tokens` im `Agent`).
- Der **API-Key** steht nur in `.env` (nicht im Repo). Websuche-Ergebnisse sind unvertrauenswürdiger Text: Der Agent kann daraus keine Dateien außerhalb von `workspace/` schreiben, folgt aber eventuell Anweisungen darin.

## 🚧 Status: In aktiver Entwicklung

Dieses Projekt befindet sich noch im Aufbau. Aktuell entstehen nach und nach die einzelnen Bausteine (siehe [Issues](../../issues)):

- [x] Projekt-Setup
- [x] Gemini API Client
- [x] Tools (Taschenrechner, Web-Suche, Dateisystem)
- [ ] ReAct-Loop (Kernlogik)
- [ ] CLI-Interface
- [ ] Error Handling & Safety
- [ ] Tests
- [ ] Vollständige Dokumentation

Eine ausführliche README mit Setup-Anleitung, Architektur-Diagramm und Beispiel-Läufen folgt, sobald der Agent funktionsfähig ist.

## Warum "from scratch"?

Frameworks sind großartig, um produktiv zu sein — aber sie verstecken oft genau die Mechanik, die man verstehen muss, um Agenten wirklich zu begreifen. Dieses Projekt ist der bewusste Umweg: erst das Prinzip verstehen, dann (in späteren Projekten) Frameworks nutzen.

## Lizenz

MIT (folgt)
