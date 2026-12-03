"""Pure-Python gentle sound synthesizer and non-blocking PipeWire/Pulse/ALSA player."""

from __future__ import annotations

import math
import shutil
import struct
import subprocess
import wave
from pathlib import Path

from boymoder_pet.paths import ensure_dir, sfx_cache_dir

SAMPLE_RATE = 22050
NOTES = {
    "celebrate": [(523.25, 0.08), (659.25, 0.09), (783.99, 0.14)],
    "attention": [(587.33, 0.09), (880.0, 0.14)],
    "pet": [(659.25, 0.07), (783.99, 0.09)],
    "error": [(330.0, 0.10), (261.63, 0.16)],
}


def _player_cmd() -> str | None:
    for tool in ("pw-play", "paplay", "aplay"):
        found = shutil.which(tool)
        if found:
            return found
    return None


def _ensure_wav(name: str, volume: float = 0.5, out_dir: Path | None = None) -> Path | None:
    vol_pct = max(0, min(100, int(round(volume * 100))))
    if vol_pct <= 0:
        return None
    seq = NOTES.get(name)
    if not seq:
        return None
    target_dir = ensure_dir(out_dir or sfx_cache_dir())
    wav_path = target_dir / f"{name}_v{vol_pct}.wav"
    if wav_path.exists():
        return wav_path

    amp = 0.36 * (vol_pct / 100.0)
    frames = bytearray()
    for freq, dur in seq:
        n_samples = int(SAMPLE_RATE * dur)
        for i in range(n_samples):
            t = i / SAMPLE_RATE
            env = min(1.0, i / (SAMPLE_RATE * 0.012)) * math.exp(-5.0 * t / max(0.05, dur))
            val = amp * env * (math.sin(2.0 * math.pi * freq * t) + 0.25 * math.sin(4.0 * math.pi * freq * t))
            frames.extend(struct.pack("<h", max(-32767, min(32767, int(val * 32767)))))

    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(bytes(frames))
    return wav_path


def play_sfx(name: str, volume: float = 0.5) -> None:
    if volume <= 0.0:
        return
    player = _player_cmd()
    if not player:
        return
    try:
        wav = _ensure_wav(name, volume=volume)
        if wav is None:
            return
        subprocess.Popen(
            [player, str(wav)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        pass
