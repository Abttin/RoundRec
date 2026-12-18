"""
RoundRec - screen recording for Telegram round video messages.
Made by CodeMate. MIT License.

Records a square area that follows your mouse (640x640, H.264, max 60s),
exactly what Telegram wants for a video message.

F9 starts / stops from anywhere.
"""
import ctypes
import json
import math
import os
import pathlib
import queue
import subprocess
import sys
import threading
import time
import wave
from datetime import datetime

if sys.platform == "win32":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # real pixels, not scaled
    except Exception:
        pass

import cv2
import customtkinter as ctk
import imageio_ffmpeg
import mss
import numpy as np
import requests
from PIL import Image, ImageTk
from pynput import keyboard, mouse

try:
    import sounddevice as sd
except Exception:  # no PortAudio / no mic driver
    sd = None

__version__ = "1.0.0"

OUT = 640          # Telegram video message size
FPS = 30
MAX_SEC = 60       # Telegram limit for video messages
CONFIG = pathlib.Path.home() / ".roundrec.json"
OUTDIR = pathlib.Path.home() / "RoundRec"
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0  # hide ffmpeg console

# ---- palette ---------------------------------------------------------------
BG = "#14101F"
CARD = "#1E1830"
CARD_2 = "#2A2242"
TRACK = "#2B2342"
INNER = "#1B1530"
LILAC = "#A78BFF"
PINK = "#FF7AC6"
PEACH = "#FFAA78"
REC = "#FF3B60"
TEXT = "#F5F1FF"
MUTED = "#9D93BD"
FONT = "Segoe UI"


def res(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


# ---- recorder --------------------------------------------------------------
class Recorder:
    def __init__(self):
        self.stop_evt = threading.Event()
        self.pressed = False
        self.elapsed = 0.0
        self.ctrl = mouse.Controller()

    def _on_click(self, x, y, button, pressed):
        if button == mouse.Button.left:
            self.pressed = pressed

    def _monitor_at(self, sct, x, y):
        for m in sct.monitors[1:]:
            if m["left"] <= x < m["left"] + m["width"] and m["top"] <= y < m["top"] + m["height"]:
                return m
        return sct.monitors[1]

    def _draw_cursor(self, frame, px, py, scale):
        pts = np.array([(0, 0), (0, 17), (4, 13), (7, 20), (10, 19), (7, 12), (12, 12)], dtype=np.float32)
        pts = (pts * 1.3 * max(scale, 0.8) + (px, py)).astype(np.int32)
        cv2.fillPoly(frame, [pts], (255, 255, 255))
        cv2.polylines(frame, [pts], True, (0, 0, 0), 2, cv2.LINE_AA)
        if self.pressed:
            cv2.circle(frame, (px, py), 24, (0, 200, 255), 3, cv2.LINE_AA)

    def _start_mic(self):
        self.mic_chunks = []
        self.mic_ok = False
        if sd is None:
            return None
        try:
            stream = sd.InputStream(samplerate=44100, channels=1, dtype="int16",
                                    callback=lambda d, f, t, s: self.mic_chunks.append(d.copy()))
            stream.start()
            self.mic_ok = True
            return stream
        except Exception:
            return None

    def _mux(self, video, final):
        wav = final.with_suffix(".wav")
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(44100)
            w.writeframes(np.concatenate(self.mic_chunks).tobytes())
        subprocess.run(
            [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(video), "-i", str(wav),
             "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(final)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW, check=True)
        wav.unlink(missing_ok=True)
        video.unlink(missing_ok=True)

    def run(self, size, path, mic=False):
        final = pathlib.Path(path)
        path = final.with_name(final.stem + "_video.mp4") if mic else final
        self.mic_ok = False
        stream = self._start_mic() if mic else None
        self.stop_evt.clear()
        self.pressed = False
        self.elapsed = 0.0
        listener = mouse.Listener(on_click=self._on_click)
        listener.start()
        ff = subprocess.Popen(
            [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
             "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{OUT}x{OUT}", "-r", str(FPS), "-i", "-",
             "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
             "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path)],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=NO_WINDOW)
        try:
            with mss.mss() as sct:
                sx, sy = self.ctrl.position
                t0 = time.perf_counter()
                written = 0
                while not self.stop_evt.is_set():
                    elapsed = time.perf_counter() - t0
                    self.elapsed = elapsed
                    if elapsed >= MAX_SEC:
                        break
                    mx, my = self.ctrl.position
                    sx += (mx - sx) * 0.25   # smooth camera movement
                    sy += (my - sy) * 0.25
                    mon = self._monitor_at(sct, mx, my)
                    s = min(size, mon["width"], mon["height"])
                    left = int(min(max(sx - s / 2, mon["left"]), mon["left"] + mon["width"] - s))
                    top = int(min(max(sy - s / 2, mon["top"]), mon["top"] + mon["height"] - s))
                    shot = sct.grab({"left": left, "top": top, "width": s, "height": s})
                    frame = np.ascontiguousarray(np.array(shot)[:, :, :3])
                    frame = cv2.resize(frame, (OUT, OUT), interpolation=cv2.INTER_AREA)
                    scale = OUT / s
                    self._draw_cursor(frame, int((mx - left) * scale), int((my - top) * scale), scale)
                    target = int((time.perf_counter() - t0) * FPS) + 1
                    data = frame.tobytes()
                    while written < target:
                        ff.stdin.write(data)
                        written += 1
                    time.sleep(max(0, (written / FPS) - (time.perf_counter() - t0)))
        finally:
            listener.stop()
            if stream is not None:
                try:
                    stream.stop()
                    stream.close()
                except Exception:
                    pass
            try:
                ff.stdin.close()
            except Exception:
                pass
            ff.wait()
        if mic:
            if self.mic_ok and self.mic_chunks:
                try:
                    self._mux(path, final)
                except Exception:
                    self.mic_ok = False
            if not self.mic_ok:
                path.replace(final)
        return written / FPS


def send_note(token, chat_id, path):
    with open(path, "rb") as f:
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendVideoNote",
            data={"chat_id": chat_id, "length": OUT},
            files={"video_note": f}, timeout=180)
    return r.ok, r.text


# ---- app -------------------------------------------------------------------
class App(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color=BG)
        ctk.set_appearance_mode("dark")
        self.title("RoundRec")
        self.geometry("400x780")
        self.resizable(False, False)
        self.after(250, self._set_icon)

        self.rec = Recorder()
        self.q = queue.Queue()
        self.recording = False
        self.busy = False
        self.last_path = None
        self.t_start = 0.0
        self.s = float(getattr(self, "_get_window_scaling", lambda: 1.0)())

        cfg = {}
        if CONFIG.exists():
            try:
                cfg = json.loads(CONFIG.read_text())
            except Exception:
                pass

        # header
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=24, pady=(22, 0))
        try:
            logo = ctk.CTkImage(Image.open(res("icon.png")), size=(40, 40))
            ctk.CTkLabel(head, image=logo, text="").pack(side="left")
        except Exception:
            pass
        titles = ctk.CTkFrame(head, fg_color="transparent")
        titles.pack(side="left", padx=12)
        ctk.CTkLabel(titles, text="RoundRec", font=ctk.CTkFont(FONT, 22, "bold"),
                     text_color=TEXT).pack(anchor="w")
        ctk.CTkLabel(titles, text="Screen recordings as round videos", font=ctk.CTkFont(FONT, 12),
                     text_color=MUTED).pack(anchor="w")

        # record ring
        self.W = int(268 * self.s)
        self.canvas = ctk.CTkCanvas(self, width=self.W, height=self.W, bg=BG, highlightthickness=0,
                                    cursor="hand2")
        self.canvas.pack(pady=(26, 4))
        self.canvas.bind("<Button-1>", lambda e: self.toggle())
        try:
            img = Image.open(res("icon.png")).resize((int(104 * self.s), int(104 * self.s)), Image.LANCZOS)
            self.logo_img = ImageTk.PhotoImage(img)
        except Exception:
            self.logo_img = None
        ctk.CTkLabel(self, text="or press F9 anywhere", font=ctk.CTkFont(FONT, 12),
                     text_color=MUTED).pack()

        # settings card
        card = ctk.CTkFrame(self, fg_color=CARD, corner_radius=22)
        card.pack(fill="x", padx=20, pady=(18, 0))

        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=(16, 0))
        ctk.CTkLabel(row, text="Capture area", font=ctk.CTkFont(FONT, 14, "bold"),
                     text_color=TEXT).pack(side="left")
        self.size = ctk.IntVar(value=cfg.get("size", 500))
        self.size_lbl = ctk.CTkLabel(row, text=f"{self.size.get()} px", font=ctk.CTkFont(FONT, 13),
                                     text_color=PINK)
        self.size_lbl.pack(side="right")
        ctk.CTkSlider(card, from_=300, to=900, number_of_steps=60, variable=self.size,
                      progress_color=PINK, button_color=LILAC, button_hover_color="#C4B2FF",
                      fg_color=CARD_2, command=self._on_size).pack(fill="x", padx=18, pady=(10, 4))
        ctk.CTkLabel(card, text="Smaller area = more zoom on your cursor",
                     font=ctk.CTkFont(FONT, 12), text_color=MUTED).pack(anchor="w", padx=18)

        sep = ctk.CTkFrame(card, height=1, fg_color=CARD_2)
        sep.pack(fill="x", padx=18, pady=14)

        rowm = ctk.CTkFrame(card, fg_color="transparent")
        rowm.pack(fill="x", padx=18, pady=(0, 14))
        ctk.CTkLabel(rowm, text="Record microphone", font=ctk.CTkFont(FONT, 14, "bold"),
                     text_color=TEXT).pack(side="left")
        self.mic = ctk.BooleanVar(value=cfg.get("mic", True))
        ctk.CTkSwitch(rowm, text="", variable=self.mic, width=44, progress_color=PINK,
                      button_color=TEXT, button_hover_color=TEXT, fg_color=CARD_2).pack(side="right")

        row2 = ctk.CTkFrame(card, fg_color="transparent")
        row2.pack(fill="x", padx=18)
        ctk.CTkLabel(row2, text="Send to Telegram", font=ctk.CTkFont(FONT, 14, "bold"),
                     text_color=TEXT).pack(side="left")
        self.send = ctk.BooleanVar(value=cfg.get("send", False))
        ctk.CTkSwitch(row2, text="", variable=self.send, command=self._toggle_send, width=44,
                      progress_color=PINK, button_color=TEXT, button_hover_color=TEXT,
                      fg_color=CARD_2).pack(side="right")

        self.tg = ctk.CTkFrame(card, fg_color="transparent")
        self.token = ctk.StringVar(value=cfg.get("token", ""))
        self.chat = ctk.StringVar(value=cfg.get("chat", ""))
        ctk.CTkLabel(self.tg, text="Bot token", font=ctk.CTkFont(FONT, 12),
                     text_color=MUTED).pack(anchor="w", pady=(10, 2))
        self.token_entry = ctk.CTkEntry(self.tg, textvariable=self.token, show="•", height=38,
                                        corner_radius=12, fg_color=CARD_2, border_width=0,
                                        text_color=TEXT, placeholder_text="123456789:AA...")
        self.token_entry.pack(fill="x")
        ctk.CTkLabel(self.tg, text="Chat ID", font=ctk.CTkFont(FONT, 12),
                     text_color=MUTED).pack(anchor="w", pady=(8, 2))
        ctk.CTkEntry(self.tg, textvariable=self.chat, height=38, corner_radius=12, fg_color=CARD_2,
                     border_width=0, text_color=TEXT, placeholder_text="Your numeric ID"
                     ).pack(fill="x")
        self.tg_pad = ctk.CTkFrame(card, height=16, fg_color="transparent")
        self.tg_pad.pack()
        self._toggle_send()

        # actions
        acts = ctk.CTkFrame(self, fg_color="transparent")
        acts.pack(fill="x", padx=20, pady=(14, 0))
        acts.columnconfigure((0, 1), weight=1, uniform="a")
        ctk.CTkButton(acts, text="Open folder", height=42, corner_radius=14, fg_color=CARD,
                      hover_color=CARD_2, text_color=TEXT, font=ctk.CTkFont(FONT, 13, "bold"),
                      command=self.open_folder).grid(row=0, column=0, padx=(0, 6), sticky="ew")
        self.play_btn = ctk.CTkButton(acts, text="Play last video", height=42, corner_radius=14,
                                      fg_color=CARD, hover_color=CARD_2, text_color=TEXT,
                                      font=ctk.CTkFont(FONT, 13, "bold"), command=self.play_last)
        self.play_btn.grid(row=0, column=1, padx=(6, 0), sticky="ew")

        # status pill
        self.status = ctk.StringVar(value="Ready when you are")
        self.pill = ctk.CTkLabel(self, textvariable=self.status, wraplength=340, justify="center",
                                 font=ctk.CTkFont(FONT, 12), text_color=TEXT, fg_color=CARD,
                                 corner_radius=14, padx=14, pady=8)
        self.pill.pack(pady=(14, 0))

        ctk.CTkLabel(self, text=f"v{__version__}  ·  made by CodeMate", font=ctk.CTkFont(FONT, 11),
                     text_color=MUTED).pack(pady=(12, 0))

        self.hotkeys = keyboard.GlobalHotKeys({"<f9>": lambda: self.q.put("toggle")})
        self.hotkeys.start()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(40, self.tick)

    # ---- ui helpers
    def _set_icon(self):
        try:
            self.iconbitmap(res("icon.ico"))
        except Exception:
            pass

    def _on_size(self, v):
        self.size_lbl.configure(text=f"{int(float(v))} px")

    def _toggle_send(self):
        if self.send.get():
            self.tg.pack(fill="x", padx=18, before=self.tg_pad)
        else:
            self.tg.pack_forget()

    def _say(self, text, color=TEXT):
        self.status.set(text)
        self.pill.configure(text_color=color)

    def open_folder(self):
        OUTDIR.mkdir(exist_ok=True)
        try:
            os.startfile(str(OUTDIR))
        except Exception:
            self._say("Couldn't open the folder. Look in your user folder: RoundRec", PEACH)

    def play_last(self):
        if self.last_path and pathlib.Path(self.last_path).exists():
            try:
                os.startfile(str(self.last_path))
            except Exception:
                self._say("Couldn't open the video. Try the folder instead.", PEACH)
        else:
            self._say("Record something first, then it shows up here.", MUTED)

    # ---- drawing
    def draw(self):
        c, s, W = self.canvas, self.s, self.W
        c.delete("all")
        pad = 16 * s
        thick = max(int(10 * s), 4)
        c.create_oval(pad, pad, W - pad, W - pad, outline=TRACK, width=thick)
        mid = W / 2
        if self.recording:
            el = min(self.rec.elapsed, MAX_SEC)
            c.create_arc(pad, pad, W - pad, W - pad, start=90, extent=-max(el / MAX_SEC * 359.9, 0.5),
                         style="arc", outline=PINK, width=thick)
            r = (92 + 3 * math.sin(time.perf_counter() * 5)) * s
            c.create_oval(mid - r, mid - r, mid + r, mid + r, fill="#2A1530", outline="")
            dot = 7 * s * (0.75 + 0.25 * (1 + math.sin(time.perf_counter() * 6)) / 2)
            c.create_oval(mid - dot, mid - 52 * s - dot, mid + dot, mid - 52 * s + dot, fill=REC, outline="")
            m, sec = divmod(int(el), 60)
            c.create_text(mid, mid - 2 * s, text=f"{m:02d}:{sec:02d}", fill=TEXT,
                          font=(FONT, -int(42 * s), "bold"))
            c.create_text(mid, mid + 40 * s, text="tap to stop", fill=MUTED, font=(FONT, -int(13 * s)))
        else:
            r = 96 * s
            c.create_oval(mid - r, mid - r, mid + r, mid + r, fill=INNER, outline="")
            if self.logo_img:
                c.create_image(mid, mid - 14 * s, image=self.logo_img)
            if self.busy:
                c.create_text(mid, mid + 66 * s, text="saving…", fill=PINK, font=(FONT, -int(14 * s), "bold"))
            else:
                c.create_text(mid, mid + 66 * s, text="tap to record", fill=MUTED,
                              font=(FONT, -int(14 * s)))

    def tick(self):
        try:
            while True:
                msg = self.q.get_nowait()
                if msg == "toggle":
                    self.toggle()
                elif msg[0] == "status":
                    self._say(msg[1])
                elif msg[0] == "done":
                    self.recording = False
                    self.busy = False
                    if msg[2]:
                        self.last_path = msg[2]
                    self.deiconify()
                    self.lift()
                    self._say(msg[1], msg[3])
        except queue.Empty:
            pass
        self.draw()
        self.after(40, self.tick)

    # ---- recording
    def toggle(self):
        if self.busy and not self.recording:
            return
        if self.recording:
            self.rec.stop_evt.set()
            self.busy = True
            return
        try:
            CONFIG.write_text(json.dumps({"size": self.size.get(), "send": self.send.get(), "mic": self.mic.get(),
                                          "token": self.token.get(), "chat": self.chat.get()}))
        except Exception:
            pass
        OUTDIR.mkdir(exist_ok=True)
        path = OUTDIR / f"round_{datetime.now():%Y%m%d_%H%M%S}.mp4"
        self.recording = True
        self._say("Recording. Press F9 to stop.", PINK)
        self.iconify()
        threading.Thread(target=self.work, args=(self.size.get(), path, self.mic.get(), self.send.get(),
                                                 self.token.get().strip(), self.chat.get().strip()),
                         daemon=True).start()

    def work(self, size, path, mic, send, token, chat):
        try:
            secs = self.rec.run(size, path, mic)
            self.busy = True
            msg, color = f"Saved {secs:.0f}s video to RoundRec folder.", TEXT
            if mic and not self.rec.mic_ok:
                msg, color = "Saved without sound. No microphone was found.", PEACH
            if send:
                if token and chat:
                    self.q.put(("status", "Sending to Telegram…"))
                    ok, text = send_note(token, chat, path)
                    if ok:
                        msg, color = "Sent to your bot chat. Forward it to a friend.", TEXT
                    elif "chat not found" in text or "can't initiate" in text or "Forbidden" in text:
                        msg, color = "Telegram said no. Open your bot and send /start first.", PEACH
                    elif "Unauthorized" in text:
                        msg, color = "Bot token looks wrong. Check it in Send to Telegram.", PEACH
                    else:
                        msg, color = f"Send failed: {text[:120]}", PEACH
                else:
                    msg, color = "Saved. Add a bot token and Chat ID to send it.", PEACH
            self.q.put(("done", msg, str(path), color))
        except Exception as e:
            self.q.put(("done", f"Something went wrong: {e}", None, PEACH))

    def close(self):
        self.rec.stop_evt.set()
        try:
            self.hotkeys.stop()
        except Exception:
            pass
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
