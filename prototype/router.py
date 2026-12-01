"""router.py: schnelle Werkzeugwahl mit Jeff, Rueckfall auf das grosse Modell."""

import json
import re
import urllib.error
import urllib.request

JEFF_URL = "http://127.0.0.1:8765/v1/systemone"
THRESHOLD = 0.75  # unter dieser Sicherheit entscheidet weiter Qwen
TIMEOUT_S = 5     # normale Anfrage
WARMUP_TIMEOUT_S = 60  # die allererste Anfrage nach dem Serverstart dauert laenger

# Reihenfolge = Nummern in Jeff. Namen muessen zu den Tool-Namen im Daemon passen.
TOOLS = {
    "1": "open_app",
    "2": "create_note",
    "3": "read_calendar",
    "4": "set_timer",
    "5": "read_screen",
    "6": None,  # keins davon: normale Frage, geht an Qwen
}

CRITERIA = {
    "1": "App oeffnen",
    "2": "Notiz anlegen",
    "3": "Kalender lesen",
    "4": "Timer stellen",
    "5": "Bildschirm lesen",
    "6": "Keins davon, normale Frage",
}

# Jeff waehlt genau EIN Werkzeug. Enthaelt der Befehl mehrere Aufgaben, wuerde der
# Rest verloren gehen. Dann entscheidet Qwen mit allen Werkzeugen.
MULTI = re.compile(
    r"\b(und|dann|danach|anschlie(?:ß|ss)end|au(?:ß|ss)erdem|sowie|zus(?:ä|ae)tzlich|and|then)\b",
    re.IGNORECASE,
)


def _ask_jeff(command: str, timeout=None) -> dict:
    """Schickt den Befehl an Jeff und gibt die Antwort zur Frage 'tool' zurueck."""
    if timeout is None:
        timeout = TIMEOUT_S
    body = {
        "model": "jeff-latest",
        "state": command,
        "questions": {
            "tool": {
                "type": "choice",
                "instructions": "Welches Werkzeug passt zum Befehl?",
                "criteria": CRITERIA,
            }
        },
    }
    req = urllib.request.Request(
        JEFF_URL,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)["answers"]["tool"]


def warm_jeff() -> None:
    """Einmal vorab anfragen, damit der erste echte Befehl nicht in den Timeout laeuft."""
    try:
        _ask_jeff("Oeffne Safari", timeout=WARMUP_TIMEOUT_S)
        print("   [Jeff vorgeladen]")
    except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as e:
        print(f"   [Jeff nicht erreichbar: {e}]")


def pick_tool(command: str):
    """Gibt (tool_name, confidence) zurueck, oder (None, confidence) bei Unsicherheit,
    Mehrfachbefehl oder Fehler. Bei None entscheidet das grosse Modell wie bisher."""
    if MULTI.search(command):
        print("   [Mehrere Aufgaben erkannt -> Qwen entscheidet]")
        return None, 0.0

    try:
        answer = _ask_jeff(command)
    except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as e:
        print(f"   [Jeff nicht erreichbar: {e}]")
        return None, 0.0

    probs = answer["probabilities"]
    choice = answer["choice"]
    confidence = probs.get(choice, 0.0)
    tool = TOOLS.get(choice)

    if tool is None or confidence < THRESHOLD:
        # die zwei besten Optionen zeigen, damit man sieht, warum Jeff nicht entschieden hat
        top = sorted(probs.items(), key=lambda kv: kv[1], reverse=True)[:2]
        shown = ", ".join(f"{k}={v:.0%}" for k, v in top)
        print(f"   [Jeff unsicher ({shown}) -> Qwen entscheidet]")
        return None, confidence

    return tool, confidence
