# -*- coding: utf-8 -*-
"""Local faster-whisper worker for the SayHand WorkBuddy bridge.

Run with the asr-env Python (3.12):
    asr-env/Scripts/python.exe asr_worker.py --daemon
Reads one JSON object per line on stdin:
    {"path": "C:/.../speech.wav", "language": "zh"}
Writes one JSON object per line on stdout:
    {"ok": true, "text": "...", "ms": 123, "lang": "zh"}
or
    {"ok": false, "error": "..."}
"""
import glob
import io
import json
import os
import sys
import time

BASE = os.environ.get("SAYHAND_ASR_BASE", r"C:/Users/mj/Documents/deepseek-harness/default-workspace")
ASR_ENV = os.path.join(BASE, "asr-env")
SITE = os.path.join(ASR_ENV, "Lib", "site-packages")
MODEL = os.environ.get("SAYHAND_ASR_MODEL", os.path.join(BASE, "models", "faster-whisper-large-v3"))


def setup_dlls():
    # ctranslate2 needs cuBLAS / cuDNN / nvrtc DLLs from the nvidia wheels on PATH
    dirs = []
    for sub in ("cublas", "cudnn", "cuda_nvrtc", "cuda_runtime"):
        for d in glob.glob(os.path.join(SITE, "nvidia", sub, "bin")):
            dirs.append(d)
            try:
                os.add_dll_directory(d)
            except Exception:
                pass
    if dirs:
        os.environ["PATH"] = ";".join(dirs) + ";" + os.environ.get("PATH", "")
    return dirs


def load_audio(path):
    """Return 16 kHz mono float32 numpy audio. WAV is read directly (SayHand sends PCM16 WAV);
    other media is decoded through PyAV, because faster-whisper's own av.open call may not match
    the installed av version."""
    import numpy as np
    import wave

    if path.lower().endswith(".wav"):
        with wave.open(path, "rb") as w:
            ch, width, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
            raw = w.readframes(n)
        if width == 2:
            a = np.frombuffer(raw, dtype="<i2").astype("float32") / 32768.0
        elif width == 1:
            a = (np.frombuffer(raw, dtype=np.uint8).astype("float32") - 128.0) / 128.0
        else:
            raise ValueError("unsupported wav sample width %d" % width)
        if ch > 1:
            a = a.reshape(-1, ch).mean(axis=1)
        if rate != 16000:
            # linear interpolation is plenty for speech
            import math
            n_out = int(round(a.size * 16000.0 / rate))
            idx = np.linspace(0, a.size - 1, n_out).astype("float64")
            a = np.interp(idx, np.arange(a.size), a).astype("float32")
        return a
    import av

    c = av.open(path)
    st = next(s for s in c.streams if s.type == "audio")
    res = av.AudioResampler(format="s16", rate=16000, layout="mono")
    chunks = []
    for fr in c.decode(st):
        for r in res.resample(fr):
            arr = r.to_ndarray().reshape(-1).astype("float32") / 32768.0
            chunks.append(arr)
    for r in res.resample(None):
        chunks.append(r.to_ndarray().reshape(-1).astype("float32") / 32768.0)
    c.close()
    return np.concatenate(chunks) if chunks else np.zeros(0, dtype="float32")


def emit(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main():
    setup_dlls()
    from faster_whisper import WhisperModel  # imported after DLL paths are set

    t0 = time.time()
    device = os.environ.get("SAYHAND_ASR_DEVICE", "cuda")
    model = None
    err = None
    for dev, dtype in ((device, "float16"), ("cpu", "int8")):
        if dev == "cpu" and device != "cpu" and model is not None:
            break
        try:
            model = WhisperModel(MODEL, device=dev, compute_type=dtype)
            device = dev
            break
        except Exception as e:  # fall back to CPU once
            err = "%s: %s" % (type(e).__name__, e)
            model = None
    load_ms = int((time.time() - t0) * 1000)
    if model is None:
        emit({"ok": False, "error": "model load failed: " + str(err), "ms": load_ms})
    else:
        # first CUDA inference pays a large one-time init cost; do it here so the first real command is fast
        wt = time.time()
        try:
            import numpy as np
            segs, _ = model.transcribe(np.zeros(16000 * 2, dtype="float32"), language="zh", beam_size=1, without_timestamps=True)
            list(segs)
        except Exception:
            pass
        emit({"ok": True, "ready": True, "device": device, "load_ms": load_ms, "warm_ms": int((time.time() - wt) * 1000)})

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        t = time.time()
        try:
            req = json.loads(line)
            path = req["path"]
            lang = req.get("language") or None
            if lang in ("auto", ""):
                lang = None
            audio = load_audio(path)
            if audio.size < 1600:
                emit({"ok": True, "text": "", "ms": int((time.time() - t) * 1000), "lang": lang or "", "device": device})
                continue
            # SayHand sends each pause-delimited piece separately (often 1-4 s) and the DeepSeek
            # route carries no language hint. Auto-detection on short pieces is unreliable, so:
            # transcribe once; if the detected language is not zh/en or the confidence is low,
            # retry forced to Chinese.
            forced = lang
            if forced:
                # known language: greedy single pass, no temperature fallback -> sub-second on short pieces
                segments, info = model.transcribe(
                    audio,
                    language=forced,
                    beam_size=1,
                    temperature=0.0,
                    condition_on_previous_text=False,
                    without_timestamps=True,
                    vad_filter=False,
                    initial_prompt=(req.get("prompt") or "以下是普通话的电脑操作指令，可能包含应用名称和快捷键。") if forced == "zh" else None,
                )
                text = "".join(s.text for s in segments).strip()
                detected = info.language
                prob = float(getattr(info, "language_probability", 0.0) or 0.0)
            else:
                # auto mode: first try detection; if it is not zh/en or unsure, retry forced to Chinese
                segments, info = model.transcribe(
                    audio,
                    language=None,
                    beam_size=1,
                    condition_on_previous_text=False,
                    without_timestamps=True,
                    vad_filter=False,
                    initial_prompt=req.get("prompt") or "以下是普通话的电脑操作指令，可能包含应用名称和快捷键。",
                )
                text = "".join(s.text for s in segments).strip()
                detected = info.language
                prob = float(getattr(info, "language_probability", 0.0) or 0.0)
                if detected not in ("zh", "en") or prob < 0.80:
                    segments2, info2 = model.transcribe(
                        audio, language="zh", beam_size=1, temperature=0.0,
                        condition_on_previous_text=False, without_timestamps=True, vad_filter=False,
                        initial_prompt=req.get("prompt") or "以下是普通话的电脑操作指令，可能包含应用名称和快捷键。",
                    )
                    text2 = "".join(s.text for s in segments2).strip()
                    if text2:
                        text, detected, prob = text2, "zh", 1.0
            emit({"ok": True, "text": text, "ms": int((time.time() - t) * 1000), "lang": detected, "prob": round(prob, 3), "device": device})
        except Exception as e:
            emit({"ok": False, "error": "%s: %s" % (type(e).__name__, e), "ms": int((time.time() - t) * 1000)})


if __name__ == "__main__":
    try:
        sys.stdin.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    main()
