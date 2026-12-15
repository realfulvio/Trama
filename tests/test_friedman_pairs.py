"""Paired rank permutations after Friedman, checked against the package oracle."""
import math
import threading
from fractions import Fraction
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from analisi import friedman_pairs as pairs
from analisi.field_error import FieldError
from analisi.inference import friedman
from analisi.monte_carlo import MonteCarloCancelled

DATA = Path(__file__).resolve().parent / "data" / "friedman_pairs"
EXPECTED = DATA / "atteso.json"


def _frame(name):
    return pd.read_csv(DATA / name)


def _run(frame, **extra):
    options = {"Dunn comparisons": "All pairs", "Comparison method": "Paired rank permutation",
               "P-value calculation": "Exact", "Dunn alpha": 0.05, **extra}
    return friedman(frame, "Response", "Group", "Subject", comparisons=options)


def _case(name):
    import json
    return json.loads(EXPECTED.read_text())[name]


def _close(actual, expected):
    left, right = Fraction(actual), Fraction(expected)
    if left.denominator == 1 and right.denominator == 1:
        assert left == right
    else:
        assert math.isclose(float(left), float(right), rel_tol=0, abs_tol=1e-12)


def test_pareggi_matches_the_oracle():
    result = _run(_frame("pareggi.csv"))
    expected = _case("pareggi")
    _close(result["Kendall W"].iloc[0]["Kendall W"], expected["Kendall W"])
    rows = result["Paired rank permutation"]
    assert list(zip(rows["First"], rows["Second"])) == [("A", "B"), ("A", "C"), ("B", "C")]
    for row, item in zip(rows.to_dict("records"), expected["pairs"]):
        assert (row["First"], row["Second"]) == (item["First"], item["Second"])
        _close(row["N"], item["N"])
        _close(row["Nonzero blocks"], item["Nonzero blocks"])
        _close(row["Rank difference"], item["Rank difference"])
        _close(row["Extreme"], item["Extreme"])
        _close(row["Draws"], item["Draws"])
        _close(row["p"], item["p"])
        _close(row["Adjusted p"], item["Adjusted p"])
        assert row["Method"] == "Exact"
    ac = rows.iloc[1]
    assert ac["p"] == pytest.approx(1 / 128) and ac["Adjusted p"] == pytest.approx(3 / 128)


def test_control_and_zeros():
    control = _run(_frame("pareggi.csv"), **{"Dunn comparisons": "Versus control", "Control group": "C"})
    rows = control["Paired rank permutation"]
    assert list(zip(rows["First"], rows["Second"])) == [("C", "A"), ("C", "B")]
    expected = _case("controllo")
    for row, item in zip(rows.to_dict("records"), expected["pairs"]):
        _close(row["Rank difference"], item["Rank difference"])
        _close(row["p"], item["p"])
        _close(row["Adjusted p"], item["Adjusted p"])
    zeros = _run(_frame("zeri.csv"))
    zero = zeros["Paired rank permutation"].iloc[0]
    assert (zero["First"], zero["Second"], zero["Nonzero blocks"], zero["Extreme"], zero["Draws"]) == ("A", "B", 0, 1, 1)
    assert zero["p"] == 1 and zero["Method"] == "Exact"
    _close(zeros["Kendall W"].iloc[0]["Kendall W"], _case("zeri")["Kendall W"])


def test_validation_matches_the_base_and_a_reversed_pair_only_changes_sign():
    for name in ("incompleto.csv", "duplicato.csv"):
        frame = _frame(name)
        with pytest.raises(ValueError) as base:
            friedman(frame, "Response", "Group", "Subject")
        with pytest.raises(ValueError) as paired:
            _run(frame)
        assert str(base.value) == str(paired.value)
    constant = pd.DataFrame({"Response": [1, 1, 1, 2, 2, 2], "Group": ["A", "B", "C"] * 2,
                             "Subject": ["S"] * 3 + ["T"] * 3})
    with pytest.raises(ValueError) as base:
        friedman(constant, "Response", "Group", "Subject")
    with pytest.raises(ValueError) as paired:
        _run(constant)
    assert str(base.value) == str(paired.value)
    forward = _run(_frame("pareggi.csv"), **{"Dunn comparisons": "Selected pairs", "Selected pairs": [["A", "C"]]})
    reverse = _run(_frame("pareggi.csv"), **{"Dunn comparisons": "Selected pairs", "Selected pairs": [["C", "A"]]})
    left, right = forward["Paired rank permutation"].iloc[0], reverse["Paired rank permutation"].iloc[0]
    assert right["Rank difference"] == pytest.approx(-left["Rank difference"])
    assert right["p"] == left["p"] and right["Adjusted p"] == left["Adjusted p"]


def test_a_recipe_without_the_new_key_keeps_dunn():
    frame = _frame("pareggi.csv")
    base = friedman(frame, "Response", "Group", "Subject", comparisons={"Dunn comparisons": "All pairs"})
    explicit = friedman(frame, "Response", "Group", "Subject", comparisons={
        "Dunn comparisons": "All pairs", "Comparison method": "Dunn"})
    assert "Dunn comparisons" in base and "Paired rank permutation" not in base
    assert base["Dunn comparisons"].equals(explicit["Dunn comparisons"])
    assert base["Friedman"].equals(explicit["Friedman"])
    paired = _run(frame)
    assert paired["Friedman"].equals(base["Friedman"])


def _nineteen():
    rows = []
    for subject in range(19):
        values = (1, 1, 2) if subject == 0 else (1, 2, 3)
        for group, value in zip("ABC", values):
            rows.append({"Response": value, "Group": group, "Subject": f"S{subject:02d}"})
    return pd.DataFrame(rows)


def test_exact_names_the_pair_before_counting_and_automatic_mixes_methods(monkeypatch):
    def fail(*_args, **_kwargs):
        raise AssertionError("exact counting started")
    monkeypatch.setattr(pairs, "_exact_tail", fail)
    with pytest.raises(FieldError) as error:
        _run(_nineteen())
    assert error.value.field == "P-value calculation"
    assert "A" in str(error.value) and "C" in str(error.value) and "19" in str(error.value)
    monkeypatch.undo()
    mixed = _run(_nineteen(), **{"P-value calculation": "Automatic", "Replications": 99, "Seed": 7})
    methods = list(mixed["Paired rank permutation"]["Method"])
    assert methods == ["Exact", "Monte Carlo", "Monte Carlo"]
    notes = dict(zip(mixed["Paired rank permutation notes"]["Setting"], mixed["Paired rank permutation notes"]["Value"]))
    assert notes["Replications"] == "99" and notes["Seed"] == "7"


def test_monte_carlo_repeats_for_the_same_seed_and_cancel_stops_it():
    options = {"P-value calculation": "Monte Carlo", "Replications": 200, "Seed": 11}
    first = _run(_frame("pareggi.csv"), **options)["Paired rank permutation"]
    second = _run(_frame("pareggi.csv"), **options)["Paired rank permutation"]
    assert first[["Extreme", "Draws", "p"]].equals(second[["Extreme", "Draws", "p"]])
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(MonteCarloCancelled):
        friedman(_frame("pareggi.csv"), "Response", "Group", "Subject", comparisons={
            "Dunn comparisons": "All pairs", "Comparison method": "Paired rank permutation",
            "P-value calculation": "Monte Carlo", "Replications": 9999, "Seed": 1}, cancel=cancel)


def test_monte_carlo_stays_far_below_a_replication_by_subject_matrix():
    import tracemalloc
    rows = [{"Response": subject + group, "Group": "ABC"[group], "Subject": f"S{subject:04d}"}
            for subject in range(1500) for group in range(3)]
    frame = pd.DataFrame(rows)
    tracemalloc.start()
    result = _run(frame, **{"P-value calculation": "Monte Carlo", "Replications": 4000, "Seed": 3})
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert list(result["Paired rank permutation"]["Method"]) == ["Monte Carlo", "Monte Carlo", "Monte Carlo"]
    # One float64 matrix of replications by subjects is 48 MB. The binomial aggregates must stay under that.
    assert peak < 4000 * 1500 * 8


def test_scipy_agrees_on_the_global_statistic_and_the_sign_tail():
    frame = _frame("pareggi.csv")
    result = _run(frame)
    wide = frame.pivot(index="Subject", columns="Group", values="Response")[["A", "B", "C"]]
    scipy_q = stats.friedmanchisquare(*[wide[name].to_numpy() for name in "ABC"]).statistic
    assert result["Friedman"].iloc[0]["Statistic"] == pytest.approx(scipy_q)
    ranks = stats.rankdata(wide.to_numpy(), axis=1)
    doubled = np.rint(2 * (ranks[:, 0] - ranks[:, 2])).astype(int)
    informative = doubled[doubled != 0]

    def statistic(sample, axis):
        return np.abs(np.sum(sample, axis=axis))

    draws = 2 ** len(informative)
    probe = stats.permutation_test((informative,), statistic, permutation_type="samples",
                                    alternative="greater", n_resamples=draws)
    observed = abs(int(informative.sum()))
    tail = int(np.count_nonzero(probe.null_distribution >= observed))
    ac = result["Paired rank permutation"].iloc[1]
    assert tail == ac["Extreme"] and draws == ac["Draws"]
