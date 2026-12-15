"""Italian captions for the paired rank permutation sheets. Canonical values stay in the frame."""
from .friedman_pairs import NOTES_SHEET, SHEET, W_SHEET
from .friedman_pairs_text import EN
from .i18n import tr

_HEADERS = {
    "First": "frp.header.first",
    "Second": "frp.header.second",
    "N": "frp.header.n",
    "Nonzero blocks": "frp.header.nonzero",
    "Rank difference": "frp.header.difference",
    "Extreme": "frp.header.extreme",
    "Draws": "frp.header.draws",
    "p": "frp.header.p",
    "Adjusted p": "frp.header.adjusted",
    "Method": "frp.header.method",
    "Alpha": "frp.header.alpha",
    "Significant": "frp.header.significant",
    "Kendall W": "frp.header.w",
    "Friedman statistic": "frp.header.statistic",
    "Subjects": "frp.header.subjects",
    "Groups": "frp.header.groups",
    "Setting": "frp.note.setting",
    "Value": "frp.note.value",
}
_SHEETS = {SHEET: "frp.sheet.pairs", W_SHEET: "frp.sheet.w", NOTES_SHEET: "frp.sheet.notes"}
_VALUES = {
    "Exact": "frp.value.exact",
    "Monte Carlo": "frp.value.monte_carlo",
    "Holm": "frp.note.holm",
    "Automatic": "frp.choice.automatic",
    "Adjustment": "frp.note.adjustment",
    "P-value calculation": "frp.note.requested",
    "Replications": "frp.note.replications",
    "Seed": "frp.note.seed",
    "Dunn": "frp.choice.dunn",
    "Paired rank permutation": "frp.choice.paired",
}


def owns(title):
    return title in _SHEETS


def labels(title, frame):
    headers = {name: tr(key) for name, key in _HEADERS.items() if frame is None or name in frame.columns}
    return tr(_SHEETS[title]), headers


def cells(title, frame):
    if not owns(title):
        return frame
    shown = frame.copy()
    if title == NOTES_SHEET:
        shown["Setting"] = shown["Setting"].map(lambda value: tr(_VALUES[value]) if value in _VALUES else value)
        shown["Value"] = shown["Value"].map(lambda value: tr(_VALUES[value]) if value in _VALUES else value)
    elif "Method" in shown.columns:
        shown["Method"] = shown["Method"].map(lambda value: tr(_VALUES[value]) if value in _VALUES else value)
        if "Significant" in shown.columns:
            shown["Significant"] = shown["Significant"].map(
                {True: tr("frp.value.yes"), False: tr("frp.value.no")})
    return shown


# The English catalog text is the source of the keys above.
_ = EN
