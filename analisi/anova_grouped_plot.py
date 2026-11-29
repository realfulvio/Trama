"""Observed replicates from a multifactor ANOVA, grouped by the saved primary factor."""

import pandas as pd

from . import extract_rearrange as rearrange
from .category_graphs import BARS, INTERLEAVED, SYMBOLS, category_graph

METHOD = "ANOVA grouped observations"
TABLE = "Grouped observations"
PRIMARY = "Grouped plot factor"
RESPONSE_LABEL = "Response label"
SERIES = "ANOVA grouped plot series"
BAR_INTERVAL = "ANOVA grouped bar interval"


def observations(data, factors, primary, response=None):
    """Make the worksheet from exactly the rows used to fit the model."""
    series = f"factor{factors.index(primary)}"
    row_factors = [f"factor{index}" for index, name in enumerate(factors) if name != primary]
    rows = list(data.loc[:, row_factors].itertuples(index=False, name=None))
    levels = sorted(set(rows))
    codes = {row: index for index, row in enumerate(levels)}
    grouped = pd.DataFrame({"Observed": data["response"].to_numpy(), "Series": data[series].to_numpy(),
                            "Row": [codes[row] for row in rows]})
    result = rearrange.extract_rearrange(grouped, {
        rearrange.OUTPUT: "Grouped", rearrange.RESPONSE: "Observed",
        rearrange.ROW_FACTOR: "Row", rearrange.COLUMN_FACTOR: "Series",
    })
    table = result.tables[rearrange.EXTRACT_TABLE]
    labels = [", ".join(row) for row in levels]
    if len(set(labels)) != len(labels):
        labels = [repr(row) for row in levels]
    table["Row title"] = pd.array([labels[int(index)] for index in table["Row title"]], dtype="string")
    table.attrs[SERIES] = sorted({value for value in data[series] if value.strip()})
    if response is not None:
        table.attrs[RESPONSE_LABEL] = response
    return table


def graph(frame, options):
    roles = frame.attrs.get("worksheet_roles", {})
    groups = roles.get("y", [])
    selected = options.get(SERIES)
    if selected is not None:
        by_label = dict(zip(frame.attrs.get(SERIES, ()), groups, strict=True))
        if (not isinstance(selected, (tuple, list)) or not selected
                or any(not isinstance(name, str) or name not in by_label for name in selected)
                or len(set(selected)) != len(selected)):
            raise ValueError("The selected series are no longer available in the grouped observations.")
        groups = [by_label[name] for name in selected]
        frame = frame.copy(deep=False)
        frame.attrs["worksheet_roles"] = {**roles, "y": groups}
    y = [name for columns in groups for name in columns]
    style = {"Graph style": SYMBOLS, "Overlay observations": True}
    if interval := options.get(BAR_INTERVAL):
        style = {"Graph style": BARS, "Center": "Mean", "Interval": interval,
                 "Placement of groups": INTERLEAVED}
    result = category_graph(frame, {"Variables": y, "Row titles": "Row title", **style}, grouped=True)
    if response := frame.attrs.get(RESPONSE_LABEL) or options.get(RESPONSE_LABEL):
        result.figure.axes[0].set_ylabel(str(response), parse_math=False)
    return result
