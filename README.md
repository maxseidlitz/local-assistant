<p align="center">
  <img src="docs/screenshots/01-daemon.png" alt="Local Assistant Daemon" width="720">
</p>

<h1 align="center">Local Assistant OS</h1>

<p align="center">
  <strong>Dein persönlicher Assistent — lokal, privat, ohne Cloud.</strong><br>
  Sprache, Hotkey oder CLI → lokales Sprachmodell → Obsidian-Vault.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/Ollama-lokal-000?style=flat-square" alt="Ollama">
  <img src="https://img.shields.io/badge/Netzwerk-127.0.0.1_only-2ea043?style=flat-square" alt="localhost only">
  <img src="https://img.shields.io/badge/Token--Kosten-0€-1f6feb?style=flat-square" alt="zero cost">
</p>

---

## Was ist das?

**Local Assistant OS** ist ein dauerhaft laufender Daemon auf deiner Hardware. Er nimmt Anfragen entgegen, routet sie intelligent an lokale Sprachmodelle, führt Werkzeuge aus und speichert Ergebnisse als lesbares Markdown in einem Obsidian-Vault.

Kein Cloud-Roundtrip. Keine laufenden API-Kosten. Alles bindet an `127.0.0.1`.

```
┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐
│  HUD        │  │  Voice      │  │  CLI        │  │  Scheduler  │
│  (Tauri)    │  │  (STT/TTS)  │  │  (Debug)    │  │  (Cron)     │
└──────┬──────┘  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘
       │                │                │                │
       └────────────────┴───────WebSocket┴────────────────┘
                                 │
                    ┌────────────▼────────────┐
                    │        DAEMON           │
                    │  Intent-Router · Tools  │
                    └───┬─────────┬────────┬──┘
                        │         │        │
              ┌─────────▼──┐ ┌────▼─────┐ ┌▼──────────────┐
              │  Ollama    │ │  Vault   │ │  Tool-Layer   │
              │  :11434    │ │ Markdown │ │  OCR · Shell  │
              └────────────┘ └──────────┘ └───────────────┘
```

> **Leitprinzip:** Der Daemon ist das Produkt. HUD, Voice und CLI sind austauschbare Clients ohne eigene Logik.

---

## Screenshots

### Daemon & Health-Check

Der Daemon startet auf `127.0.0.1:8765` und meldet sich sofort bereit.

<p align="center">
  <img src="docs/screenshots/01-daemon.png" alt="Daemon-Start und Health-Check" width="720">
</p>

### CLI mit Tool-Calls

Natürlichsprachige Anfragen werden regelbasiert auf Werkzeuge gemappt — ohne unnötigen LLM-Aufruf.

<p align="center">
  <img src="docs/screenshots/02-cli-time.png" alt="CLI Tool-Call Uhrzeit" width="720">
</p>

### Vault & semantische Suche

Notizen landen im Obsidian-Vault und sind per Hybrid-Retrieval (ripgrep + Embeddings) wiederauffindbar.

<p align="center">
  <img src="docs/screenshots/03-cli-vault.png" alt="Vault schreiben und suchen" width="720">
</p>

### Tests

<p align="center">
  <img src="docs/screenshots/04-tests.png" alt="Pytest Suite" width="720">
</p>

---

## Features

| Bereich | Status | Beschreibung |
|---------|--------|--------------|
| Daemon + WebSocket | ✅ | FastAPI, Streaming-Protokoll, Session-Management |
| Intent-Router | ✅ | Regeln zuerst, dann Router-Modell (`gemma4:e2b`) |
| Tool-Loop | ✅ | Max. 8 Iterationen, 45 s Timeout, Duplikat-Erkennung |
| Obsidian-Vault | ✅ | Lesen, Schreiben, Daily Notes, Frontmatter |
| Hybrid-Suche | ✅ | ripgrep + `sqlite-vec`, Dateisystem-Watcher |
| LLM-Abstraktion | ✅ | Modellwechsel nur in `daemon/config.toml` |
| HUD (Web) | ✅ | Overlay unter `http://127.0.0.1:8765/` |
| HUD (Tauri) | ✅ | Tray, `Alt+Space`, Always-on-Top |
| Vision / OCR | ✅ | macOS Vision + `look_at` über `gemma4:26b` |
| Voice | ✅ | Push-to-Talk (`Ctrl+Space`), Whisper CPU, Piper/`say` |

---

## Schnellstart

### Voraussetzungen

- **Python 3.12+**
- **[uv](https://docs.astral.sh/uv/)** — Paketmanager
- **[Ollama](https://ollama.com/)** — lokale Modell-Runtime
- **ripgrep** (`rg`) — für Vault-Volltextsuche
- **Rust + Node.js 20+** — nur für das Tauri-HUD
- **32 GB RAM / 24 GB VRAM** empfohlen (siehe [PROJECT.md](PROJECT.md))

### Installation

```bash
git clone <dein-privates-repo>
cd local-assistant

chmod +x scripts/setup.sh
./scripts/setup.sh
```

Das Setup-Skript richtet die Python-Umgebung ein und zieht die konfigurierten Ollama-Modelle.

### Starten

```bash
# Terminal 1 — Daemon
uv run assistant-daemon

# Browser — HUD
open http://127.0.0.1:8765/

# Terminal 2 — Tauri-Overlay (optional)
cd hud && npm install && npm run tauri dev

# Terminal 3 — CLI
uv run assistant-cli "wie spät ist es"
uv run assistant-cli "note: Einkaufsliste — Milch, Brot"
uv run assistant-cli "search: Einkauf"
```

Hotkeys im Tauri-HUD: `Alt+Space` ein-/ausblenden, `Ctrl+Space` halten zum Sprechen, `Esc` blendet aus.

### Healthcheck

```bash
uv run python scripts/healthcheck.py
```

Gibt Latenz für Router- und Workhorse-Modell sowie VRAM-Auslastung aus.

### Früher Prototyp (`prototype/`)

Vor der heutigen Architektur gab es einen eigenständigen Prototyp. Er liegt unverändert in [`prototype/`](prototype/) und ist **nicht** Teil des Daemons:

| Datei | Zweck |
|---|---|
| `daemon.py` | Phase-1-Daemon: Jeff wählt das Werkzeug, Ollama füllt die Parameter, danach läuft die Mac-Aktion |
| `router.py` | schnelle Werkzeugwahl über Jeff (`/v1/systemone`), Rückfall auf Qwen bei Sicherheit unter 0,75 |
| `helper.py` | Schwarm-Avatar (tkinter) mit lokalem Diktat |
| `dictate.swift` | lokales Diktat mit Apples SpeechAnalyzer (macOS 26) |

Das kompilierte Binary `dictate` ist nicht eingecheckt. Neu bauen:

```bash
swiftc -parse-as-library -o dictate dictate.swift   # Mikrofon- und Spracherkennungs-Rechte erlauben
```

### Jeff-Modell (nur für den Prototyp)

Der Prototyp erwartet einen lokalen Jeff-Server auf `127.0.0.1:8765`. Jeff ist ein **fremdes** Modell (Fine-Tune von Qwen3.5, Apache-2.0, von `mstrasser`) und gehört **nicht** in dieses Repo. Die Gewichte lassen sich jederzeit neu laden:

```bash
git clone https://github.com/firelex/jeff && cd jeff
uv run --no-default-groups hf download mstrasser/jeff-base --revision v1.3 --local-dir jeff-base-v1.3
```

Zuletzt genutzt wurde `Jeff-Qwen3.5-2B` v1.2 (inzwischen als veraltet markiert, als Revision weiter abrufbar). Der Jeff-Server nutzt denselben Port wie der Daemon, einen davon daher umkonfigurieren.

---

## Konfiguration

Alle Laufzeit-Entscheidungen liegen in einer Datei:

```toml
# daemon/config.toml

[models]
router    = "gemma4:e2b"       # ~2 GB, permanent geladen
workhorse = "gemma4:26b"       # ~15–18 GB, 10 min keep_alive
embed     = "nomic-embed-text"

[vault]
path = "~/Vault"

[server]
host = "127.0.0.1"
port = 8765
```

Ein Modellwechsel (z. B. Fallback auf `qwen3.6:27b`) betrifft **ausschließlich** diese Datei — nie den Code.

---

## Projektstruktur

```
local-assistant/
├── daemon/           # Kern: Router, Tool-Loop, Memory, LLM
│   ├── main.py       # FastAPI + WebSocket
│   ├── config.toml   # ← hier konfigurieren
│   ├── llm/          # Ollama-Abstraktion
│   ├── memory/       # Vault, Index, Retrieval
│   └── tools/        # Werkzeugkatalog
├── cli.py            # WebSocket-CLI-Client
├── hud/              # Web-Overlay + Tauri (Tray, Hotkey)
├── voice/            # STT/TTS (Phase 5)
├── scripts/          # Setup, Healthcheck, Screenshots
└── docs/screenshots/ # README-Screenshots
```

Vollständige Spezifikation: **[PROJECT.md](PROJECT.md)**

---

## Entwicklung

```bash
# Abhängigkeiten synchronisieren
uv sync --group dev

# Tests
uv run pytest

# README-Screenshots neu generieren (Daemon muss laufen)
uv run python scripts/generate_screenshots.py
```

---

## Roadmap

| Phase | Fokus | Akzeptanzkriterium |
|-------|-------|-------------------|
| **0** Fundament | uv, Ollama, Healthcheck | Latenz für Router + Workhorse |
| **1** Daemon-Kern | WebSocket, Tool-Loop, CLI | `cli.py "wie spät ist es"` via Tool-Call |
| **2** Memory | Vault, Index, Scheduler | Semantische Wiederfindung |
| **3** HUD | Tauri, Tray, Hotkey | Overlay < 150 ms, < 100 MB idle |
| **4** Vision | Native OCR, `look_at` | Aktives Fenster < 200 ms |
| **5** Voice | Wake-Word, STT, TTS | End-to-end < 6 s |
| **6** Härtung | Reconnect, Autostart, A/B-Tests | Produktionsreife |

---

## Privates Repository einrichten

Dieses Projekt ist für den **privaten Gebrauch** gedacht. So legst du ein privates GitHub-Repository an:

```bash
# GitHub CLI installieren & anmelden
gh auth login

# Privates Repo erstellen und pushen
gh repo create local-assistant --private --source=. --remote=origin --push
```

Alternativ manuell auf [github.com/new](https://github.com/new) ein **privates** Repository anlegen, dann:

```bash
git remote add origin git@github.com:<dein-user>/local-assistant.git
git push -u origin cursor/local-assistant-os-3f7d
```

> **Hinweis:** Das Repository enthält absichtlich keine Lizenz. Nutzung und Weitergabe liegen vollständig in deiner Verantwortung.

---

## Offene Entscheidungen

Vor Phase 3 und 4 sollten diese Punkte geklärt werden:

1. **Betriebssystem** — bestimmt OCR-Backend und HUD-Overlay
2. **Vault-Standort** — neuer Vault oder bestehender Obsidian-Ordner?
3. **Wake-Word vs. Hotkey** — Hotkey ist zuverlässiger und günstiger
4. **Cloud-Eskalation** — optional für `complex`-Anfragen (opt-in)
5. **Projektname** — noch offen

---

<p align="center">
  <sub>Lokal gebaut. Für dich. Ohne Cloud.</sub>
</p>
