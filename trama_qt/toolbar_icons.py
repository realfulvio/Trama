"""Original 16-unit vector artwork for the Classica Qt toolbar."""

DOC = ('<path d="M2.5 1.7h6l3.6 3.6v8.9H2.5z" fill="@paper" stroke="@blue"/>'
        '<path d="M8.5 1.9v3.7h3.3" stroke="@blue"/>')
GRID = ('<rect x="1.8" y="2.7" width="12.4" height="10.6" rx="1" fill="@paper" stroke="@mint"/>'
        '<path d="M2.3 3.1h11.4v3.1H2.3z" fill="@softmint"/>'
        '<path d="M2 6.1h12M2 9.7h12M6 6.1v7M10 6.1v7" stroke="@mint" stroke-width="1.05"/>')
AXES = '<path d="M2 2.3v11.2h12" stroke="@ink"/>'
TRAY = '<path d="M2 10v3.2h12V10" fill="@softblue" stroke="@blue"/>'
PLUS = '<path d="M12.1 8.7v6M9.1 11.7h6" stroke="@mint" stroke-width="1.7"/>'
INFO = ('<circle cx="8" cy="8" r="6" fill="@softblue" stroke="@blue"/>'
        '<path d="M8 7.2v4.4" stroke="@blue" stroke-width="1.6"/>'
        '<circle cx="8" cy="4.9" r="0.85" fill="@blue"/>')
ICONS = {
    "sort_rows": ('<path d="M1.5 6.7 3.8 1.5 6 6.7M2.4 5h2.8M1.8 9.2h4.4l-4.4 5h4.4" stroke="@blue"/>'
        '<path d="M11.5 2v10.8M8.6 10l2.9 3.2 2.9-3.2" stroke="@mint" stroke-width="1.7"/>'),
    "create_numeric_series": ('<path d="M1 3.6 2.7 2v6M5.5 3.5C5.8 1.1 9.5 1.7 8.7 4L5.5 8h3.6'
        'M11.5 2.1Q17 2 12.5 5Q17 7.9 11.5 8" stroke="@blue"/>'
        '<path d="M8 10v4.5M5.5 12 8 14.5l2.5-2.5" stroke="@mint" stroke-width="1.6"/>'),
    "column_width": ('<path d="M1.5 2v12M14.5 2v12" stroke="@blue"/>'
        '<path d="M3.3 8h9.4M6.1 5.2 3.3 8l2.8 2.8M9.9 5.2l2.8 2.8-2.8 2.8" stroke="@mint"/>'),
    "number_format": ('<path d="M7 4 5 5.4M7 4v8M5.2 12h3.5" stroke="@blue"/>'
        '<path d="M10.3 5.7c.8-3.1 5-2 4 .8L10 12h4.5" stroke="@blue"/>'
        '<circle cx="2.1" cy="11.5" r="1.25" fill="@coral"/>'),
    "cell_background": ('<path d="m2 8 5-5 5 5-5 5z" fill="@softamber" stroke="@amber"/>'
        '<path d="M4 1.6 8.5 6" stroke="@ink"/><path d="M2 14.5h12" stroke="@amber" stroke-width="2"/>'
        '<path d="M13.5 8.4q3.3 4.3 0 4.3t0-4.3" fill="@blue"/>'),
    "new_table": (DOC + '<path d="M4.6 7.9h3.3M4.6 10.2h2.5" stroke="@blue"/>'
        '<circle cx="11.7" cy="11.6" r="3.4" fill="@softmint"/>' + PLUS),
    "open": ('<path d="M1.4 12.4V3.4h4.3l1.4 1.5H13v7.5z" fill="@softamber" stroke="@amber"/>'
        '<path d="M1.5 12.9l2.3-5.7h11l-2.1 5.7z" fill="@softamber" stroke="@amber"/>'),
    "save": ('<path d="M2.1 2h9.1L14 4.8v9.1H2.1z" fill="@softblue" stroke="@blue"/>'
        '<path d="M5 2.4v3.3h5V2.4M4.6 13.6V9.1h6.8v4.5" fill="@paper" stroke="@blue"/>'
        '<path d="M6.5 11h2.9" stroke="@blue"/>'),
    "save_as": ('<path d="M7.2 14H2V2h9l2.8 2.8v2.4M5 2.5V6h4.9V2.5M4.7 13.5V9.5h3.2" stroke="@blue" fill="@softblue"/>'
        '<path d="M8.7 14.2l.5-3 4.3-4.3 2 2-4.4 4.4z" fill="@softamber" stroke="@amber"/>'),
    "insert_row": ('<rect x="1.5" y="2.4" width="13" height="6.3" rx="0.8" fill="@softmint" stroke="@mint"/>'
        '<path d="M2 5.5h12M6 2.8v5.6M10 2.8v5.6M8 10.6v4.1M5.8 12.7h4.4" stroke="@mint"/>'),
    "insert_column": ('<rect x="2.3" y="1.5" width="6.4" height="13" rx="0.8" fill="@softmint" stroke="@mint"/>'
        '<path d="M5.5 2v12.2M2.4 6h6M2.4 10h6M10.7 8h4M12.7 5.8v4.4" stroke="@mint"/>'),
    "insert_cells": (GRID + '<circle cx="11.8" cy="11.5" r="3.9" fill="@paper"/>' + PLUS),
    "delete_cells": (GRID + '<circle cx="11.8" cy="11.5" r="3.9" fill="@softcoral" stroke="@coral"/>'
        '<path d="M9.6 11.5H14" stroke="@coral" stroke-width="1.8"/>'),
    "new_info": INFO,
    "exclude": ('<circle cx="8" cy="8" r="5.9" fill="@softcoral" stroke="@coral"/>'
        '<path d="M4 12l8-8" stroke="@coral" stroke-width="1.7"/>'),
    "cut": ('<circle cx="4.7" cy="11.7" r="2.1" fill="@softcoral" stroke="@coral"/>'
        '<circle cx="11.2" cy="11.7" r="2.1" fill="@softcoral" stroke="@coral"/>'
        '<path d="M6.2 10.3l6.2-8.2M9.8 10.3L3.6 2.1" stroke="@ink"/>'),
    "copy": ('<rect x="2" y="1.8" width="8" height="9" rx="1" fill="@softblue" stroke="@blue"/>'
        '<rect x="5.5" y="5.2" width="8.7" height="9" rx="1" fill="@paper" stroke="@blue"/>'
        '<path d="M7.4 8.1h4.9M7.4 11h3.8" stroke="@blue"/>'),
    "paste": ('<rect x="2.6" y="3" width="10.8" height="11.2" rx="1" fill="@softamber" stroke="@amber"/>'
        '<path d="M5.6 1.8h4.8v3.4H5.6z" fill="@paper" stroke="@amber"/>'
        '<path d="M5.2 8.4h5.6M5.2 11h4.3" stroke="@amber"/>'),
    "paste_table": GRID,
    "linear": (AXES + '<path d="M4.4 10.8l8.9-7.5" stroke="@blue" stroke-width="1.55"/>'
        '<circle cx="5.2" cy="8.3" r="1.05" fill="@coral"/>'
        '<circle cx="8.5" cy="8.5" r="1.05" fill="@coral"/>'
        '<circle cx="11.5" cy="3.8" r="1.05" fill="@coral"/>'),
    "nonlinear": (AXES + '<path d="M4.2 10.8C9 10.8 7.7 4.4 13.7 4.4" stroke="@purple" stroke-width="1.8"/>'
        '<circle cx="7.8" cy="8.3" r="1.05" fill="@purple"/>'
        '<circle cx="13.5" cy="4.5" r="1.05" fill="@purple"/>'),
    "descriptive": ('<path d="M1.8 13.5h12.6" stroke="@ink"/>'
        '<rect x="3" y="8.5" width="2.4" height="4.5" rx=".3" fill="@blue"/>'
        '<rect x="7" y="4" width="2.4" height="9" rx=".3" fill="@mint"/>'
        '<rect x="11" y="6.6" width="2.4" height="6.4" rx=".3" fill="@amber"/>'),
    "correlation_matrix": ('<rect x="2" y="2" width="12" height="12" rx=".8" fill="@paper" stroke="@blue"/>'
        '<path d="M2.6 2.6H6v3.4H2.6zM6 6h4v4H6zM10 10h3.4v3.4H10z" fill="@mint"/>'
        '<path d="M6 2v12M10 2v12M2 6h12M2 10h12" stroke="@blue" stroke-width=".95"/>'),
    "new_graph": (AXES + '<path d="M4.5 10.5l3-4 2.4 2 3.6-5" stroke="@mint" stroke-width="1.65"/>'
        '<circle cx="4.5" cy="10.5" r=".9" fill="@mint"/>'
        '<circle cx="13.5" cy="3.5" r=".9" fill="@mint"/>'),
    "new_layout": ('<rect x="2" y="2" width="12" height="12" rx="1" fill="@softpurple" stroke="@purple"/>'
        '<path d="M7.5 2.6v10.8M7.7 8.2h5.6" stroke="@purple"/>'),
    "format_data_table": GRID,
    "change": ('<path d="M2 4.5h12M2 11.5h12" stroke="@ink"/>'
        '<circle cx="6" cy="4.5" r="2" fill="@softblue" stroke="@blue"/>'
        '<circle cx="10.5" cy="11.5" r="2" fill="@softmint" stroke="@mint"/>'),
    "format_graph": AXES + '<path d="M5.5 10.8l.6-2.8 5.3-5.3 2.1 2.1-5.3 5.3z" fill="@softpurple" stroke="@purple"/>',
    "variable_properties": GRID,
    "import": TRAY + '<path d="M8 1.8V10M4.7 6.7 8 10l3.3-3.3" stroke="@mint" stroke-width="1.75"/>',
    "import_excel": GRID + '<path d="M9.1 11.1l2.5 3 3-3M11.6 7.5v6.5" stroke="@mint" stroke-width="1.5"/>',
    "export": TRAY + '<path d="M8 9.8V1.7M4.7 5 8 1.7 11.3 5" stroke="@amber" stroke-width="1.75"/>',
    "export_options": ('<path d="M5.5 12.6V2.3M2.6 5.2l2.9-2.9 2.9 2.9" stroke="@amber" stroke-width="1.6"/>'
        '<path d="M9.9 7.6h4.5M9.9 10.3h4.5M9.9 13h4.5" stroke="@ink"/>'),
    "shapes": ('<rect x="1.8" y="7" width="7.1" height="7.1" rx=".6" fill="@softblue" stroke="@blue"/>'
        '<circle cx="11" cy="5.1" r="3.3" fill="@softpurple" stroke="@purple"/>'),
    "sheet_notes": DOC + '<path d="M4.6 8.2h5M4.6 10.7h4.2" stroke="@purple"/>',
    "print": ('<path d="M4.2 5.7V1.8h7.6v3.9" fill="@paper" stroke="@ink"/>'
        '<rect x="1.8" y="5.8" width="12.4" height="5.6" rx="1.1" fill="@softblue" stroke="@blue"/>'
        '<path d="M4.3 9.9h7.4v4.3H4.3z" fill="@paper" stroke="@ink"/>'
        '<circle cx="11.8" cy="7.8" r=".75" fill="@blue"/>'),
    "about": INFO,
}
