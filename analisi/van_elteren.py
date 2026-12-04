"""Stratified Wilcoxon test with van Elteren weights.

Each informative stratum is ranked on its own. The weight is 1/(N+1). A stratum
with one group, or with every value equal, is reported and left out of the sum.
The normal tail has no continuity correction. Exact enumeration keeps each
stratum's margins and is refused, before any permutation is built, when the
product of the assignment counts exceeds 200,000.
"""
from collections import Counter
from itertools import combinations, product
from math import comb, erfc, prod, sqrt

import numpy as np
import pandas as pd
from scipy import stats

from .analysis_chain import ChainCancelled
from .field_error import FieldError
from .reporting import Result
from .van_elteren_text import text

METHOD = "van Elteren test"
RESPONSE, GROUP, STRATUM = "Response", "Group", "Stratum"
FIRST, ALTERNATIVE, P_METHOD = "First group", "Alternative", "p-value method"
HIGHER, LOWER, TWO_SIDED = "First group higher", "First group lower", "Two-sided"
ALTERNATIVES = (TWO_SIDED, HIGHER, LOWER)
NORMAL, EXACT, AUTOMATIC = "Normal", "Exact", "Automatic"
METHODS = (AUTOMATIC, NORMAL, EXACT)
SUMMARY, STRATA = "Summary", "Strata"
MAX_ASSIGNMENTS = 200_000
_CANCEL_EVERY = 8192

OPTIONS = {
    RESPONSE: None, GROUP: None, STRATUM: None, FIRST: "group-level",
    ALTERNATIVE: ALTERNATIVES, P_METHOD: METHODS,
}
DATA_FIELDS = (RESPONSE, GROUP, STRATUM, FIRST)
TAB_KEYS = {"Data": "ve.tab.data", "Test": "ve.tab.test"}
LABEL_KEYS = {
    RESPONSE: "ve.field.response", GROUP: "ve.field.group", STRATUM: "ve.field.stratum",
    FIRST: "ve.field.first", ALTERNATIVE: "ve.field.alternative", P_METHOD: "ve.field.method",
}
CHOICE_KEYS = {
    HIGHER: "ve.choice.higher", LOWER: "ve.choice.lower", TWO_SIDED: "ve.choice.two_sided",
    NORMAL: "ve.choice.normal", EXACT: "ve.choice.exact", AUTOMATIC: "ve.choice.automatic",
}
_STATUS = {"ok": "ve.status.ok", "monogruppo": "ve.status.one_group", "costante": "ve.status.constant",
           "nessuno_informativo": "ve.status.none"}


def describe_error(error, field=None):
    from .i18n import tr, translate_message
    field = getattr(error, "field", field)
    shown = translate_message(str(error), "ve.error.")
    key = LABEL_KEYS.get(field)
    label = tr(key) if key else (field or "")
    if field and label and label.lower() not in shown.lower() and str(field).lower() not in shown.lower():
        return f"{label}: {shown}"
    return shown


def _check_cancel(cancel, count=0):
    if cancel is not None and (count % _CANCEL_EVERY == 0) and cancel.is_set():
        raise ChainCancelled("van Elteren test cancelled.")


def _label(value):
    if isinstance(value, str):
        return value
    if isinstance(value, (bool, np.bool_)):
        return str(value)
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return str(int(value))
    return str(value)


def _column(frame, options, name):
    value = options.get(name)
    if not isinstance(value, str) or not value:
        raise FieldError(name, text("ve.error.column", field=name))
    if value not in frame.columns:
        raise FieldError(name, text("ve.error.missing", name=value))
    return value


def _number(value, name, row):
    if isinstance(value, (bool, np.bool_)):
        raise FieldError(RESPONSE, text("ve.error.boolean", name=name))
    if isinstance(value, str):
        token = value.strip()
        if not token:
            return None
        raise FieldError(RESPONSE, text("ve.error.text", name=name, row=row, token=token))
    try:
        if pd.isna(value):
            return None
    except TypeError:
        pass
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if not np.isfinite(number):
            raise FieldError(RESPONSE, text("ve.error.text", name=name, row=row, token=str(value)))
        return number
    raise FieldError(RESPONSE, text("ve.error.text", name=name, row=row, token=str(value)))


def _read(frame, options, cancel=None):
    response, group, stratum = (_column(frame, options, name) for name in (RESPONSE, GROUP, STRATUM))
    if len({response, group, stratum}) < 3:
        raise FieldError(STRATUM, text("ve.error.distinct"))
    excluded = frame.attrs.get("excluded_cells", ())
    buckets = {}
    omitted = excluded_rows = 0
    seen = 0
    for row in range(len(frame)):
        seen += 1
        _check_cancel(cancel, seen)
        cells = ((row, response), (row, group), (row, stratum))
        if any(cell in excluded for cell in cells):
            excluded_rows += 1
            continue
        group_value = frame.at[frame.index[row], group]
        stratum_value = frame.at[frame.index[row], stratum]
        number = _number(frame.at[frame.index[row], response], response, row + 1)
        if number is None or pd.isna(group_value) or pd.isna(stratum_value) or str(group_value) == "" or str(stratum_value) == "":
            omitted += 1
            continue
        buckets.setdefault(_label(stratum_value), []).append((number, _label(group_value)))
    levels = []
    for values in buckets.values():
        for _, label in values:
            if label not in levels:
                levels.append(label)
    if len(levels) != 2:
        raise FieldError(GROUP, text("ve.error.groups"))
    first = options.get(FIRST) or levels[0]
    first = _label(first)
    if first not in levels:
        raise FieldError(FIRST, text("ve.error.first"))
    if not buckets:
        raise FieldError(RESPONSE, text("ve.error.rows"))
    return buckets, first, omitted, excluded_rows, levels


def _alternative(options):
    choice = options.get(ALTERNATIVE, TWO_SIDED)
    if choice not in ALTERNATIVES:
        raise FieldError(ALTERNATIVE, text("ve.error.alternative"))
    return choice


def _method(options):
    choice = options.get(P_METHOD, AUTOMATIC)
    if choice not in METHODS:
        raise FieldError(P_METHOD, text("ve.error.method"))
    return choice


def group_levels(frame, name):
    if not isinstance(name, str) or name not in getattr(frame, "columns", ()):
        return []
    found = []
    for value in frame[name]:
        try:
            if pd.isna(value) or str(value) == "":
                continue
        except TypeError:
            pass
        label = _label(value)
        if label not in found:
            found.append(label)
    return found


def check_options(frame, options):
    """Validate the recipe. Enumeration waits until the test is actually run."""
    _alternative(options)
    _method(options)
    return _read(frame, options)


def _stratum(values, first):
    ys = np.asarray([value for value, _ in values], dtype=float)
    n = len(ys)
    chosen = np.fromiter((group == first for _, group in values), dtype=bool, count=n)
    k = int(chosen.sum())
    ranks = stats.rankdata(ys, method="average")
    weight = 1 / (n + 1)
    rank_sum = float(ranks[chosen].sum()) if k else 0.0
    status = "monogruppo" if k in (0, n) else "costante" if len(np.unique(ys)) == 1 else "ok"
    detail = {"n_primo": k, "n_secondo": n - k, "peso": weight, "somma_ranghi": rank_sum, "stato": status,
              "ranks": ranks, "chosen": k}
    if status != "ok":
        return detail
    detail["contributo"] = weight * (rank_sum - k * (n + 1) / 2)
    detail["varianza"] = weight ** 2 * k * (n - k) / n * float(ranks.var(ddof=1))
    return detail


def _assignment_count(details):
    total = 1
    for detail in details:
        if detail["stato"] != "ok":
            continue
        ways = comb(detail["n_primo"] + detail["n_secondo"], detail["n_primo"])
        if ways > MAX_ASSIGNMENTS // total:
            return None
        total *= ways
    return total


def _distribution(detail, cancel, counter):
    n = detail["n_primo"] + detail["n_secondo"]
    k = detail["n_primo"]
    ranks = detail["ranks"]
    weight = detail["peso"]
    center = k * (n + 1) / 2
    found = Counter()
    _check_cancel(cancel, 0)
    for sample in combinations(range(n), k):
        counter[0] += 1
        _check_cancel(cancel, counter[0])
        found[weight * (float(ranks[list(sample)].sum()) - center)] += 1
    return found


def _tails(score, laws, cancel):
    lower = upper = both = total = 0
    counter = [0]
    for terms in product(*(law.items() for law in laws)):
        counter[0] += 1
        _check_cancel(cancel, counter[0])
        value = sum(point for point, _ in terms)
        ways = prod(count for _, count in terms)
        total += ways
        lower += ways * (value <= score + 1e-15)
        upper += ways * (value >= score - 1e-15)
        both += ways * (abs(value) >= abs(score) - 1e-15)
    return {"p_crescente": upper / total, "p_decrescente": lower / total,
            "p_bilaterale": both / total, "assignments": total}


def _normal_tail(z, alternative):
    if z is None:
        return None
    if alternative == HIGHER:
        return 0.5 * erfc(z / sqrt(2))
    if alternative == LOWER:
        return 0.5 * erfc(-z / sqrt(2))
    return erfc(abs(z) / sqrt(2))


def _primary(alternative, tails):
    if not tails:
        return None
    if alternative == HIGHER:
        return tails["p_crescente"]
    if alternative == LOWER:
        return tails["p_decrescente"]
    return tails["p_bilaterale"]


def van_elteren(frame, options, cancel=None):
    """Summary and one row per stratum. No figure."""
    buckets, first, omitted, excluded_rows, _levels = _read(frame, options, cancel)
    alternative, requested = _alternative(options), _method(options)
    details = []
    for label, values in buckets.items():
        detail = _stratum(values, first)
        detail["stratum"] = label
        details.append(detail)
    informative = [detail for detail in details if detail["stato"] == "ok"]
    score = sum(detail["contributo"] for detail in informative)
    variance = sum(detail["varianza"] for detail in informative)
    note = ""
    tails = None
    effective = requested
    if not informative:
        z = None
        normal_p = None
        note = text("ve.note.none")
        status = "nessuno_informativo"
        effective = requested
    else:
        status = "ok"
        z = float(score) / sqrt(float(variance))
        normal_p = erfc(abs(z) / sqrt(2))
        count = _assignment_count(informative)
        if requested == NORMAL:
            effective = NORMAL
        elif count is None:
            effective = EXACT if requested == EXACT else NORMAL
            note = text("ve.note.budget" if requested == EXACT else "ve.note.automatic")
        else:
            laws = []
            counter = [0]
            for detail in informative:
                laws.append(_distribution(detail, cancel, counter))
            tails = _tails(score, laws, cancel)
            effective = EXACT if requested != NORMAL else NORMAL
            if requested == AUTOMATIC:
                effective = EXACT
    if tails:
        primary = _primary(alternative, tails)
    elif requested == EXACT or not informative:
        primary = None
    else:
        primary = _normal_tail(z, alternative)
    summary = pd.DataFrame([{
        "Statistic": score if informative else pd.NA,
        "Variance": variance if informative else pd.NA,
        "z": z if z is not None else pd.NA,
        "p": float(primary) if primary is not None else pd.NA,
        "Normal two-sided p": normal_p if normal_p is not None else pd.NA,
        "Exact higher p": float(tails["p_crescente"]) if tails else pd.NA,
        "Exact lower p": float(tails["p_decrescente"]) if tails else pd.NA,
        "Exact two-sided p": float(tails["p_bilaterale"]) if tails else pd.NA,
        "Assignments": tails["assignments"] if tails else pd.NA,
        "Requested method": requested,
        "Effective method": effective,
        "Alternative": alternative,
        "First group": first,
        "Valid rows": sum(detail["n_primo"] + detail["n_secondo"] for detail in details),
        "Omitted rows": omitted,
        "Excluded rows": excluded_rows,
        "Informative strata": len(informative),
        "Status": status,
        "Note": note,
    }])
    for column in ("Statistic", "Variance", "z", "p", "Normal two-sided p",
                   "Exact higher p", "Exact lower p", "Exact two-sided p"):
        summary[column] = summary[column].astype("Float64")
    summary["Assignments"] = summary["Assignments"].astype("Int64")
    summary["Valid rows"] = summary["Valid rows"].astype("Int64")
    summary["Omitted rows"] = summary["Omitted rows"].astype("Int64")
    summary["Excluded rows"] = summary["Excluded rows"].astype("Int64")
    summary["Informative strata"] = summary["Informative strata"].astype("Int64")
    rows = []
    for detail in details:
        rows.append({
            "Stratum": detail["stratum"],
            "N first": detail["n_primo"],
            "N second": detail["n_secondo"],
            "Weight": float(detail["peso"]),
            "Rank sum": float(detail["somma_ranghi"]),
            "Contribution": float(detail["contributo"]) if "contributo" in detail else pd.NA,
            "Variance": float(detail["varianza"]) if "varianza" in detail else pd.NA,
            "Status": detail["stato"],
        })
    strata = pd.DataFrame(rows, columns=["Stratum", "N first", "N second", "Weight", "Rank sum",
                                         "Contribution", "Variance", "Status"])
    strata["Contribution"] = strata["Contribution"].astype("Float64")
    strata["Variance"] = strata["Variance"].astype("Float64")
    return Result({SUMMARY: summary, STRATA: strata})
