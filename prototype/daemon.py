#!/usr/bin/env python3
"""Daemon Phase 1: Text rein, Jeff waehlt das Werkzeug, Ollama fuellt die Parameter, Mac-Aktion raus."""

import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

from router import pick_tool, warm_jeff

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_GENERATE_URL = "http://127.0.0.1:11434/api/generate"
MODEL = "qwen3:8b"  # zum Vergleich: "ministral-3:8b"
VAULT = Path.home() / "Obsidian" / "Inbox"  # nur fuer Notizen, Pfad anpassen
MAX_STEPS = 5  # maximale Anzahl Werkzeugaufrufe pro Befehl
TIMER_SHORTCUT = "LA Timer"  # Kurzbefehl mit der Aktion "Timer starten", Dauer = Kurzbefehl-Eingabe in Sekunden
KEEP_ALIVE = "30m"  # Modell bleibt 30 Minuten nach dem letzten Befehl geladen
# Werkzeuge, deren Ergebnis das Modell noch in Worte fassen muss:
NEEDS_SUMMARY = {"read_calendar", "read_screen"}

# Kurzes Gedaechtnis: die letzten Runden, damit Rueckfragen wie "Nein." oder "und morgen?" Sinn ergeben
MAX_HISTORY = 6        # Nachrichten (3 Runden)
HISTORY_TTL_S = 300    # nach 5 Minuten Pause beginnt ein neues Gespraech
HISTORY: list = []
_last_turn = 0.0


def _no_status(state: str) -> None:
    pass


# Der Helper ersetzt das durch seine Anzeige: "thinking" oder "acting"
STATUS = _no_status


def run_osascript(script: str) -> str:
    result = subprocess.run(
        ["osascript", "-e", script], capture_output=True, text=True, timeout=20
    )
    return (result.stdout or result.stderr).strip()


def open_app(name: str) -> str:
    subprocess.run(["open", "-a", name], check=False)
    return f"App geoeffnet: {name}"


def create_note(title: str, text: str) -> str:
    VAULT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    safe_title = str(title).replace("/", "-")
    path = VAULT / f"{stamp}_{safe_title}.md"
    path.write_text(f"# {title}\n\n{text}\n", encoding="utf-8")
    return f"Notiz angelegt: {path.name}"


def read_calendar(day: str = "heute") -> str:
    offset = 1 if str(day).lower() == "morgen" else 0
    script = f'''
    set d to (current date) + {offset} * days
    set time of d to 0
    tell application "Calendar"
        set out to ""
        repeat with c in calendars
            set evs to (every event of c whose start date >= d and start date < d + 1 * days)
            repeat with e in evs
                set out to out & (summary of e) & " um " & (time string of (start date of e)) & "; "
            end repeat
        end repeat
        return out
    end tell
    '''
    return run_osascript(script) or "Keine Termine."


def set_timer(seconds: int = 60, label: str = "Timer") -> str:
    seconds = int(float(seconds))
    safe_label = str(label).replace('"', "").replace("'", "")

    # 1) Echter Timer in der Uhr-App ueber einen Kurzbefehl (Eingabe = Sekunden per stdin)
    try:
        r = subprocess.run(
            ["shortcuts", "run", TIMER_SHORTCUT, "--input-path", "-"],
            input=str(seconds), capture_output=True, text=True, timeout=20,
        )
        if r.returncode == 0:
            return f"Timer in der Uhr-App gestellt: {seconds} Sekunden"
        print(f"   [Kurzbefehl '{TIMER_SHORTCUT}' fehlgeschlagen: {(r.stderr or r.stdout).strip()}]")
    except (FileNotFoundError, subprocess.TimeoutExpired) as e:
        print(f"   [Kurzbefehl nicht ausfuehrbar: {e}]")

    # 2) Rueckfall: Benachrichtigung nach Ablauf (nicht sichtbar in der Uhr-App)
    script = f'display notification "{safe_label}" with title "Timer"'
    subprocess.Popen(
        ["bash", "-c", f"sleep {seconds}; osascript -e '{script}'"]
    )
    return f"Timer gestellt (nur Benachrichtigung): {seconds} Sekunden ({safe_label})"


def read_screen() -> str:
    # Platzhalter: spaeter macOS Vision Framework OCR
    return "Bildschirm-OCR noch nicht implementiert."


TOOLS = {
    "open_app": open_app,
    "create_note": create_note,
    "read_calendar": read_calendar,
    "set_timer": set_timer,
    "read_screen": read_screen,
}

TOOL_SPECS = [
    {"type": "function", "function": {
        "name": "open_app",
        "description": "Oeffnet eine Mac-App, z.B. Safari, Mail, Kalender, Notizen.",
        "parameters": {"type": "object", "properties": {
            "name": {"type": "string", "description": "App-Name"}},
            "required": ["name"]}}},
    {"type": "function", "function": {
        "name": "create_note",
        "description": "Legt eine Textnotiz an. Nutze das fuer Notizen, Merkzettel, Zusammenfassungen.",
        "parameters": {"type": "object", "properties": {
            "title": {"type": "string", "description": "Kurzer Titel"},
            "text": {"type": "string", "description": "Inhalt der Notiz"}},
            "required": ["title", "text"]}}},
    {"type": "function", "function": {
        "name": "read_calendar",
        "description": "Liest die Kalendertermine fuer heute oder morgen.",
        "parameters": {"type": "object", "properties": {
            "day": {"type": "string", "enum": ["heute", "morgen"]}},
            "required": ["day"]}}},
    {"type": "function", "function": {
        "name": "set_timer",
        "description": "Stellt einen Timer. Dauer immer in Sekunden angeben: 1 Minute = 60, eine halbe Stunde = 1800.",
        "parameters": {"type": "object", "properties": {
            "seconds": {"type": "integer", "description": "Dauer in Sekunden"},
            "label": {"type": "string", "description": "Kurze Bezeichnung"}},
            "required": ["seconds"]}}},
    {"type": "function", "function": {
        "name": "read_screen",
        "description": "Liest den sichtbaren Text auf dem Bildschirm.",
        "parameters": {"type": "object", "properties": {}}}},
]


def system_prompt() -> str:
    now = datetime.now().strftime("%A, %d.%m.%Y, %H:%M Uhr")
    return (
        f"Du bist ein Assistent, der den Mac des Nutzers bedient. Jetzt ist {now}. "
        "Du hast nur die bereitgestellten Werkzeuge. "
        "Verstehe den Wunsch aus dem Zusammenhang, auch bei freier Formulierung. "
        "Rechne Zeitangaben selbst um, zum Beispiel in Sekunden. "
        "Du darfst mehrere Werkzeuge nacheinander nutzen, wenn der Wunsch es erfordert, "
        "zum Beispiel erst Termine lesen und dann eine Notiz anlegen. "
        "Ruf ein Werkzeug nur auf, wenn es wirklich noetig ist. "
        "Passt kein Werkzeug zum Wunsch, sag in einem Satz, dass du das nicht kannst. "
        "Stell keine Gegenfragen, ausser es fehlt eine Angabe. "
        "Wenn du fertig bist, antworte auf Deutsch in ein bis zwei kurzen Saetzen "
        "und sag, was du getan hast."
    )


def call_tool(name: str, args) -> str:
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except json.JSONDecodeError:
            return f"Ungueltige Argumente fuer {name}"
    if name not in TOOLS:
        return f"Unbekanntes Werkzeug: {name}"
    try:
        return str(TOOLS[name](**(args or {})))
    except Exception as e:
        return f"Aktion fehlgeschlagen ({name}): {e}"


def warm_up() -> None:
    """Jeff und Qwen vorab laden, damit der erste Befehl nicht ~17 s wartet."""
    warm_jeff()
    try:
        requests.post(OLLAMA_GENERATE_URL, json={
            "model": MODEL, "prompt": "", "stream": False, "keep_alive": KEEP_ALIVE,
        }, timeout=120)
        print("   [Qwen vorgeladen]")
    except requests.RequestException as e:
        print(f"   [Vorladen fehlgeschlagen: {e}]")


def unload_model() -> None:
    """Qwen sofort aus dem Speicher nehmen (keep_alive 0). Beim Beenden aufrufen."""
    try:
        requests.post(OLLAMA_GENERATE_URL, json={
            "model": MODEL, "keep_alive": 0,
        }, timeout=10)
    except requests.RequestException:
        pass


def ask_model(messages, tools):
    resp = requests.post(OLLAMA_URL, json={
        "model": MODEL,
        "stream": False,
        "think": False,          # kein Denkmodus: spart Sekunden pro Aufruf
        "keep_alive": KEEP_ALIVE,
        "tools": tools,
        "messages": messages,
    }, timeout=120)
    resp.raise_for_status()
    body = resp.json()
    ms = body.get("total_duration", 0) / 1e6
    print(f"   [Qwen {ms:.0f} ms, laden {body.get('load_duration', 0) / 1e6:.0f} ms]")
    return body["message"]


def _handle(command: str, history: list) -> str:
    messages = [
        {"role": "system", "content": system_prompt()},
        *history,
        {"role": "user", "content": command},
    ]

    # Schnellweg: Jeff waehlt das Werkzeug, Qwen fuellt nur die Parameter
    tool, conf = pick_tool(command)
    tools = TOOL_SPECS
    if tool:
        print(f"   [Jeff -> {tool}, {conf:.0%}]")
        tools = [t for t in TOOL_SPECS if t["function"]["name"] == tool]

    for step in range(MAX_STEPS):
        STATUS("thinking")
        msg = ask_model(messages, tools)
        messages.append(msg)
        calls = msg.get("tool_calls") or []
        if not calls:
            return msg.get("content", "").strip() or "Erledigt."

        STATUS("acting")
        results = []
        for call in calls:
            fn = call["function"]
            result = call_tool(fn["name"], fn.get("arguments", {}))
            print(f"[Schritt {step + 1}] {fn['name']} -> {result}")
            messages.append({"role": "tool", "content": result})
            results.append((fn["name"], result))

        # Einfache Aktion, Jeff war sicher: Rueckmeldung selbst geben, kein zweiter Aufruf
        if tool and not any(name in NEEDS_SUMMARY for name, _ in results):
            return " ".join(r for _, r in results)

        # Ab dem zweiten Schritt wieder alle Werkzeuge erlauben
        tools = TOOL_SPECS

    return "Abgebrochen: zu viele Schritte."


def handle(command: str) -> str:
    global _last_turn
    if time.time() - _last_turn > HISTORY_TTL_S:
        HISTORY.clear()  # lange Pause: neues Gespraech
    answer = _handle(command, list(HISTORY))
    HISTORY.append({"role": "user", "content": command})
    HISTORY.append({"role": "assistant", "content": answer})
    del HISTORY[:-MAX_HISTORY]
    _last_turn = time.time()
    return answer


if __name__ == "__main__":
    text = " ".join(sys.argv[1:]) or input("Befehl: ")
    print(handle(text))
