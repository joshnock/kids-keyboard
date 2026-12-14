#!/usr/bin/env python3
"""Build the Letter Invaders sound effects next to this script.

The clips are ordinary wav files so the game can play them offline.
Regenerate them by running this file.
"""

import math
import random
import struct
import subprocess
import wave
from pathlib import Path

RATE = 44100
HERE = Path(__file__).resolve().parent


def _clip(sample):
    if sample > 1:
        return 1.0
    if sample < -1:
        return -1.0
    return sample


def _save(name, samples):
    path = HERE / f"{name}.wav"
    with wave.open(str(path), "w") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        frames = b"".join(
            struct.pack("<h", int(_clip(sample) * 28000)) for sample in samples
        )
        handle.writeframes(frames)
    print(path, f"{len(samples) / RATE:.2f}s")


def _silence(seconds):
    return [0.0] * int(RATE * seconds)


def _mix(into, extra, at=0):
    end = at + len(extra)
    if end > len(into):
        into.extend([0.0] * (end - len(into)))
    for index, sample in enumerate(extra):
        into[at + index] += sample


def _env(length, attack, release):
    values = []
    for index in range(length):
        t = index / RATE
        fade = 1.0
        if t < attack:
            fade = t / attack
        tail = length / RATE - t
        if tail < release:
            fade *= tail / release
        values.append(max(0.0, fade))
    return values


def _sweep(seconds, start, end, kind="square", attack=0.01, release=0.08):
    length = int(RATE * seconds)
    envelope = _env(length, attack, release)
    phase = 0.0
    samples = []
    for index in range(length):
        along = index / max(1, length - 1)
        freq = start + (end - start) * along
        phase += 2 * math.pi * freq / RATE
        if kind == "square":
            raw = 1.0 if math.sin(phase) >= 0 else -1.0
            raw = 0.65 * raw + 0.35 * math.sin(phase * 2)
        elif kind == "sine":
            raw = math.sin(phase)
        else:
            raw = 2.0 * ((phase / (2 * math.pi)) % 1.0) - 1.0
        samples.append(raw * envelope[index])
    return samples


def _noise(seconds, decay, rng):
    length = int(RATE * seconds)
    samples = []
    level = 1.0
    for _ in range(length):
        level *= decay
        samples.append((rng.random() * 2 - 1) * level)
    return samples


def _lowpass(samples, cutoff):
    out = []
    state = 0.0
    coeff = min(1.0, cutoff / RATE * 2 * math.pi)
    for sample in samples:
        state += coeff * (sample - state)
        out.append(state)
    return out


def laser_blast():
    """A descending 80s laser that ends in a small explosion."""
    rng = random.Random(7)
    clip = _silence(0.7)
    _mix(clip, _sweep(0.34, 1680, 280, "square", 0.005, 0.05), 0)
    _mix(clip, [sample * 0.35 for sample in _sweep(0.28, 900, 140, "sine")], 0)
    boom = _lowpass(_noise(0.42, 0.9992, rng), 900)
    _mix(clip, [sample * 0.95 for sample in boom], int(RATE * 0.22))
    return clip


def pew_boom():
    """Two silly pews and a soft boom."""
    rng = random.Random(11)
    clip = _silence(0.62)
    _mix(clip, _sweep(0.09, 1480, 620, "square", 0.004, 0.03), 0)
    _mix(clip, _sweep(0.09, 1760, 540, "square", 0.004, 0.03), int(RATE * 0.11))
    boom = _lowpass(_noise(0.4, 0.9988, rng), 700)
    _mix(clip, [sample * 0.8 for sample in boom], int(RATE * 0.2))
    return clip


def ricochet():
    """A short metallic ping that bounces away."""
    rng = random.Random(3)
    clip = _silence(0.42)
    tick = _noise(0.03, 0.96, rng)
    _mix(clip, [sample * 0.5 for sample in tick], 0)
    _mix(clip, _sweep(0.16, 2100, 740, "sine", 0.002, 0.05), int(RATE * 0.02))
    _mix(clip, [sample * 0.55 for sample in _sweep(0.14, 1600, 480, "sine")], int(RATE * 0.14))
    _mix(clip, [sample * 0.28 for sample in _sweep(0.12, 980, 320, "sine")], int(RATE * 0.26))
    return clip


def laser_pistol():
    """A short sci-fi pistol zap, with no explosion."""
    clip = _silence(0.2)
    zap = _sweep(0.16, 2400, 520, "square", 0.003, 0.04)
    _mix(clip, [sample * 0.7 for sample in zap], 0)
    return clip


def _radio(samples):
    """Band-limit a voice and lay a little static over it."""
    rng = random.Random(19)
    high = 0.0
    low = 0.0
    high_coeff = 500 / RATE * 2 * math.pi
    low_coeff = min(1.0, 2600 / RATE * 2 * math.pi)
    out = []
    for index, sample in enumerate(samples):
        high += high_coeff * (sample - high)
        voiced = sample - high
        low += low_coeff * (voiced - low)
        flutter = 0.82 + 0.18 * math.sin(2 * math.pi * 6 * index / RATE)
        static = (rng.random() * 2 - 1) * 0.045
        shaped = math.tanh((low * flutter + static) * 1.6)
        out.append(shaped * 0.85)
    return out


def _read_wav(path):
    with wave.open(str(path), "r") as handle:
        rate = handle.getframerate()
        frames = handle.readframes(handle.getnframes())
        width = handle.getsampwidth()
        channels = handle.getnchannels()
    if width != 2:
        raise RuntimeError(f"{path} is not 16-bit")
    count = len(frames) // 2
    unpacked = struct.unpack("<" + "h" * count, frames)
    if channels == 2:
        unpacked = unpacked[::2]
    if rate == RATE:
        return [sample / 32768 for sample in unpacked]
    # espeak writes 22050 Hz. Stretch it to RATE by repeating samples.
    step = rate / RATE
    samples = []
    position = 0.0
    while int(position) < len(unpacked):
        samples.append(unpacked[int(position)] / 32768)
        position += step
    return samples


def houston():
    """A man on a cheap radio: 'Uh, Houston, that was a miss.'"""
    raw = HERE / "_houston_raw.wav"
    proc = subprocess.run(
        [
            "espeak-ng",
            "-v",
            "en-us",
            "-p",
            "38",
            "-s",
            "148",
            "-g",
            "3",
            "-w",
            str(raw),
            "Uh, Houston, that was a miss.",
        ],
        check=False,
    )
    if proc.returncode != 0 or not raw.exists():
        raise RuntimeError("espeak-ng could not say the Houston line")
    voice = _radio(_read_wav(raw))
    raw.unlink()
    peak = max(abs(sample) for sample in voice) or 1.0
    voice = [sample * (0.8 / peak) for sample in voice]
    click = [0.4, -0.2, 0.1] * 40
    clip = _silence(0.08)
    _mix(clip, click, 0)
    _mix(clip, voice, int(RATE * 0.06))
    _mix(clip, [sample * 0.4 for sample in click], len(clip))
    return clip


def main():
    _save("laser_blast", laser_blast())
    _save("pew_boom", pew_boom())
    _save("ricochet", ricochet())
    _save("laser_pistol", laser_pistol())
    _save("houston", houston())


if __name__ == "__main__":
    main()
