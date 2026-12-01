#!/usr/bin/env python3
"""Helper: Schwarm-Avatar (Staren-Schwarm) mit lokaler Spracherkennung.
Startet ./dictate (Apple SpeechAnalyzer) als Unterprozess und gibt jeden
erkannten Satz an den Daemon weiter. Tippen im Textfeld geht weiter."""

import math
import random
import subprocess
import threading
import tkinter as tk
from pathlib import Path

import daemon
from daemon import handle, unload_model, warm_up

SIZE = 240                 # Fenster- und Canvas-Groesse in Punkten
N_BOIDS = 240              # Anzahl der Schwarm-Punkte
FRAME_MS_ACTIVE = 33       # ca. 30 Bilder pro Sekunde beim Arbeiten
FRAME_MS_IDLE = 50         # ca. 20 Bilder pro Sekunde in Ruhe (spart Waerme)
DICTATE_BIN = Path(__file__).parent / "dictate"
IGNORE_LINES = ("Hoere zu",)

BG_RGB = (20, 17, 15)
BG = "#%02x%02x%02x" % BG_RGB

# Zustandsparameter: Kraefte in Pixel pro Bild^2, Tempo in Pixel pro Bild.
# color    Grundfarbe (R, G, B)       speed   Reisetempo
# cohesion Zug zu nahen Nachbarn      align   Richtung der Nachbarn uebernehmen
# sep      Abstand halten             noise   zufaelliges Abdriften
# pull     Zug zum Flugziel           gc      Zug zur Schwarmmitte
# swirl    Wirbel ums Flugziel        flow    Wellen im Schwarm
# path     Tempo des Flugziels        size    Punktgroesse
STATES = {
    "idle":      dict(color=(176, 98, 70),   speed=1.7, cohesion=0.020, align=0.050, sep=0.55, noise=0.050, pull=0.0020, gc=0.0016, swirl=0.006, flow=0.040, path=0.55, size=1.0),
    "listening": dict(color=(224, 138, 95),  speed=2.2, cohesion=0.030, align=0.070, sep=0.55, noise=0.050, pull=0.0026, gc=0.0030, swirl=0.008, flow=0.045, path=0.80, size=1.1),
    "thinking":  dict(color=(255, 196, 140), speed=3.4, cohesion=0.015, align=0.030, sep=0.50, noise=0.170, pull=0.0034, gc=0.0016, swirl=0.050, flow=0.130, path=1.90, size=1.2),
    "acting":    dict(color=(255, 154, 82),  speed=4.0, cohesion=0.025, align=0.110, sep=0.50, noise=0.060, pull=0.0040, gc=0.0026, swirl=0.015, flow=0.060, path=2.60, size=1.2),
    "done":      dict(color=(217, 167, 127), speed=1.0, cohesion=0.035, align=0.070, sep=0.60, noise=0.020, pull=0.0006, gc=0.0045, swirl=0.004, flow=0.012, path=0.15, size=1.0),
    "error":     dict(color=(255, 93, 115),  speed=2.6, cohesion=0.015, align=0.020, sep=0.55, noise=0.140, pull=0.0004, gc=0.0028, swirl=0.020, flow=0.080, path=0.80, size=1.1),
}

R = 30.0                 # Wahrnehmungsradius fuer Nachbarn
R2 = R * R
SEP_R = 20.0             # darunter stossen sich Punkte ab
SEP_R2 = SEP_R ** 2
MARGIN = 28.0            # Abstand zum Rand, ab dem der Schwarm sanft umkehrt


class Swarm:
    def __init__(self, size=SIZE, n=N_BOIDS, seed=None):
        rnd = random.Random(seed)
        self.rnd = rnd
        self.size = size
        self.n = n
        self.frame = 0
        self.pt = rnd.uniform(0, 100)   # Zeit des Flugziels
        self.attractor = (size / 2, size / 2)
        mid = size / 2
        self.x, self.y, self.vx, self.vy = [], [], [], []
        self.z, self.wander, self.k, self.vf = [], [], [], []
        self.sx = [0.0] * n
        self.sy = [0.0] * n
        for _ in range(n):
            a = rnd.uniform(0, math.tau)
            r = rnd.uniform(15, size * 0.30)
            self.x.append(mid + math.cos(a) * r)
            self.y.append(mid + math.sin(a) * r)
            h = rnd.uniform(0, math.tau)
            self.vx.append(math.cos(h))
            self.vy.append(math.sin(h))
            self.z.append(rnd.uniform(0.55, 1.0))      # Tiefe: klein/dunkel = weit weg
            self.wander.append(rnd.uniform(0, math.tau))
            self.k.append(rnd.uniform(0.6, 1.4))       # individuelle Zugstaerke
            self.vf.append(rnd.uniform(0.85, 1.15))    # individuelles Tempo
        self.params = dict(STATES["idle"])
        self.target = STATES["idle"]

    def set_state(self, name):
        self.target = STATES[name]

    def _blend_params(self, rate=0.05):
        p, t = self.params, self.target
        for key, v in t.items():
            if key == "color":
                p[key] = tuple(c + (tc - c) * rate for c, tc in zip(p[key], v))
            else:
                p[key] += (v - p[key]) * rate

    def _flock(self, i, grid, cs):
        xi, yi = self.x[i], self.y[i]
        cx, cy = int(xi // cs), int(yi // cs)
        alx = aly = cox = coy = sepx = sepy = 0.0
        cnt = 0
        x, y, vx, vy = self.x, self.y, self.vx, self.vy
        for gx in (cx - 1, cx, cx + 1):
            for gy in (cy - 1, cy, cy + 1):
                for j in grid.get((gx, gy), ()):
                    if j == i:
                        continue
                    dx = x[j] - xi
                    dy = y[j] - yi
                    d2 = dx * dx + dy * dy
                    if d2 < R2:
                        cnt += 1
                        alx += vx[j]
                        aly += vy[j]
                        cox += dx
                        coy += dy
                        if d2 < SEP_R2:
                            d = math.sqrt(d2) + 0.01
                            push = (1.0 - d / SEP_R) / d
                            sepx -= dx * push
                            sepy -= dy * push
        if cnt:
            p = self.params
            k = 1.0 / cnt
            self.sx[i] = p["align"] * (alx * k - vx[i]) + p["cohesion"] * cox * k * 0.25 + p["sep"] * sepx
            self.sy[i] = p["align"] * (aly * k - vy[i]) + p["cohesion"] * coy * k * 0.25 + p["sep"] * sepy
        else:
            self.sx[i] = self.sy[i] = 0.0

    def step(self):
        self._blend_params()
        p = self.params
        size, mid, n = self.size, self.size / 2, self.n
        self.frame += 1
        self.pt += p["path"] * 0.016
        amp = size * 0.22
        tx = mid + amp * math.sin(self.pt * 1.00)
        ty = mid + amp * math.sin(self.pt * 1.37 + 1.3)
        self.attractor = (tx, ty)
        ft = self.pt * 1.3

        # Raster fuer die Nachbarsuche
        x, y = self.x, self.y
        grid = {}
        for i in range(n):
            grid.setdefault((int(x[i] // R), int(y[i] // R)), []).append(i)

        gcx, gcy = sum(x) / n, sum(y) / n
        gc, pull, noise = p["gc"], p["pull"], p["noise"]
        swirl, flow, speed = p["swirl"], p["flow"], p["speed"]
        vx, vy, w, kk, vf = self.vx, self.vy, self.wander, self.k, self.vf
        rnd, f = self.rnd, self.frame
        sin, cos, hypot = math.sin, math.cos, math.hypot

        for i in range(n):
            if (i + f) % 3 == 0:                 # Nachbarregeln nur jedes dritte Bild
                self._flock(i, grid, R)
            xi, yi = x[i], y[i]
            ax = self.sx[i] + (tx - xi) * pull * kk[i] + (gcx - xi) * gc
            ay = self.sy[i] + (ty - yi) * pull * kk[i] + (gcy - yi) * gc
            # Wirbel um das Flugziel
            rx, ry = xi - tx, yi - ty
            d = hypot(rx, ry) + 1.0
            m = swirl * min(1.0, d / 30.0) * kk[i]
            ax += -ry / d * m
            ay += rx / d * m
            # Wellen im Schwarm
            ax += flow * sin(yi * 0.045 + ft)
            ay += flow * cos(xi * 0.045 - ft * 0.8)
            # individuelles Abdriften
            w[i] += rnd.uniform(-0.35, 0.35)
            ax += cos(w[i]) * noise
            ay += sin(w[i]) * noise
            # weiche Grenze
            if xi < MARGIN:
                ax += (MARGIN - xi) * 0.03
            elif xi > size - MARGIN:
                ax -= (xi - (size - MARGIN)) * 0.03
            if yi < MARGIN:
                ay += (MARGIN - yi) * 0.03
            elif yi > size - MARGIN:
                ay -= (yi - (size - MARGIN)) * 0.03

            vxi, vyi = vx[i] + ax, vy[i] + ay
            sp = hypot(vxi, vyi) or 1e-6
            vmax = speed * vf[i]
            vmin = vmax * 0.55
            if sp > vmax:
                s = vmax / sp
                vxi *= s
                vyi *= s
            elif sp < vmin:
                s = vmin / sp
                vxi *= s
                vyi *= s
            xi += vxi
            yi += vyi
            if xi < 2:
                xi, vxi = 2, abs(vxi)
            elif xi > size - 2:
                xi, vxi = size - 2, -abs(vxi)
            if yi < 2:
                yi, vyi = 2, abs(vyi)
            elif yi > size - 2:
                yi, vyi = size - 2, -abs(vyi)
            x[i], y[i], vx[i], vy[i] = xi, yi, vxi, vyi


class SwarmView:
    """Zeichnet den Schwarm: Punkte werden einmal angelegt und danach nur verschoben."""

    def __init__(self, canvas):
        self.canvas = canvas
        self.swarm = Swarm(SIZE, N_BOIDS)
        self.dots = [canvas.create_oval(0, 0, 0, 0, fill=BG, outline="") for _ in range(N_BOIDS)]
        self.depth = [0.35 + 0.65 * z for z in self.swarm.z]  # weit weg = dunkler
        self._applied = None
        self._apply_color(force=True)

    def set_state(self, name):
        self.swarm.set_state(name)

    def frame(self):
        s = self.swarm
        s.step()
        grow = s.params["size"] * 1.2
        coords = self.canvas.coords
        for dot, x, y, z in zip(self.dots, s.x, s.y, s.z):
            r = grow * z
            coords(dot, x - r, y - r, x + r, y + r)
        if s.frame % 3 == 0:
            self._apply_color()

    def _apply_color(self, force=False):
        col = self.swarm.params["color"]
        if not force and self._applied is not None:
            if max(abs(a - b) for a, b in zip(col, self._applied)) < 2:
                return
        self._applied = col
        for dot, d in zip(self.dots, self.depth):
            rgb = tuple(int(bg + (c - bg) * d) for bg, c in zip(BG_RGB, col))
            self.canvas.itemconfigure(dot, fill="#%02x%02x%02x" % rgb)


class Helper:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("Helper")
        self.root.attributes("-topmost", True)
        self.root.configure(bg=BG)

        screen_w = self.root.winfo_screenwidth()
        self.root.geometry(f"{SIZE}x{SIZE + 34}+{screen_w - SIZE - 24}+60")

        self.canvas = tk.Canvas(
            self.root, width=SIZE, height=SIZE, bg=BG, highlightthickness=0
        )
        self.canvas.pack()

        self.text = tk.StringVar()
        self.entry = tk.Entry(
            self.root, textvariable=self.text, bg="#2a2420", fg="#f3e9e0",
            insertbackground="#f3e9e0", relief="flat", font=("Menlo", 10),
        )
        self.entry.pack(fill="x", padx=4, pady=4)
        self.entry.bind("<Return>", self.on_enter)
        self.root.bind("<Escape>", lambda e: self.close())
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        self.canvas.bind("<ButtonPress-1>", self.start_move)
        self.canvas.bind("<B1-Motion>", self.do_move)
        self._drag = (0, 0)

        self.view = SwarmView(self.canvas)
        self.state = "idle"
        self.busy = False
        self.proc = None

        daemon.STATUS = self.set_state                      # Daemon meldet "thinking" / "acting"
        threading.Thread(target=warm_up, daemon=True).start()  # Jeff und Qwen vorladen
        self.start_dictation()
        self.tick()

    # ---------- Spracherkennung ----------
    def start_dictation(self) -> None:
        if not DICTATE_BIN.exists():
            print(f"dictate nicht gefunden: {DICTATE_BIN} (nur Tippen moeglich)")
            return
        self.proc = subprocess.Popen(
            [str(DICTATE_BIN)],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
        )
        threading.Thread(target=self.read_dictation, daemon=True).start()

    def read_dictation(self) -> None:
        assert self.proc and self.proc.stdout
        for line in self.proc.stdout:
            line = line.strip()
            if not line or line.startswith(IGNORE_LINES):
                continue
            self.root.after(0, self.show_and_submit, line)

    def close(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
        unload_model()  # Qwen sofort aus dem Speicher nehmen
        self.root.destroy()

    # ---------- Fenster bewegen ----------
    def start_move(self, event) -> None:
        self._drag = (event.x, event.y)

    def do_move(self, event) -> None:
        x = self.root.winfo_x() + event.x - self._drag[0]
        y = self.root.winfo_y() + event.y - self._drag[1]
        self.root.geometry(f"+{x}+{y}")

    # ---------- Animation ----------
    def tick(self) -> None:
        self.view.frame()
        delay = FRAME_MS_IDLE if self.state in ("idle", "done") else FRAME_MS_ACTIVE
        self.root.after(delay, self.tick)

    def set_state(self, state: str) -> None:
        # darf aus Hintergrund-Threads aufgerufen werden
        self.root.after(0, self._apply_state, state)

    def _apply_state(self, state: str) -> None:
        self.state = state
        self.view.set_state(state)

    # ---------- Eingabe ----------
    def show_and_submit(self, line: str) -> None:
        # erkannten Satz kurz im Feld zeigen, dann ausfuehren
        self.text.set(line)
        if not self.busy:
            self._apply_state("listening")
        self.root.after(400, self.send_field)

    def send_field(self) -> None:
        command = self.text.get().strip()
        self.text.set("")
        self.submit_text(command)

    def on_enter(self, _event) -> None:
        command = self.text.get().strip()
        self.text.set("")
        self.submit_text(command)

    def submit_text(self, command: str) -> None:
        if not command or self.busy:
            if not self.busy:
                self._apply_state("idle")
            return
        self.busy = True
        self._apply_state("thinking")
        print(f"> {command}")
        threading.Thread(target=self.run, args=(command,), daemon=True).start()

    def run(self, command: str) -> None:
        try:
            result = handle(command)  # der Daemon meldet thinking / acting selbst
            print(result)
            self.set_state("done")
        except Exception as e:
            print(f"Fehler: {e}")
            self.set_state("error")
        finally:
            self.root.after(2500, self.finish)

    def finish(self) -> None:
        self.busy = False
        self._apply_state("idle")

    def start(self) -> None:
        try:
            self.root.mainloop()
        except KeyboardInterrupt:  # Strg+C im Terminal: trotzdem sauber beenden
            self.close()


if __name__ == "__main__":
    Helper().start()
