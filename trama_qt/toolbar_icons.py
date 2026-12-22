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
CLIP = ('<rect x="1.7" y="3" width="10.6" height="11" rx="1" fill="@softamber" stroke="@amber"/>'
        '<path d="M4.6 1.6h4.8v3H4.6z" fill="@paper" stroke="@amber"/>')
LINK = ('<path d="M6.4 5.4 9 2.8a3.1 3.1 0 0 1 4.4 4.4L11 9.6" stroke="@blue" stroke-width="1.7"/>'
        '<path d="m9.6 10.6-2.5 2.5a3.1 3.1 0 0 1-4.4-4.4L5 6.4" stroke="@mint" stroke-width="1.7"/>'
        '<path d="M5.5 10.5l5-5" stroke="@ink" stroke-width="1.5"/>')
LENS = ('<circle cx="6.8" cy="6.8" r="5.1" fill="@softblue" stroke="@blue"/>'
        '<path d="m10.5 10.5 4 4" stroke="@ink" stroke-width="2"/>')
ZOOM_OUT = LENS + '<path d="M4.5 6.8h4.6" stroke="@blue" stroke-width="1.5"/>'
LETTER = '<path d="m1.4 13 4.2-10.2L9.8 13M3 9.6h5.2" stroke="@ink" stroke-width="1.5"/>'

FRAME = '<path d="M1.5 2h13v12h-13z" fill="@paper" stroke="@purple"/>'
CURVE = '<path d="m3.7 10.3 2.8-4 3 2 3.4-5.3" stroke="@mint" stroke-width="1.6"/>'
BARS = '<path d="M3.3 12V8h2.5v4zm4 0V3.5h2.5V12zm4 0V6h2.5v6z" fill="@blue"/>'
PAIRS = ('<path d="M2.4 3.5h5v5h-5z" fill="@softblue" stroke="@blue"/>'
         '<path d="M8.6 7.5h5v5h-5z" fill="@softamber" stroke="@amber"/>')
LAYERS = '<path d="m2 8 6 3.2L14 8M2 11.6l6 3.1 6-3.1" stroke="@purple"/>'
TOP = '<path d="M2 4.5 8 1.4l6 3.1-6 3.1z" fill="@softblue" stroke="@blue"/>'
PEN = ('<path d="m2.2 13.9.9-3.7 8.8-8.8 2.8 2.8-8.8 8.8z" fill="@softamber" stroke="@amber"/>'
       '<path d="m10 3.4 2.7 2.7M3.2 10.3l2.5 2.5" stroke="@ink"/>')
FIT = '<path d="M5 1.5H1.5V5m9.5-3.5h3.5V5M5 14.5H1.5V11m9.5 3.5h3.5V11" stroke="@mint" stroke-width="1.5"/>'

ICONS = {
    "undo": ('<path d="M2 5.8h7.4a4.2 4.2 0 0 1 0 8.4H6" stroke="@blue" stroke-width="1.8"/>'
        '<path d="M6.2 2 2 5.8l4.2 3.8" stroke="@blue" stroke-width="1.8"/>'),
    "redo": ('<path d="M14 5.8H6.6a4.2 4.2 0 0 0 0 8.4H10" stroke="@mint" stroke-width="1.8"/>'
        '<path d="m9.8 2 4.2 3.8-4.2 3.8" stroke="@mint" stroke-width="1.8"/>'),
    "formula": ('<path d="M2 14q2.4.4 3-2.7l1.5-6.9Q7 1.5 9.8 2M3.3 6h6" stroke="@blue" stroke-width="1.65"/>'
        '<path d="m9.5 8.6 4.4 5.5m0-5.5-4.4 5.5" stroke="@mint" stroke-width="1.55"/>'),
    "pairwise": ('<path d="M2 13h12M4.5 5V3.5h7V5" stroke="@ink"/>'
        '<path d="M7.8 1.6v3.8M6.1 2.6l3.4 1.8m-3.4 0 3.4-1.8" stroke="@coral" stroke-width="1"/>'
        '<path d="M3 8h3v4H3z" fill="@blue"/><path d="M10 6.5h3V12h-3z" fill="@mint"/>'),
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
    "new_info": (DOC + '<path d="M5 6h1.7M5 8.5h3" stroke="@blue"/>' + PLUS),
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
    "paste_special": (CLIP + '<path d="M6.3 8.6h8v5.6h-8z" fill="@paper" stroke="@purple"/>'
        '<path d="m8 11.2 1.5 1.4 2.9-2.8" stroke="@purple"/>'),
    "paste_table": (CLIP + '<path d="M5.5 7.1h9v7.4h-9z" fill="@softmint" stroke="@mint"/>'
        '<path d="M6 10.4h8M10 7.6v6.6" stroke="@mint"/>'),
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
    "variable_properties": ('<rect x="1.7" y="2.5" width="7" height="11.5" rx=".7" fill="@softpurple" stroke="@purple"/>'
        '<path d="M2 6.4h6.4M2 10.1h6.4" stroke="@purple"/>'
        '<path d="M12.5 1.8v12.4" stroke="@ink"/><circle cx="12.5" cy="8" r="2" fill="@paper" stroke="@mint"/>'),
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
    "insert_layout_text": ('<path d="M1.5 5.5V2.2h13v3.3M8 2.5v11.2M5.2 13.7h5.6" stroke="@purple" stroke-width="1.7"/>'),
    "annotations": ('<path d="M2 2.5h12v8.4H8l-3.4 3v-3H2z" fill="@softamber" stroke="@amber"/>'
        '<path d="M5 5h6M8 5v3.4" stroke="@ink" stroke-width="1.5"/>'),
    "linked_table": (GRID + '<g transform="translate(6.6,6.6) scale(.61)">'
        '<circle cx="8" cy="8" r="8" fill="@paper"/>' + LINK + '</g>'),
    "linked_table_move": ('<path d="M1.6 2h9v7h-9z" fill="@softmint" stroke="@mint"/>'
        '<path d="M2 5h8M5.6 2v7" stroke="@mint"/>'
        '<path d="M6.3 11.6h8m-2.8-2.8 2.8 2.8-2.8 2.8" stroke="@purple" stroke-width="1.6"/>'),
    "text_grow": LETTER + '<path d="M9.3 6.1 12.2 2l2.9 4.1Z" fill="@mint"/>',
    "text_shrink": LETTER + '<path d="M9.3 3h5.8l-2.9 4.1Z" fill="@coral"/>',
    "print_preview": (DOC + '<path d="M4.8 5.6h1.7M4.8 8h2.5" stroke="@blue"/>'
        '<circle cx="10.7" cy="10.5" r="3" fill="@softamber" stroke="@amber"/>'
        '<path d="m13 12.8 2 2" stroke="@ink" stroke-width="1.6"/>'),
    "send_word": (DOC + '<path d="M4.2 6.5H15V14H4.2Z" fill="@blue"/>'
        '<path d="m6.3 8.2 1.5 4.1 1.8-3 1.7 3 1.5-4.1" stroke="@paper" stroke-width="1.2"/>'),
    "send_powerpoint": ('<path d="M1.5 2.5h13V12h-13z" fill="@softcoral" stroke="@coral"/>'
        '<path d="M8 12v2.4M5 14.4h6" stroke="@ink"/>'
        '<path d="M6.4 10V4.8H9a1.5 1.5 0 0 1 0 3H6.4" stroke="@coral" stroke-width="1.6"/>'),
    "about": INFO,
    "search": LENS,
    "navigator": ('<rect x="1.6" y="2.5" width="12.8" height="11" rx=".8" fill="@paper" stroke="@ink"/>'
        '<path d="M2.2 3.2h4v9.6h-4z" fill="@softblue"/><path d="M6 3.3v9.4M8 5.5h4M8 8h4" stroke="@blue"/>'),
    "previous_sheet": '<path d="M12 2.4 3 8l9 5.6z" fill="@softmint" stroke="@mint" stroke-width="1.5"/>',
    "next_sheet": '<path d="M4 2.4 13 8l-9 5.6z" fill="@softmint" stroke="@mint" stroke-width="1.5"/>',
    "gallery": ('<path d="M2 2h4.8v4.8H2zM9.2 9.2H14V14H9.2z" fill="@softpurple" stroke="@purple"/>'
        '<path d="M9.2 2H14v4.8H9.2zM2 9.2h4.8V14H2z" fill="@softblue" stroke="@blue"/>'),
    "section_data": GRID,
    "section_info": INFO,
    "section_result": (DOC + '<path d="M4.6 7.6h5.1M4.6 10h5.1M4.6 12.3h3" stroke="@blue"/>'),
    "section_graph": AXES + '<path d="M4.2 10.4 7 6.3l2.8 2 3.8-5.2" stroke="@amber" stroke-width="1.8"/>',
    "section_layout": ('<rect x="1.7" y="1.8" width="12.6" height="12.4" rx=".6" fill="@paper" stroke="@purple"/>'
        '<path d="M3.5 3.5h9v3h-9zM3.5 8H7v4.4H3.5zM8.6 8h3.9v4.4H8.6z" fill="@purple"/>'),
    "family_gallery": LINK,
    "zoom_minus": ZOOM_OUT,
    "zoom_plus": ZOOM_OUT + '<path d="M6.8 4.5v4.6" stroke="@blue" stroke-width="1.5"/>',
    # Plot appearance, canvas tools and navigation.
    "change_graph_type": AXES + BARS + '<path d="m2.8 7 3.7-4.9 3.2 2.8 4.5-3" stroke="@coral" stroke-width="1.5"/>',
    "graph_style_presets": ('<path d="M2 2h5v12H2z" fill="@mint"/>'
        '<path d="m4.5 13 4-11 4.4 1.6-4 10.8z" fill="@softamber" stroke="@amber"/>'
        '<path d="M4.6 12 13 6l2.3 3.4-8.6 5.2z" fill="@softpurple" stroke="@purple"/>'),
    "format_legend": ('<path d="M2 2.8h12v10.4H2z" fill="@paper" stroke="@ink"/>'
        '<circle cx="5" cy="6" r="1.3" fill="@blue"/><path d="M3.7 8.9h2.6v2.6H3.7z" fill="@coral"/>'
        '<path d="M8.5 6H12m-3.5 4H12" stroke="@ink"/>'),
    "text_graph": AXES + '<path d="M5 2h8v2M5 4V2m4 0v8m-2 0h4" stroke="@purple" stroke-width="1.7"/>',
    "format_axis_x": (AXES + '<path d="M2 13.5h12M6 13.5v-2m4 2v-2M7 3l5 6m0-6L7 9" stroke="@blue" stroke-width="1.6"/>'),
    "format_axis_y": (AXES + '<path d="M2 2v11M2 5h2m-2 4h2M7 3l2.8 3.6L12.6 3M9.8 7v3.5" stroke="@mint" stroke-width="1.6"/>'),
    "format_axis_right": (AXES + '<path d="M14 2v11m0-8h-2m2 4h-2M4.6 3l2.5 3.6L9.6 3M7 7v3.5" stroke="@coral" stroke-width="1.6"/>'),
    "plot_margins": FRAME + '<path d="M4.3 4.6h7.4v6.8H4.3z" fill="@softblue" stroke="@blue" stroke-dasharray="2 2"/>',
    "fit_graph": FIT + '<path d="m4.6 10 2.6-3.3 2 1.5L12 4.7" stroke="@blue" stroke-width="1.7"/>',
    "fit_layout_page": FIT + '<path d="M5.2 3.8h5.6v8.4H5.2z" fill="@softpurple" stroke="@purple"/>',
    "draw": PEN,
    "draw_select": '<path d="m3 1.5 10 7.6-5 .3-2.7 4.8z" fill="@softblue" stroke="@blue" stroke-width="1.5"/>',
    "draw_line": ('<path d="M3 13 13 3" stroke="@ink" stroke-width="1.6"/>'
        '<path d="M1.4 11.5h3v3h-3zm10-10h3v3h-3z" fill="@blue"/>'),
    "draw_arrow": '<path d="M2.4 13.6 13.6 2.4M6.5 2.4h7.1v7.1" stroke="@mint" stroke-width="2"/>',
    "draw_rectangle": '<path d="M1.8 3.2h12.4v9.6H1.8z" fill="@softpurple" stroke="@purple" stroke-width="1.5"/>',
    "draw_ellipse": '<ellipse cx="8" cy="8" rx="6.4" ry="5.1" fill="@softamber" stroke="@amber" stroke-width="1.5"/>',
    "arrange_shapes": TOP + LAYERS,
    "series_drawing_order": ('<path d="M2 3h7M2 8h5M2 13h8" stroke="@blue" stroke-width="2"/>'
        '<path d="M12.5 2v11m-2.4-3 2.4 3 2.4-3" stroke="@mint" stroke-width="1.6"/>'),
    "reverse_series_drawing_order": ('<path d="M2 4h7l-2-2m2 2L7 6M14 12H7l2-2m-2 2 2 2" stroke="@ink"/>'
        '<path d="M11 2h4v4h-4z" fill="@blue"/><circle cx="3" cy="12" r="2" fill="@coral"/>'),
    "reverse_legend": ('<circle cx="3" cy="4" r="1.7" fill="@coral"/><path d="M1.4 10.3h3.2v3.2H1.4z" fill="@blue"/>'
        '<path d="M6.4 4H10m-3.6 8H10" stroke="@ink"/><path d="M13 13V3m-2 3 2-3 2 3" stroke="@mint"/>'),
    "plot_insets": AXES + CURVE + '<path d="M7.3 8h7v6h-7z" fill="@softamber" stroke="@amber"/>',
    "plot_home": ('<path d="M3 7v7h10V7" fill="@softblue" stroke="@blue"/>'
        '<path d="M1.4 7 8 1.9 14.6 7" stroke="@blue" stroke-width="1.8"/><path d="M6.5 9h3v5h-3z" fill="@mint"/>'),
    "plot_back": '<path d="M14 8H2.2l5-5M2.2 8l5 5" stroke="@blue" stroke-width="2"/>',
    "plot_forward": '<path d="M2 8h11.8l-5-5m5 5-5 5" stroke="@blue" stroke-width="2"/>',
    "plot_pan": ('<path d="M1.5 8h13M4 5.6 1.5 8 4 10.4m8-4.8L14.5 8 12 10.4" stroke="@blue" stroke-width="1.5"/>'
        '<path d="M8 1.5v13M5.6 4 8 1.5 10.4 4m-4.8 8L8 14.5l2.4-2.5" stroke="@mint" stroke-width="1.5"/>'),
    "plot_zoom": ZOOM_OUT + '<path d="M6.8 4.5v4.6" stroke="@blue" stroke-width="1.5"/>',
    "inspect_xy_points": (LENS + '<circle cx="6.8" cy="6.8" r="1.8" fill="@coral"/>'
        '<circle cx="4.3" cy="4.3" r="1" fill="@blue"/>'),
    "select_xy_region": ('<path d="M1.5 2h13v12h-13z" stroke="@blue" stroke-dasharray="2 2"/>'
        '<circle cx="5" cy="9" r="1.5" fill="@mint"/><circle cx="10.5" cy="6" r="1.5" fill="@coral"/>'),
    "xy_source_sheet": (FRAME + '<path d="M8 2v12M8 6h6M8 10h6M11 6v8" stroke="@mint"/>'
        '<path d="m3 10 2-4 1.5 2" stroke="@blue"/>'),
    "edit_plot_insets": ('<path d="M1.5 1.5h11v10h-11z" fill="@softblue" stroke="@blue"/>'
        '<path d="M6.5 7h8v7h-8z" fill="@softamber" stroke="@amber"/>'
        '<path d="M8.6 10.5h4m-2-2v4" stroke="@ink"/>'),
    "inspector": ('<path d="M2 2h12v12H2z" fill="@paper" stroke="@ink"/>'
        '<path d="M9 2h5v12H9z" fill="@softblue" stroke="@blue"/><path d="M4 5h3M4 8h2" stroke="@mint"/>'),
    # Layout panels and stacking.
    "edit_layout": FRAME + '<path d="M3.6 4h4v8h-4zM9 4h3.4v3H9zm0 5h3.4v3H9z" fill="@purple"/>',
    "layout_position": ('<path d="M2 2h10v10H2z" fill="@softpurple" stroke="@purple"/>'
        '<path d="M6 6h8v8H6z" fill="@paper" stroke="@blue" stroke-dasharray="2 2"/>'),
    "layout_objects": ('<path d="M1 2h3v3H1z" fill="@purple"/><path d="M1 6.5h3v3H1z" fill="@mint"/>'
        '<path d="M1 11h3v3H1z" fill="@amber"/><path d="M6.5 3.5h8M6.5 8h6M6.5 12.5h8" stroke="@ink"/>'),
    "place_layout_graph": FRAME + CURVE + PLUS,
    "replace_layout_graph": (FRAME + CURVE + '<path d="M4 11h8l-2-2m2 2-2 2" stroke="@coral" stroke-width="1.6"/>'),
    "layout_go_origin": AXES + '<path d="M14 3H5m3-2L5 3l3 2" stroke="@blue"/><path d="m4 11 4-3 4 2" stroke="@mint"/>',
    "layout_align_edges": ('<path d="M2 1v14" stroke="@ink"/>'
        '<path d="M4 3h10v3.6H4z" fill="@blue"/><path d="M4 9h6v3.6H4z" fill="@mint"/>'),
    "layout_distribute": ('<path d="M1.6 2v12M14.4 2v12" stroke="@purple"/>'
        '<path d="M4 5h2.6v6H4zm5.4 0H12v6H9.4z" fill="@mint"/>'),
    "layout_equalize": ('<path d="M1.3 2h5v7h-5zm8.4 0h5v7h-5z" fill="@softblue" stroke="@blue"/>'
        '<path d="M5 11.7h6M5 14.3h6" stroke="@mint" stroke-width="1.5"/>'),
    "layout_group": FRAME + PAIRS,
    "layout_ungroup": '<path d="M1 1h8v9H1zm6 5h8v9H7z" stroke="@purple" stroke-dasharray="2 2"/>' + PAIRS,
    "layout_lock": ('<path d="M5 7V5a3 3 0 0 1 6 0v2" stroke="@ink" stroke-width="1.6"/>'
        '<path d="M3 7h10v7H3z" fill="@softamber" stroke="@amber"/><path d="M8 9.5v2" stroke="@ink"/>'),
    "layout_rulers": ('<path d="M1.5 1.5h13v4h-9v9h-4z" fill="@softamber" stroke="@amber"/>'
        '<path d="M4 1.5v2m3-2v2m3-2v2m3-2v2M1.5 7h2m-2 3h2m-2 3h2" stroke="@amber" stroke-width="1"/>'),
    "layout_page_grid": '<path d="M2 2h12v12H2zM2 6h12M2 10h12M6 2v12m4-12v12" stroke="@purple"/>',
    "layout_front": '<path d="M2 6h8v8H2z" fill="@paper" stroke="@ink"/><path d="M6 2h8v8H6z" fill="@blue"/>',
    "layout_forward": LAYERS + '<path d="M8 9V1.6L5 4.5m3-2.9 3 2.9" stroke="@blue" stroke-width="1.8"/>',
    "layout_backward": TOP + '<path d="M8 6v8.4L5 11.5m3 2.9 3-2.9" stroke="@purple" stroke-width="1.8"/>',
    "layout_back": '<path d="M2 6h8v8H2z" fill="@purple"/><path d="M6 2h8v8H6z" fill="@paper" stroke="@ink"/>',
    "layout_align_x": PAIRS + '<path d="M1 8h14" stroke="@coral" stroke-width="1.8"/>',
    "layout_align_y": PAIRS + '<path d="M8 1v14" stroke="@coral" stroke-width="1.8"/>',
    "layout_center_page": FRAME + '<path d="M4 8h8M8 4v8" stroke="@blue"/><circle cx="8" cy="8" r="2" fill="@mint"/>',
    "layout_duplicate": '<path d="M2 2h8v8H2z" fill="@softpurple" stroke="@purple"/><path d="M6 6h8v8H6z" fill="@softblue" stroke="@blue"/>',
    # Notes and results.
    "info_properties": INFO,
    "note_font": LETTER + '<path d="M9 6h6m-3 0v7m-2 0h4" stroke="@purple" stroke-width="1.4"/>',
    "note_link": LINK,
    "note_layout": DOC + '<path d="M4.6 7.5H10M4.6 10h4M4.6 12.4H10" stroke="@purple"/>',
    "analysis_graph": AXES + CURVE,
    "analyze_result": (DOC + '<path d="M13.5 5h-6l3.6 4-3.6 4h6" stroke="@mint" stroke-width="1.8"/>'),
    "recalculate": ('<path d="M2 6A6.2 6.2 0 0 1 13 4l.7 1.8m-4.4-.2 4.4.2.2-4" stroke="@blue" stroke-width="1.6"/>'
        '<path d="M14 10A6.2 6.2 0 0 1 3 12l-.7-1.8m4.4.2-4.4-.2-.2 4" stroke="@mint" stroke-width="1.6"/>'),
    "use_result": GRID + '<path d="M4 2h8l-2-1.5M12 2l-2 2" stroke="@blue" stroke-width="1.6"/>',
    "family_data": GRID,
    "source_analysis": DOC + '<path d="M15 10H6l3-3m-3 3 3 3" stroke="@mint" stroke-width="1.7"/>',
    "change_input": GRID + '<path d="M8 8h7l-2-2m2 2-2 2" stroke="@coral" stroke-width="1.6"/>',
    # Overflow button and toolbar group emblems.
    "overflow_more": ('<path d="M1.8 2.4h12.4v3.2H1.8z" fill="@softblue" stroke="@blue"/>'
        '<path d="M1.8 5.6h12.4v8H1.8z" fill="@paper" stroke="@ink"/>'
        '<circle cx="4.8" cy="9.6" r="1.1" fill="@blue"/>'
        '<circle cx="8" cy="9.6" r="1.1" fill="@mint"/>'
        '<circle cx="11.2" cy="9.6" r="1.1" fill="@amber"/>'),
    "group_analysis": ('<rect x="2" y="2" width="12" height="12" rx="1" fill="@softmint" stroke="@mint"/>'
        '<path d="M11.3 4.4H5.1L8.8 8l-3.7 3.6h6.2" stroke="@mint" stroke-width="1.65"/>'),
    "group_text": ('<path d="M3.4 10.7 8 2.2l4.6 8.5M5 8.1h6" stroke="@ink" stroke-width="1.65"/>'
        '<path d="M2 13.6h12" stroke="@coral" stroke-width="2.1"/>'),
    "group_send": ('<path d="M1.8 7.6 14.2 2.2 10.6 14 7.7 9.6z" fill="@softblue" stroke="@blue" stroke-width="1.35"/>'
        '<path d="M7.7 9.6 14.2 2.2" stroke="@coral" stroke-width="1.3"/>'),
    "group_axes": ('<path d="M3.5 13V2.2M1.9 4.3 3.5 2.2l1.6 2.1" stroke="@mint" stroke-width="1.35"/>'
        '<path d="M2.3 6.8h2.4M2.3 9.9h2.4" stroke="@mint" stroke-width="1.15"/>'
        '<path d="M3.5 12.6h10.3M11.7 11l2.1 1.6-2.1 1.6" stroke="@blue" stroke-width="1.35"/>'
        '<path d="M7.2 11.4v2.4M10.2 11.4v2.4" stroke="@blue" stroke-width="1.15"/>'),
}
