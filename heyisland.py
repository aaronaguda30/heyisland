"""HeyIsland: listens all the time, acts only when a sentence starts with "hey".

  "hey, open YouTube"            -> does it
  "hey, what's the dollar rate"  -> the answer pops up in the island above the clock
  "Hey Jarvis" / "Hey Island" ... (pause) ... "pause the video"  -> also works

Speech detection, the wake word and speech-to-text all run on this computer. Audio is
never saved or sent. Sentences that do not start with the trigger are dropped without
being logged. Only questions and selected-text requests go out, to Groq.
"""
import atexit
import json
import os
import queue
import re
import socket
import subprocess
import sys
import threading
import time
from collections import deque

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("DISPLAY", ":0")

import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel
from openwakeword.model import Model as WakeModel
from openwakeword.vad import VAD

import commands
import features
import settings
from brain import Brain

HERE = settings.HERE
MODELS = settings.MODELS
RATE, BLOCK = 16000, 1280                     # 80 ms blocks
WAKE_THRESHOLD = float(os.environ.get("HEYISLAND_WAKE_THRESHOLD", "0.5"))
ISLAND_SOCK = settings.SOCK

# "Hey Jarvis" is the ready-made openWakeWord model; "Hey Island" is matched from the transcript.
STRONG = re.compile(r"^(?:(?:hey|hay|hi|ok|okay|yo)\s+)?(?:jarvis|jervis|travis|charvis|island|hey island)\b[\s,.!?]*")
WEAK = re.compile(r"^(?:hey|hay|hei)\b[\s,.!?]*")
INTENT = re.compile(
    r"^(open|launch|start|close|quit|switch|go|play|pause|stop|resume|continue|next|previous|skip|"
    r"rewind|forward|volume|louder|quieter|mute|unmute|scroll|new tab|refresh|reload|full ?screen|"
    r"search|google|look up|download|youtube|show|set|turn|"
    r"what|what's|whats|who|who's|when|where|why|how|which|is|are|was|were|can|could|do|does|did|"
    r"will|should|tell|check|give|find|define|explain|convert|calculate|"
    r"summari[sz]e|fix|correct|make|rewrite|translate|reply|write|paste|send|remind|timer|cancel|clear|"
    r"note|take a note|remember|read|list|run|build|git|project|reload|edit|switch to|\w+ mode)\b")
CHATTER = re.compile(r"\b(guys|everyone|everybody|welcome back|subscribe|what's up|whats up)\b")


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def clean(text):
    return re.sub(r"\s+", " ", text.lower().replace("’", "'")).strip()


def trigger(text, armed):
    """Return the command after the trigger, "" for a bare trigger, or None to ignore.
    armed: "strong" after "Hey Jarvis"/"Hey Island" (take anything), "weak" after a bare "hey"."""
    t = clean(text)
    m = STRONG.match(t)
    if m:
        return t[m.end():].strip(" ,.!?")
    m = WEAK.match(t)
    if m:
        rest = t[m.end():].strip(" ,.!?")
        if not rest:
            return ""
        if INTENT.match(rest) and not CHATTER.search(rest):
            return rest
        return None
    rest = t.strip(" ,.!?")
    if armed == "strong":
        return rest
    if armed == "weak" and INTENT.match(rest) and not CHATTER.search(rest):
        return rest
    return None


class HeyIsland:
    def __init__(self):
        log("loading models...")
        self.wake = WakeModel(wakeword_models=[str(MODELS / "hey_jarvis_v0.1.onnx")],
                              inference_framework="onnx",
                              melspec_model_path=str(MODELS / "melspectrogram.onnx"),
                              embedding_model_path=str(MODELS / "embedding_model.onnx"))
        self.vad = VAD(model_path=str(MODELS / "silero_vad.onnx"))
        self.fast = WhisperModel("base.en", device="cpu", compute_type="int8",
                                 download_root=str(MODELS / "whisper"), cpu_threads=4)
        self.accurate = WhisperModel("small.en", device="cpu", compute_type="int8",
                                     download_root=str(MODELS / "whisper"), cpu_threads=4)
        self.brain = Brain()
        self.audio = queue.Queue()
        self.armed_until = 0.0
        self.armed_kind = None
        self.tick = self._tone([1200], 0.05)
        self.done = self._tone([1000, 1500], 0.05)
        self.fail = self._tone([330], 0.14)
        self.alarm = self._tone([880, 0, 880, 0, 1320], 0.12, vol=0.22)
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.island_proc = subprocess.Popen(["/usr/bin/python3", str(HERE / "island.py")],
                                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        atexit.register(self.island_proc.terminate)
        self.features = features.Features(self.island, lambda kind: self.sound(getattr(self, kind)))
        log("ready" + ("" if self.brain.key else " (no GROQ_API_KEY: commands only)"))

    # ---------- output ----------
    def _tone(self, freqs, dur, vol=0.10, rate=22050):
        parts = []
        for f in freqs:
            t = np.arange(int(rate * dur)) / rate
            parts.append(vol * np.sin(2 * np.pi * f * t) * np.hanning(len(t)))
        return np.concatenate(parts).astype(np.float32), rate

    def sound(self, tone):
        try:
            sd.play(*tone)
        except sd.PortAudioError:
            pass

    def island(self, state, **kw):
        try:
            self.sock.sendto(json.dumps({"state": state, **kw}).encode(), ISLAND_SOCK)
        except OSError:
            pass

    # ---------- input ----------
    def _callback(self, indata, frames, time_info, status):
        self.audio.put(indata[:, 0].copy())

    def transcribe(self, model, audio):
        segs, _ = model.transcribe(audio.astype(np.float32) / 32768, language="en", beam_size=1,
                                   vad_filter=False, condition_on_previous_text=False,
                                   initial_prompt="Hey Island, open YouTube. Hey, what's the time?")
        return " ".join(s.text for s in segs).strip()

    def run(self):
        pre = deque(maxlen=5)            # 0.4 s before speech starts
        seg, speech, silent = None, 0, 0
        with sd.InputStream(samplerate=RATE, channels=1, dtype="int16",
                            blocksize=BLOCK, callback=self._callback):
            while True:
                block = self.audio.get()
                score = self.wake.predict(block)["hey_jarvis_v0.1"]
                if score >= WAKE_THRESHOLD and time.time() > self.armed_until:
                    log(f"wake word ({score:.2f})")
                    self.armed_until, self.armed_kind = time.time() + 7, "strong"
                    self.sound(self.tick)
                    self.island("listening")
                is_speech = self.vad.predict(block) > 0.5
                if seg is None:
                    pre.append(block)
                    if is_speech:
                        seg, speech, silent = list(pre), 1, 0
                    continue
                seg.append(block)
                if is_speech:
                    speech, silent = speech + 1, 0
                else:
                    silent += 1
                if speech < 3 and silent >= 6:           # a short noise, not speech
                    seg = None
                elif (speech >= 3 and silent >= 9) or len(seg) >= 150:   # 0.7 s pause or 12 s
                    audio = np.concatenate(seg)
                    seg = None
                    self.process(audio)
                    self.wake.reset()
                    self.vad.reset_states()

    # ---------- one sentence ----------
    def process(self, audio):
        armed = self.armed_kind if time.time() < self.armed_until else None
        quick = self.transcribe(self.fast, audio)
        if trigger(quick, armed) is None and armed != "strong":
            log(f"ignored speech ({len(quick.split())} words)")
            return
        text = self.transcribe(self.accurate, audio) or quick
        cmd = trigger(text, armed)
        if cmd is None:
            cmd = trigger(quick, armed)
        log(f"heard: {text!r} -> {cmd!r}")
        if cmd is None:
            return
        if cmd == "":
            strong = bool(STRONG.match(clean(text))) or armed == "strong"
            self.armed_until, self.armed_kind = time.time() + 7, ("strong" if strong else "weak")
            self.sound(self.tick)
            self.island("listening")
            return
        self.armed_until = 0
        if re.search(r"\b(shut ?down|turn off|exit|quit) (yourself|jarvis|island|heyisland|hey island)\b", cmd):
            self.island("done", text="HeyIsland is off. Click the tray icon to turn it on")
            settings.set_enabled(False)
            self.sound(self.done)
            time.sleep(1.5)
            sys.exit(0)
        self.sound(self.tick)
        self.island("heard", text=cmd)
        try:
            reply = self.features.handle(cmd, self.brain.key)
            if reply is features.ASYNC:
                log("running in background:", cmd)
                return
            if reply is None:
                reply = commands.handle(cmd)
        except commands.Failed as e:
            self.sound(self.fail)
            self.island("fail", text=str(e) or "Didn't catch that")
            return
        if reply is not None:
            log("done:", reply)
            self.sound(self.done)
            self.island("done", text=reply)
            return
        threading.Thread(target=self.answer, args=(cmd,), daemon=True).start()

    def answer(self, question):
        self.island("thinking", text="Thinking")
        ans, source = self.brain.answer(question, status=lambda s: self.island("thinking", text=s))
        log(f"answer ({source}): {ans}")
        self.sound(self.done)
        self.island("answer", title=f"{question[:1].upper()}{question[1:]}  ·  {source}", text=ans)


if __name__ == "__main__":
    if "--ask" in sys.argv:       # test without the mic: heyisland.py --ask "hey what's the dollar rate"
        text = sys.argv[sys.argv.index("--ask") + 1]
        cmd = trigger(text, False)
        print("trigger ->", repr(cmd))
        if cmd:
            try:
                print(commands.handle(cmd) or Brain().answer(cmd))
            except commands.Failed as e:
                print("failed:", e)
        sys.exit(0)
    HeyIsland().run()
