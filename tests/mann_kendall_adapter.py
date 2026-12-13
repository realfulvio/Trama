"""Map Mann–Kendall result sheets onto the package verifier's JSON.

The package oracle (``verifica.py`` next to the task zip) is the acceptance reference. This module only reads
Trama's sheets, or a CSV exported from them, and builds that schema. It does not reimplement the test.
"""
import math
from pathlib import Path

import pandas as pd

from analisi import mann_kendall as mk

PACKAGE = Path(__file__).resolve().parent / "data" / "mann_kendall"
P_EXACT = (mk.EXACT, "p_esatto")
P_NORMAL = (mk.NORMAL, "p_normale")


def frame_from_rows(rows, *, exclude=()):
    """A worksheet frame. ``exclude`` is 1-based rows whose response cell is excluded."""
    frame = pd.DataFrame(rows)
    if exclude:
        column = "Valore" if "Valore" in frame.columns else frame.columns[-1]
        frame.attrs["excluded_cells"] = [(row - 1, column) for row in exclude]
    return frame


def package_frames():
    """The four delivered sheets. Row 6 of serie is excluded; row 7 is empty."""
    root = PACKAGE / "dati"
    frames = {name: pd.read_csv(root / f"{name}.csv") for name in ("serie", "pareggi", "costante", "tempi-duplicati")}
    frames["serie"].attrs["excluded_cells"] = [(5, "Valore")]
    return frames


def _blank(value):
    if value is None:
        return True
    try:
        if pd.isna(value):
            return True
    except TypeError:
        return False
    return False


def _number(value):
    if _blank(value):
        return None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        return float(text)
    number = int(value) if isinstance(value, int) or (hasattr(value, "is_integer") and float(value).is_integer()
                                                      and abs(float(value)) < 2**53 and type(value) is not float
                                                      and not isinstance(value, float)) else float(value)
    if isinstance(number, float) and number.is_integer() and abs(number) < 2**53 and _blank(value) is False:
        # Counts are integers. A float that is a whole number and came from an integer column stays a float when
        # the caller asks for a measurement (variance, tau, p, slope).
        return number
    return number


def count(value):
    """An integer count. A blank is not a count."""
    if _blank(value):
        raise ValueError("missing count")
    number = int(value) if not isinstance(value, str) else int(float(value))
    return number


def measurement(value):
    """A JSON number, or None when the cell is empty."""
    if _blank(value):
        return None
    if isinstance(value, str):
        text = value.strip().replace(",", ".")
        if not text:
            return None
        return float(text)
    return float(value)


def tails(summary):
    """[increasing, decreasing, two-sided], or None when every p cell is empty."""
    values = [measurement(summary[name].iloc[0]) for name in ("p increasing", "p decreasing", "p two-sided")]
    return None if all(value is None for value in values) else values


def record(summary, omitted):
    """One case of the verifier schema, apart from the two p lists (those come from two runs)."""
    row = summary.iloc[0]
    return {
        "n": count(row["n"]),
        "C": count(row["Concordant pairs"]),
        "D": count(row["Discordant pairs"]),
        "T": count(row["Tied pairs"]),
        "S": count(row["S"]),
        "varianza": measurement(row["Variance of S"]),
        "tau": measurement(row["Kendall tau-b"]),
        "sen": measurement(row["Sen slope"]),
        "righe_scartate": [] if omitted is None or len(omitted) == 0 else [count(value) for value in omitted["Source row"]],
    }


def case_json(exact_summary, exact_omitted, normal_summary, normal_omitted):
    """The verifier object: counts from either run, both p lists, and the same omitted rows."""
    left = record(exact_summary, exact_omitted)
    right = record(normal_summary, normal_omitted)
    for key in ("n", "C", "D", "T", "S", "varianza", "tau", "sen", "righe_scartate"):
        if left[key] != right[key] and not (isinstance(left[key], float) and isinstance(right[key], float)
                                             and math.isclose(left[key], right[key], rel_tol=0, abs_tol=0)):
            raise ValueError(f"{key} differs between the exact and the normal run: {left[key]!r} vs {right[key]!r}")
    left["p_esatto"] = tails(exact_summary)
    left["p_normale"] = tails(normal_summary)
    return left


def run(frame, method):
    """Summary and omitted sheets for one p-value method, two-sided, with the Sen slope."""
    result = mk.mann_kendall(frame, {
        mk.RESPONSE: "Valore", mk.TIME: "Tempo", mk.P_METHOD: method, mk.ALTERNATIVE: mk.TWO_SIDED, mk.SEN: True,
    })
    return result.tables[mk.SUMMARY], result.tables[mk.OMITTED_SHEET]


def package_result():
    """The three cases of atteso.json, from the engine, in that order."""
    frames = package_frames()
    found = {}
    for name in ("serie", "pareggi", "costante"):
        exact = run(frames[name], mk.EXACT)
        normal = run(frames[name], mk.NORMAL)
        found[name] = case_json(*exact, *normal)
    return found
