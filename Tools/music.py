"""Bake a short celesta waltz locally, with no synthesizer needed at runtime."""

import wave
from pathlib import Path

import numpy as np


RATE = 44100
BEAT = .48
OUT = Path(__file__).resolve().parents[1] / "Art" / "Noel.wav"
PHRASE = [
    (60, 67, 76, 79, 83), (55, 62, 81, 79, 74),
    (57, 64, 76, 81, 84), (52, 59, 83, 79, 76),
    (53, 60, 77, 81, 88), (60, 67, 86, 84, 79),
    (55, 62, 81, 83, 74), (48, 55, 72, 79, 84),
]


def tine(note):
    t = np.arange(2 * RATE) / RATE
    phase = t * (2 * np.pi * 440 * 2 ** ((note - 69) / 12))
    tone = (np.sin(phase) + .16 * np.sin(phase * 2.004)) * np.exp(-3.8 * t)
    attack = np.exp(-14 * t) * (.18 * np.sin(phase * 3.06) + .08 * np.sin(phase * 5.13))
    return (tone + attack) * (1 - np.exp(-450 * t))


if __name__ == "__main__":
    track = np.zeros(round((len(PHRASE) * 3 * BEAT + 2) * RATE))
    for bar, chord in enumerate(PHRASE):
        for note, beat, gain in zip(chord, (0, 1, .03, 1.51, 2), (.45, .22, .8, .48, .6)):
            start = round((bar * 3 + beat) * BEAT * RATE)
            track[start:start + 2 * RATE] += gain * tine(note)
    with wave.open(str(OUT), "wb") as audio:
        audio.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        audio.writeframes((track / np.max(np.abs(track)) * 9000).astype("<i2").tobytes())
