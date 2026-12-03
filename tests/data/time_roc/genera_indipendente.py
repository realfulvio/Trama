"""Writes indipendente.csv and indipendente-distinti.csv: 300 synthetic subjects with tied times and tied scores (seed 20261203).

Times are rounded to 0.5 and scores to one decimal, so both kinds of ties occur; about a third of the subjects are
censored, some before the first event. Run with the standard library and NumPy: ``python genera_indipendente.py``.
"""
from pathlib import Path

import numpy as np

rng = np.random.Generator(np.random.PCG64(20261203))
n = 300
score = np.round(rng.normal(0.0, 1.0, n), 1)
event_time = rng.exponential(6.0 * np.exp(-0.8 * score))
censor_time = rng.uniform(0.2, 14.0, n)
time = np.round(np.minimum(event_time, censor_time) * 2) / 2 + 0.5
event = (event_time <= censor_time).astype(int)
lines = ["ID,Tempo,Evento,Punteggio"]
lines += [f"S{i + 1:03d},{t:g},{e},{s:g}" for i, (t, e, s) in enumerate(zip(time, event, score))]
Path(__file__).with_name("indipendente.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")

# The same subjects with every censoring moved by +0.25: events and censorings never share a time (ties remain among
# the events and among the censorings). On these data the tie convention of the censoring curve cannot matter.
shifted = time + np.where(event == 1, 0.0, 0.25)
lines = ["ID,Tempo,Evento,Punteggio"]
lines += [f"S{i + 1:03d},{t:g},{e},{s:g}" for i, (t, e, s) in enumerate(zip(shifted, event, score))]
Path(__file__).with_name("indipendente-distinti.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
