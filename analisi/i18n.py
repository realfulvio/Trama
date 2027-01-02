"""Interface language for the main window: catalogs, translation and the user preference.

Only display text goes through this module. Menu dispatch, recipe fields, table formats and
the .alab metadata keep their English identifiers, so a translation never reaches a project.
"""
import json
import os
from pathlib import Path
import re
import sys
import tempfile

DEFAULT_LANGUAGE = "en"
LANGUAGES = ("en", "it")
# Always shown in their own language so anyone can find the way back to English.
LANGUAGE_NAMES = {"en": "English", "it": "Italiano"}
PREFERENCES_FILE = "preferences.json"

_EN = {
    "xy.invalid_date": "Invalid X date in row {row}. Use YYYY-MM-DD or DD/MM/YYYY.",
    "xy.invalid_elapsed": "Invalid duration in row {row}. Use hours:minutes or hours:minutes:seconds.",
    "xy.first_date": "Enter a date in the first row or select a fixed origin.",
    "worksheet.import_precision": "Column {column}, data row {row} would lose precision. Check the number or import the column as text.",
    "worksheet.link_precision": "Updating column {column} would change an integer. Check the values in the worksheet and the file.",
    "worksheet.integer_precision": "This column cannot store the integer at full precision. Use an integer or text column.",
    "xy.generated_locked": "Switch to manual X values in Format data table before editing this series.",
    "crash.unexpected": "The last command may have failed. Save your work in a new copy. The error was recorded in {path}.",
    "project.unreadable_syntax": "The project file is incomplete or unreadable. Try opening a backup or a recovered copy.",
    "project.invalid_structure": "The project contains damaged data. Try opening a backup or a recovered copy.",
    "project.unsupported_version": "This project format is unsupported. Try a newer version of Trama.",
    "worksheet.formula.title": "Column formula",
    "worksheet.formula.columns": "Columns",
    "worksheet.formula.functions": "Functions",
    "worksheet.formula.find": "Search by name or letter",
    "worksheet.formula.search_functions": "Search functions",
    "worksheet.formula.insert": "Insert",
    "worksheet.formula.no_matches": "No matches",
    "worksheet.formula.kind.calculated": "Calculated column",
    "worksheet.formula.kind.logical": "Logical values",
    "worksheet.formula.kind.numeric": "Numeric values",
    "worksheet.formula.kind.text": "Text or categories",
    "worksheet.formula.arity": "{minimum}–{maximum} arguments",
    "worksheet.formula.window_hint": "Can be used with OVER, WHERE, ORDER BY and ROWS.",
    "worksheet.formula.position": "Column {letter} · {name}",
    "worksheet.formula.letters": "Use a column name or a letter from the worksheet, such as A * 2.",
    "worksheet.formula.replace_warning": "Applying this formula will replace the values in this column. Undo restores them.",
    "worksheet.formula.replace": "Replace values",
    "worksheet.formula.freeze": "Keep calculated values",
    "worksheet.formula.required": "Enter a formula.",
    "worksheet.formula.error.syntax": "Invalid formula syntax.",
    "worksheet.formula.error.cycle": "A calculated column cannot depend on itself, directly or indirectly.",
    "worksheet.formula.error.unknown_column": "Unknown column: {name}",
    "worksheet.formula.error.last_source": "Keep at least one source column in a worksheet with formulas.",
    "worksheet.formula.examples": ('Arithmetic: =COL("Sample mass") / 10\n'
                                   'Group mean: =MEAN(Response) OVER Cohort\n'
                                   'Running total: =SUM(Response) ROWS UNBOUNDED PRECEDING\n'
                                   'Upper tail: =NORMDIST(Response, 0, 1, "right")'),
    "arrange.title": "Arrange drawing objects",
    "command.arrange_shapes": "Arrange drawing objects…",
    "arrange.hint": "Select two or more drawings (Ctrl/Shift for multiple selection). Alignment uses the enclosing selected endpoint bounds; equal spacing requires three objects and enough room.",
    "arrange.horizontal": "Move horizontally",
    "arrange.vertical": "Move vertically",
    "arrange.option.none": "No change",
    "arrange.option.left": "Align left edges",
    "arrange.option.center": "Align centers",
    "arrange.option.right": "Align right edges",
    "arrange.option.top": "Align top edges",
    "arrange.option.middle": "Align middle",
    "arrange.option.bottom": "Align bottom edges",
    "arrange.option.distribute": "Equal spacing",
    "arrange.error.selection": "Select at least two distinct native drawing objects.",
    "arrange.error.three": "Select at least three objects for equal spacing.",
    "arrange.error.mode": "Choose one of the available alignment options.",
    "arrange.error.space": "There is not enough room between the outer objects for non-overlapping equal gaps.",
    "shape.objects.group": "Group",
    "shape.objects.ungroup": "Ungroup",
    "shape.objects.lock": "Lock",
    "shape.objects.unlock": "Unlock",
    "shape.objects.group_number": "Group {number}",
    "shape.objects.locked_label": "Locked",
    "shape.objects.clear_unlocked": "Remove unlocked",
    "shape.objects.locked": "Unlock this drawing object before changing it.",
    "shape.objects.ungroup_first": "Ungroup these drawings before formatting an individual shape.",
    "shape.objects.selection": "Select drawings that can be grouped, ungrouped, locked or unlocked.",
    "shape.objects.align_hint": "Select two objects to align, or three to distribute.",
    "shape.objects.hint": "Select drawings with Ctrl or Shift. Groups move as one object. Unlock drawings before moving or editing them.",
    "arrange.error.locked": "Unlock the selected drawings before arranging them.",
    "arrange.error.domain": "The arrangement would produce coordinates outside the supported axis domain.",
    "shape.hatch_color": "Pattern color", "shape.error.hatch_color": "Enter a valid pattern color, or leave blank to follow the border.",
    "shape.context.pattern_color": "Pattern color…", "shape.context.pattern_follow": "Use border color for pattern",
    "shape.clipboard.copy": "Copy drawing", "shape.clipboard.cut": "Cut drawing",
    "shape.clipboard.paste": "Paste drawing", "shape.clipboard.copied": "Drawing copied.",
    "shape.clipboard.pasted": "Drawing pasted. Undo/Redo affects this graph.",
    "shape.clipboard.select": "Select a native drawing to copy or cut.",
    "shape.clipboard.invalid": "The clipboard does not contain a supported Trama drawing.",
    # Menu headers.
    "menu.file": "File", "menu.edit": "Edit", "menu.view": "View", "menu.insert": "Insert",
    "menu.analyze": "Analyze", "menu.change": "Change", "menu.arrange": "Arrange",
    "menu.family": "Family", "menu.tools": "Tools",
    # Menu commands (File).
    "command.new_project": "New project", "command.new_table": "New table", "command.open": "Open…",
    "command.import_into_project": "Import into project…", "command.save_project": "Save project",
    "command.save_project_as": "Save project as…", "command.export": "Export…",
    "command.export_with_options": "Export with options…",
    "command.export_multiple_pdf": "Export multiple sheets to PDF…",
    "command.close_project": "Close project", "command.exit": "Exit",
    # Edit.
    "command.undo": "Undo", "command.redo": "Redo", "command.cut_cells": "Cut cells",
    "command.copy_cells": "Copy cells", "command.paste_into_table": "Paste into table",
    "command.paste_special": "Paste Special…", "command.paste_transpose": "Paste Transpose",
    "command.clear_selected_cells": "Clear selected cells", "command.paste_as_new_table": "Paste as new table",
    "command.toggle_exclusion": "Exclude / include selected cell", "command.language": "Language…",
    # View.
    "command.toggle_navigator": "Show or hide Navigator",
    "command.toggle_data_results": "Show or hide Data + Results", "command.sheet_gallery": "Sheet gallery",
    "command.previous_sheet": "Previous sheet", "command.next_sheet": "Next sheet",
    "command.previous_in_section": "Previous sheet in section", "command.next_in_section": "Next sheet in section",
    "command.back_sheet": "Back in sheet history", "command.forward_sheet": "Forward in sheet history",
    # Insert.
    "command.new_table_dialog": "New table…", "command.new_info": "New Info sheet…", "command.add_row": "Add row",
    "command.add_column": "Add column…", "command.calculated_column": "Calculated column…",
    "command.new_graph": "New graph…", "command.pairwise": "Pairwise Comparisons…", "command.compact_letters": "Compact Letter Display…",
    "command.graph_annotations": "Graph annotations…", "command.graph_shapes": "Graph shapes…",
    "command.new_layout": "New layout…",
    # Analyze, Change, Arrange.
    "command.analyze_data": "Analyze data…", "command.change_parameters": "Change parameters…",
    "command.load_example": "Load example", "command.format_graph": "Format graph…",
    "command.edit_layout": "Edit layout…", "command.info_properties": "Info sheet properties…",
    "command.category_order": "Category order…",
    "command.variable_properties": "Variable properties…",
    "worksheet.imported_note": "Note {number} · {name}",
    "variables.title": "Variable properties",
    "variables.name": "Name",
    "variables.type": "Variable type",
    "variables.observed": "Detected type",
    "variables.auto": "Automatic",
    "variables.numeric": "Numeric",
    "variables.text": "Text",
    "variables.categorical": "Categorical",
    "variables.levels": "{count} levels",
    "variables.calculated": "Calculated",
    "variables.error.worksheet": "Select an editable multiple-variables table.",
    "variables.error.numeric": "“{name}” contains values that cannot be converted to finite numbers without loss.",
    "variables.error.names": "Use distinct names of 1 to 160 characters.",
    "variables.error.reference": "“{name}” is used by an analysis. Change the analysis before renaming this variable.",
    "variables.error.formula_reference": "The formula reference to “{name}” could not be updated. Check the formula before renaming this variable.",
    "worksheet_order.note": "Set the display order for grouped distributions and scatter plots.",
    "worksheet_order.reset": "Use automatic order",
    "worksheet_order.select": "Select a cell in a source column.",
    "worksheet_order.limit": "Use a column with up to {limit} distinct levels and shorter labels.",
    "worksheet_order.empty": "The selected column needs at least two distinct values.",
    "category_levels.note": "Reorder levels and edit the new names to rename or merge categories in one step.",
    "category_levels.note_order_only": "Numeric or read-only column: you can reorder levels; renaming is available on text or categorical columns.",
    "category_levels.col.level": "Level",
    "category_levels.col.count": "Count",
    "category_levels.col.excluded": "Excluded",
    "category_levels.move.first": "Move to top",
    "category_levels.move.last": "Move to bottom",
    "category_levels.sort": "Sort levels",
    "category_levels.sort.name.up": "Name, A to Z",
    "category_levels.sort.name.down": "Name, Z to A",
    "category_levels.sort.frequency.up": "Frequency, lowest first",
    "category_levels.sort.frequency.down": "Frequency, highest first",
    "category_levels.sort.row.up": "First appearance, top to bottom",
    "category_levels.sort.row.down": "First appearance, reverse order",
    "category_levels.col.new_name": "New name",
    "category_levels.search_placeholder": "Filter levels…",
    "category_levels.filter_active_hint": "Clear the filter to reorder levels.",
    "category_levels.error.empty": "Enter a non-empty name for “{level}”.",
    "category_levels.error.too_long": "The new name for “{level}” cannot exceed {limit} characters.",
    "category_levels.error.ineligible": "Levels can only be renamed on editable text or categorical columns of a multiple-variables table.",
    "category_levels.error.no_levels": "The selected column has no non-missing levels.",
    "category_levels.error.recipe_blocked": "Cannot remove {levels}: the analysis “{recipe}” requires it in “{field}”. Update that analysis before applying.",
    "category_levels.error.recipe_blocked_more": "({count} more dependent recipe(s) blocked.)",
    "category_levels.error.join_source": "Calculate “{recipe}” to verify the levels used in the linked join.",
    "category_levels.merge.title": "Confirm category merge",
    "category_levels.merge.intro": "Multiple levels share the same destination name and will be merged:",
    "category_levels.merge.item": "• {sources} → “{target}” ({total} rows)",
    "category_levels.merge.question": "Apply this merge?",
    "category_levels.merge.confirm": "Merge",
    "category_levels.history_label": "Edit category levels",
    # Family.
    "command.source_table": "Source data table", "command.family_gallery": "Family gallery",
    "command.linked_info": "Linked Info sheet", "command.analysis_results": "Analysis results",
    "command.family_results": "Family results",
    "command.graphs": "Graphs", "command.duplicate_family": "Duplicate family…",
    "command.save_family": "Save family as…",
    # Tools.
    "command.power": "Power and sample size…", "command.simulate": "Simulate data…",
    "command.monte_carlo": "Monte Carlo study…", "command.plot_function": "Plot a function…",
    "command.transpose_xy": "Transpose X and Y…",
    # Ribbon groups and buttons.
    "ribbon.sheet": "Sheet", "ribbon.undo_group": "Undo", "ribbon.clipboard": "Clipboard",
    "ribbon.analysis": "Analysis", "ribbon.import_export": "Import / Export", "ribbon.graph": "Graph",
    "ribbon.new": "New", "ribbon.open": "Open", "ribbon.save": "Save", "ribbon.save_as": "Save as…",
    "ribbon.exclude": "Exclude / include cell", "ribbon.formula": "Formula…", "ribbon.copy": "Copy",
    "ribbon.paste": "Paste", "ribbon.linear": "Linear regression", "ribbon.nonlinear": "Nonlinear regression",
    "ribbon.descriptive": "Descriptive statistics", "ribbon.analyze": "Analyze…",
    "ribbon.correlation": "Correlation matrix", "ribbon.format": "Format", "ribbon.add_formula": "Add formula…",
    "ribbon.import": "Import…", "ribbon.export": "Export", "ribbon.layout": "Layout",
    # Bottom bar.
    "bar.linked_sheets": "Linked sheets", "bar.data_tables": "Data tables", "bar.info_sheets": "Info sheets",
    "bar.results": "Results", "bar.layouts": "Layouts", "bar.cancel_calculation": "Cancel calculation",
    "bar.cell_hint": "Shift + arrows to select · Ctrl+C / Ctrl+V · F2 to edit",
    "bar.view_family_gallery": "View Family Gallery",
    # Navigator.
    "nav.search": "Search sheets…", "nav.family": "Family", "nav.search_results": "Search results",
    "nav.data_results": "Data + Results", "nav.data_tables": "Data Tables", "nav.info": "Info",
    "nav.results": "Results", "nav.graphs": "Graphs", "nav.layouts": "Layouts",
    "nav.new_data_table": "New Data Table…", "nav.new_info_sheet": "New Info Sheet…",
    "nav.new_analysis": "New Analysis…", "nav.new_graph": "New Graph…", "nav.new_layout": "New Layout…",
    "nav.hide_data_results": "Hide Data + Results", "nav.show_data_results": "Show Data + Results",
    "nav.expand_all": "Expand all folders", "nav.collapse_all": "Collapse all folders",
    # Project strip.
    "project.untitled": "Untitled {number}", "project.new_hint": "New project · Ctrl+Shift+N",
    "project.close_hint": "Close project · Ctrl+W",
    # Start screen and New table.
    "setup.version": "Version {version}", "setup.new_data_table": "NEW DATA TABLE",
    "setup.existing_project": "EXISTING PROJECT", "setup.open_file": "Open a file…",
    "setup.new_project_info": "New project Info…", "setup.worksheet_preview": "WORKSHEET PREVIEW",
    "setup.graph_example": "GRAPH EXAMPLE", "setup.data_table": "Data table",
    "setup.blank_table": "Blank table", "setup.with_example": "Use sample data",
    "setup.recent_projects": "Recent projects", "setup.no_recent_projects": "No recent projects",
    "setup.quick_start": "Quick guide", "setup.create_blank": "Create table", "setup.create_example": "Create example",
    "setup.table_type": "Table type", "setup.configuration": "Configuration", "setup.data_origin": "Data source",
    "setup.example_data": "Sample data", "setup.preview_title": "Worksheet preview", "setup.chart_title": "Graph example",
    "setup.more_projects": "More…", "setup.xy_title": "XY table", "setup.preview_row_title": "Row title",
    "setup.preview_control": "Control", "setup.preview_treatment": "Treatment",
    "setup.qt_dialog_title": "New data table",
    "setup.enter_data": "Enter or import data into a new table", "setup.sample_data": "Start with sample data",
    "setup.x_numbers": "X:  Numbers", "setup.data_sets": "Data sets", "setup.replicates": "Replicates",
    "setup.row_titles": "Row titles", "setup.create": "Create", "setup.cancel": "Cancel",
    "setup.heading.xy": "XY tables", "setup.heading.column": "Column tables",
    "setup.heading.grouped": "Grouped tables", "setup.heading.contingency": "Contingency tables",
    "setup.heading.survival": "Survival tables", "setup.heading.parts_of_whole": "Parts of whole tables",
    "setup.heading.multivariable": "Multiple variables tables", "setup.heading.nested": "Nested tables",
    "setup.preview_note": "Preview shows {shown} of {total} columns",
    "setup.select_sample": "Select a sample data set", "setup.options": "Options",
    "setup.structure": "Table structure", "setup.dialog_title": "New table and graph",
    # Table formats, bound to their canonical codes.
    "table.xy": "XY", "table.column": "Column", "table.grouped": "Grouped", "table.contingency": "Contingency",
    "table.survival": "Survival", "table.parts_of_whole": "Parts of whole",
    "table.multivariable": "Multiple variables", "table.nested": "Nested",
    "table_detail.xy": "Pair an X value with one or more Y series. Use this for curves and regression.",
    "table_detail.column": "Place each group in its own column. Use this for comparisons and distributions.",
    "table_detail.grouped": "Organize observations by row and column groups, with separate replicate columns.",
    "table_detail.contingency": "Enter whole counts for each combination of group and outcome.",
    "table_detail.survival": "Record a time, event indicator and group for each subject.",
    "table_detail.parts_of_whole": "Enter one value per category to plot each part as a share of the total.",
    "table_detail.multivariable": "Record each observation as a row with numeric or categorical variables.",
    "table_detail.nested": ("Give each independent subject or unit its own subcolumn and stack its "
                            "repeated measurements."),
    "format.xy_single": "A single Y value for each X", "format.replicates": "Replicates in side-by-side subcolumns",
    "format.xy_mean_sd_n": "Precalculated mean, SD and N", "format.mean_sd_n": "Mean, SD and N",
    "format.mean_sem": "Mean and SEM", "format.mean_distances": "Mean with minus and plus distances",
    "format.mean_limits": "Mean with lower and upper limits",
    "example.curves": "Curves and regression", "example.replicates": "Replicates and error bars",
    "example.dose_response": "Dose–response with two data sets",
    "example.duplicates": "Measure duplicate observations",
    "example.means": "Enter means, SD and sample sizes",
    "example.column": "Compare a control and a treated group", "example.grouped": "Repeated measurements by week",
    "example.contingency": "Treatment and event counts", "example.survival": "Time to event in two groups",
    "example.parts_of_whole": "Composition of four categories",
    "example.multivariable": "Subject, measurement and group",
    "example.nested": "Repeated measurements within independent units",
    # Essential states and prompts.
    "status.welcome": "Open a project, import data, or start with the example.",
    "status.opened": "Opened {name}.", "status.saved": "Saved {name}.",
    "import.skipped_info_note": "notes in “{name}”",
    "import.skipped_info_link": "data link for “{name}” (constants disabled)",
    "import.analysis_note_without_result": "The notes for “{name}” have no imported result sheet.",
    "nav.imported_xy_linked": "Linked XY graph with saved axis limits and series formatting. "
                              "Edits to the linked source sheets update this graph.",
    "nav.imported_cluster_snapshot": "Saved observation coordinates and axis limits. Trama assigns colors to the clusters.",
    "nav.imported_hierarchy_link": "Recalculates the plot from the linked native hierarchy.",
    "nav.imported_hierarchy_gap": "Saved Gap values and error bars from the original reference samples.",
    "nav.imported_hierarchy_analysis": "Recalculates the saved clustering directions, scales, cuts and supported reports "
                                       "with native cluster numbering. Native graph styling is used; additional plots "
                                       "and original formatting remain in saved views when available.",
    "nav.imported_hierarchy_styled": "Recalculates the supported hierarchy and restores selected saved graph settings. "
                                     "Other settings use Trama formatting.",
    "nav.imported_hierarchy_view": "Recalculates this view from the linked native hierarchy. "
                                   "Selected saved graph settings are restored.",
    "status.imported": "Imported {count} data table(s).", "status.info_sheets": "{count} Info sheet(s).",
    "status.unsupported": "Unsupported sheets: {names}",
    "prompt.unsaved_title": "Unsaved data", "prompt.save_changes": 'Save changes to "{name}"?',
    "prompt.project_filetype": "Trama project", "prompt.data_files": "Data and projects",
    "prompt.legacy_files": "Legacy project files", "prompt.all_files": "All files",
    "error.alab_name": "Choose a Trama project filename ending in .alab.",
    "error.info_missing": "Missing or ambiguous Info constant for {sheet}: {fields}.",
    "error.info_formula": "Cannot save the project. Check the formulas in “{sheet}” and the values of these Info fields: {fields}.",
    "error.open_elsewhere": "That project is open in another tab. Choose a different filename.",
    # Multi-page PDF dialog.
    "pdf.title": "Export multiple sheets to PDF",
    "pdf.sheets": "Graphs and layouts (select one or more)",
    "pdf.up": "Move up", "pdf.down": "Move down", "pdf.pages": "Pages",
    "pdf.graph": "Graph", "pdf.layout": "Layout", "pdf.width": "Width (mm)",
    "pdf.transparent": "Transparent background",
    "pdf.width_hint": "Empty width keeps each page at its original size; a width keeps each aspect ratio.",
    "pdf.invalid_width": "Width must be a number in millimetres.",
    "pdf.select": "Select at least one graph or layout.",
    "pdf.one_page": "1 page", "pdf.many_pages": "{count} pages",
    "pdf.order": "{pages}, in this order:\n{order}",
    "pdf.vector": "Native graphs and layout panels retain vector graphics and text.",
    "pdf.images": "Sheets with embedded images: {names}.",
    "layout.export_current_emf": "Export current EMF…",
    "layout.export_original_emf": "File → Export can save the original EMF.",
    "layout.create": "Compose layout", "layout.edit": "Edit layout",
    "layout.name": "Name", "layout.page": "Page", "layout.paper": "Paper", "layout.columns": "Columns",
    "layout.background": "Background", "layout.choose": "Choose…",
    "layout.imported_editable": "Editable",
    "graph.imported_editable_title": "{title} · Editable",
    "graph.imported_replicate_intervals": "The error bars update when you edit the replicates.",
    "layout.imported_positioned_data": "The panels keep their saved positions and update from the linked worksheets.",
    "layout.available": "Available graphs", "layout.panels": "Panels in order",
    "layout.add": "Add →", "layout.remove": "Remove", "layout.up": "Move up", "layout.down": "Move down",
    "layout.panel_limit": "A layout holds up to 12 panels.",
    "layout.select": "Add at least one graph to the layout.",
    "layout.panel_size": "Panel size",
    "layout.panel_size.original": "Fit each graph",
    "layout.panel_size.width": "Same width",
    "layout.panel_size.height": "Same height",
    "layout.panel_size.both": "Same width and height",
    "layout.panel_size.tip": "Match panel sizes in this layout. A common width and height reflows the panels onto the same canvas size.",
    "layout.axis_alignment": "Plot axes",
    "layout.axis_alignment.none": "Keep graph positions",
    "layout.axis_alignment.x": "Align X axes in each row",
    "layout.axis_alignment.y": "Align Y axes in each column",
    "layout.axis_alignment.both": "Align X and Y axes",
    "layout.axis_alignment.tip": "Align bottom and left edges of single-plot panels. Panels with independent subplots or fixed aspect keep their positions.",
    "layout.undo_unavailable": "This layout changed after the recorded edit.",
    "layout.paper.Automatic": "Automatic", "layout.paper.A4 portrait": "A4 portrait",
    "layout.paper.A4 landscape": "A4 landscape", "layout.paper.Letter portrait": "Letter portrait",
    "layout.paper.Letter landscape": "Letter landscape",
    "layout.legend.section": "Layout legend",
    "layout.legend.enable": "Use a common legend for layout panels",
    "layout.legend.placement": "Position",
    "layout.legend.placement.top": "Above panels",
    "layout.legend.placement.bottom": "Below panels",
    "layout.legend.orientation": "Orientation",
    "layout.legend.orientation.horizontal": "Horizontal",
    "layout.legend.orientation.vertical": "Vertical",
    "layout.legend.columns": "Columns",
    "layout.legend.entries": "Legend entries",
    "layout.legend.col.label": "Label",
    "layout.legend.col.sources": "Sources",
    "layout.legend.col.status": "Status",
    "layout.legend.up": "Move up",
    "layout.legend.down": "Move down",
    "layout.legend.rename": "Rename…",
    "layout.legend.rename_prompt": "Legend entry label",
    "layout.legend.remove": "Remove",
    "layout.legend.merge": "Merge equivalent",
    "layout.legend.split": "Split merged",
    "layout.legend.reset": "Reset from panels",
    "layout.legend.preview": "Legend preview",
    "layout.legend.merge_select": "Select two or more entries to merge.",
    "layout.legend.merge_diff": "Cannot merge entries that differ ({diffs}). Only equivalent symbols and colors can be merged.",
    "layout.legend.diff_color": "color",
    "layout.legend.diff_symbol": "symbol",
    "layout.legend.diff_line": "line style",
    "layout.legend.diff_kind": "series type",
    "layout.legend.diff_size": "size",
    "layout.legend.conflict": "Members differ ({diffs})",
    "layout.legend.status_ok": "Active",
    "layout.legend.status_missing_panel": "Panel removed from layout (kept repairable)",
    "layout.legend.status_missing_series": "Series missing in source graph (kept repairable)",
    "layout.legend.status_uncalculated": "Source graph not calculated",
    "layout.legend.status_partial": "Partial ({count} unresolved)",
    "layout.legend.empty_entries": "Add or restore at least one legend entry, or turn off the common legend.",
    "layout.legend.space_width": "The common legend is wider than the page. Reduce legend columns, shorten labels, or choose a wider paper size.",
    "layout.legend.space_height": "There is not enough vertical space on the chosen paper size for both the panels and the common legend.",
    "layout.legend.space_tables": "The common legend overlaps a linked table on this layout page.",
    "layout.legend.version_error": "Common layout legends require project format version 31 or later.",
    "pdf.stale": "Not calculated, so not listed (open or recalculate them first): {names}.",
    "pdf.imported": "Imported graphs and layouts keep their original export: {names}.",
    "pdf.empty": "There is no calculated native graph or layout in this project.",
    "pdf.wait": "Wait for the current calculation to finish.",
    "pdf.exported": "Exported {pages} to {name}.",
    # Language dialog.
    "language.title": "Language / Lingua",
    "language.note": "The language is applied the next time Trama starts.",
    "language.ok": "OK", "language.cancel": "Cancel",
    "language.saved": "Language saved. It applies at the next start.",
    "language.unchanged": "Language unchanged.",
    "language.error": "The language preference could not be saved: {error}",
    # Logistic regression dialog. English text matches the stored option keys.
    "analysis.logistic.tab": "Diagnostics and profiles",
    "analysis.logistic.diagnostics": "Logistic diagnostics",
    "analysis.logistic.cutoff": "Logistic cutoff",
    "analysis.logistic.profiles": "Logistic profiles",
    "analysis.logistic.confidence": "Logistic confidence (%)",
    "analysis.logistic.hint": "Up to 12 profiles. Predictions use this fit and its reference levels.",
    # PCA graph dialog. English text matches the stored option keys.
    "analysis.pca.tab": "Graph",
    "analysis.pca.display": "Graph display",
    "analysis.pca.horizontal": "Horizontal PC",
    "analysis.pca.vertical": "Vertical PC",
    "analysis.pca.label": "Label column",
    "analysis.pca.show": "Show row labels",
    "analysis.pca.color_groups": "Color groups by",
    "pca.overlays.tab": "Overlays",
    "pca.overlays.kind": "PCA overlay",
    "pca.overlays.grouping": "PCA overlay grouping",
    "pca.overlays.level": "PCA overlay level (%)",
    "pca.overlays.none": "None",
    "pca.overlays.mean": "Confidence region of mean",
    "pca.overlays.data": "Data ellipse",
    "pca.overlays.hull": "Convex hull",
    "pca.overlays.all": "All plotted points",
    "pca.overlays.by_points": "By point group",
    "pca.graph.error.groups": "Choose a column with at most {count} color groups.",
    "pca.graph.error.column": "Choose a color grouping column from this table.",
    "pca.reports.tab": "Reports",
    "pca.reports.input": "Report transformed data",
    "pca.reports.variables": "Variable contributions",
    "pca.reports.correlations": "Variable–component correlations",
    "pca.reports.cases": "Observation contributions",
    "pca.reports.matrix": "Report variable matrix",
    # PCA component selection. English text matches the stored option keys.
    "pca.select.selection": "Selection",
    "pca.select.retained": "Retained components",
    "pca.select.threshold": "Eigenvalue threshold",
    "pca.select.cumulative": "Cumulative variance (%)",
    "pca.select.simulations": "Parallel simulations",
    "pca.select.seed": "Parallel seed",
    "pca.select.percentile": "Parallel percentile (%)",
    "pca.select.save": "Save parallel simulations",
    "pca.select.choice.all": "All",
    "pca.select.choice.fixed": "Fixed number",
    "pca.select.choice.threshold": "Eigenvalue threshold",
    "pca.select.choice.cumulative": "Cumulative variance",
    "pca.select.choice.parallel": "Parallel analysis",
    # PCA regression tab. English text matches the stored option keys; the result sheets stay in English.
    "analysis.pca.regression.tab": "Regression",
    "analysis.pca.regression.enable": "Principal component regression",
    "analysis.pca.regression.response": "PCR response",
    "analysis.pca.regression.confidence": "PCR confidence (%)",
    "analysis.pca.regression.plot": "PCR plot",
    "analysis.pca.regression.plot.keep": "Keep PCA",
    "analysis.pca.regression.plot.observed": "Observed vs fitted",
    "analysis.pca.regression.plot.residuals": "Residuals vs fitted",
    "pca.regression.error.confidence": "PCR confidence (%) must be greater than 0 and less than 100.",
    "pca.regression.error.choose": "Choose a column for PCR response.",
    "pca.regression.error.missing": 'Column "{name}" is not in the table.',
    "pca.regression.error.predictor": "PCR response must be a column that is not one of the PCA variables.",
    "pca.regression.error.plot": "Choose a PCR plot.",
    "pca.regression.error.switch": "Principal component regression must be on or off.",
    "pca.regression.error.components": "Selection retains no components, so there is nothing to regress on.",
    "pca.regression.error.value": ('Column "{name}" has a non-numeric or infinite value in row {row}. '
                                   "Empty cells are allowed; text and infinity are not."),
    "pca.regression.error.rows": ("PCR response needs more than {columns} rows with a response for "
                                  "{components} component(s); {rows} found."),
    "pca.regression.error.rank": ("The rows with a response lose rank: the {components} retained score(s) "
                                  "and the intercept are not independent on them."),
    "pca.regression.error.range": "The values are outside the supported numeric range for this regression.",
    "pca.regression.error.number": "{name} must be a number.",
    "pca.regression.error.finite": "{name} must be finite.",
    # Composition segment style dialog.
    "parts.style.title": "Segment styles",
    "parts.style.edit_button": "Edit slices…",
    "parts.style.row_hint": "Color, distance and visibility follow the row number.",
    "parts.style.note": ("Styles follow the sheet row number. Inserting or deleting rows changes which category is styled. "
                         "Two rows with the same label do not share a style."),
    "parts.style.color": "Color",
    "parts.style.pick": "Pick…",
    "parts.style.explode": "Explode",
    "parts.style.visible": "Visible",
    "parts.style.restore": "Restore default",
    "parts.style.explode_hint": "Explode is a fraction of the radius, from 0 to 0.35.",
    "parts.style.error_title": "Check the slice",
    # XY error bars dialog.
    "xy.error.x_distance_real": "X error distances must be real numbers.",
    "xy.error.x_distance_existing": "Choose an existing X error column.",
    "xy.error.x_distance_distinct": "Choose an X error column distinct from X and the Y series.",
    "xy.error.x_distance_invalid": "Enter a finite, nonnegative X error distance with finite endpoints (row {row}).",
    "xy_error.group.x": "X errors",
    "xy_error.group.y": "Y errors",
    "xy_error.group.appearance": "Error appearance",
    "xy_error.field.x": "X",
    "xy_error.field.y": "Y",
    "xy_error.field.group": "Group",
    "xy_error.field.x_distance": "Symmetric X error distance",
    "xy_error.field.x_lower": "X lower error",
    "xy_error.field.x_upper": "X upper error",
    "xy_error.field.x_values": "X error values",
    "xy_error.field.x_direction": "X error direction",
    "xy_error.field.y_lower": "Y lower error",
    "xy_error.field.y_upper": "Y upper error",
    "xy_error.field.y_values": "Y error values",
    "xy_error.field.y_direction": "Y error direction",
    "xy_error.field.cap_size": "Error cap size (pt)",
    "xy_error.field.width": "Error width (pt)",
    "xy_error.field.color": "Error color",
    "xy_error.field.line_style": "Error line style",
    "xy_error.choice.distances": "Distances",
    "xy_error.choice.endpoints": "Endpoints",
    "xy_error.choice.both": "Both",
    "xy_error.choice.negative": "Negative only",
    "xy_error.choice.positive": "Positive only",
}

_IT = {
    "xy.invalid_date": "Data X non valida alla riga {row}. Usa GG/MM/AAAA o AAAA-MM-GG.",
    "xy.invalid_elapsed": "Durata non valida alla riga {row}. Usa ore:minuti oppure ore:minuti:secondi.",
    "xy.first_date": "Inserisci una data nella prima riga o scegli un’origine fissa.",
    "worksheet.import_precision": "La colonna {column}, riga dati {row}, perderebbe precisione. Controlla il numero o importa la colonna come testo.",
    "worksheet.link_precision": "L’aggiornamento della colonna {column} cambierebbe un intero. Controlla i valori nel foglio e nel file.",
    "worksheet.integer_precision": "La colonna non può conservare la precisione di questo intero. Usa una colonna di interi o di testo.",
    "xy.generated_locked": "Per modificare la serie scegli X manuali in Formato tabella dati.",
    "crash.unexpected": "L’ultimo comando potrebbe essere fallito. Salva il lavoro in una nuova copia. L’errore è stato registrato in {path}.",
    "project.unreadable_syntax": "Il file del progetto è incompleto o illeggibile. Prova ad aprire un backup o una copia di recupero.",
    "project.invalid_structure": "Il progetto contiene dati danneggiati. Prova ad aprire un backup o una copia di recupero.",
    "project.unsupported_version": "Il formato del progetto non è supportato. Prova con una versione più recente di Trama.",
    "worksheet.formula.title": "Formula di colonna",
    "worksheet.formula.columns": "Colonne",
    "worksheet.formula.functions": "Funzioni",
    "worksheet.formula.find": "Cerca per nome o lettera",
    "worksheet.formula.search_functions": "Cerca funzioni",
    "worksheet.formula.insert": "Inserisci",
    "worksheet.formula.no_matches": "Nessuna corrispondenza",
    "worksheet.formula.kind.calculated": "Colonna calcolata",
    "worksheet.formula.kind.logical": "Valori logici",
    "worksheet.formula.kind.numeric": "Valori numerici",
    "worksheet.formula.kind.text": "Testo o categorie",
    "worksheet.formula.arity": "{minimum}–{maximum} argomenti",
    "worksheet.formula.window_hint": "Si può usare con OVER, WHERE, ORDER BY e ROWS.",
    "worksheet.formula.position": "Colonna {letter} · {name}",
    "worksheet.formula.letters": "Usa il nome o la lettera della colonna, per esempio A * 2.",
    "worksheet.formula.replace_warning": "Applicando la formula sostituirai i valori della colonna. Puoi recuperarli con Annulla.",
    "worksheet.formula.replace": "Sostituisci valori",
    "worksheet.formula.freeze": "Mantieni i valori calcolati",
    "worksheet.formula.required": "Inserisci una formula.",
    "worksheet.formula.error.syntax": "La sintassi della formula non è valida.",
    "worksheet.formula.error.cycle": "Una colonna calcolata non può dipendere da sé stessa, direttamente o indirettamente.",
    "worksheet.formula.error.unknown_column": "Colonna sconosciuta: {name}",
    "worksheet.formula.error.last_source": "Mantieni almeno una colonna sorgente in un foglio con formule.",
    "worksheet.formula.examples": ('Aritmetica: =COL("Massa campione") / 10\n'
                                   'Media per gruppo: =MEAN(Risposta) OVER Coorte\n'
                                   'Totale cumulato: =SUM(Risposta) ROWS UNBOUNDED PRECEDING\n'
                                   'Coda destra: =NORMDIST(Risposta, 0, 1, "right")'),
    "arrange.title": "Disponi le forme del grafico",
    "command.arrange_shapes": "Disponi forme del grafico…",
    "arrange.hint": "Seleziona almeno due forme (Ctrl/Maiusc per la selezione multipla). Allinea rispetto al rettangolo che le racchiude; per la spaziatura servono tre forme e spazio sufficiente.",
    "arrange.horizontal": "Sposta orizzontalmente",
    "arrange.vertical": "Sposta verticalmente",
    "arrange.option.none": "Nessuna modifica",
    "arrange.option.left": "Allinea bordi sinistri",
    "arrange.option.center": "Allinea centri",
    "arrange.option.right": "Allinea bordi destri",
    "arrange.option.top": "Allinea bordi superiori",
    "arrange.option.middle": "Allinea al centro in verticale",
    "arrange.option.bottom": "Allinea bordi inferiori",
    "arrange.option.distribute": "Spaziatura uguale",
    "arrange.error.selection": "Seleziona almeno due forme native distinte.",
    "arrange.error.three": "Seleziona almeno tre forme per la spaziatura uguale.",
    "arrange.error.mode": "Scegli una delle opzioni di allineamento disponibili.",
    "arrange.error.space": "Lo spazio tra le forme esterne non basta per intervalli uguali senza sovrapposizioni.",
    "shape.objects.group": "Raggruppa",
    "shape.objects.ungroup": "Separa gruppo",
    "shape.objects.lock": "Blocca",
    "shape.objects.unlock": "Sblocca",
    "shape.objects.group_number": "Gruppo {number}",
    "shape.objects.locked_label": "Bloccato",
    "shape.objects.clear_unlocked": "Rimuovi forme sbloccate",
    "shape.objects.locked": "Sblocca la forma o il gruppo prima di modificarlo.",
    "shape.objects.ungroup_first": "Separa il gruppo prima di formattare una singola forma.",
    "shape.objects.selection": "Seleziona le forme da raggruppare, separare, bloccare o sbloccare.",
    "shape.objects.align_hint": "Seleziona due oggetti per allinearli o tre per distribuirli.",
    "shape.objects.hint": "Seleziona le forme con Ctrl o Maiusc. I gruppi si spostano insieme. Sblocca le forme prima di spostarle o modificarle.",
    "arrange.error.locked": "Sblocca le forme selezionate prima di disporle.",
    "arrange.error.domain": "La disposizione produrrebbe coordinate fuori dal dominio degli assi supportato.",
    "shape.hatch_color": "Colore del motivo", "shape.error.hatch_color": "Inserisci un colore valido per il motivo, oppure lascia vuoto per seguire il contorno.",
    "shape.context.pattern_color": "Colore del motivo…", "shape.context.pattern_follow": "Usa il colore del contorno per il motivo",
    "shape.clipboard.copy": "Copia disegno", "shape.clipboard.cut": "Taglia disegno",
    "shape.clipboard.paste": "Incolla disegno", "shape.clipboard.copied": "Disegno copiato.",
    "shape.clipboard.pasted": "Disegno incollato. Annulla/Ripeti agisce su questo grafico.",
    "shape.clipboard.select": "Seleziona un disegno nativo da copiare o tagliare.",
    "shape.clipboard.invalid": "Gli appunti non contengono un disegno Trama supportato.",
    "menu.file": "File", "menu.edit": "Modifica", "menu.view": "Visualizza", "menu.insert": "Inserisci",
    "menu.analyze": "Analisi", "menu.change": "Cambia", "menu.arrange": "Disponi",
    "menu.family": "Famiglia", "menu.tools": "Strumenti",
    "command.new_project": "Nuovo progetto", "command.new_table": "Nuova tabella", "command.open": "Apri…",
    "command.import_into_project": "Importa nel progetto…", "command.save_project": "Salva progetto",
    "command.save_project_as": "Salva progetto con nome…", "command.export": "Esporta…",
    "command.export_with_options": "Esporta con opzioni…",
    "command.export_multiple_pdf": "Esporta più fogli in PDF…",
    "command.close_project": "Chiudi progetto", "command.exit": "Esci",
    "command.undo": "Annulla", "command.redo": "Ripeti", "command.cut_cells": "Taglia celle",
    "command.copy_cells": "Copia celle", "command.paste_into_table": "Incolla nella tabella",
    "command.paste_special": "Incolla speciale…", "command.paste_transpose": "Incolla trasposto",
    "command.clear_selected_cells": "Cancella celle selezionate",
    "command.paste_as_new_table": "Incolla come nuova tabella",
    "command.toggle_exclusion": "Escludi / includi cella selezionata", "command.language": "Lingua…",
    "command.toggle_navigator": "Mostra/nascondi Navigatore",
    "command.toggle_data_results": "Mostra/nascondi Dati + Risultati", "command.sheet_gallery": "Galleria fogli",
    "command.previous_sheet": "Foglio precedente", "command.next_sheet": "Foglio successivo",
    "command.previous_in_section": "Foglio precedente nella sezione", "command.next_in_section": "Foglio successivo nella sezione",
    "command.back_sheet": "Indietro nella cronologia dei fogli", "command.forward_sheet": "Avanti nella cronologia dei fogli",
    "command.new_table_dialog": "Nuova tabella…", "command.new_info": "Nuovo foglio Info…",
    "command.add_row": "Aggiungi riga", "command.add_column": "Aggiungi colonna…",
    "command.calculated_column": "Colonna calcolata…", "command.new_graph": "Nuovo grafico…",
    "command.pairwise": "Confronti a coppie…", "command.compact_letters": "Lettere compatte…", "command.new_layout": "Nuovo layout…",
    "command.graph_annotations": "Annotazioni grafico…", "command.graph_shapes": "Forme del grafico…",
    "command.analyze_data": "Analizza dati…", "command.change_parameters": "Cambia parametri…",
    "command.load_example": "Carica esempio", "command.format_graph": "Formatta grafico…",
    "command.edit_layout": "Modifica layout…", "command.info_properties": "Proprietà foglio Info…",
    "command.category_order": "Ordine categorie…",
    "command.variable_properties": "Proprietà variabili…",
    "worksheet.imported_note": "Nota {number} · {name}",
    "variables.title": "Proprietà variabili",
    "variables.name": "Nome",
    "variables.type": "Tipo di variabile",
    "variables.observed": "Tipo rilevato",
    "variables.auto": "Automatico",
    "variables.numeric": "Numerico",
    "variables.text": "Testo",
    "variables.categorical": "Categorico",
    "variables.levels": "{count} livelli",
    "variables.calculated": "Calcolata",
    "variables.error.worksheet": "Seleziona una tabella modificabile a variabili multiple.",
    "variables.error.numeric": "«{name}» contiene valori che non possono essere convertiti in numeri finiti senza perdita.",
    "variables.error.names": "Usa nomi distinti da 1 a 160 caratteri.",
    "variables.error.reference": "«{name}» è usata da un’analisi. Modifica l’analisi prima di rinominare questa variabile.",
    "variables.error.formula_reference": "Impossibile aggiornare il riferimento a «{name}». Controlla la formula prima di rinominare questa variabile.",
    "worksheet_order.note": "Imposta l’ordine nei grafici a distribuzioni raggruppate e a dispersione.",
    "worksheet_order.reset": "Ordine automatico",
    "worksheet_order.select": "Seleziona una cella in una colonna sorgente.",
    "worksheet_order.limit": "Usa una colonna con al massimo {limit} categorie distinte ed etichette più brevi.",
    "worksheet_order.empty": "La colonna selezionata richiede almeno due valori distinti.",
    "category_levels.note": "Riordina i livelli e modifica i nuovi nomi per rinominare o unire le categorie in un solo passaggio.",
    "category_levels.note_order_only": "Colonna numerica o di sola lettura: puoi riordinare i livelli; la rinomina è attiva su colonne testuali o categoriche.",
    "category_levels.col.level": "Livello",
    "category_levels.col.count": "Conteggio",
    "category_levels.col.excluded": "Escluse",
    "category_levels.move.first": "Sposta in cima",
    "category_levels.move.last": "Sposta in fondo",
    "category_levels.sort": "Ordina livelli",
    "category_levels.sort.name.up": "Nome, da A a Z",
    "category_levels.sort.name.down": "Nome, da Z ad A",
    "category_levels.sort.frequency.up": "Frequenza, meno frequenti prima",
    "category_levels.sort.frequency.down": "Frequenza, più frequenti prima",
    "category_levels.sort.row.up": "Prima comparsa, dall’alto in basso",
    "category_levels.sort.row.down": "Prima comparsa, ordine inverso",
    "category_levels.col.new_name": "Nuovo nome",
    "category_levels.search_placeholder": "Filtra livelli…",
    "category_levels.filter_active_hint": "Svuota il filtro per riordinare i livelli.",
    "category_levels.error.empty": "Inserisci un nome non vuoto per «{level}».",
    "category_levels.error.too_long": "Il nuovo nome per «{level}» non può superare {limit} caratteri.",
    "category_levels.error.ineligible": "I livelli si possono rinominare solo su colonne testuali o categoriche di una tabella modificabile a variabili multiple.",
    "category_levels.error.no_levels": "La colonna selezionata non contiene livelli non mancanti.",
    "category_levels.error.recipe_blocked": "Impossibile rimuovere {levels}: l’analisi «{recipe}» lo richiede in «{field}». Aggiorna l’analisi prima di applicare.",
    "category_levels.error.recipe_blocked_more": "(Altri {count} riferimenti bloccanti.)",
    "category_levels.error.join_source": "Calcola «{recipe}» per verificare i livelli usati nel join collegato.",
    "category_levels.merge.title": "Conferma unione categorie",
    "category_levels.merge.intro": "Più livelli condividono lo stesso nome di destinazione e verranno uniti:",
    "category_levels.merge.item": "• {sources} → «{target}» ({total} righe)",
    "category_levels.merge.question": "Applicare questa unione?",
    "category_levels.merge.confirm": "Unisci",
    "category_levels.history_label": "Modifica livelli categorie",
    "command.source_table": "Tabella dati di origine", "command.family_gallery": "Galleria famiglia",
    "command.linked_info": "Foglio Info collegato", "command.analysis_results": "Risultati analisi",
    "command.family_results": "Risultati della famiglia",
    "command.graphs": "Grafici", "command.duplicate_family": "Duplica famiglia…",
    "command.save_family": "Salva famiglia come…",
    "command.power": "Potenza e numerosità…", "command.simulate": "Simula dati…",
    "command.monte_carlo": "Studio Monte Carlo…", "command.plot_function": "Traccia una funzione…",
    "command.transpose_xy": "Trasponi X e Y…",
    "ribbon.sheet": "Foglio", "ribbon.undo_group": "Annulla", "ribbon.clipboard": "Appunti",
    "ribbon.analysis": "Analisi", "ribbon.import_export": "Importa/Esporta", "ribbon.graph": "Grafico",
    "ribbon.new": "Nuovo", "ribbon.open": "Apri", "ribbon.save": "Salva", "ribbon.save_as": "Salva con nome…",
    "ribbon.exclude": "Escludi / includi cella", "ribbon.formula": "Formula…", "ribbon.copy": "Copia",
    "ribbon.paste": "Incolla", "ribbon.linear": "Regressione lineare", "ribbon.nonlinear": "Regressione non lineare",
    "ribbon.descriptive": "Statistica descrittiva", "ribbon.analyze": "Analizza…",
    "ribbon.correlation": "Matrice di correlazione", "ribbon.format": "Formato",
    "ribbon.add_formula": "Aggiungi formula…", "ribbon.import": "Importa…", "ribbon.export": "Esporta",
    "ribbon.layout": "Layout",
    "bar.linked_sheets": "Fogli collegati", "bar.data_tables": "Tabelle dati", "bar.info_sheets": "Fogli Info",
    "bar.results": "Risultati", "bar.layouts": "Layout", "bar.cancel_calculation": "Annulla calcolo",
    "bar.cell_hint": "Maiusc + frecce per selezionare · Ctrl+C / Ctrl+V · F2 per modificare",
    "bar.view_family_gallery": "Apri galleria famiglia",
    "nav.search": "Cerca fogli…", "nav.family": "Famiglia", "nav.search_results": "Risultati ricerca",
    "nav.data_results": "Dati + Risultati", "nav.data_tables": "Tabelle dati", "nav.info": "Info",
    "nav.results": "Risultati", "nav.graphs": "Grafici", "nav.layouts": "Layout",
    "nav.new_data_table": "Nuova tabella dati…", "nav.new_info_sheet": "Nuovo foglio Info…",
    "nav.new_analysis": "Nuova analisi…", "nav.new_graph": "Nuovo grafico…", "nav.new_layout": "Nuovo layout…",
    "nav.hide_data_results": "Nascondi Dati + Risultati", "nav.show_data_results": "Mostra Dati + Risultati",
    "nav.expand_all": "Espandi tutte le cartelle", "nav.collapse_all": "Comprimi tutte le cartelle",
    "project.untitled": "Senza titolo {number}", "project.new_hint": "Nuovo progetto · Ctrl+Shift+N",
    "project.close_hint": "Chiudi progetto · Ctrl+W",
    "setup.version": "Versione {version}", "setup.new_data_table": "NUOVA TABELLA DATI",
    "setup.existing_project": "PROGETTO ESISTENTE", "setup.open_file": "Apri un file…",
    "setup.new_project_info": "Nuove Info progetto…", "setup.worksheet_preview": "ANTEPRIMA FOGLIO",
    "setup.graph_example": "ESEMPIO DI GRAFICO", "setup.data_table": "Tabella dati",
    "setup.blank_table": "Tabella vuota", "setup.with_example": "Usa dati di esempio",
    "setup.recent_projects": "Progetti recenti", "setup.no_recent_projects": "Nessun progetto recente",
    "setup.quick_start": "Guida rapida", "setup.create_blank": "Crea tabella", "setup.create_example": "Crea esempio",
    "setup.table_type": "Tipo di tabella", "setup.configuration": "Configurazione", "setup.data_origin": "Origine dei dati",
    "setup.example_data": "Dati di esempio", "setup.preview_title": "Anteprima del foglio",
    "setup.chart_title": "Esempio di grafico", "setup.more_projects": "Altri…", "setup.xy_title": "Tabella XY",
    "setup.preview_row_title": "Titolo riga", "setup.preview_control": "Controllo", "setup.preview_treatment": "Trattamento",
    "setup.qt_dialog_title": "Nuova tabella dati",
    "setup.enter_data": "Inserisci o importa dati in una nuova tabella",
    "setup.sample_data": "Inizia con dati di esempio",
    "setup.x_numbers": "X:  Numeri", "setup.data_sets": "Serie di dati", "setup.replicates": "Repliche",
    "setup.row_titles": "Titoli di riga", "setup.create": "Crea", "setup.cancel": "Annulla",
    "setup.heading.xy": "Tabelle XY", "setup.heading.column": "Tabelle a colonne",
    "setup.heading.grouped": "Tabelle raggruppate", "setup.heading.contingency": "Tabelle di contingenza",
    "setup.heading.survival": "Tabelle di sopravvivenza", "setup.heading.parts_of_whole": "Tabelle parti di un intero",
    "setup.heading.multivariable": "Tabelle a variabili multiple", "setup.heading.nested": "Tabelle annidate",
    "setup.preview_note": "Anteprima di {shown} colonne su {total}",
    "setup.select_sample": "Scegli un set di dati di esempio", "setup.options": "Opzioni",
    "setup.structure": "Struttura della tabella", "setup.dialog_title": "Nuova tabella e grafico",
    "table.xy": "XY", "table.column": "Colonne", "table.grouped": "Raggruppata",
    "table.contingency": "Contingenza", "table.survival": "Sopravvivenza", "table.parts_of_whole": "Parti di un intero",
    "table.multivariable": "Variabili multiple", "table.nested": "Annidata",
    "table_detail.xy": "Associa un valore X a una o più serie Y. Per curve e regressione.",
    "table_detail.column": "Ogni gruppo nella propria colonna. Per confronti e distribuzioni.",
    "table_detail.grouped": "Osservazioni per gruppi di riga e di colonna, con colonne separate per le repliche.",
    "table_detail.contingency": "Conteggi interi per ogni combinazione di gruppo ed esito.",
    "table_detail.survival": "Tempo, indicatore di evento e gruppo per ogni soggetto.",
    "table_detail.parts_of_whole": "Un valore per categoria, per mostrare ogni parte come quota del totale.",
    "table_detail.multivariable": "Ogni osservazione in una riga, con variabili numeriche o categoriche.",
    "table_detail.nested": ("Ogni soggetto o unità indipendente nella propria sottocolonna, con le misure "
                            "ripetute impilate."),
    "format.xy_single": "Un solo valore Y per ogni X", "format.replicates": "Repliche in sottocolonne affiancate",
    "format.xy_mean_sd_n": "Media, DS e N precalcolati", "format.mean_sd_n": "Media, DS e N",
    "format.mean_sem": "Media e SEM", "format.mean_distances": "Media con distanze meno e più",
    "format.mean_limits": "Media con limiti inferiore e superiore",
    "example.curves": "Curve e regressione", "example.replicates": "Repliche e barre di errore",
    "example.dose_response": "Dose–risposta con due serie di dati",
    "example.duplicates": "Misure in doppio",
    "example.means": "Medie, DS e numerosità",
    "example.column": "Confronto tra controllo e trattati", "example.grouped": "Misure ripetute per settimana",
    "example.contingency": "Trattamento e conteggi di eventi", "example.survival": "Tempo all'evento in due gruppi",
    "example.parts_of_whole": "Composizione di quattro categorie",
    "example.multivariable": "Soggetto, misura e gruppo",
    "example.nested": "Misure ripetute in unità indipendenti",
    "status.welcome": "Apri un progetto, importa dati o parti dall'esempio.",
    "status.opened": "Aperto {name}.", "status.saved": "Salvato {name}.",
    "import.skipped_info_note": "note in «{name}»",
    "import.skipped_info_link": "collegamento ai dati di «{name}» (costanti disattivate)",
    "import.analysis_note_without_result": "Le note di «{name}» non hanno un foglio Risultati importato.",
    "nav.imported_xy_linked": "Il grafico XY conserva i limiti degli assi e lo stile delle serie. "
                              "Si aggiorna se modifichi i dati di origine nei fogli collegati.",
    "nav.imported_cluster_snapshot": "Coordinate delle osservazioni e limiti degli assi salvati. Trama assegna i colori ai gruppi.",
    "nav.imported_hierarchy_link": "Il grafico si aggiorna con il raggruppamento gerarchico collegato.",
    "nav.imported_hierarchy_gap": "Valori Gap e barre d’errore salvati dai campioni di riferimento originali.",
    "nav.imported_hierarchy_analysis": "Ricalcola direzioni, scale, tagli e risultati supportati, "
                                       "con la numerazione dei gruppi di Trama. I grafici ricalcolati usano lo stile di Trama. "
                                       "Quando disponibili, le viste salvate conservano gli altri grafici e la formattazione originale.",
    "nav.imported_hierarchy_styled": "Ricalcola il raggruppamento gerarchico e recupera le impostazioni grafiche "
                                     "compatibili. Le altre impostazioni usano la formattazione di Trama.",
    "nav.imported_hierarchy_view": "Ricalcola la vista dal raggruppamento gerarchico collegato e recupera "
                                   "le impostazioni grafiche compatibili.",
    "status.imported": "Importate {count} tabelle dati.", "status.info_sheets": "{count} fogli Info.",
    "status.unsupported": "Fogli non supportati: {names}",
    "prompt.unsaved_title": "Dati non salvati", "prompt.save_changes": 'Salvare le modifiche a "{name}"?',
    "prompt.project_filetype": "Progetto Trama", "prompt.data_files": "Dati e progetti",
    "prompt.legacy_files": "Progetti in formato precedente", "prompt.all_files": "Tutti i file",
    "error.alab_name": "Scegli un nome di progetto Trama che termini con .alab.",
    "error.info_missing": "Costante Info mancante o ambigua per «{sheet}»: {fields}.",
    "error.info_formula": "Impossibile salvare il progetto. Controlla le formule in «{sheet}» e i valori dei campi Info indicati: {fields}.",
    "error.open_elsewhere": "Il progetto è aperto in un'altra scheda. Scegli un altro nome di file.",
    "pdf.title": "Esporta più fogli in PDF",
    "pdf.sheets": "Grafici e layout (selezionane uno o più)",
    "pdf.up": "Sposta su", "pdf.down": "Sposta giù", "pdf.pages": "Pagine",
    "pdf.graph": "Grafico", "pdf.layout": "Layout", "pdf.width": "Larghezza (mm)",
    "pdf.transparent": "Sfondo trasparente",
    "pdf.width_hint": "Lascia vuoto per le dimensioni originali; una larghezza mantiene le proporzioni di ogni pagina.",
    "pdf.invalid_width": "La larghezza deve essere un numero in millimetri.",
    "pdf.select": "Seleziona almeno un grafico o un layout.",
    "pdf.one_page": "1 pagina", "pdf.many_pages": "{count} pagine",
    "pdf.order": "{pages}, in questo ordine:\n{order}",
    "pdf.vector": "Grafici e pannelli dei layout nativi conservano testo ed elementi vettoriali.",
    "pdf.images": "Fogli con immagini incorporate: {names}.",
    "layout.export_current_emf": "Esporta EMF corrente…",
    "layout.export_original_emf": "File → Esporta permette di salvare l’EMF originale.",
    "layout.create": "Componi layout", "layout.edit": "Modifica layout",
    "layout.name": "Nome", "layout.page": "Pagina", "layout.paper": "Formato", "layout.columns": "Colonne",
    "layout.background": "Sfondo", "layout.choose": "Scegli…",
    "layout.imported_editable": "Modificabile",
    "graph.imported_editable_title": "{title} · Modificabile",
    "graph.imported_replicate_intervals": "Le barre d’errore si aggiornano quando modifichi le repliche.",
    "layout.imported_positioned_data": "I pannelli mantengono le posizioni salvate e si aggiornano dai fogli collegati.",
    "layout.available": "Grafici disponibili", "layout.panels": "Ordine dei pannelli",
    "layout.add": "Aggiungi →", "layout.remove": "Rimuovi", "layout.up": "Sposta su", "layout.down": "Sposta giù",
    "layout.panel_limit": "Un layout contiene fino a 12 pannelli.",
    "layout.select": "Aggiungi almeno un grafico al layout.",
    "layout.panel_size": "Dimensione pannelli",
    "layout.panel_size.original": "Adatta ogni grafico",
    "layout.panel_size.width": "Stessa larghezza",
    "layout.panel_size.height": "Stessa altezza",
    "layout.panel_size.both": "Stessa larghezza e altezza",
    "layout.panel_size.tip": "Uniforma le dimensioni dei pannelli in questo layout. Con larghezza e altezza comuni ogni grafico viene ridisegnato nella stessa area.",
    "layout.axis_alignment": "Assi dei grafici",
    "layout.axis_alignment.none": "Mantieni le posizioni",
    "layout.axis_alignment.x": "Allinea gli assi X per riga",
    "layout.axis_alignment.y": "Allinea gli assi Y per colonna",
    "layout.axis_alignment.both": "Allinea gli assi X e Y",
    "layout.axis_alignment.tip": "Allinea i bordi inferiore e sinistro dei pannelli con un solo grafico. I pannelli con più grafici indipendenti o con proporzioni fisse mantengono le loro posizioni.",
    "layout.undo_unavailable": "Il layout è cambiato dopo la modifica registrata.",
    "layout.paper.Automatic": "Automatico", "layout.paper.A4 portrait": "A4 verticale",
    "layout.paper.A4 landscape": "A4 orizzontale", "layout.paper.Letter portrait": "Letter verticale",
    "layout.paper.Letter landscape": "Letter orizzontale",
    "layout.legend.section": "Legenda del layout",
    "layout.legend.enable": "Usa una legenda comune per i pannelli del layout",
    "layout.legend.placement": "Posizione",
    "layout.legend.placement.top": "Sopra i pannelli",
    "layout.legend.placement.bottom": "Sotto i pannelli",
    "layout.legend.orientation": "Orientamento",
    "layout.legend.orientation.horizontal": "Orizzontale",
    "layout.legend.orientation.vertical": "Verticale",
    "layout.legend.columns": "Colonne",
    "layout.legend.entries": "Voci della legenda",
    "layout.legend.col.label": "Etichetta",
    "layout.legend.col.sources": "Sorgenti",
    "layout.legend.col.status": "Stato",
    "layout.legend.up": "Sposta su",
    "layout.legend.down": "Sposta giù",
    "layout.legend.rename": "Rinomina…",
    "layout.legend.rename_prompt": "Etichetta della voce di legenda",
    "layout.legend.remove": "Rimuovi",
    "layout.legend.merge": "Unisci equivalenti",
    "layout.legend.split": "Separa",
    "layout.legend.reset": "Ripristina dai pannelli",
    "layout.legend.preview": "Anteprima legenda",
    "layout.legend.merge_select": "Seleziona due o più voci da unire.",
    "layout.legend.merge_diff": "Impossibile unire voci con aspetto diverso ({diffs}). È possibile unire solo simboli e colori equivalenti.",
    "layout.legend.diff_color": "colore",
    "layout.legend.diff_symbol": "simbolo",
    "layout.legend.diff_line": "stile linea",
    "layout.legend.diff_kind": "tipo di serie",
    "layout.legend.diff_size": "dimensione",
    "layout.legend.conflict": "Membri diversi ({diffs})",
    "layout.legend.status_ok": "Attiva",
    "layout.legend.status_missing_panel": "Grafico rimosso dal layout (riferimento riparabile)",
    "layout.legend.status_missing_series": "Serie assente nel grafico sorgente (riferimento riparabile)",
    "layout.legend.status_uncalculated": "Grafico sorgente non calcolato",
    "layout.legend.status_partial": "Parziale ({count} non risolte)",
    "layout.legend.empty_entries": "Aggiungi o ripristina almeno una voce di legenda, oppure disattiva la legenda comune.",
    "layout.legend.space_width": "La legenda comune supera la larghezza della pagina. Riduci le colonne della legenda, accorcia le etichette o scegli un formato più ampio.",
    "layout.legend.space_height": "Lo spazio verticale sul formato scelto non è sufficiente per i pannelli e la legenda comune.",
    "layout.legend.space_tables": "La legenda comune si sovrapporrebbe a una tabella collegata in questo layout.",
    "layout.legend.version_error": "La legenda comune del layout richiede la versione del formato progetto 31 o successiva.",
    "pdf.stale": "Fogli non calcolati, esclusi dalla lista (aprili o ricalcolali prima): {names}.",
    "pdf.imported": "I grafici e layout importati conservano la propria esportazione originale: {names}.",
    "pdf.empty": "Il progetto non contiene grafici o layout nativi già calcolati.",
    "pdf.wait": "Attendi la fine del calcolo in corso.",
    "pdf.exported": "PDF esportato in {name} ({pages}).",
    "language.title": "Lingua / Language",
    "language.note": "La lingua si applica al prossimo avvio di Trama.",
    "language.ok": "OK", "language.cancel": "Annulla",
    "language.saved": "Lingua salvata. Si applica al prossimo avvio.",
    "language.unchanged": "Lingua invariata.",
    "language.error": "Impossibile salvare la preferenza della lingua: {error}",
    "analysis.logistic.tab": "Diagnostica e profili",
    "analysis.logistic.diagnostics": "Diagnostica logistica",
    "analysis.logistic.cutoff": "Soglia logistica",
    "analysis.logistic.profiles": "Profili logistici",
    "analysis.logistic.confidence": "Confidenza logistica (%)",
    "analysis.logistic.hint": "Fino a 12 profili. Le previsioni usano il modello stimato e i suoi livelli di riferimento.",
    "analysis.pca.tab": "Grafico",
    "analysis.pca.display": "Vista del grafico",
    "analysis.pca.horizontal": "Componente orizzontale",
    "analysis.pca.vertical": "Componente verticale",
    "analysis.pca.label": "Colonna etichette",
    "analysis.pca.show": "Mostra etichette di riga",
    "analysis.pca.color_groups": "Colora gruppi per",
    "pca.overlays.tab": "Contorni",
    "pca.overlays.kind": "Contorno",
    "pca.overlays.grouping": "Raggruppamento dei contorni",
    "pca.overlays.level": "Confidenza o copertura (%)",
    "pca.overlays.none": "Nessuno",
    "pca.overlays.mean": "Regione di confidenza della media",
    "pca.overlays.data": "Ellisse dei dati",
    "pca.overlays.hull": "Inviluppo convesso",
    "pca.overlays.all": "Tutti i punti del grafico",
    "pca.overlays.by_points": "Per gruppo di punti",
    "pca.graph.error.groups": "Scegli una colonna con al massimo {count} gruppi di colore.",
    "pca.graph.error.column": "Scegli una colonna di questa tabella per raggruppare i colori.",
    "pca.reports.tab": "Risultati",
    "pca.reports.input": "Mostra i dati trasformati",
    "pca.reports.variables": "Contributi delle variabili",
    "pca.reports.correlations": "Correlazioni variabili–componenti",
    "pca.reports.cases": "Contributi delle osservazioni",
    "pca.reports.matrix": "Mostra la matrice delle variabili",
    "pca.select.selection": "Selezione",
    "pca.select.retained": "Componenti trattenute",
    "pca.select.threshold": "Soglia degli autovalori",
    "pca.select.cumulative": "Varianza cumulata (%)",
    "pca.select.simulations": "Simulazioni parallele",
    "pca.select.seed": "Seme parallelo",
    "pca.select.percentile": "Percentile parallelo (%)",
    "pca.select.save": "Salva le simulazioni parallele",
    "pca.select.choice.all": "Tutte",
    "pca.select.choice.fixed": "Numero fisso",
    "pca.select.choice.threshold": "Soglia degli autovalori",
    "pca.select.choice.cumulative": "Varianza cumulata",
    "pca.select.choice.parallel": "Analisi parallela",
    "analysis.pca.regression.tab": "Regressione",
    "analysis.pca.regression.enable": "Regressione sulle componenti principali",
    "analysis.pca.regression.response": "Risposta PCR",
    "analysis.pca.regression.confidence": "Confidenza PCR (%)",
    "analysis.pca.regression.plot": "Grafico PCR",
    "analysis.pca.regression.plot.keep": "Mantieni grafico PCA",
    "analysis.pca.regression.plot.observed": "Osservati rispetto agli stimati",
    "analysis.pca.regression.plot.residuals": "Residui rispetto agli stimati",
    "pca.regression.error.confidence": "Confidenza PCR (%) deve essere maggiore di 0 e minore di 100.",
    "pca.regression.error.choose": "Scegli una colonna per Risposta PCR.",
    "pca.regression.error.missing": 'La colonna "{name}" non è nella tabella.',
    "pca.regression.error.predictor": "Risposta PCR deve essere una colonna diversa dalle variabili della PCA.",
    "pca.regression.error.plot": "Scegli un Grafico PCR.",
    "pca.regression.error.switch": "Regressione sulle componenti principali deve essere attiva o disattiva.",
    "pca.regression.error.components": "Selezione: nessuna componente trattenuta, quindi non c'è nulla su cui regredire.",
    "pca.regression.error.value": ('La colonna "{name}" ha un valore non numerico o infinito alla riga {row}. '
                                   "Le celle vuote sono ammesse; testo e infinito no."),
    "pca.regression.error.rows": ("Risposta PCR richiede più di {columns} righe con una risposta per "
                                  "{components} componente/i; ne risultano {rows}."),
    "pca.regression.error.rank": ("Sulle righe con una risposta si perde rango: i {components} punteggi trattenuti "
                                  "e l'intercetta non sono indipendenti."),
    "pca.regression.error.range": "I valori sono fuori dall'intervallo numerico supportato da questa regressione.",
    "pca.regression.error.number": "{name} deve essere un numero.",
    "pca.regression.error.finite": "{name} deve essere finito.",
    "parts.style.title": "Stili dei segmenti",
    "parts.style.edit_button": "Modifica segmenti…",
    "parts.style.row_hint": "Colore, distanza e visibilità seguono il numero di riga.",
    "parts.style.note": ("Gli stili seguono il numero di riga del foglio. Inserire o eliminare righe cambia "
                         "la categoria associata allo stile. Due righe con la stessa etichetta non condividono lo stile."),
    "parts.style.color": "Colore",
    "parts.style.pick": "Scegli…",
    "parts.style.explode": "Distacco",
    "parts.style.visible": "Visibile",
    "parts.style.restore": "Ripristina predefinito",
    "parts.style.explode_hint": "Il distacco è una frazione del raggio, da 0 a 0.35.",
    "parts.style.error_title": "Controlla il segmento",
    "xy.error.x_distance_real": "Le distanze d’errore X devono essere numeri reali.",
    "xy.error.x_distance_existing": "Scegli una colonna d’errore X esistente.",
    "xy.error.x_distance_distinct": "Scegli una colonna d’errore X distinta da X e dalle serie Y.",
    "xy.error.x_distance_invalid": "Inserisci una distanza d’errore X finita e non negativa, con estremi finiti (riga {row}).",
    "xy_error.group.x": "Errori X",
    "xy_error.group.y": "Errori Y",
    "xy_error.group.appearance": "Aspetto degli errori",
    "xy_error.field.x": "X",
    "xy_error.field.y": "Y",
    "xy_error.field.group": "Gruppo",
    "xy_error.field.x_distance": "Distanza X simmetrica",
    "xy_error.field.x_lower": "Errore X inferiore",
    "xy_error.field.x_upper": "Errore X superiore",
    "xy_error.field.x_values": "Valori errore X",
    "xy_error.field.x_direction": "Direzione errore X",
    "xy_error.field.y_lower": "Errore Y inferiore",
    "xy_error.field.y_upper": "Errore Y superiore",
    "xy_error.field.y_values": "Valori errore Y",
    "xy_error.field.y_direction": "Direzione errore Y",
    "xy_error.field.cap_size": "Dimensione cappucci (pt)",
    "xy_error.field.width": "Spessore errori (pt)",
    "xy_error.field.color": "Colore errori",
    "xy_error.field.line_style": "Stile linea errori",
    "xy_error.choice.distances": "Distanze",
    "xy_error.choice.endpoints": "Estremi",
    "xy_error.choice.both": "Entrambe",
    "xy_error.choice.negative": "Solo negativa",
    "xy_error.choice.positive": "Solo positiva",
}

# Format Graph and Inspector. Choice labels are display text only: the dialogs keep and store the
# canonical values (linear/log, upper right, marker names, Left/Right, ...).
_GRAPH_EN = {
    "graph.format.title": "Format Graph", "graph.format.appearance": "Appearance", "graph.format.axes": "Axes",
    "annotation.title": "Graph annotations", "annotation.button": "Annotations…",
    "annotation.add": "Add…", "annotation.edit": "Edit…", "annotation.remove": "Remove",
    "annotation.text": "Text", "annotation.units": "Coordinates", "annotation.align": "Alignment",
    "annotation.position": "Text X, Y", "annotation.target": "Arrow X, Y", "annotation.arrow": "Add an arrow",
    "annotation.arrow_short": "Arrow", "annotation.size": "Text size (pt)", "annotation.color": "Color",
    "annotation.option.axes": "Plot fractions (0–1)", "annotation.option.data": "Data (left Y axis)",
    "annotation.option.left": "Left", "annotation.option.center": "Center", "annotation.option.right": "Right",
    "annotation.invalid_fields": "Enter valid coordinates and text size.",
    "annotation.axis_domain": "Choose coordinates within the domain of the current axis scales.",
    "annotation.native": "Select a calculated native graph to add annotations.",
    "annotation.applied": "Graph annotations applied.",
    "annotation.error.text": "Enter annotation text between 1 and 500 characters.",
    "annotation.error.coordinates": "Enter finite X and Y coordinates.",
    "annotation.error.fractions": "Plot fractions must be between 0 and 1.",
    "annotation.error.size": "Enter a text size between 4 and 72 points.",
    "annotation.error.color": "Enter a valid text color.",
    "shape.title": "Graph shapes", "shape.button": "Graph shapes…",
    "shape.add": "Add…", "shape.edit": "Edit…", "shape.duplicate": "Duplicate",
    "shape.remove": "Remove", "shape.clear": "Clear all", "shape.up": "Up", "shape.down": "Down",
    "shape.preview": "Preview", "shape.kind": "Shape", "shape.units": "Coordinates",
    "shape.point1": "First point (X1, Y1)", "shape.point2": "Second point (X2, Y2)", "shape.points": "Points",
    "shape.stroke": "Stroke color", "shape.width": "Line width (pt)", "shape.line_style": "Line style",
    "shape.fill": "Fill color", "shape.no_fill": "No fill", "shape.alpha": "Opacity (0–1)", "shape.layer": "Layer",
    "shape.fill_hint": "Leave fill blank for a transparent interior. Line shapes do not use fill.",
    "shape.axis_hint": "Data coordinates use the primary X and left Y axes.",
    "shape.option.line": "Line", "shape.option.rectangle": "Rectangle", "shape.option.ellipse": "Ellipse",
    "shape.option.axes": "Plot fractions (0–1)", "shape.option.data": "Data (left Y axis)",
    "shape.option.below": "Below data", "shape.option.above": "Above data",
    "shape.option.solid": "Solid", "shape.option.dashed": "Dashed", "shape.option.dotted": "Dotted",
    "shape.option.dash-dot": "Dash-dot",
    "shape.native": "Select a calculated native graph to edit shapes.",
    "shape.applied": "Graph shapes applied.",
    "shape.domain_warning": "Some data shapes are outside the current axis domain and were skipped.",
    "shape.error.limit": "A graph supports up to 100 shapes.",
    "shape.error.coordinates": "Enter finite X and Y coordinates.",
    "shape.error.fractions": "Plot fractions must be between 0 and 1.",
    "shape.error.line_zero": "Line endpoints must be distinct.",
    "shape.error.box_zero": "Shape width and height must be positive.",
    "shape.error.stroke": "Enter a valid stroke color.",
    "shape.error.fill": "Enter a valid fill color or leave it blank.",
    "shape.error.width": "Enter a line width between 0.1 and 12 points.",
    "shape.error.alpha": "Enter an opacity between 0 and 1.",
    "shape.error.line_style": "Choose a valid line style.",
    "shape.error.layer": "Choose a valid shape layer.",
    "shape.error.kind": "Choose a valid shape type.",
    "shape.error.units": "Choose valid shape coordinates.",
    "shape.error.axis_domain": "Choose coordinates within the domain of the current axis scales.",
    "graph.format.series": "Series", "graph.format.references": "Reference Lines",
    "graph.format.apply": "Apply", "graph.format.cancel": "Cancel", "graph.format.reset": "Reset to Defaults",
    "graph.format.error_title": "Check graph style",
    "graph.field.title": "Graph title", "graph.field.xlabel": "X axis title", "graph.field.ylabel": "Y axis title",
    "graph.field.font_family": "Font family", "graph.field.legend_position": "Legend position",
    "graph.field.frame": "Frame", "graph.field.major_grid": "Major grid lines",
    "graph.field.minor_grid": "Minor grid lines", "graph.field.font_sizes": "Font sizes in points",
    "graph.field.font_title": "Title", "graph.field.font_labels": "Axis titles",
    "graph.field.font_ticks": "Tick labels", "graph.field.font_legend": "Legend",
    "graph.field.font_hint": "Leave blank to use the analysis default.",
    "graph.field.accent": "Legacy first-series color", "graph.field.pick": "Pick…",
    "graph.axis.block": "{axis} axis", "graph.axis.scale": "Scale", "graph.axis.min": "Minimum",
    "graph.axis.max": "Maximum", "graph.axis.step": "Major interval", "graph.axis.start": "Major tick origin",
    "graph.axis.minor": "Minor divisions", "graph.axis.decimals": "Decimal places",
    "graph.axis.categorical": "Categorical labels",
    "graph.axis.hint": ("Leave both limits blank for auto range. Leave tick settings blank for auto ticks.\n"
                        "Enter 0 to hide minor ticks, or choose from 2 to 10 on linear axes."),
    "graph.axis.right": "Right axis", "graph.axis.right_title": "Title",
    "graph.axis.right_show_title": "Show title",
    "graph.axis.right_unused_left": "Show unused left axis",
    "graph.series.element": "Plot element", "graph.series.label": "Legend label", "graph.series.color": "Color",
    "graph.series.line_style": "Line pattern", "graph.series.width": "Line width (pt)",
    "graph.series.marker": "Symbol", "graph.series.marker_size": "Symbol size (pt)",
    "graph.series.marker_color": "Symbol color", "graph.series.draw_style": "Draw style",
    "graph.series.side": "Axis",
    # Mixed XY series: Step and Bars (analisi/xy_series.py). Recipes keep the English values.
    "graph.series.visible": "Show series", "graph.series.bar_width": "Bar cluster width",
    "graph.series.bar_width_hint": "X units; blank is Auto",
    "graph.series.sources_group": "Series and sources",
    "graph.series.col_name": "Series",
    "graph.series.col_sheet": "Sheet",
    "graph.series.col_x": "X",
    "graph.series.col_y": "Y",
    "graph.series.col_visible": "Visible",
    "graph.series.col_order": "Order",
    "graph.series.add": "Add…",
    "graph.series.replace": "Replace…",
    "graph.series.remove": "Remove",
    "graph.series.move_up": "Up",
    "graph.series.move_down": "Down",
    "graph.series.add_title": "Add XY Series",
    "graph.series.replace_title": "Replace Series Source",
    "graph.series.source_sheet": "Source sheet",
    "graph.series.source_x": "X column",
    "graph.series.source_y": "Y column",
    "graph.series.source_missing": "Missing",
    "graph.series.source_incompatible": "Incompatible",
    "graph.series.sources_hint": ("Order sets legend and bar cluster order. "
                                  "Unchecked series remain saved without drawing."),
    "graph.series.need_one": "Keep at least one series on the graph.",
    "graph.series.bad_source": "Choose a sheet with distinct numeric X and Y columns.",
    "graph.series.warnings_banner": ("Unresolved series sources remain saved; repair them with Replace…: "
                                     "{details}"),
    "graph.series.hint": "Choose a plot element. Blank fields keep their original settings.",
    "graph.series.inactive_hint": ("Choose a plot element. Blank fields keep their original settings. "
                                   "Disabled fields stay saved for the other draw styles."),
    "graph.series.none": "This graph has no individual plot elements to format.",
    "graph.kind.line": "Line", "graph.kind.errorbar": "Error bars", "graph.kind.scatter": "Scatter",
    "graph.kind.bar": "Bar",
    "graph.references.hint": ("Add up to 12 reference lines, one per row.\n"
                              "Use X or Y, followed by a comma and a value. Add an optional label.\n"
                              "Example  Y, 2.5, Response threshold"),
    "graph.references.error": "Enter each reference line as X or Y, a number, and an optional label.",
    # Inspector.
    "graph.inspector.title": "Inspector", "graph.inspector.apply": "Apply", "graph.inspector.cancel": "Cancel",
    "graph.inspector.review": "Saved graph settings need review. {warning}",
    "graph.inspector.data": "Data", "graph.inspector.axes": "Axes", "graph.inspector.page": "Page",
    "graph.inspector.reset_section": "Reset section", "graph.inspector.element": "Element",
    "graph.inspector.xy_hint": ("Use Format Graph to change the draw style, axis side, "
                                "Y scale and right-axis settings."),
    "graph.inspector.xy_inactive": ("Use Format Graph to change the draw style, axis side, Y scale and right-axis "
                                    "settings. Disabled fields stay saved for the other draw styles."),
    "graph.inspector.label": "Label", "graph.inspector.color": "Color", "graph.inspector.line_style": "Line",
    "graph.inspector.width": "Width (pt)", "graph.inspector.marker": "Symbol",
    "graph.inspector.marker_size": "Size (pt)", "graph.inspector.marker_color": "Symbol color",
    "graph.inspector.show": "Show", "graph.inspector.show_kind.box": "Show box",
    "graph.inspector.show_kind.violin": "Show violin", "graph.inspector.show_kind.pair": "Show pair",
    "graph.inspector.show_kind.trajectory": "Show trajectory",
    "graph.inspector.show_kind.trajectory-mean": "Show trajectory-mean",
    "graph.inspector.blank_hint": "Blank fields keep the analysis default.",
    "graph.inspector.scale": "{axis} scale", "graph.inspector.range": "{axis} range",
    "graph.inspector.automatic": "Blank means automatic.", "graph.inspector.categorical": "Categorical labels.",
    "graph.inspector.legend": "Legend", "graph.inspector.fix_fields": "Fix the highlighted fields, or press Cancel.",
    "graph.inspector.applied": "Applied.",
    "graph.inspector.enter_number": "Enter a number.",
    "graph.inspector.enter_minimum": "Enter a number for the minimum.",
    "graph.inspector.enter_maximum": "Enter a number for the maximum.",
    "graph.inspector.enter_size": "Enter a size between 0.1 and 72 points.",
    "graph.inspector.both_limits": "Enter both limits, or leave both blank for an automatic range.",
    "graph.guides.button": "Additional ticks and grids…",
    "graph.bands.button": "Shaded ranges…",
    "graph.guides.summary_count": "{count} configured",
    "graph.guides.summary_none": "None",
    "axis_guides.guides.title": "Additional ticks and grids",
    "axis_guides.bands.title": "Shaded ranges",
    "axis_guides.guide.add_title": "Add guide",
    "axis_guides.guide.edit_title": "Edit guide",
    "axis_guides.band.add_title": "Add shaded range",
    "axis_guides.band.edit_title": "Edit shaded range",
    "axis_guides.col.axis": "Axis",
    "axis_guides.col.value": "Value",
    "axis_guides.col.tick": "Tick",
    "axis_guides.col.line": "Line",
    "axis_guides.col.label": "Label",
    "axis_guides.col.side": "Side",
    "axis_guides.col.visible": "Visible",
    "axis_guides.col.lower": "Lower",
    "axis_guides.col.upper": "Upper",
    "axis_guides.col.color": "Color",
    "axis_guides.col.alpha": "Opacity",
    "axis_guides.col.hatch": "Pattern",
    "axis_guides.field.axis": "Axis",
    "axis_guides.field.value": "Coordinate",
    "axis_guides.field.tick": "Show tick mark and label",
    "axis_guides.field.line": "Show reference line",
    "axis_guides.field.visible": "Visible",
    "axis_guides.field.label": "Label (optional, literal)",
    "axis_guides.field.color": "Color",
    "axis_guides.field.width": "Width (pt)",
    "axis_guides.field.style": "Line style",
    "axis_guides.field.side": "Tick / label side",
    "axis_guides.field.label_color": "Label color (blank = line color)",
    "axis_guides.field.font_size": "Font size (pt, blank = 9)",
    "axis_guides.field.lower": "Lower bound",
    "axis_guides.field.upper": "Upper bound",
    "axis_guides.field.alpha": "Opacity (0–1)",
    "axis_guides.field.hatch": "Hatch pattern",
    "axis_guides.axis.x": "X",
    "axis_guides.axis.y": "Y",
    "axis_guides.side.primary": "Primary",
    "axis_guides.side.opposite": "Opposite",
    "axis_guides.style.solid": "Solid (-)",
    "axis_guides.style.dashed": "Dashed (--)",
    "axis_guides.style.dotted": "Dotted (:)",
    "axis_guides.style.dash_dot": "Dash-dot (-.)",
    "axis_guides.hatch.none": "Solid (no pattern)",
    "axis_guides.hatch.slash": "Diagonal (/)",
    "axis_guides.hatch.backslash": "Backslash (\\)",
    "axis_guides.hatch.pipe": "Vertical (|)",
    "axis_guides.hatch.dash": "Horizontal (-)",
    "axis_guides.hatch.plus": "Grid (+)",
    "axis_guides.hatch.cross": "Crosshatch (x)",
    "axis_guides.hatch.dot": "Dots (.)",
    "axis_guides.hatch.circle": "Circles (o)",
    "axis_guides.btn.add": "Add…",
    "axis_guides.btn.edit": "Edit…",
    "axis_guides.btn.duplicate": "Duplicate",
    "axis_guides.btn.remove": "Remove",
    "axis_guides.btn.preview": "Preview",
    "axis_guides.btn.apply": "Apply",
    "axis_guides.btn.cancel": "Cancel",
    "axis_guides.btn.ok": "OK",
    "axis_guides.note.unsupported_both": ("Neither axis on this view supports numeric guides or bands "
                                          "(categorical, probability, or non-native view)."),
    "axis_guides.note.unsupported_one": ("The {axis} axis does not support numeric guides or bands; "
                                         "only the {other} axis can be used."),
    "axis_guides.note.decimal_hint": "Labels are literal text; commas inside labels are preserved.",
    "axis_guides.preview.accessible_name": "Graph preview with reference lines and ranges",
    "axis_guides.preview.hint": ("Drag a line or a range along its axis; drag a handle to move one bound. "
                                  "Arrow keys move the selection by one logical pixel (Shift: ten). Esc cancels the drag."),
    "axis_guides.preview.status_hint": "Drag a line or range; arrow keys move it; Esc cancels.",
    "axis_guides.preview.field_hint": "Use a dot or a comma for decimals; values keep full precision.",
    "axis_guides.preview.hidden": "Hidden item: not drawn in the preview. Edit its values with the numeric fields.",
    "axis_guides.preview.unavailable": "Preview unavailable for this graph.",
    "axis_guides.preview.limit_breaks": ("Broken axes: the preview is a schematic without the breaks; "
                                         "positions follow the full data axis."),
    "axis_guides.preview.limit_secondary": "The right Y axis is shown; guides and ranges apply to the primary axis.",
    "axis_guides.preview.limit_sampled": "Simplified preview: {count} long series are sampled.",
    "axis_guides.preview.limit_partial": "Simplified preview: some drawing elements are not reproduced.",
    "axis_guides.preview.limit_scale": ("Preview limits: scale {scale} is shown approximately; "
                                        "direct dragging is disabled on that axis."),
    "axis_guides.preview.selected_guide": "{axis} guide, value {value}",
    "axis_guides.preview.selected_band": "{axis} range, from {lower} to {upper}",
    "axis_guides.yes": "Yes",
    "axis_guides.no": "No",
    "axis_guides.error.guide_record": "Invalid axis guide record.",
    "axis_guides.error.guide_required": "Each axis guide requires an ID, axis, and value.",
    "axis_guides.error.guide_uuid": "Each axis guide requires a canonical lowercase UUID.",
    "axis_guides.error.guide_axis": "Axis guide axis must be X or Y.",
    "axis_guides.error.guide_value": "Axis guide coordinate must be a finite number.",
    "axis_guides.error.guide_tick": "Axis guide tick setting must be true or false.",
    "axis_guides.error.guide_line": "Axis guide line setting must be true or false.",
    "axis_guides.error.guide_visible": "Axis guide visibility must be true or false.",
    "axis_guides.error.guide_visible_part": "A visible axis guide must show a tick, a line, or both.",
    "axis_guides.error.guide_label": "Axis guide label must be a single line of up to 160 characters.",
    "axis_guides.error.guide_color": "Enter a valid axis guide color, for example #657486.",
    "axis_guides.error.guide_width": "Axis guide width must be between 0.2 and 8 points.",
    "axis_guides.error.guide_style": "Choose -, --, :, or -. for the axis guide line style.",
    "axis_guides.error.guide_label_color": "Enter a valid axis guide label color.",
    "axis_guides.error.guide_font_size": "Axis guide font size must be between 4 and 72 points.",
    "axis_guides.error.guide_side": "Axis guide side must be primary or opposite.",
    "axis_guides.error.guides_list": "Invalid axis guides.",
    "axis_guides.error.guides_total": "Add up to {count} axis guides per graph.",
    "axis_guides.error.guide_dup": "Duplicate axis guide ID {id}.",
    "axis_guides.error.guides_axis_limit": "Add up to {count} axis guides on the {axis} axis.",
    "axis_guides.error.tick_collision": "Two visible custom ticks cannot share the same coordinate on an axis.",
    "axis_guides.error.band_record": "Invalid axis band record.",
    "axis_guides.error.band_required": "Each axis band requires an ID, axis, lower and upper bounds, and a color.",
    "axis_guides.error.band_uuid": "Each axis band requires a canonical lowercase UUID.",
    "axis_guides.error.band_axis": "Axis band axis must be X or Y.",
    "axis_guides.error.band_bounds": "Axis band limits must be finite numbers.",
    "axis_guides.error.band_order": "Axis band lower limit must be smaller than the upper limit with a finite span.",
    "axis_guides.error.band_color": "Enter a valid axis band color.",
    "axis_guides.error.band_alpha": "Axis band opacity must be between 0 and 1.",
    "axis_guides.error.band_hatch": "Choose a valid axis band hatch pattern.",
    "axis_guides.error.band_visible": "Axis band visibility must be true or false.",
    "axis_guides.error.bands_list": "Invalid axis bands.",
    "axis_guides.error.bands_limit": "Add up to {count} axis bands per graph.",
    "axis_guides.error.band_dup": "Duplicate axis band ID {id}.",
    "axis_guides.error.non_native": "Axis guides and bands are only supported on native numeric plots.",
    "axis_guides.error.scale_unsupported": "The {axis} axis scale does not support axis guides or bands.",
    "axis_guides.error.categorical": "The {axis} axis is categorical and does not support numeric guides or bands.",
    "axis_guides.error.log_guide": "Visible guides on a logarithmic axis must be strictly positive.",
    "axis_guides.error.log_band": "Visible bands on a logarithmic axis must have strictly positive bounds.",
    "axis_guides.error.busy": "Wait for the current calculation to finish.",
    "grouped_bar.command": "Format individual bar…",
    "grouped_bar.title": "Format individual bar",
    "grouped_bar.choice": "Row {row} · {category} · {series}",
    "grouped_bar.bar": "Bar",
    "grouped_bar.inherit": "As series",
    "grouped_bar.fill": "Fill",
    "grouped_bar.border": "Border",
    "grouped_bar.transparent": "Transparent",
    "grouped_bar.transparent_fill": "Transparent fill",
    "grouped_bar.transparent_border": "Transparent border",
    "grouped_bar.width": "Border width (pt)",
    "grouped_bar.pattern": "Fill pattern",
    "grouped_bar.pattern.dense_dots": "Dense dots",
    "grouped_bar.pattern.checker": "Checkerboard",
    "grouped_bar.pattern.back_diagonal": "Descending diagonal",
    "grouped_bar.pattern.bands_down": "Descending bands",
    "grouped_bar.pattern.bands_up": "Ascending bands",
    "grouped_bar.pattern.bands_vertical": "Vertical bands",
    "grouped_bar.pattern.bands_horizontal": "Horizontal bands",
    "grouped_bar.pattern.blocks": "Square blocks",
    "grouped_bar.pattern.weave": "Diamond lattice",
    "grouped_bar.pattern.brick": "Brickwork",
    "grouped_bar.pattern.dark_brick": "Dark brickwork",
    "grouped_bar.pattern.flecks": "Flecks",
    "grouped_bar.pattern.sprigs": "Sprigs",
    "grouped_bar.pattern_toggle": "Turn the fill pattern on or off",
    "grouped_bar.settings": "Graph settings",
    "grouped_bar.datasets": "Data sets on graph", "grouped_bar.dataset": "Data set",
    "grouped_bar.previous": "Previous data set",
    "grouped_bar.next": "Next data set",
    "grouped_bar.style": "Style",
    "grouped_bar.symbols": "Symbols",
    "grouped_bar.errors": "Error bars",
    "grouped_bar.show_legend": "Show in legend",
    "grouped_bar.revert_legend": "Revert legend to column title",
    "grouped_bar.lines": "Lines",
    "grouped_bar.options": "Additional options",
    "grouped_bar.bars": "Bars and boxes",
    "grouped_bar.help": "Help", "grouped_bar.ok": "OK",
    "grouped_bar.global": "Global",
    "grouped.scope.scope": "Data sets to format",
    "grouped.scope.quick": "Select",
    "grouped.scope.change_all": "Change all data sets",
    "grouped.scope.select": "Select data sets…",
    "grouped.scope.all": "All",
    "grouped.scope.none": "None",
    "grouped.scope.even": "Even",
    "grouped.scope.odd": "Odd",
    "grouped.scope.first": "First half",
    "grouped.scope.second": "Second half",
    "grouped.scope.selected": "{count} data sets selected",
    "grouped.scope.count": "Selected {count} of {total} data sets",
    "grouped_bar.apply_all": "Copy bar appearance to all bar series",
    "grouped_bar.annotations": "Annotations",
    "grouped_bar.edit_series": "Edit series appearance",
    "grouped_bar.pattern.none": "Solid",
    "grouped_bar.pattern.diagonal": "Diagonal",
    "grouped_bar.pattern.cross": "Crosshatch",
    "grouped_bar.pattern.dots": "Dots",
    "grouped_bar.pattern.horizontal": "Horizontal lines",
    "grouped_bar.pattern.vertical": "Vertical lines",
    "grouped_bar.pattern.grid": "Grid",
    "grouped_bar.pattern_color": "Pattern color",
    "grouped_bar.transparent_pattern_color": "Transparent pattern",
    "grouped_bar.appearance": "Bar appearance",
    "grouped_bar.reset": "Reset bar",
    "grouped_bar.error": "Enter colors as #RRGGBB and a border width between 0 and 72 points.",
    "grouped_bar.limit": "Format up to {count} individual bars per graph. Reset another bar first.",
    "grouped_bar.suspended": "Saved formatting for {count} bars is temporarily unavailable.",
    "legend_editor.button": "Legend formatting…",
    "legend_editor.legend": "Legend {number}",
    "legend_editor.panel.normal": "Normal",
    "legend_editor.panel.lognormal": "Lognormal",
    "legend_editor.dialog_title": "Legend formatting",
    "legend_editor.summary_none": "Analysis default",
    "legend_editor.summary_custom": "Customized",
    "legend_editor.section.general": "Layout and title",
    "legend_editor.section.frame": "Frame and background",
    "legend_editor.section.entries": "Entry order and labels",
    "legend_editor.field.title": "Legend title",
    "legend_editor.field.columns": "Columns (1-8)",
    "legend_editor.field.frame": "Frame",
    "legend_editor.field.facecolor": "Background color",
    "legend_editor.field.edgecolor": "Border color",
    "legend_editor.field.width": "Border width (0-10 pt)",
    "legend_editor.field.alpha": "Frame opacity (0-1)",
    "legend_editor.field.reverse": "Reverse entry order",
    "legend_editor.frame.default": "Analysis default",
    "legend_editor.frame.shown": "Shown",
    "legend_editor.frame.hidden": "Hidden",
    "legend_editor.hint.literal": "Leave fields blank for analysis defaults. Title and entry labels are shown literally (no math formatting).",
    "legend_editor.hint.no_legend": "This graph currently has no legend. Any settings saved here will apply if a legend appears after recalculation.",
    "legend_editor.hint.non_native": "Legend formatting is not available for raster or archived preview figures without native plot artists.",
    "legend_editor.btn.reset": "Reset",
    "legend_editor.btn.preview": "Preview",
    "legend_editor.btn.apply": "Apply",
    "legend_editor.btn.cancel": "Cancel",
    "legend_editor.error.invalid": "Invalid legend formatting options.",
    "legend_editor.error.title": "Enter a legend title of up to 160 characters.",
    "legend_editor.error.columns": "Enter a legend column count from 1 to 8.",
    "legend_editor.error.frame": "Invalid legend frame setting.",
    "legend_editor.error.facecolor": "Enter a valid legend background color, for example #ffffff.",
    "legend_editor.error.edgecolor": "Enter a valid legend border color, for example #445566.",
    "legend_editor.error.width": "Enter a legend border width between 0 and 10 points.",
    "legend_editor.error.alpha": "Enter a legend frame opacity between 0 and 1.",
    "legend_editor.error.reverse": "Invalid legend entry order setting.",
    "legend_editor.error.labels_dict": "Invalid legend entry labels.",
    "legend_editor.error.entry_key": "Invalid legend entry key.",
    "legend_editor.error.entry_label": "Enter a legend entry label of 1 to 160 characters that does not start with an underscore.",
    "legend_editor.error.non_native": "Legend formatting is not supported on raster or archived preview figures without native artists.",
    "legend_editor.error.busy": "Wait for the current calculation to finish.",
    "qq.panels.button": "Q–Q panels…",
    "qq.panels.dialog_title": "Q–Q panels",
    "qq.panels.panel_label": "Panel",
    "qq.panels.panel.normal": "Normal Q–Q (normal)",
    "qq.panels.panel.lognormal": "Lognormal Q–Q (lognormal)",
    "qq.panels.tab.axes": "Axes & title",
    "qq.panels.tab.points": "Points",
    "qq.panels.tab.reference": "Reference line",
    "qq.panels.title": "Title",
    "qq.panels.xlabel": "X label",
    "qq.panels.ylabel": "Y label",
    "qq.panels.xrange": "X range",
    "qq.panels.yrange": "Y range",
    "qq.panels.show_legend": "Show legend",
    "qq.panels.hint": "Leave fields blank for automatic defaults. Labels are shown literally (no math formatting).",
    "qq.panels.points.visible": "Show points",
    "qq.panels.points.marker": "Symbol",
    "qq.panels.points.size": "Size (0.5–36 pt)",
    "qq.panels.points.color": "Color (#RRGGBB)",
    "qq.panels.points.alpha": "Opacity (0–1)",
    "qq.panels.points.hint": "Leave Auto or blank to inherit defaults. Size is the marker diameter in points (area = size²; default area 26).",
    "qq.panels.ref.visible": "Show reference line",
    "qq.panels.ref.color": "Color (#RRGGBB)",
    "qq.panels.ref.width": "Line width (0.1–10 pt)",
    "qq.panels.ref.style": "Line style",
    "qq.panels.ref.alpha": "Opacity (0–1)",
    "qq.panels.ref.hint": "Leave Auto or blank to inherit defaults.",
    "qq.panels.ref.unavailable": "No reference line was produced by this analysis (disabled in options or zero variance). Controls are disabled; any saved preferences are kept.",
    "qq.panels.choose_color": "Choose…",
    "qq.panels.auto": "Auto (default)",
    "qq.panels.preview": "Preview",
    "qq.panels.reset_selected": "Reset selected",
    "qq.panels.apply": "Apply",
    "qq.panels.cancel": "Cancel",
    "qq.panels.error.title": "Check Q–Q panel settings",
    "qq.panels.error.label_length": "Graph labels are limited to 160 characters.",
    "qq.panels.error.both_limits": "Enter both axis limits, or leave both blank for an automatic range.",
    "qq.panels.error.number": "Enter finite numbers for axis options.",
    "qq.panels.error.order": "The axis minimum must be smaller than the maximum and the span must be finite.",
    "qq.panels.error.nonsingular": "These axis limits are too close together to render.",
    "qq.panels.error.size": "Enter a finite point size between 0.5 and 36 points.",
    "qq.panels.error.width": "Enter a finite line width between 0.1 and 10 points.",
    "qq.panels.error.alpha": "Enter a finite opacity between 0 and 1.",
    "qq.panels.error.color": "Enter a valid color, for example #127A78.",
    # Choices: display labels of canonical values.
    "graph.choice.analysis_default": "Analysis default", "graph.choice.default": "Default",
    "graph.choice.linear": "Linear", "graph.choice.log": "Logarithmic",
    "graph.choice.probability": "Probability", "graph.choice.probability_percent": "Probability %",
    "graph.legend.hidden": "hidden", "graph.legend.best": "best", "graph.legend.upper_right": "upper right",
    "graph.legend.upper_left": "upper left", "graph.legend.lower_left": "lower left",
    "graph.legend.lower_right": "lower right", "graph.legend.center_left": "center left",
    "graph.legend.center_right": "center right", "graph.legend.lower_center": "lower center",
    "graph.legend.upper_center": "upper center",
    "graph.frame.open": "open", "graph.frame.box": "box",
    "graph.line.solid": "solid", "graph.line.dashed": "dashed", "graph.line.dotted": "dotted",
    "graph.line.dash_dot": "dash-dot", "graph.line.none": "none",
    "graph.marker.circle": "Circle", "graph.marker.square": "Square", "graph.marker.diamond": "Diamond",
    "graph.marker.triangle_up": "Triangle up", "graph.marker.triangle_down": "Triangle down",
    "graph.marker.plus": "Plus", "graph.marker.cross": "Cross", "graph.marker.star": "Star",
    "graph.marker.none": "No symbol",
    "graph.draw.points": "Points", "graph.draw.line": "Line", "graph.draw.line_points": "Line and points",
    "graph.draw.step": "Step", "graph.draw.bars": "Bars",
    "graph.side.left": "Left", "graph.side.right": "Right",
    # Validation messages of presentation.py, matched by their English text (see translate_message).
    "graph.error.float": "could not convert string to float: {value}",
    "graph.error.int": "invalid literal for int() with base 10: {value}",
    "graph.error.math": "Invalid math notation in graph label {label}.",
    "graph.error.axis_options": "Invalid axis options.",
    "graph.error.finite": "Enter finite numbers for axis options.",
    "graph.error.both_limits": "Enter both axis limits, or leave both blank for an automatic range.",
    "graph.error.limit_order": "The axis minimum must be smaller than the maximum and the span must be finite.",
    "graph.error.limits_close": "These axis limits are too close together to render.",
    "graph.error.minor": "Use 0 to hide minor ticks, or enter 2 to 10 divisions per major interval.",
    "graph.error.decimals": "Enter 0 to 10 decimal places.",
    "graph.error.start": "Enter a major interval to choose its starting value.",
    "graph.error.step_positive": "The major interval must be positive.",
    "graph.error.too_many_ticks": "The major interval places too many ticks or is too small at this range.",
    "graph.error.probability_limits": "Probability limits must be strictly between 0 and {limit}.",
    "graph.error.probability_ticks": "Probability axes use fixed tick positions and labels.",
    "graph.error.log_limits": "Logarithmic axis limits must be strictly positive.",
    "graph.error.log_ticks": "Logarithmic axes use logarithmic tick spacing.",
    "graph.error.series_reference": "Invalid graph series reference.",
    "graph.error.series_setting": "This setting is not available for the selected series.",
    "graph.error.color": "Enter a valid color, for example #2866ae.",
    "graph.error.sizes": "Enter line widths and symbol sizes between 0.1 and 72 points.",
    "graph.error.line_style": "Choose a valid line style.",
    "graph.error.marker": "Choose a valid symbol.",
    "graph.error.series_label": ("Enter a series legend label of up to 160 characters that does not start "
                                 "with an underscore."),
    "graph.error.series_visible": "Invalid series visibility.",
    "graph.error.xy_bars_x_scale": "{column} is drawn as bars, which need a linear X axis.",
    "graph.error.xy_bars_left_scale": "{column} is drawn as bars, which need a linear left Y axis.",
    "graph.error.group_count": "Format up to {count} box or violin groups.",
    "graph.error.group_reference": "Invalid graph group reference.",
    "graph.error.group_setting": "This setting is not available for box and violin groups.",
    "graph.error.group_visibility": "Invalid group visibility.",
    "graph.error.style": "Invalid graph style.",
    "graph.error.label_length": "Graph labels are limited to 160 characters.",
    "graph.error.scale": "Choose a supported axis scale.",
    "graph.error.grid": "Invalid grid setting.",
    "graph.error.frame": "Invalid graph frame.",
    "graph.error.font_family": "Choose a valid font family.",
    "graph.error.font_sizes": "Enter font sizes between 4 and 72 points.",
    "graph.error.legend": "Choose a valid legend position.",
    "graph.error.axis": "Invalid graph axis.",
    "graph.error.series_count": "Format up to 256 individual series.",
    "graph.error.reference_count": "Add up to 12 reference lines per graph.",
    "graph.error.reference": ("Each reference needs an axis, a finite value and an optional label "
                              "up to 160 characters."),
    "graph.error.not_available": "This setting is not available for {series}.",
    "graph.error.numeric_ticks": "The {axis} axis needs numeric ticks for these settings.",
    "graph.error.stacked_log": ("Stacked bars start at zero, so the {axis} axis cannot use a logarithmic "
                                "scale. Choose linear, or change Placement of groups in Graph settings."),
    "graph.error.stacked_probability": ("Stacked bars start at zero, so the {axis} axis cannot use a probability "
                                        "scale. Choose linear, or change Placement of groups in Graph settings."),
    "graph.error.log_data": "A logarithmic axis requires strictly positive data.",
    "graph.error.log_reference": "A reference on a logarithmic axis must be strictly positive.",
    "graph.error.probability_data": "A probability axis accepts data from 0 to {limit}.",
    "graph.error.probability_reference": "A probability reference must be inside the probability range.",
}

_GRAPH_IT = {
    "graph.format.title": "Formato grafico", "graph.format.appearance": "Aspetto", "graph.format.axes": "Assi",
    "annotation.title": "Annotazioni grafico", "annotation.button": "Annotazioni…",
    "annotation.add": "Aggiungi…", "annotation.edit": "Modifica…", "annotation.remove": "Rimuovi",
    "annotation.text": "Testo", "annotation.units": "Coordinate", "annotation.align": "Allineamento",
    "annotation.position": "X, Y del testo", "annotation.target": "X, Y della freccia", "annotation.arrow": "Aggiungi una freccia",
    "annotation.arrow_short": "Freccia", "annotation.size": "Dimensione testo (pt)", "annotation.color": "Colore",
    "annotation.option.axes": "Frazioni del grafico (0–1)", "annotation.option.data": "Dati (asse Y sinistro)",
    "annotation.option.left": "Sinistra", "annotation.option.center": "Centro", "annotation.option.right": "Destra",
    "annotation.invalid_fields": "Inserisci coordinate e dimensione del testo valide.",
    "annotation.axis_domain": "Scegli coordinate nel dominio delle scale correnti degli assi.",
    "annotation.native": "Seleziona un grafico nativo già calcolato per aggiungere annotazioni.",
    "annotation.applied": "Annotazioni applicate.",
    "annotation.error.text": "Inserisci un testo tra 1 e 500 caratteri.",
    "annotation.error.coordinates": "Inserisci coordinate X e Y finite.",
    "annotation.error.fractions": "Le frazioni del grafico devono essere comprese tra 0 e 1.",
    "annotation.error.size": "Inserisci una dimensione del testo tra 4 e 72 punti.",
    "annotation.error.color": "Inserisci un colore di testo valido.",
    "shape.title": "Forme del grafico", "shape.button": "Forme del grafico…",
    "shape.add": "Aggiungi…", "shape.edit": "Modifica…", "shape.duplicate": "Duplica",
    "shape.remove": "Elimina", "shape.clear": "Elimina tutto", "shape.up": "Su", "shape.down": "Giù",
    "shape.preview": "Anteprima", "shape.kind": "Forma", "shape.units": "Coordinate",
    "shape.point1": "Primo punto (X1, Y1)", "shape.point2": "Secondo punto (X2, Y2)", "shape.points": "Punti",
    "shape.stroke": "Colore contorno", "shape.width": "Spessore linea (pt)", "shape.line_style": "Stile linea",
    "shape.fill": "Colore riempimento", "shape.no_fill": "Senza riempimento", "shape.alpha": "Opacità (0–1)",
    "shape.layer": "Livello",
    "shape.fill_hint": "Lascia vuoto il riempimento per un interno trasparente. Le linee non usano riempimento.",
    "shape.axis_hint": "Le coordinate dati usano l'asse X primario e l'asse Y sinistro.",
    "shape.option.line": "Linea", "shape.option.rectangle": "Rettangolo", "shape.option.ellipse": "Ellisse",
    "shape.option.axes": "Frazioni del grafico (0–1)", "shape.option.data": "Dati (asse Y sinistro)",
    "shape.option.below": "Sotto i dati", "shape.option.above": "Sopra i dati",
    "shape.option.solid": "Continua", "shape.option.dashed": "Tratteggiata", "shape.option.dotted": "Punteggiata",
    "shape.option.dash-dot": "Tratto-punto",
    "shape.native": "Seleziona un grafico nativo già calcolato per modificare le forme.",
    "shape.applied": "Forme del grafico applicate.",
    "shape.domain_warning": "Alcune forme in coordinate dati sono fuori dal dominio corrente degli assi e sono state omesse.",
    "shape.error.limit": "Un grafico supporta fino a 100 forme.",
    "shape.error.coordinates": "Inserisci coordinate X e Y finite.",
    "shape.error.fractions": "Le frazioni del grafico devono essere comprese tra 0 e 1.",
    "shape.error.line_zero": "Gli estremi della linea devono essere distinti.",
    "shape.error.box_zero": "Larghezza e altezza della forma devono essere positive.",
    "shape.error.stroke": "Inserisci un colore di contorno valido.",
    "shape.error.fill": "Inserisci un colore di riempimento valido oppure lascia vuoto.",
    "shape.error.width": "Inserisci uno spessore linea tra 0.1 e 12 punti.",
    "shape.error.alpha": "Inserisci un'opacità compresa tra 0 e 1.",
    "shape.error.line_style": "Scegli uno stile di linea valido.",
    "shape.error.layer": "Scegli un livello valido.",
    "shape.error.kind": "Scegli un tipo di forma valido.",
    "shape.error.units": "Scegli coordinate valide per la forma.",
    "shape.error.axis_domain": "Scegli coordinate nel dominio delle scale correnti degli assi.",
    "graph.format.series": "Serie", "graph.format.references": "Linee di riferimento",
    "graph.format.apply": "Applica", "graph.format.cancel": "Annulla",
    "graph.format.reset": "Ripristina predefiniti",
    "graph.format.error_title": "Controlla lo stile del grafico",
    "graph.field.title": "Titolo del grafico", "graph.field.xlabel": "Titolo asse X",
    "graph.field.ylabel": "Titolo asse Y", "graph.field.font_family": "Famiglia di caratteri",
    "graph.field.legend_position": "Posizione della legenda", "graph.field.frame": "Cornice",
    "graph.field.major_grid": "Griglia principale", "graph.field.minor_grid": "Griglia secondaria",
    "graph.field.font_sizes": "Dimensioni dei caratteri in punti",
    "graph.field.font_title": "Titolo", "graph.field.font_labels": "Titoli assi",
    "graph.field.font_ticks": "Etichette tacche", "graph.field.font_legend": "Legenda",
    "graph.field.font_hint": "Lascia vuoto per usare il valore predefinito dell'analisi.",
    "graph.field.accent": "Colore prima serie (versioni precedenti)", "graph.field.pick": "Scegli…",
    "graph.axis.block": "Asse {axis}", "graph.axis.scale": "Scala", "graph.axis.min": "Minimo",
    "graph.axis.max": "Massimo", "graph.axis.step": "Intervallo principale",
    "graph.axis.start": "Origine tacche principali", "graph.axis.minor": "Suddivisioni secondarie",
    "graph.axis.decimals": "Cifre decimali", "graph.axis.categorical": "Etichette categoriali",
    "graph.axis.hint": ("Lascia vuoti entrambi i limiti per l'intervallo automatico e le impostazioni delle "
                        "tacche per le tacche automatiche.\nInserisci 0 per nascondere le tacche secondarie, "
                        "oppure da 2 a 10 sugli assi lineari."),
    "graph.axis.right": "Asse destro", "graph.axis.right_title": "Titolo",
    "graph.axis.right_show_title": "Mostra titolo",
    "graph.axis.right_unused_left": "Mostra asse sinistro senza serie",
    "graph.series.element": "Elemento del grafico", "graph.series.label": "Etichetta in legenda",
    "graph.series.color": "Colore", "graph.series.line_style": "Tratto della linea",
    "graph.series.width": "Spessore linea (pt)", "graph.series.marker": "Simbolo",
    "graph.series.marker_size": "Dimensione simbolo (pt)", "graph.series.marker_color": "Colore simbolo",
    "graph.series.draw_style": "Stile di disegno", "graph.series.side": "Asse",
    "graph.series.visible": "Mostra la serie", "graph.series.bar_width": "Larghezza del gruppo di barre",
    "graph.series.bar_width_hint": "unità di X; vuoto è Automatica",
    "graph.series.sources_group": "Serie e sorgenti",
    "graph.series.col_name": "Serie",
    "graph.series.col_sheet": "Foglio",
    "graph.series.col_x": "X",
    "graph.series.col_y": "Y",
    "graph.series.col_visible": "Visibile",
    "graph.series.col_order": "Ordine",
    "graph.series.add": "Aggiungi…",
    "graph.series.replace": "Sostituisci…",
    "graph.series.remove": "Rimuovi",
    "graph.series.move_up": "Su",
    "graph.series.move_down": "Giù",
    "graph.series.add_title": "Aggiungi serie XY",
    "graph.series.replace_title": "Sostituisci sorgente serie",
    "graph.series.source_sheet": "Foglio sorgente",
    "graph.series.source_x": "Colonna X",
    "graph.series.source_y": "Colonna Y",
    "graph.series.source_missing": "Mancante",
    "graph.series.source_incompatible": "Incompatibile",
    "graph.series.sources_hint": ("L'ordine imposta legenda e gruppi di barre. "
                                  "Le serie deselezionate restano salvate senza essere disegnate."),
    "graph.series.need_one": "Mantieni almeno una serie nel grafico.",
    "graph.series.bad_source": "Scegli un foglio con colonne X e Y numeriche e distinte.",
    "graph.series.warnings_banner": ("Sorgenti serie non risolte mantenute in elenco; riparale con "
                                     "Sostituisci…: {details}"),
    "graph.series.hint": "Scegli un elemento del grafico. I campi vuoti mantengono le impostazioni originali.",
    "graph.series.inactive_hint": ("Scegli un elemento del grafico. I campi vuoti mantengono le impostazioni "
                                   "originali; i campi disabilitati restano salvati per gli altri stili di disegno."),
    "graph.series.none": "Questo grafico non ha singoli elementi da formattare.",
    "graph.kind.line": "Linea", "graph.kind.errorbar": "Barre di errore", "graph.kind.scatter": "Punti",
    "graph.kind.bar": "Barre",
    "graph.references.hint": ("Aggiungi fino a 12 linee di riferimento, una per riga.\n"
                              "Scrivi X o Y, una virgola e un valore. Puoi aggiungere un'etichetta.\n"
                              "Esempio  Y, 2.5, Soglia di risposta"),
    "graph.references.error": ("Scrivi ogni linea di riferimento come X o Y, un numero e un'etichetta "
                               "facoltativa."),
    "graph.inspector.title": "Ispettore", "graph.inspector.apply": "Applica", "graph.inspector.cancel": "Annulla",
    "graph.inspector.review": "Le impostazioni salvate del grafico vanno ricontrollate. {warning}",
    "graph.inspector.data": "Dati", "graph.inspector.axes": "Assi", "graph.inspector.page": "Pagina",
    "graph.inspector.reset_section": "Ripristina sezione", "graph.inspector.element": "Elemento",
    "graph.inspector.xy_hint": ("Usa Formato grafico per cambiare stile di disegno, lato dell'asse, "
                                "scala Y e asse destro."),
    "graph.inspector.xy_inactive": ("Usa Formato grafico per cambiare stile di disegno, lato dell'asse, scala Y e "
                                    "asse destro. I campi disabilitati restano salvati per gli altri stili di disegno."),
    "graph.inspector.label": "Etichetta", "graph.inspector.color": "Colore", "graph.inspector.line_style": "Linea",
    "graph.inspector.width": "Spessore (pt)", "graph.inspector.marker": "Simbolo",
    "graph.inspector.marker_size": "Dimensione (pt)", "graph.inspector.marker_color": "Colore simbolo",
    "graph.inspector.show": "Mostra", "graph.inspector.show_kind.box": "Mostra box",
    "graph.inspector.show_kind.violin": "Mostra violino", "graph.inspector.show_kind.pair": "Mostra coppia",
    "graph.inspector.show_kind.trajectory": "Mostra traiettoria",
    "graph.inspector.show_kind.trajectory-mean": "Mostra traiettoria media",
    "graph.inspector.blank_hint": "I campi vuoti mantengono il valore dell'analisi.",
    "graph.inspector.scale": "Scala {axis}", "graph.inspector.range": "Intervallo {axis}",
    "graph.inspector.automatic": "Vuoto significa automatico.", "graph.inspector.categorical": "Etichette categoriali.",
    "graph.inspector.legend": "Legenda",
    "graph.inspector.fix_fields": "Correggi i campi evidenziati, oppure premi Annulla.",
    "graph.inspector.applied": "Applicato.",
    "graph.inspector.enter_number": "Inserisci un numero.",
    "graph.inspector.enter_minimum": "Inserisci un numero per il minimo.",
    "graph.inspector.enter_maximum": "Inserisci un numero per il massimo.",
    "graph.inspector.enter_size": "Inserisci una dimensione tra 0.1 e 72 punti.",
    "graph.inspector.both_limits": "Inserisci entrambi i limiti, oppure lasciali vuoti per l'intervallo automatico.",
    "graph.guides.button": "Tacche e griglie aggiuntive…",
    "graph.bands.button": "Fasce sugli assi…",
    "graph.guides.summary_count": "{count} configurate",
    "graph.guides.summary_none": "Nessuna",
    "axis_guides.guides.title": "Tacche e griglie aggiuntive",
    "axis_guides.bands.title": "Fasce sugli assi",
    "axis_guides.guide.add_title": "Aggiungi guida",
    "axis_guides.guide.edit_title": "Modifica guida",
    "axis_guides.band.add_title": "Aggiungi fascia",
    "axis_guides.band.edit_title": "Modifica fascia",
    "axis_guides.col.axis": "Asse",
    "axis_guides.col.value": "Valore",
    "axis_guides.col.tick": "Tacca",
    "axis_guides.col.line": "Linea",
    "axis_guides.col.label": "Etichetta",
    "axis_guides.col.side": "Lato",
    "axis_guides.col.visible": "Visibile",
    "axis_guides.col.lower": "Da",
    "axis_guides.col.upper": "A",
    "axis_guides.col.color": "Colore",
    "axis_guides.col.alpha": "Opacità",
    "axis_guides.col.hatch": "Tratteggio",
    "axis_guides.field.axis": "Asse",
    "axis_guides.field.value": "Coordinata",
    "axis_guides.field.tick": "Mostra tacca ed etichetta",
    "axis_guides.field.line": "Mostra linea di riferimento",
    "axis_guides.field.visible": "Visibile",
    "axis_guides.field.label": "Etichetta (facoltativa, letterale)",
    "axis_guides.field.color": "Colore",
    "axis_guides.field.width": "Spessore (pt)",
    "axis_guides.field.style": "Stile linea",
    "axis_guides.field.side": "Lato tacca / etichetta",
    "axis_guides.field.label_color": "Colore etichetta (vuoto = colore linea)",
    "axis_guides.field.font_size": "Dimensione testo (pt, vuoto = 9)",
    "axis_guides.field.lower": "Limite inferiore",
    "axis_guides.field.upper": "Limite superiore",
    "axis_guides.field.alpha": "Opacità (0–1)",
    "axis_guides.field.hatch": "Tratteggio",
    "axis_guides.axis.x": "X",
    "axis_guides.axis.y": "Y",
    "axis_guides.side.primary": "Primario",
    "axis_guides.side.opposite": "Opposto",
    "axis_guides.style.solid": "Continua (-)",
    "axis_guides.style.dashed": "Tratteggiata (--)",
    "axis_guides.style.dotted": "Punteggiata (:)",
    "axis_guides.style.dash_dot": "Tratto-punto (-.)",
    "axis_guides.hatch.none": "Pieno (nessun tratteggio)",
    "axis_guides.hatch.slash": "Diagonale (/)",
    "axis_guides.hatch.backslash": "Diagonale inversa (\\)",
    "axis_guides.hatch.pipe": "Verticale (|)",
    "axis_guides.hatch.dash": "Orizzontale (-)",
    "axis_guides.hatch.plus": "Griglia (+)",
    "axis_guides.hatch.cross": "Incrociato (x)",
    "axis_guides.hatch.dot": "Puntini (.)",
    "axis_guides.hatch.circle": "Cerchi (o)",
    "axis_guides.btn.add": "Aggiungi…",
    "axis_guides.btn.edit": "Modifica…",
    "axis_guides.btn.duplicate": "Duplica",
    "axis_guides.btn.remove": "Elimina",
    "axis_guides.btn.preview": "Anteprima",
    "axis_guides.btn.apply": "Applica",
    "axis_guides.btn.cancel": "Annulla",
    "axis_guides.btn.ok": "OK",
    "axis_guides.note.unsupported_both": ("Nessun asse di questa vista supporta guide o fasce numeriche "
                                          "(asse categoriale, probabilistico o vista non nativa)."),
    "axis_guides.note.unsupported_one": ("L'asse {axis} non supporta guide o fasce numeriche; "
                                         "è disponibile solo l'asse {other}."),
    "axis_guides.note.decimal_hint": "Le etichette sono testo letterale; le virgole nelle etichette restano intatte.",
    "axis_guides.preview.accessible_name": "Anteprima del grafico con linee e fasce di riferimento",
    "axis_guides.preview.hint": ("Trascina una linea o una fascia lungo il suo asse; trascina una maniglia per "
                                  "spostare un estremo. Le frecce spostano di un pixel logico (Shift: dieci). "
                                  "Esc annulla il trascinamento."),
    "axis_guides.preview.status_hint": "Trascina una linea o una fascia; le frecce la spostano; Esc annulla.",
    "axis_guides.preview.field_hint": "Usa il punto o la virgola per i decimali; i valori restano alla massima precisione.",
    "axis_guides.preview.hidden": "Oggetto nascosto: non è disegnato nell'anteprima. Regola i valori con i campi numerici.",
    "axis_guides.preview.unavailable": "Anteprima non disponibile per questo grafico.",
    "axis_guides.preview.limit_breaks": ("Assi spezzati: l'anteprima è schematica, senza interruzioni; "
                                         "le posizioni seguono l'asse dati completo."),
    "axis_guides.preview.limit_secondary": "L'asse Y destro è mostrato; guide e fasce si riferiscono all'asse primario.",
    "axis_guides.preview.limit_sampled": "Anteprima semplificata: {count} serie lunghe sono campionate.",
    "axis_guides.preview.limit_partial": "Anteprima semplificata: alcuni elementi del disegno non sono riprodotti.",
    "axis_guides.preview.limit_scale": ("Limiti dell'anteprima: la scala {scale} è mostrata in modo approssimato; "
                                        "il trascinamento diretto è disattivato su quell'asse."),
    "axis_guides.preview.selected_guide": "Guida {axis}, valore {value}",
    "axis_guides.preview.selected_band": "Fascia {axis}, da {lower} a {upper}",
    "axis_guides.yes": "Sì",
    "axis_guides.no": "No",
    "axis_guides.error.guide_record": "Record guida asse non valido.",
    "axis_guides.error.guide_required": "Ogni guida richiede un ID, un asse e un valore.",
    "axis_guides.error.guide_uuid": "Ogni guida richiede un UUID minuscolo canonico.",
    "axis_guides.error.guide_axis": "L'asse della guida deve essere X o Y.",
    "axis_guides.error.guide_value": "La coordinata della guida deve essere un numero finito.",
    "axis_guides.error.guide_tick": "L'opzione tacca deve essere vero o falso.",
    "axis_guides.error.guide_line": "L'opzione linea deve essere vero o falso.",
    "axis_guides.error.guide_visible": "La visibilità della guida deve essere vero o falso.",
    "axis_guides.error.guide_visible_part": "Una guida visibile deve mostrare almeno una tacca o una linea.",
    "axis_guides.error.guide_label": "L'etichetta della guida deve essere su una riga di al massimo 160 caratteri.",
    "axis_guides.error.guide_color": "Inserisci un colore valido per la guida, ad esempio #657486.",
    "axis_guides.error.guide_width": "Lo spessore della guida deve essere tra 0.2 e 8 punti.",
    "axis_guides.error.guide_style": "Scegli -, --, : o -. per lo stile di linea della guida.",
    "axis_guides.error.guide_label_color": "Inserisci un colore valido per l'etichetta della guida.",
    "axis_guides.error.guide_font_size": "La dimensione del testo della guida deve essere tra 4 e 72 punti.",
    "axis_guides.error.guide_side": "Il lato della guida deve essere primario o opposto.",
    "axis_guides.error.guides_list": "Elenco guide asse non valido.",
    "axis_guides.error.guides_total": "Aggiungi al massimo {count} guide per grafico.",
    "axis_guides.error.guide_dup": "ID guida duplicato {id}.",
    "axis_guides.error.guides_axis_limit": "Aggiungi al massimo {count} guide sull'asse {axis}.",
    "axis_guides.error.tick_collision": "Due tacche personalizzate visibili non possono condividere la stessa coordinata sullo stesso asse.",
    "axis_guides.error.band_record": "Record fascia asse non valido.",
    "axis_guides.error.band_required": "Ogni fascia richiede un ID, un asse, i limiti inferiore e superiore e un colore.",
    "axis_guides.error.band_uuid": "Ogni fascia richiede un UUID minuscolo canonico.",
    "axis_guides.error.band_axis": "L'asse della fascia deve essere X o Y.",
    "axis_guides.error.band_bounds": "I limiti della fascia devono essere numeri finiti.",
    "axis_guides.error.band_order": "Il limite inferiore della fascia deve essere minore del superiore con ampiezza finita.",
    "axis_guides.error.band_color": "Inserisci un colore valido per la fascia.",
    "axis_guides.error.band_alpha": "L'opacità della fascia deve essere tra 0 e 1.",
    "axis_guides.error.band_hatch": "Scegli un tratteggio valido per la fascia.",
    "axis_guides.error.band_visible": "La visibilità della fascia deve essere vero o falso.",
    "axis_guides.error.bands_list": "Elenco fasce asse non valido.",
    "axis_guides.error.bands_limit": "Aggiungi al massimo {count} fasce per grafico.",
    "axis_guides.error.band_dup": "ID fascia duplicato {id}.",
    "axis_guides.error.non_native": "Guide e fasce degli assi sono supportate solo su grafici numerici nativi.",
    "axis_guides.error.scale_unsupported": "La scala dell'asse {axis} non supporta guide o fasce.",
    "axis_guides.error.categorical": "L'asse {axis} è categoriale e non supporta guide o fasce numeriche.",
    "axis_guides.error.log_guide": "Le guide visibili su un asse logaritmico devono essere strettamente positive.",
    "axis_guides.error.log_band": "Le fasce visibili su un asse logaritmico devono avere limiti strettamente positivi.",
    "axis_guides.error.busy": "Attendi il completamento del calcolo corrente.",
    "grouped_bar.command": "Formato singola barra…",
    "grouped_bar.title": "Formato singola barra",
    "grouped_bar.choice": "Riga {row} · {category} · {series}",
    "grouped_bar.bar": "Barra",
    "grouped_bar.inherit": "Come la serie",
    "grouped_bar.fill": "Riempimento",
    "grouped_bar.border": "Bordo",
    "grouped_bar.transparent": "Trasparente",
    "grouped_bar.transparent_fill": "Riempimento trasparente",
    "grouped_bar.transparent_border": "Bordo trasparente",
    "grouped_bar.width": "Spessore bordo (pt)",
    "grouped_bar.pattern": "Motivo di riempimento",
    "grouped_bar.pattern.dense_dots": "Puntinato fitto",
    "grouped_bar.pattern.checker": "Scacchiera",
    "grouped_bar.pattern.back_diagonal": "Diagonale discendente",
    "grouped_bar.pattern.bands_down": "Bande discendenti",
    "grouped_bar.pattern.bands_up": "Bande ascendenti",
    "grouped_bar.pattern.bands_vertical": "Bande verticali",
    "grouped_bar.pattern.bands_horizontal": "Bande orizzontali",
    "grouped_bar.pattern.blocks": "Quadretti",
    "grouped_bar.pattern.weave": "Reticolo a rombi",
    "grouped_bar.pattern.brick": "Mattoni",
    "grouped_bar.pattern.dark_brick": "Mattoni scuri",
    "grouped_bar.pattern.flecks": "Trattini",
    "grouped_bar.pattern.sprigs": "Rametti",
    "grouped_bar.pattern_toggle": "Attiva o disattiva il motivo di riempimento",
    "grouped_bar.settings": "Impostazioni grafico",
    "grouped_bar.datasets": "Serie nel grafico", "grouped_bar.dataset": "Serie di dati",
    "grouped_bar.previous": "Serie precedente",
    "grouped_bar.next": "Serie successiva",
    "grouped_bar.style": "Stile",
    "grouped_bar.symbols": "Simboli",
    "grouped_bar.errors": "Barre di errore",
    "grouped_bar.show_legend": "Mostra nella legenda",
    "grouped_bar.revert_legend": "Ripristina il titolo della colonna in legenda",
    "grouped_bar.lines": "Linee",
    "grouped_bar.options": "Altre opzioni",
    "grouped_bar.bars": "Barre e riquadri",
    "grouped_bar.help": "Aiuto", "grouped_bar.ok": "OK",
    "grouped_bar.global": "Globale",
    "grouped.scope.scope": "Serie da formattare",
    "grouped.scope.quick": "Seleziona",
    "grouped.scope.change_all": "Modifica tutte le serie",
    "grouped.scope.select": "Seleziona serie…",
    "grouped.scope.all": "Tutte",
    "grouped.scope.none": "Nessuna",
    "grouped.scope.even": "Pari",
    "grouped.scope.odd": "Dispari",
    "grouped.scope.first": "Prima metà",
    "grouped.scope.second": "Seconda metà",
    "grouped.scope.selected": "{count} serie selezionate",
    "grouped.scope.count": "Serie selezionate: {count} su {total}",
    "grouped_bar.apply_all": "Copia aspetto su tutte le serie a barre",
    "grouped_bar.annotations": "Annotazioni",
    "grouped_bar.edit_series": "Modifica aspetto della serie",
    "grouped_bar.pattern.none": "Tinta unita",
    "grouped_bar.pattern.diagonal": "Diagonale",
    "grouped_bar.pattern.cross": "Incrociato",
    "grouped_bar.pattern.dots": "Puntinato",
    "grouped_bar.pattern.horizontal": "Righe orizzontali",
    "grouped_bar.pattern.vertical": "Righe verticali",
    "grouped_bar.pattern.grid": "Griglia",
    "grouped_bar.pattern_color": "Colore del motivo",
    "grouped_bar.transparent_pattern_color": "Motivo trasparente",
    "grouped_bar.appearance": "Aspetto delle barre",
    "grouped_bar.reset": "Ripristina barra",
    "grouped_bar.error": "Inserisci i colori come #RRGGBB e uno spessore del bordo da 0 a 72 punti.",
    "grouped_bar.limit": "Puoi formattare fino a {count} barre per grafico. Prima ripristina un’altra barra.",
    "grouped_bar.suspended": "La formattazione salvata per {count} barre è temporaneamente indisponibile.",
    "legend_editor.button": "Formato legenda…",
    "legend_editor.legend": "Legenda {number}",
    "legend_editor.panel.normal": "Normale",
    "legend_editor.panel.lognormal": "Lognormale",
    "legend_editor.dialog_title": "Formato legenda",
    "legend_editor.summary_none": "Predefinito analisi",
    "legend_editor.summary_custom": "Personalizzata",
    "legend_editor.section.general": "Disposizione e titolo",
    "legend_editor.section.frame": "Cornice e sfondo",
    "legend_editor.section.entries": "Ordine ed etichette delle voci",
    "legend_editor.field.title": "Titolo della legenda",
    "legend_editor.field.columns": "Colonne (1-8)",
    "legend_editor.field.frame": "Cornice",
    "legend_editor.field.facecolor": "Colore sfondo",
    "legend_editor.field.edgecolor": "Colore bordo",
    "legend_editor.field.width": "Spessore bordo (0-10 pt)",
    "legend_editor.field.alpha": "Opacità cornice (0-1)",
    "legend_editor.field.reverse": "Inverti ordine delle voci",
    "legend_editor.frame.default": "Predefinito analisi",
    "legend_editor.frame.shown": "Mostrata",
    "legend_editor.frame.hidden": "Nascosta",
    "legend_editor.hint.literal": "Lascia i campi vuoti per i predefiniti. Titolo ed etichette delle voci sono letterali (nessuna formattazione matematica).",
    "legend_editor.hint.no_legend": "Questo grafico non ha attualmente una legenda. Le impostazioni salvate verranno applicate se compare una legenda dopo il ricalcolo.",
    "legend_editor.hint.non_native": "Il formato della legenda non è disponibile per anteprime raster o archiviate senza artisti nativi.",
    "legend_editor.btn.reset": "Ripristina",
    "legend_editor.btn.preview": "Anteprima",
    "legend_editor.btn.apply": "Applica",
    "legend_editor.btn.cancel": "Annulla",
    "legend_editor.error.invalid": "Opzioni di formattazione legenda non valide.",
    "legend_editor.error.title": "Inserisci un titolo della legenda di al massimo 160 caratteri.",
    "legend_editor.error.columns": "Inserisci un numero di colonne della legenda da 1 a 8.",
    "legend_editor.error.frame": "Impostazione cornice della legenda non valida.",
    "legend_editor.error.facecolor": "Inserisci un colore di sfondo valido per la legenda, ad esempio #ffffff.",
    "legend_editor.error.edgecolor": "Inserisci un colore di bordo valido per la legenda, ad esempio #445566.",
    "legend_editor.error.width": "Inserisci uno spessore del bordo tra 0 e 10 punti.",
    "legend_editor.error.alpha": "Inserisci un'opacità della cornice tra 0 e 1.",
    "legend_editor.error.reverse": "Impostazione ordine delle voci non valida.",
    "legend_editor.error.labels_dict": "Etichette delle voci della legenda non valide.",
    "legend_editor.error.entry_key": "Chiave della voce di legenda non valida.",
    "legend_editor.error.entry_label": "Inserisci un'etichetta da 1 a 160 caratteri che non inizi con un trattino basso.",
    "legend_editor.error.non_native": "Il formato della legenda non è supportato su anteprime raster o archiviate senza artisti nativi.",
    "legend_editor.error.busy": "Attendi il completamento del calcolo corrente.",
    "qq.panels.button": "Pannelli Q–Q…",
    "qq.panels.dialog_title": "Pannelli Q–Q",
    "qq.panels.panel_label": "Pannello",
    "qq.panels.panel.normal": "Q–Q normale (normal)",
    "qq.panels.panel.lognormal": "Q–Q lognormale (lognormal)",
    "qq.panels.tab.axes": "Assi e titolo",
    "qq.panels.tab.points": "Punti",
    "qq.panels.tab.reference": "Retta di riferimento",
    "qq.panels.title": "Titolo",
    "qq.panels.xlabel": "Etichetta X",
    "qq.panels.ylabel": "Etichetta Y",
    "qq.panels.xrange": "Intervallo X",
    "qq.panels.yrange": "Intervallo Y",
    "qq.panels.show_legend": "Mostra legenda",
    "qq.panels.hint": "Lascia i campi vuoti per i predefiniti automatici. Le etichette sono letterali (nessuna formattazione matematica).",
    "qq.panels.points.visible": "Mostra punti",
    "qq.panels.points.marker": "Simbolo",
    "qq.panels.points.size": "Dimensione (0,5–36 pt)",
    "qq.panels.points.color": "Colore (#RRGGBB)",
    "qq.panels.points.alpha": "Opacità (0–1)",
    "qq.panels.points.hint": "Lascia Auto o vuoto per ereditare i predefiniti. La dimensione è in punti (area = dimensione²; area predefinita 26).",
    "qq.panels.ref.visible": "Mostra retta di riferimento",
    "qq.panels.ref.color": "Colore (#RRGGBB)",
    "qq.panels.ref.width": "Spessore linea (0,1–10 pt)",
    "qq.panels.ref.style": "Stile linea",
    "qq.panels.ref.alpha": "Opacità (0–1)",
    "qq.panels.ref.hint": "Lascia Auto o vuoto per ereditare i predefiniti.",
    "qq.panels.ref.unavailable": "Nessuna retta di riferimento prodotta da questa analisi (disattivata nelle opzioni o varianza nulla). I controlli sono disabilitati; le eventuali preferenze salvate restano conservate.",
    "qq.panels.choose_color": "Scegli…",
    "qq.panels.auto": "Auto (predefinito)",
    "qq.panels.preview": "Anteprima",
    "qq.panels.reset_selected": "Ripristina selezionato",
    "qq.panels.apply": "Applica",
    "qq.panels.cancel": "Annulla",
    "qq.panels.error.title": "Controlla le impostazioni dei pannelli Q–Q",
    "qq.panels.error.label_length": "Le etichette possono contenere al massimo 160 caratteri.",
    "qq.panels.error.both_limits": "Inserisci entrambi i limiti, oppure lasciali vuoti per l’intervallo automatico.",
    "qq.panels.error.number": "Inserisci numeri finiti per le opzioni dell’asse.",
    "qq.panels.error.order": "Il minimo dell’asse deve essere minore del massimo e l’intervallo deve essere finito.",
    "qq.panels.error.nonsingular": "Questi limiti dell’asse sono troppo vicini per essere disegnati.",
    "qq.panels.error.size": "Inserisci una dimensione punti finita tra 0,5 e 36 punti.",
    "qq.panels.error.width": "Inserisci uno spessore linea finito tra 0,1 e 10 punti.",
    "qq.panels.error.alpha": "Inserisci un’opacità finita tra 0 e 1.",
    "qq.panels.error.color": "Inserisci un colore valido, ad esempio #127A78.",
    "graph.choice.analysis_default": "Predefinito dell'analisi", "graph.choice.default": "Predefinito",
    "graph.choice.linear": "Lineare", "graph.choice.log": "Logaritmica",
    "graph.choice.probability": "Probabilità", "graph.choice.probability_percent": "Probabilità %",
    "graph.legend.hidden": "nascosta", "graph.legend.best": "posizione migliore",
    "graph.legend.upper_right": "in alto a destra", "graph.legend.upper_left": "in alto a sinistra",
    "graph.legend.lower_left": "in basso a sinistra", "graph.legend.lower_right": "in basso a destra",
    "graph.legend.center_left": "al centro a sinistra", "graph.legend.center_right": "al centro a destra",
    "graph.legend.lower_center": "in basso al centro", "graph.legend.upper_center": "in alto al centro",
    "graph.frame.open": "aperta", "graph.frame.box": "riquadro",
    "graph.line.solid": "continua", "graph.line.dashed": "tratteggiata", "graph.line.dotted": "punteggiata",
    "graph.line.dash_dot": "tratto-punto", "graph.line.none": "nessuna",
    "graph.marker.circle": "Cerchio", "graph.marker.square": "Quadrato", "graph.marker.diamond": "Rombo",
    "graph.marker.triangle_up": "Triangolo in su", "graph.marker.triangle_down": "Triangolo in giù",
    "graph.marker.plus": "Più", "graph.marker.cross": "Croce", "graph.marker.star": "Stella",
    "graph.marker.none": "Nessun simbolo",
    "graph.draw.points": "Punti", "graph.draw.line": "Linea", "graph.draw.line_points": "Linea e punti",
    "graph.draw.step": "Gradini", "graph.draw.bars": "Barre",
    "graph.side.left": "Sinistra", "graph.side.right": "Destra",
    "graph.error.float": "Inserisci un numero: {value} non è valido.",
    "graph.error.int": "Inserisci un numero intero: {value} non è valido.",
    "graph.error.math": "Notazione matematica non valida nell'etichetta {label}.",
    "graph.error.axis_options": "Opzioni dell'asse non valide.",
    "graph.error.finite": "Inserisci numeri finiti nelle opzioni dell'asse.",
    "graph.error.both_limits": ("Inserisci entrambi i limiti dell'asse, oppure lasciali vuoti per "
                                "l'intervallo automatico."),
    "graph.error.limit_order": ("Il minimo dell'asse deve essere minore del massimo e l'intervallo deve "
                                "essere finito."),
    "graph.error.limits_close": "Questi limiti dell'asse sono troppo vicini per essere disegnati.",
    "graph.error.minor": ("Usa 0 per nascondere le tacche secondarie, oppure da 2 a 10 suddivisioni per "
                          "intervallo principale."),
    "graph.error.decimals": "Inserisci da 0 a 10 cifre decimali.",
    "graph.error.start": "Inserisci un intervallo principale per sceglierne il valore iniziale.",
    "graph.error.step_positive": "L'intervallo principale deve essere positivo.",
    "graph.error.too_many_ticks": ("L'intervallo principale crea troppe tacche o è troppo piccolo per "
                                   "questo intervallo."),
    "graph.error.probability_limits": "I limiti di probabilità devono essere strettamente tra 0 e {limit}.",
    "graph.error.probability_ticks": "Gli assi di probabilità usano posizioni ed etichette fisse delle tacche.",
    "graph.error.log_limits": "I limiti di un asse logaritmico devono essere strettamente positivi.",
    "graph.error.log_ticks": "Gli assi logaritmici usano una spaziatura logaritmica delle tacche.",
    "graph.error.series_reference": "Riferimento alla serie non valido.",
    "graph.error.series_setting": "Questa impostazione non è disponibile per la serie selezionata.",
    "graph.error.color": "Inserisci un colore valido, per esempio #2866ae.",
    "graph.error.sizes": "Inserisci spessori di linea e dimensioni dei simboli tra 0.1 e 72 punti.",
    "graph.error.line_style": "Scegli un tratto di linea valido.",
    "graph.error.marker": "Scegli un simbolo valido.",
    "graph.error.series_label": ("Inserisci un'etichetta di legenda di al massimo 160 caratteri che non "
                                 "inizi con un trattino basso."),
    "graph.error.series_visible": "Visibilità della serie non valida.",
    "graph.error.xy_bars_x_scale": "{column} è disegnata a barre, che richiedono un asse X lineare.",
    "graph.error.xy_bars_left_scale": "{column} è disegnata a barre, che richiedono un asse Y sinistro lineare.",
    "graph.error.group_count": "Formatta al massimo {count} gruppi box o violino.",
    "graph.error.group_reference": "Riferimento al gruppo non valido.",
    "graph.error.group_setting": "Questa impostazione non è disponibile per i gruppi box e violino.",
    "graph.error.group_visibility": "Visibilità del gruppo non valida.",
    "graph.error.style": "Stile del grafico non valido.",
    "graph.error.label_length": "Le etichette del grafico sono limitate a 160 caratteri.",
    "graph.error.scale": "Scegli una scala dell'asse supportata.",
    "graph.error.grid": "Impostazione della griglia non valida.",
    "graph.error.frame": "Cornice del grafico non valida.",
    "graph.error.font_family": "Scegli una famiglia di caratteri valida.",
    "graph.error.font_sizes": "Inserisci dimensioni dei caratteri tra 4 e 72 punti.",
    "graph.error.legend": "Scegli una posizione della legenda valida.",
    "graph.error.axis": "Asse del grafico non valido.",
    "graph.error.series_count": "Formatta al massimo 256 serie singole.",
    "graph.error.reference_count": "Aggiungi al massimo 12 linee di riferimento per grafico.",
    "graph.error.reference": ("Ogni riferimento richiede un asse, un valore finito e un'etichetta facoltativa "
                              "di al massimo 160 caratteri."),
    "graph.error.not_available": "Questa impostazione non è disponibile per {series}.",
    "graph.error.numeric_ticks": "Per queste impostazioni l'asse {axis} deve avere tacche numeriche.",
    "graph.error.stacked_log": ("Le barre impilate partono da zero, quindi l'asse {axis} non può usare una scala "
                                "logaritmica. Scegli lineare, oppure cambia la disposizione dei gruppi nelle "
                                "impostazioni del grafico."),
    "graph.error.stacked_probability": ("Le barre impilate partono da zero, quindi l'asse {axis} non può usare "
                                        "una scala di probabilità. Scegli lineare, oppure cambia la disposizione "
                                        "dei gruppi nelle impostazioni del grafico."),
    "graph.error.log_data": "Un asse logaritmico richiede dati strettamente positivi.",
    "graph.error.log_reference": "Un riferimento su un asse logaritmico deve essere strettamente positivo.",
    "graph.error.probability_data": "Un asse di probabilità accetta dati da 0 a {limit}.",
    "graph.error.probability_reference": "Un riferimento di probabilità deve stare nell'intervallo di probabilità.",
}
# Compare models (AICc): the model picker. Equation names, columns and recipe keys stay literal.
_AICC_EN = {
    "aicc.add": "Add…", "aicc.remove": "Remove", "aicc.up": "Up", "aicc.down": "Down",
    "aicc.count": "{count} selected (choose {minimum} to {maximum}, in the order of the legend)",
    "aicc.note": ("Akaike weights are shares relative to the selected models, not the probability that a model "
                  "is true. All fits are unweighted and no p value is produced."),
}
_AICC_IT = {
    "aicc.add": "Aggiungi…", "aicc.remove": "Rimuovi", "aicc.up": "Su", "aicc.down": "Giù",
    "aicc.count": "{count} selezionati (da {minimum} a {maximum}, nell'ordine della legenda)",
    "aicc.note": ("I pesi di Akaike sono quote relative ai modelli scelti, non la probabilità che un modello sia "
                  "vero. Tutti i fit sono non pesati e non si ottiene alcun p value."),
}
_EN.update(_GRAPH_EN)
_IT.update(_GRAPH_IT)
_EN.update(_AICC_EN)
_IT.update(_AICC_IT)

# Settings → Multicore calculation… (analisi.parallel).
from .parallel_text import EN as _PROCESSES_EN, IT as _PROCESSES_IT  # noqa: E402

_EN.update(_PROCESSES_EN)
_IT.update(_PROCESSES_IT)

# Analyze → Data Processing → Join worksheets by key (analisi.worksheet_join).
from .worksheet_join_text import EN as _JOIN_EN, IT as _JOIN_IT  # noqa: E402

_EN.update(_JOIN_EN)
_IT.update(_JOIN_IT)

# Nonlinear and global nonlinear regression: one line under the Weighting field explains its denominator.
_WEIGHTING_EN = {
    "weighting.note.unweighted": "Every point counts equally: the fit minimises the sum of squared residuals r².",
    "weighting.note.inverse_variance": "Each residual is divided by the value in the SD column: the fit minimises "
                                       "the sum of r² / SD².",
    "weighting.note.abs_y": "The denominator is the observed |Y| of each point: the fit minimises the sum of r² / |Y|. "
                            "Y values of zero are not allowed.",
    "weighting.note.y_squared": "The denominator is the observed Y² of each point: the fit minimises the sum of "
                                "r² / Y² (relative distances). Y values of zero are not allowed.",
    "weighting.note.abs_yfit": "The denominator is |Yfit|, the fitted value at each point: the fit minimises the sum "
                               "of r² / |Yfit|. It starts unweighted and is refitted up to 50 times with the previous "
                               "weights held fixed. Intervals and comparisons use the final weights.",
    "weighting.note.yfit_squared": "The denominator is Yfit², the fitted value squared at each point: the fit minimises "
                                   "the sum of r² / Yfit². It starts unweighted and is refitted up to 50 times with the "
                                   "previous weights held fixed. Intervals and comparisons use the final weights.",
}
_WEIGHTING_IT = {
    "weighting.note.unweighted": "Ogni punto conta allo stesso modo: il fit minimizza la somma dei residui al quadrato r².",
    "weighting.note.inverse_variance": "Ogni residuo è diviso per il valore della colonna SD: il fit minimizza "
                                       "la somma di r² / SD².",
    "weighting.note.abs_y": "Il denominatore è |Y| osservato di ogni punto: il fit minimizza la somma di r² / |Y|. "
                            "Non sono ammessi valori Y uguali a zero.",
    "weighting.note.y_squared": "Il denominatore è Y² osservato di ogni punto: il fit minimizza la somma di "
                                "r² / Y² (distanze relative). Non sono ammessi valori Y uguali a zero.",
    "weighting.note.abs_yfit": "Il denominatore è |Yfit|, il valore stimato in ogni punto: il fit minimizza la somma di "
                               "r² / |Yfit|. Parte senza pesi e viene rifatto fino a 50 volte con i pesi precedenti "
                               "tenuti fissi. Intervalli e confronti usano i pesi finali.",
    "weighting.note.yfit_squared": "Il denominatore è Yfit², il valore stimato al quadrato in ogni punto: il fit "
                                   "minimizza la somma di r² / Yfit². Parte senza pesi e viene rifatto fino a 50 volte "
                                   "con i pesi precedenti tenuti fissi. Intervalli e confronti usano i pesi finali.",
}
_EN.update(_WEIGHTING_EN)
_IT.update(_WEIGHTING_IT)

# Permutation test for mean difference (0.93): captions, choices, notes and the exact engine messages.
from .mean_permutation_text import EN as _PERMUTATION_EN, IT as _PERMUTATION_IT  # noqa: E402

_EN.update(_PERMUTATION_EN)
_IT.update(_PERMUTATION_IT)

# Mann–Whitney and Wilcoxon signed-rank dialogs.
_EN["rank.hint"] = ("Automatic uses the exact conditional p value, with ties, while it fits the work limit, "
                    "and otherwise the normal approximation. The continuity correction applies only to the "
                    "normal approximation.")
_IT["rank.hint"] = ("Automatico usa il valore p esatto condizionato, con i legami, finché rientra nel limite di "
                    "calcolo, altrimenti l'approssimazione normale. La correzione di continuità vale solo per "
                    "l'approssimazione normale.")
_EN.update({
    "rank.field.p_value": "P value", "rank.field.alternative": "Alternative",
    "rank.field.continuity": "Continuity correction", "rank.field.zero_differences": "Zero differences",
    "rank.choice.automatic": "Automatic", "rank.choice.exact": "Exact conditional",
    "rank.choice.normal": "Normal approximation", "rank.choice.two_sided": "Two-sided",
    "rank.choice.less": "Less", "rank.choice.greater": "Greater",
    "rank.choice.discard": "Discard", "rank.choice.pratt": "Pratt",
})
_IT.update({
    "rank.field.p_value": "Valore p", "rank.field.alternative": "Ipotesi alternativa",
    "rank.field.continuity": "Correzione di continuità", "rank.field.zero_differences": "Differenze nulle",
    "rank.choice.automatic": "Automatico", "rank.choice.exact": "Esatto condizionato",
    "rank.choice.normal": "Approssimazione normale", "rank.choice.two_sided": "Bilaterale",
    "rank.choice.less": "Minore", "rank.choice.greater": "Maggiore",
    "rank.choice.discard": "Escludi", "rank.choice.pratt": "Pratt",
})

# Nonlinear regression bands (0.61).
_EN.update({
    "bands.field.band": "Band", "bands.field.level": "Confidence level (%)", "bands.field.drawing": "Band drawing",
    "bands.choice.none": "None", "bands.choice.mean": "Confidence (mean)",
    "bands.choice.prediction": "Prediction (new observation)", "bands.choice.filled": "Filled",
    "bands.choice.lines": "Lines",
    "bands.hint": ("Pointwise bands on the fitted curve, not simultaneous. Confidence (mean) bounds the mean "
                   "response at each X; Prediction bounds one new observation and needs an unweighted fit. "
                   "With observed-Y or fitted-Y weights only the mean band is offered, using the final weights."),
})
_IT.update({
    "bands.field.band": "Banda", "bands.field.level": "Livello di confidenza (%)", "bands.field.drawing": "Disegno banda",
    "bands.choice.none": "Nessuna", "bands.choice.mean": "Confidenza (media)",
    "bands.choice.prediction": "Predizione (nuova osservazione)", "bands.choice.filled": "Area",
    "bands.choice.lines": "Linee",
    "bands.hint": ("Bande puntuali sulla curva stimata, non simultanee. Confidenza (media) delimita la risposta "
                   "media a ogni X; Predizione delimita una nuova osservazione e richiede un fit non pesato. "
                   "Con pesi su Y osservato o stimato è ammessa solo la banda della media, con i pesi finali."),
})

# Fit custom equation (0.61). The custom.error.* texts are the exact messages of the engine with placeholders.
_EN.update({
    "custom.tab.variables": "Variables", "custom.tab.output": "Output",
    "custom.field.Equation": "Equation", "custom.field.Parameters": "Parameters", "custom.field.X": "X",
    "custom.field.Y": "Y", "custom.field.Group": "Group", "custom.field.Weighting": "Weighting",
    "custom.field.SD column": "SD column", "custom.field.Confidence level (%)": "Confidence level (%)",
    "custom.field.Curve points": "Curve points",
    "custom.weighting.unweighted": "Unweighted", "custom.weighting.inverse_variance": "Inverse variance (column)",
    "custom.preview": "Formula", "custom.check": "Check equation", "custom.check_ok": "The equation is valid and defined at the starting values.",
    "custom.grammar": "Use X, the coefficients listed in Parameters, pi, e, numbers, + - * / ^ ( ) and the "
                      "functions {functions}.",
    "custom.add": "Add", "custom.remove": "Remove", "custom.from_equation": "Add from equation",
    "custom.start": "Starting value", "custom.value": "Fixed value", "custom.fixed_hint": "Fixed (keep this value, do not estimate)",
    "custom.parameters_note": "Leave a limit empty for no limit. A fixed coefficient is used as typed and is not estimated.",
    "custom.column.name": "Name", "custom.column.start": "Start / value", "custom.column.fixed": "Fixed",
    "custom.column.lower": "Lower", "custom.column.upper": "Upper",
    "custom.group_prefix": "Group {group}:",
    "custom.error.name_chars": "Coefficient name {name} must be letters, digits and underscores, starting with a letter.",
    "custom.error.name_long": "Coefficient name {name}… is longer than 32 characters.",
    "custom.error.reserved": "{name} is reserved (X, Y, pi, e and function names cannot be coefficients).",
    "custom.error.too_long": "The equation is longer than 1024 characters.",
    "custom.error.unexpected_long": "Unexpected {char} at position {position}. Use numbers, X, the coefficients, + - * / ^ ( ) and the functions {functions}.",
    "custom.error.unexpected": "Unexpected {char} at position {position}.",
    "custom.error.bad_number": "Invalid number near position {position} (complex, hexadecimal and attribute syntax are not supported).",
    "custom.error.not_finite_number": "The number {number} is not finite.",
    "custom.error.too_many_nodes": "The equation has more than 128 elements.",
    "custom.error.too_deep": "The equation is nested deeper than 32 levels.",
    "custom.error.function_call": "{name} is a function: write it with an argument in parentheses, for example {example}.",
    "custom.error.close_call": "Missing ) after the argument of {name}.",
    "custom.error.one_argument": "{name} takes exactly one argument.",
    "custom.error.unknown_function": "{name} is not an available function. Functions: {functions}.",
    "custom.error.y_in_equation": "Y is the response and cannot appear in the equation.",
    "custom.error.undeclared": "{name} is not declared as a coefficient. Add it to Parameters or check the spelling (names are case-sensitive).",
    "custom.error.close_paren": "Missing ) to close a parenthesis.",
    "custom.error.ends_early": "The equation ends too early: something is missing after position {position}.",
    "custom.error.missing_value": "Missing a value for {name}.",
    "custom.error.empty": "Enter an equation, for example A + B*X.",
    "custom.error.too_many_parameters": "Use at most 12 coefficients.",
    "custom.error.distinct_names": "Coefficient names must be distinct.",
    "custom.error.unused": "The equation does not use {names}. Remove the coefficient or add it to the equation.",
    "custom.error.parameter_list": "Parameters must be a list of coefficients.",
    "custom.error.parameter_record": "Each coefficient needs a name, a starting value and its limits.",
    "custom.error.duplicate": "The coefficient {name} appears more than once.",
    "custom.error.fixed_flag": "{name}: Fixed must be true or false.",
    "custom.error.value_number": "{name}: the value must be a finite number.",
    "custom.error.start_number": "{name}: the starting value must be a finite number.",
    "custom.error.limit_order": "{name}: the lower limit must be smaller than the upper limit.",
    "custom.error.value_outside": "{name}: the value {value} lies outside its limits.",
    "custom.error.start_outside": "{name}: the starting value {value} lies outside its limits.",
    "custom.error.lower_number": "{name}: the lower limit must be a finite number or empty.",
    "custom.error.upper_number": "{name}: the upper limit must be a finite number or empty.",
    "custom.error.column": "Choose an existing column for {field}.",
    "custom.error.distinct_xy": "Select distinct columns for X and Y.",
    "custom.error.group_column": "Group must be an existing column different from X and Y.",
    "custom.error.weighting": "Choose Unweighted or Inverse variance (column).",
    "custom.error.sd_choose": "Choose the column with the relative standard deviations.",
    "custom.error.sd_differ": "The SD column must differ from X, Y and Group.",
    "custom.error.level": "The confidence level must be between 0 and 100 (exclusive).",
    "custom.error.points": "Curve points must be a whole number from 20 to 10000.",
    "custom.error.non_numeric": "Column {column} contains non-numeric values (first at source row {row}).",
    "custom.error.infinite": "Column {column} contains infinite values.",
    "custom.error.group_ambiguous": "Different group values look the same as text; make them distinct first.",
    "custom.error.groups_max": "Use at most 12 groups.",
    "custom.error.groups_none": "The group column has no values.",
    "custom.error.sd_positive": "The SD column needs positive values on every used row (source row {row}). Leave a cell empty to skip that row.",
    "custom.error.pairs_max": "The analysis supports up to 100,000 complete pairs.",
    "custom.error.undefined_start": "The equation is not defined with the starting values at X = {x} (source row {row}). Check divisions, logarithms and roots.",
    "custom.error.undefined_solution": "The equation is not defined at the solution at X = {x} (source row {row}). Check divisions, logarithms and roots.",
    "custom.error.undefined_curve": "The equation is not defined on the drawn curve at X = {x}.",
    "custom.error.no_pairs": "No complete X and Y pairs.",
    "custom.error.too_few_rows": "{n} complete rows cannot estimate {p} free coefficients; fix some coefficients or add data.",
    "custom.error.no_convergence": "The fit did not converge within {count} evaluations. Change the starting values or limits, or fix some coefficients.",
    "custom.error.rank": "The coefficients are not identifiable from these data (the Jacobian is rank deficient). Fix or remove coefficients, or check the equation.",
})
_IT.update({
    "custom.tab.variables": "Variabili", "custom.tab.output": "Risultati",
    "custom.field.Equation": "Equazione", "custom.field.Parameters": "Coefficienti", "custom.field.X": "X",
    "custom.field.Y": "Y", "custom.field.Group": "Gruppo", "custom.field.Weighting": "Pesatura",
    "custom.field.SD column": "Colonna SD", "custom.field.Confidence level (%)": "Livello di confidenza (%)",
    "custom.field.Curve points": "Punti della curva",
    "custom.weighting.unweighted": "Senza pesi", "custom.weighting.inverse_variance": "Varianza inversa (colonna)",
    "custom.preview": "Formula", "custom.check": "Verifica equazione", "custom.check_ok": "L'equazione è valida e definita ai valori iniziali.",
    "custom.grammar": "Usa X, i coefficienti elencati in Coefficienti, pi, e, numeri, + - * / ^ ( ) e le funzioni "
                      "{functions}.",
    "custom.add": "Aggiungi", "custom.remove": "Rimuovi", "custom.from_equation": "Aggiungi dall'equazione",
    "custom.start": "Valore iniziale", "custom.value": "Valore fissato", "custom.fixed_hint": "Fisso (mantieni questo valore, non stimare)",
    "custom.parameters_note": "Lascia vuoto un limite per non imporlo. Un coefficiente fisso è usato come scritto e non viene stimato.",
    "custom.column.name": "Nome", "custom.column.start": "Iniziale / valore", "custom.column.fixed": "Fisso",
    "custom.column.lower": "Minimo", "custom.column.upper": "Massimo",
    "custom.group_prefix": "Gruppo {group}:",
    "custom.error.name_chars": "Il nome del coefficiente {name} deve essere formato da lettere, cifre e trattini bassi, e iniziare con una lettera.",
    "custom.error.name_long": "Il nome del coefficiente {name}… supera i 32 caratteri.",
    "custom.error.reserved": "{name} è riservato (X, Y, pi, e e i nomi delle funzioni non possono essere coefficienti).",
    "custom.error.too_long": "L'equazione supera i 1024 caratteri.",
    "custom.error.unexpected_long": "Carattere {char} inatteso alla posizione {position}. Usa numeri, X, i coefficienti, + - * / ^ ( ) e le funzioni {functions}.",
    "custom.error.unexpected": "Carattere {char} inatteso alla posizione {position}.",
    "custom.error.bad_number": "Numero non valido vicino alla posizione {position} (numeri complessi, esadecimali e attributi non sono supportati).",
    "custom.error.not_finite_number": "Il numero {number} non è finito.",
    "custom.error.too_many_nodes": "L'equazione ha più di 128 elementi.",
    "custom.error.too_deep": "L'equazione è annidata per più di 32 livelli.",
    "custom.error.function_call": "{name} è una funzione: scrivila con un argomento tra parentesi, per esempio {example}.",
    "custom.error.close_call": "Manca ) dopo l'argomento di {name}.",
    "custom.error.one_argument": "{name} accetta un solo argomento.",
    "custom.error.unknown_function": "{name} non è una funzione disponibile. Funzioni: {functions}.",
    "custom.error.y_in_equation": "Y è la risposta e non può comparire nell'equazione.",
    "custom.error.undeclared": "{name} non è dichiarato come coefficiente. Aggiungilo ai Coefficienti o controlla l'ortografia (i nomi distinguono maiuscole e minuscole).",
    "custom.error.close_paren": "Manca ) per chiudere una parentesi.",
    "custom.error.ends_early": "L'equazione finisce troppo presto: manca qualcosa dopo la posizione {position}.",
    "custom.error.missing_value": "Manca il valore di {name}.",
    "custom.error.empty": "Scrivi un'equazione, per esempio A + B*X.",
    "custom.error.too_many_parameters": "Usa al massimo 12 coefficienti.",
    "custom.error.distinct_names": "I nomi dei coefficienti devono essere distinti.",
    "custom.error.unused": "L'equazione non usa {names}. Rimuovi il coefficiente o aggiungilo all'equazione.",
    "custom.error.parameter_list": "I coefficienti devono essere un elenco.",
    "custom.error.parameter_record": "Ogni coefficiente ha bisogno di un nome, di un valore iniziale e dei suoi limiti.",
    "custom.error.duplicate": "Il coefficiente {name} compare più di una volta.",
    "custom.error.fixed_flag": "{name}: Fisso deve essere vero o falso.",
    "custom.error.value_number": "{name}: il valore deve essere un numero finito.",
    "custom.error.start_number": "{name}: il valore iniziale deve essere un numero finito.",
    "custom.error.limit_order": "{name}: il limite minimo deve essere minore del massimo.",
    "custom.error.value_outside": "{name}: il valore {value} è fuori dai suoi limiti.",
    "custom.error.start_outside": "{name}: il valore iniziale {value} è fuori dai suoi limiti.",
    "custom.error.lower_number": "{name}: il limite minimo deve essere un numero finito oppure vuoto.",
    "custom.error.upper_number": "{name}: il limite massimo deve essere un numero finito oppure vuoto.",
    "custom.error.column": "Scegli una colonna esistente per {field}.",
    "custom.error.distinct_xy": "Scegli colonne diverse per X e Y.",
    "custom.error.group_column": "Il gruppo deve essere una colonna esistente diversa da X e Y.",
    "custom.error.weighting": "Scegli Senza pesi oppure Varianza inversa (colonna).",
    "custom.error.sd_choose": "Scegli la colonna con le deviazioni standard relative.",
    "custom.error.sd_differ": "La colonna SD deve essere diversa da X, Y e Gruppo.",
    "custom.error.level": "Il livello di confidenza deve essere compreso tra 0 e 100 (estremi esclusi).",
    "custom.error.points": "I punti della curva devono essere un intero da 20 a 10000.",
    "custom.error.non_numeric": "La colonna {column} contiene valori non numerici (prima riga sorgente {row}).",
    "custom.error.infinite": "La colonna {column} contiene valori infiniti.",
    "custom.error.group_ambiguous": "Valori diversi del gruppo risultano uguali come testo: rendili distinti prima.",
    "custom.error.groups_max": "Usa al massimo 12 gruppi.",
    "custom.error.groups_none": "La colonna dei gruppi non ha valori.",
    "custom.error.sd_positive": "La colonna SD richiede valori positivi in ogni riga usata (riga sorgente {row}). Lascia vuota una cella per saltare quella riga.",
    "custom.error.pairs_max": "L'analisi supporta fino a 100.000 coppie complete.",
    "custom.error.undefined_start": "L'equazione non è definita con i valori iniziali in X = {x} (riga sorgente {row}). Controlla divisioni, logaritmi e radici.",
    "custom.error.undefined_solution": "L'equazione non è definita nella soluzione in X = {x} (riga sorgente {row}). Controlla divisioni, logaritmi e radici.",
    "custom.error.undefined_curve": "L'equazione non è definita sulla curva disegnata in X = {x}.",
    "custom.error.no_pairs": "Nessuna coppia completa di X e Y.",
    "custom.error.too_few_rows": "{n} righe complete non bastano a stimare {p} coefficienti liberi: fissa alcuni coefficienti o aggiungi dati.",
    "custom.error.no_convergence": "Il fit non è convergente entro {count} valutazioni. Cambia i valori iniziali o i limiti, oppure fissa alcuni coefficienti.",
    "custom.error.rank": "I coefficienti non sono identificabili da questi dati (lo Jacobiano ha rango incompleto). Fissa o rimuovi coefficienti, oppure controlla l'equazione.",
})

# Conditional equation syntax (0.81) of Fit custom equation and Global fit custom equation. The
# conditional.error.* texts are the exact engine messages with placeholders; recipe values stay English.
_EN.update({
    "conditional.field.syntax": "Equation syntax",
    "conditional.choice.arithmetic": "Arithmetic", "conditional.choice.conditional": "Conditional",
    "conditional.guide": ("Conditional: if(condition, value if true, value if false), also nested. Compare numbers "
                          "with < <= > >= == != and combine conditions with not, and, or (in this order); "
                          "write (0<X) and (X<1), not 0<X<1. Each branch is computed only where it applies. "
                          "A coefficient inside a condition is a known threshold: mark it Fixed. Change points "
                          "are not estimated."),
    "conditional.examples": "Examples (select to copy, or Insert at the cursor):",
    "conditional.insert": "Insert",
    "conditional.error.compare_hint": "Unexpected {char} at position {position}. Compare with < <= > >= == or != inside if(...).",
    "conditional.error.needs_conditional": "Unexpected {char} at position {position}. Comparisons and if(...) need the Conditional equation syntax.",
    "conditional.error.not_a_number": "A comparison is not a number ({operator} at position {position}). Use comparisons only as the condition of if(condition, value if true, value if false).",
    "conditional.error.word": "{word} combines conditions: use it only inside the condition of if(condition, value if true, value if false).",
    "conditional.error.if_call": "if is the conditional: write if(condition, value if true, value if false).",
    "conditional.error.arity": "if takes exactly three arguments: if(condition, value if true, value if false).",
    "conditional.error.close_if": "Missing ) after the arguments of if.",
    "conditional.error.no_comparison": "A condition needs a comparison such as X < T (use < <= > >= == or !=); none was found before position {position}.",
    "conditional.error.no_comparison_end": "A condition needs a comparison such as X < T (use < <= > >= == or !=); the equation ends before one.",
    "conditional.error.chained": "Chained comparisons such as 0<X<1 are not supported ({operator} at position {position}). Join two comparisons with and, as in (0<X) and (X<1).",
    "conditional.error.reserved": "{name} is a word of the Conditional syntax and cannot be a coefficient there. Rename the coefficient, or choose Arithmetic.",
    "conditional.error.syntax": "Choose Arithmetic or Conditional.",
    "conditional.error.condition_row": "A condition of if(...) is not defined at X = {x} (source row {row}): one side of a comparison is not a finite number. Check divisions, logarithms and roots in the condition.",
    "conditional.error.condition": "A condition of if(...) is not defined at X = {x}: one side of a comparison is not a finite number. Check divisions, logarithms and roots in the condition.",
    "conditional.error.condition_curve": "A condition of if(...) is not defined on the drawn curve at X = {x}.",
    "conditional.error.free_threshold": "{names} appears in a condition of if(...) and must be Fixed: this fit uses known thresholds and does not estimate change points. Tick Fixed and type the threshold value.",
    "conditional.error.free_shared": "{names} appears in a condition of if(...) and must be Fixed: a shared coefficient cannot be a threshold to estimate. This fit uses known thresholds and does not estimate change points.",
    "conditional.error.free_series": "{names} appears in a condition of if(...) and is not fixed for series {series}: this fit uses known thresholds and does not estimate change points. Mark it Fixed, or give it a fixed value for every series in Series constraints.",
})
_IT.update({
    "conditional.field.syntax": "Sintassi dell'equazione",
    "conditional.choice.arithmetic": "Aritmetica", "conditional.choice.conditional": "Condizionale",
    "conditional.guide": ("Condizionale: if(condizione, valore se vera, valore se falsa), anche annidato. Confronta "
                          "numeri con < <= > >= == != e combina le condizioni con not, and, or (in quest'ordine); "
                          "scrivi (0<X) and (X<1), non 0<X<1. Ogni ramo è calcolato solo dove vale. Un "
                          "coefficiente dentro una condizione è una soglia nota: segnalo come Fisso. I punti di "
                          "cambio non vengono stimati."),
    "conditional.examples": "Esempi (seleziona per copiare, o Inserisci nel punto del cursore):",
    "conditional.insert": "Inserisci",
    "conditional.error.compare_hint": "{char} inatteso alla posizione {position}. Confronta con < <= > >= == o != dentro if(...).",
    "conditional.error.needs_conditional": "{char} inatteso alla posizione {position}. Confronti e if(...) richiedono la sintassi Condizionale.",
    "conditional.error.not_a_number": "Un confronto non è un numero ({operator} alla posizione {position}). Usa i confronti solo come condizione di if(condizione, valore se vera, valore se falsa).",
    "conditional.error.word": "{word} combina condizioni: usalo solo dentro la condizione di if(condizione, valore se vera, valore se falsa).",
    "conditional.error.if_call": "if è il condizionale: scrivi if(condizione, valore se vera, valore se falsa).",
    "conditional.error.arity": "if vuole esattamente tre argomenti: if(condizione, valore se vera, valore se falsa).",
    "conditional.error.close_if": "Manca ) dopo gli argomenti di if.",
    "conditional.error.no_comparison": "Una condizione richiede un confronto come X < T (usa < <= > >= == o !=); non ce n'è prima della posizione {position}.",
    "conditional.error.no_comparison_end": "Una condizione richiede un confronto come X < T (usa < <= > >= == o !=); l'equazione finisce prima.",
    "conditional.error.chained": "I confronti concatenati come 0<X<1 non sono ammessi ({operator} alla posizione {position}). Unisci due confronti con and, come in (0<X) and (X<1).",
    "conditional.error.reserved": "{name} è una parola della sintassi Condizionale e lì non può essere un coefficiente. Rinomina il coefficiente o scegli Aritmetica.",
    "conditional.error.syntax": "Scegli Aritmetica o Condizionale.",
    "conditional.error.condition_row": "Una condizione di if(...) non è definita in X = {x} (riga sorgente {row}): un lato del confronto non è un numero finito. Controlla divisioni, logaritmi e radici nella condizione.",
    "conditional.error.condition": "Una condizione di if(...) non è definita in X = {x}: un lato del confronto non è un numero finito. Controlla divisioni, logaritmi e radici nella condizione.",
    "conditional.error.condition_curve": "Una condizione di if(...) non è definita sulla curva disegnata in X = {x}.",
    "conditional.error.free_threshold": "{names} compare in una condizione di if(...) e deve essere Fisso: questo fit usa soglie note e non stima punti di cambio. Spunta Fisso e scrivi il valore della soglia.",
    "conditional.error.free_shared": "{names} compare in una condizione di if(...) e deve essere Fisso: un coefficiente condiviso non può essere una soglia da stimare. Questo fit usa soglie note e non stima punti di cambio.",
    "conditional.error.free_series": "{names} compare in una condizione di if(...) e non è fisso per la serie {series}: questo fit usa soglie note e non stima punti di cambio. Segnalalo come Fisso, oppure dagli un valore fisso per ogni serie in Vincoli di serie.",
})

# Global fit custom equation. gfit.error.* texts are the engine sentences that Fit custom equation does not already use.
_EN.update({
    "gfit.tab.variables": "Variables", "gfit.tab.equation": "Equation", "gfit.tab.parameters": "Parameters",
    "gfit.tab.series": "Series constraints", "gfit.tab.output": "Output",
    "gfit.field.X": "X", "gfit.field.Y": "Y", "gfit.field.Group": "Group", "gfit.field.Equation": "Equation",
    "gfit.field.Parameters": "Parameters", "gfit.field.Series constraints": "Series constraints",
    "gfit.field.Weighting": "Weighting", "gfit.field.SD column": "SD column",
    "gfit.field.Confidence level (%)": "Confidence level (%)", "gfit.field.Curve points": "Curve points",
    "gfit.weighting.unweighted": "Unweighted", "gfit.weighting.inverse_variance": "Inverse variance (column)",
    "gfit.check_ok": "The equation is valid and defined at the starting values.",
    "gfit.scope.local": "Local", "gfit.scope.shared": "Shared", "gfit.scope.fixed": "Fixed",
    "gfit.column.name": "Name", "gfit.column.scope": "Local / shared", "gfit.column.start": "Start / value",
    "gfit.column.lower": "Lower", "gfit.column.upper": "Upper",
    "gfit.add": "Add", "gfit.remove": "Remove", "gfit.from_equation": "Add from equation",
    "gfit.start": "Starting value", "gfit.value": "Fixed value",
    "gfit.parameters_note": "Local estimates one value per series. Shared estimates one value for every series. "
                            "Fixed keeps the typed value. Leave a limit empty for no limit.",
    "gfit.unused": "Not used by the equation: {names}. Remove the coefficient or add it to the equation.",
    "gfit.series.title": "Override limits and values for one series.",
    "gfit.series.series": "Series", "gfit.series.clear": "Clear this series", "gfit.series.clear_all": "Clear all overrides",
    "gfit.series.blank": "A blank field inherits the common setting. A fixed value and a start apply only to a local "
                         "coefficient. Bounds also apply to a shared coefficient.",
    "gfit.series.outside": "outside selection",
    "gfit.series.none": "Select X, Y and Group on the Variables tab.",
    "gfit.series.parameter": "Coefficient", "gfit.series.fixed": "Fixed value", "gfit.series.lower": "Lower",
    "gfit.series.upper": "Upper", "gfit.series.initial": "Start",
    "gfit.series.leftover": "Overrides remain for {names}. Remove them or restore the coefficient.",
    "gfit.series.outside_list": "Overrides remain for series outside the selection: {names}.",
    "gfit.error.flag": "{name}: {flag} must be true or false.",
    "gfit.error.both": "{name}: a coefficient cannot be both fixed and shared.",
    "gfit.error.group_required": "Group is required and must be an existing column different from X and Y.",
    "gfit.error.constraints_list": "Series constraints must be a list of series records.",
    "gfit.error.constraints_record": "Invalid series constraint record.",
    "gfit.error.constraints_duplicate": "Duplicate series constraint record for {label}.",
    "gfit.error.constraints_parameters": "Invalid parameters for series {label}.",
    "gfit.error.series_label": "A series label must be text or a finite number.",
    "gfit.error.series_unknown": "Series {label} is not among the series with complete rows. Remove that override or correct the name.",
    "gfit.error.series_shape": "Series {label}: specify overrides by coefficient.",
    "gfit.error.series_coefficient": "Series {label}, {name} is not a coefficient of this equation. Remove the override or restore the coefficient.",
    "gfit.error.series_keys": "Series {label}, {name}: use only fixed, lower, upper and initial.",
    "gfit.error.series_shared_override": "Series {label}, {name}: a shared coefficient cannot have its own fixed value or starting value. Set the common value on Parameters, or stop sharing it.",
    "gfit.error.series_already_fixed": "Series {label}, {name}: this coefficient is already fixed for every series. Remove the series override.",
    "gfit.error.series_limit_order": "Series {label}, {name}: the lower limit must be smaller than the upper limit.",
    "gfit.error.series_number": "Series {label}, {name}: {item} must be a finite number.",
    "gfit.error.series_fixed_and_initial": "Series {label}, {name}: a fixed coefficient does not need a starting value.",
    "gfit.error.series_fixed_outside": "Series {label}, {name}: the fixed value {value} lies outside its limits.",
    "gfit.error.series_start_outside": "Series {label}, {name}: the starting value {value} lies outside its limits.",
    "gfit.error.shared_overlap": "{name}: the shared limits do not overlap. Widen a series limit.",
    "gfit.error.shared_start": "{name}: the starting value {value} lies outside the shared limits. Change the start or the series limits.",
    "gfit.error.series_start_limits": "Series {label}, {name}: the starting value {value} lies outside the limits of this series.",
    "gfit.error.interior": "The limits leave no usable interior starting value.",
    "gfit.error.budget": "The global fit exceeds the dense Jacobian budget. Use fewer rows or share more coefficients.",
    "gfit.error.convergence": "The fit did not converge. Change the starting values or limits, or fix some coefficients.",
    "gfit.error.global_identifiability": "Global regression parameters are not identifiable from these observations.",
    "gfit.error.breakpoint_numeric": "Could not resolve the shared breakpoint profile numerically.",
    "gfit.error.breakpoint_budget": "Could not certify the minimum of the shared breakpoint profile.",
    "gfit.error.rss_range": "The residual sum of squares exceeds the numerical range.",
    "gfit.error.covariance_range": "The covariance of the global fit exceeds the numerical range.",
    "gfit.error.undefined_solution": "The equation is not defined at the solution.",
    "gfit.error.two_series": "Global fitting needs at least two series with complete observations.",
})
_IT.update({
    "gfit.tab.variables": "Variabili", "gfit.tab.equation": "Equazione", "gfit.tab.parameters": "Coefficienti",
    "gfit.tab.series": "Vincoli di serie", "gfit.tab.output": "Risultati",
    "gfit.field.X": "X", "gfit.field.Y": "Y", "gfit.field.Group": "Gruppo", "gfit.field.Equation": "Equazione",
    "gfit.field.Parameters": "Coefficienti", "gfit.field.Series constraints": "Vincoli di serie",
    "gfit.field.Weighting": "Pesatura", "gfit.field.SD column": "Colonna SD",
    "gfit.field.Confidence level (%)": "Livello di confidenza (%)", "gfit.field.Curve points": "Punti della curva",
    "gfit.weighting.unweighted": "Senza pesi", "gfit.weighting.inverse_variance": "Varianza inversa (colonna)",
    "gfit.check_ok": "L'equazione è valida e definita ai valori iniziali.",
    "gfit.scope.local": "Locale", "gfit.scope.shared": "Condiviso", "gfit.scope.fixed": "Fisso",
    "gfit.column.name": "Nome", "gfit.column.scope": "Locale / condiviso", "gfit.column.start": "Iniziale / valore",
    "gfit.column.lower": "Minimo", "gfit.column.upper": "Massimo",
    "gfit.add": "Aggiungi", "gfit.remove": "Rimuovi", "gfit.from_equation": "Aggiungi dall'equazione",
    "gfit.start": "Valore iniziale", "gfit.value": "Valore fissato",
    "gfit.parameters_note": "Locale stima un valore per ogni serie. Condiviso stima un solo valore per tutte le serie. "
                            "Fisso mantiene il valore scritto. Lascia vuoto un limite per non imporlo.",
    "gfit.unused": "Non usati nell'equazione: {names}. Rimuovi il coefficiente o aggiungilo all'equazione.",
    "gfit.series.title": "Sovrascrivi limiti e valori di una serie.",
    "gfit.series.series": "Serie", "gfit.series.clear": "Azzera questa serie",
    "gfit.series.clear_all": "Azzera tutti i vincoli",
    "gfit.series.blank": "Un campo vuoto eredita l'impostazione comune. Il valore fisso e l'iniziale valgono solo per un "
                         "coefficiente locale. I limiti valgono anche per un coefficiente condiviso.",
    "gfit.series.outside": "fuori selezione",
    "gfit.series.none": "Scegli X, Y e Gruppo nella scheda Variabili.",
    "gfit.series.parameter": "Coefficiente", "gfit.series.fixed": "Valore fisso", "gfit.series.lower": "Minimo",
    "gfit.series.upper": "Massimo", "gfit.series.initial": "Iniziale",
    "gfit.series.leftover": "Restano vincoli per {names}. Rimuovili o ripristina il coefficiente.",
    "gfit.series.outside_list": "Restano vincoli per serie fuori selezione: {names}.",
    "gfit.error.flag": "{name}: {flag} deve essere vero o falso.",
    "gfit.error.both": "{name}: un coefficiente non può essere insieme fisso e condiviso.",
    "gfit.error.group_required": "Il gruppo è obbligatorio e deve essere una colonna esistente diversa da X e Y.",
    "gfit.error.constraints_list": "I vincoli di serie devono essere un elenco di schede.",
    "gfit.error.constraints_record": "Scheda di vincolo di serie non valida.",
    "gfit.error.constraints_duplicate": "Scheda di vincolo duplicata per la serie {label}.",
    "gfit.error.constraints_parameters": "Coefficienti non validi per la serie {label}.",
    "gfit.error.series_label": "L'etichetta di una serie deve essere testo o un numero finito.",
    "gfit.error.series_unknown": "La serie {label} non è tra le serie con righe complete. Rimuovi quel vincolo o correggi il nome.",
    "gfit.error.series_shape": "Serie {label}: indica i vincoli coefficiente per coefficiente.",
    "gfit.error.series_coefficient": "Serie {label}, {name} non è un coefficiente di questa equazione. Rimuovi il vincolo o ripristina il coefficiente.",
    "gfit.error.series_keys": "Serie {label}, {name}: usa solo fixed, lower, upper e initial.",
    "gfit.error.series_shared_override": "Serie {label}, {name}: un coefficiente condiviso non può avere un valore fisso o iniziale proprio. Imposta il valore comune nei Coefficienti, oppure smetti di condividerlo.",
    "gfit.error.series_already_fixed": "Serie {label}, {name}: questo coefficiente è già fisso per ogni serie. Rimuovi il vincolo della serie.",
    "gfit.error.series_limit_order": "Serie {label}, {name}: il limite minimo deve essere minore del massimo.",
    "gfit.error.series_number": "Serie {label}, {name}: {item} deve essere un numero finito.",
    "gfit.error.series_fixed_and_initial": "Serie {label}, {name}: un coefficiente fisso non ha bisogno di un valore iniziale.",
    "gfit.error.series_fixed_outside": "Serie {label}, {name}: il valore fisso {value} è fuori dai suoi limiti.",
    "gfit.error.series_start_outside": "Serie {label}, {name}: il valore iniziale {value} è fuori dai suoi limiti.",
    "gfit.error.shared_overlap": "{name}: i limiti condivisi non si sovrappongono. Allarga un limite di serie.",
    "gfit.error.shared_start": "{name}: il valore iniziale {value} è fuori dai limiti condivisi. Cambia l'iniziale o i limiti di serie.",
    "gfit.error.series_start_limits": "Serie {label}, {name}: il valore iniziale {value} è fuori dai limiti di questa serie.",
    "gfit.error.interior": "I limiti non lasciano un valore iniziale interno utilizzabile.",
    "gfit.error.budget": "Il fit globale supera il budget dello Jacobiano denso. Usa meno righe o condividi più coefficienti.",
    "gfit.error.convergence": "Il fit non è convergente. Cambia i valori iniziali o i limiti, oppure fissa alcuni coefficienti.",
    "gfit.error.global_identifiability": "Queste osservazioni non permettono di stimare tutti i parametri della regressione globale.",
    "gfit.error.breakpoint_numeric": "Non è possibile calcolare il profilo numerico del punto di cambio condiviso.",
    "gfit.error.breakpoint_budget": "Non è stato possibile verificare il minimo del profilo del punto di cambio condiviso.",
    "gfit.error.rss_range": "La somma dei quadrati dei residui supera l'intervallo numerico.",
    "gfit.error.covariance_range": "La covarianza del fit globale supera l'intervallo numerico.",
    "gfit.error.undefined_solution": "L'equazione non è definita nella soluzione.",
    "gfit.error.two_series": "Il fit globale richiede almeno due serie con osservazioni complete.",
})

# Global fit custom equation, 0.70: response bands and predictions for new X. Recipes keep the English keys and
# values; gfit.error.* are the engine sentences of global_uncertainty, matched with their placeholders.
_EN.update({
    "gfit.tab.response": "Response",
    "gfit.field.Curve band": "Curve band", "gfit.field.Response level (%)": "Response level (%)",
    "gfit.field.Band drawing": "Band drawing", "gfit.field.Predict responses": "Predict responses",
    "gfit.field.Query X": "Query X", "gfit.field.Query group": "Query group",
    "gfit.field.Query interval": "Query interval", "gfit.field.Query replicate count": "Query replicate count",
    "gfit.field.Allow extrapolation": "Allow extrapolation",
    "gfit.choice.none": "None", "gfit.choice.confidence": "Confidence (mean)",
    "gfit.choice.prediction": "Prediction (new observations)", "gfit.choice.filled": "Filled",
    "gfit.choice.lines": "Lines",
    "gfit.response.note": "Confidence is for the fitted mean response; Prediction is for new observations, so it "
                          "adds the residual variance. The curve band is for one new observation. For a query, "
                          "Query replicate count k gives the interval of the mean of k new observations (empty = 1). "
                          "Intervals are pointwise, at the response level, from the covariance of this one joint "
                          "fit; the Confidence level (%) on Output applies to the coefficients only. Query columns "
                          "never add observations to the fit.",
    "gfit.error.response_level": "The response level must be a number strictly between 0 and 100.",
    "gfit.error.band_choice": "Choose None, Confidence or Prediction for the curve band.",
    "gfit.error.band_weights": "Curve bands are available for Unweighted fits only. With an SD column the variance "
                               "of a new observation is not defined along the curve. Use Unweighted, or turn the band "
                               "off.",
    "gfit.error.band_unweighted": "Curve bands are available for Unweighted fits only.",
    "gfit.error.drawing_choice": "Choose Filled or Lines for the band drawing.",
    "gfit.error.flag_on_off": "{field} must be on or off.",
    "gfit.error.query_x_column": "Choose the column with the X values to predict.",
    "gfit.error.query_group_column": "Choose the column that assigns each new X to a series.",
    "gfit.error.query_group_same": "Query group must be a different column from Query X.",
    "gfit.error.query_interval_choice": "Choose None, Confidence or Prediction for the query interval.",
    "gfit.error.query_weights": "Intervals for new X values are available for Unweighted fits only. With an SD "
                                "column only the predicted values are given: choose None.",
    "gfit.error.query_k_column": "Choose an existing column for the replicate count, or leave it empty for k = 1.",
    "gfit.error.query_k_same": "The replicate count column must differ from Query X and Query group.",
    "gfit.error.query_x_infinite": "Column {column} contains infinite values (source row {row}).",
    "gfit.error.query_x_text": "Column {column} must hold real numbers; source row {row} contains {value}.",
    "gfit.error.query_k_value": "Column {column}: the replicate count must be a whole number from 1 to 2^53 "
                                "(source row {row} contains {value}).",
    "gfit.error.query_limit": "Predict at most {count} rows at a time.",
    "gfit.error.budget_bands": "The response bands exceed the uncertainty budget of {cells} cells. Use fewer curve "
                               "points.",
    "gfit.error.budget_bands_queries": "The response bands exceed the uncertainty budget of {cells} cells. Use fewer "
                                       "curve points or fewer queries.",
    "gfit.error.budget_queries": "The predictions exceed the uncertainty budget of {cells} cells. Use fewer query "
                                 "rows.",
})
_IT.update({
    "gfit.tab.response": "Bande e previsioni",
    "gfit.field.Curve band": "Banda della curva", "gfit.field.Response level (%)": "Livello della risposta (%)",
    "gfit.field.Band drawing": "Disegno della banda", "gfit.field.Predict responses": "Prevedi risposte",
    "gfit.field.Query X": "X da prevedere", "gfit.field.Query group": "Serie della previsione",
    "gfit.field.Query interval": "Intervallo della previsione", "gfit.field.Query replicate count": "Numero di repliche",
    "gfit.field.Allow extrapolation": "Consenti estrapolazione",
    "gfit.choice.none": "Nessuno", "gfit.choice.confidence": "Confidenza (media)",
    "gfit.choice.prediction": "Predizione (nuove osservazioni)", "gfit.choice.filled": "Area",
    "gfit.choice.lines": "Linee",
    "gfit.response.note": "Confidenza riguarda la risposta media prevista; Predizione riguarda nuove osservazioni e "
                          "aggiunge la varianza residua. La banda della curva vale per una nuova osservazione. Per "
                          "una previsione, il Numero di repliche k dà l'intervallo della media di k nuove "
                          "osservazioni (vuoto = 1). Gli intervalli sono puntuali, al livello della risposta, dalla "
                          "covarianza di questo unico fit congiunto; il Livello di confidenza (%) in Risultati vale "
                          "solo per i coefficienti. Le colonne delle previsioni non aggiungono osservazioni al fit.",
    "gfit.error.response_level": "Il livello della risposta deve essere un numero strettamente compreso tra 0 e 100.",
    "gfit.error.band_choice": "Scegli Nessuno, Confidenza o Predizione per la banda della curva.",
    "gfit.error.band_weights": "Le bande della curva sono disponibili solo per i fit senza pesi. Con una colonna SD la "
                               "varianza di una nuova osservazione non è definita lungo la curva. Usa Senza pesi "
                               "oppure disattiva la banda.",
    "gfit.error.band_unweighted": "Le bande della curva sono disponibili solo per i fit senza pesi.",
    "gfit.error.drawing_choice": "Scegli Area o Linee per il disegno della banda.",
    "gfit.error.flag_on_off": "{field}: scegli attivo o disattivo.",
    "gfit.error.query_x_column": "Scegli la colonna con le X da prevedere.",
    "gfit.error.query_group_column": "Scegli la colonna che assegna ogni nuova X a una serie.",
    "gfit.error.query_group_same": "La serie della previsione deve essere una colonna diversa da X da prevedere.",
    "gfit.error.query_interval_choice": "Scegli Nessuno, Confidenza o Predizione per l'intervallo della previsione.",
    "gfit.error.query_weights": "Gli intervalli per nuove X sono disponibili solo per i fit senza pesi. Con una "
                                "colonna SD si ottengono solo i valori previsti: scegli Nessuno.",
    "gfit.error.query_k_column": "Scegli una colonna esistente per il numero di repliche, oppure lasciala vuota per "
                                 "k = 1.",
    "gfit.error.query_k_same": "La colonna del numero di repliche deve essere diversa da X da prevedere e dalla serie "
                               "della previsione.",
    "gfit.error.query_x_infinite": "La colonna {column} contiene valori infiniti (riga sorgente {row}).",
    "gfit.error.query_x_text": "La colonna {column} deve contenere numeri reali; la riga sorgente {row} contiene "
                               "{value}.",
    "gfit.error.query_k_value": "Colonna {column}: il numero di repliche deve essere un intero da 1 a 2^53 (la riga "
                                "sorgente {row} contiene {value}).",
    "gfit.error.query_limit": "Prevedi al massimo {count} righe alla volta.",
    "gfit.error.budget_bands": "Le bande della risposta superano il limite di calcolo di {cells} celle. Usa meno "
                               "punti della curva.",
    "gfit.error.budget_bands_queries": "Le bande della risposta superano il limite di calcolo di {cells} celle. Usa "
                                       "meno punti della curva o meno previsioni.",
    "gfit.error.budget_queries": "Le previsioni superano il limite di calcolo di {cells} celle. Usa meno righe da "
                                 "prevedere.",
})

# Ordinal trend after ordinary one-way ANOVA. English text matches the engine fallbacks.
_EN.update({
    "analysis.trend.heading.trend": "Linear trend",
    "analysis.trend.heading.order": "Trend group order",
    "analysis.trend.up": "Up",
    "analysis.trend.down": "Down",
    "analysis.trend.note.positions": "Scores are equally spaced positions. Group titles are not doses.",
    "analysis.trend.removed": "removed",
    "analysis.trend.added": "new",
    "analysis.trend.review": "Review the order. Removed: {removed}. New: {added}.",
    "analysis.trend.kind.number": "number",
    "analysis.trend.kind.text": "text",
    "analysis.trend.error.order_shape": "Trend group order must list each level as text or a finite number.",
    "analysis.trend.error.duplicate": "Trend group order lists the same level more than once.",
    "analysis.trend.error.levels": "Trend group order must list each remaining level once. Review {levels}.",
    "analysis.trend.error.identity": "Linear trend cannot use this group level. Turn the trend off or remove the unsupported level.",
    "analysis.trend.error.degrees": "Linear trend needs at least two groups and residual degrees of freedom.",
    "analysis.trend.error.numeric": "Linear trend is outside the supported numeric range.",
    "analysis.trend.error.variance": "Linear trend needs a positive pooled variance.",
    "analysis.trend.error.method": "Linear trend requires an ordinary independent ANOVA.",
    "analysis.trend.note.planned": "The linear and nonlinear tests are planned contrasts and are not adjusted for multiplicity. "
                                   "The slope is the change in the response for one group position, not for a dose written in the title.",
    "analysis.trend.note.flat": "The group means do not differ, so R² alerting is not available.",
    "analysis.trend.note.few_groups": "The nonlinear test is published from four groups upward.",
})
_IT.update({
    "analysis.trend.heading.trend": "Trend lineare",
    "analysis.trend.heading.order": "Ordine dei gruppi del trend",
    "analysis.trend.up": "Su",
    "analysis.trend.down": "Giù",
    "analysis.trend.note.positions": "I punteggi sono posizioni equidistanti. I titoli dei gruppi non sono dosi.",
    "analysis.trend.removed": "rimosso",
    "analysis.trend.added": "nuovo",
    "analysis.trend.review": "Rivedi l'ordine. Rimossi: {removed}. Nuovi: {added}.",
    "analysis.trend.kind.number": "numero",
    "analysis.trend.kind.text": "testo",
    "analysis.trend.error.order_shape": "L'ordine dei gruppi del trend deve elencare ogni livello come testo o come numero finito.",
    "analysis.trend.error.duplicate": "L'ordine dei gruppi del trend elenca lo stesso livello più di una volta.",
    "analysis.trend.error.levels": "L'ordine dei gruppi del trend deve elencare ogni livello rimasto una sola volta. Rivedi {levels}.",
    "analysis.trend.error.identity": "Il trend lineare non può usare questo livello di gruppo. Spegni il trend o rimuovi il livello non supportato.",
    "analysis.trend.error.degrees": "Il trend lineare richiede almeno due gruppi e gradi di libertà residui.",
    "analysis.trend.error.numeric": "Il trend lineare è fuori dall'intervallo numerico supportato.",
    "analysis.trend.error.variance": "Il trend lineare richiede una varianza pooled positiva.",
    "analysis.trend.error.method": "Il trend lineare richiede un'ANOVA ordinaria su gruppi indipendenti.",
    "analysis.trend.note.planned": "I test lineare e non lineare sono contrasti pianificati e non sono corretti di nuovo per la molteplicità. "
                                   "La pendenza è la variazione della risposta per una posizione di gruppo, non per una dose scritta nel titolo.",
    "analysis.trend.note.flat": "Le medie dei gruppi non differiscono, quindi R² alerting non è disponibile.",
    "analysis.trend.note.few_groups": "Il test non lineare è pubblicato da quattro gruppi in su.",
})

# Optional nonlinear-fit diagnostics. English text matches the engine fallbacks.
_EN.update({
    "analysis.fit.heading.runs": "Runs test",
    "analysis.fit.heading.replicates": "Replicate lack of fit",
    "analysis.fit.heading.residuals": "Residuals versus X",
    "analysis.fit.note.diagnostics": "The runs test and the replicate lack-of-fit test require an unweighted fit. "
                                     "Residuals versus X shows the raw residuals.",
    "analysis.fit.error.unweighted": "This diagnostic requires unweighted fitting.",
    "analysis.fit.runs.nonfinite": "Runs test needs finite X values and finite residuals.",
    "analysis.fit.runs.duplicate": "X values are repeated. Use the replicate lack-of-fit test instead of the runs test.",
    "analysis.fit.runs.order": "X values are not strictly increasing. Reorder the source rows and calculate again.",
    "analysis.fit.runs.budget": "Runs test uses an exact distribution and is available for up to 2000 fitted rows.",
    "analysis.fit.runs.domain": "Runs test needs more than five non-zero residuals and at least two of each sign.",
    "analysis.fit.runs.available": "Exact lower tail conditional on the sign counts. This does not prove that the errors are independent.",
    "analysis.fit.lof.parameters": "Replicate lack of fit needs a nonnegative whole number of free parameters.",
    "analysis.fit.lof.nonfinite": "Replicate lack of fit needs finite X values, observations and predictions.",
    "analysis.fit.lof.inconsistent": "Predictions at the same X do not agree, so lack of fit was not calculated.",
    "analysis.fit.lof.residuals": "The stored residuals do not agree with the fit, so lack of fit was not calculated.",
    "analysis.fit.lof.negative": "The lack-of-fit sum of squares is negative beyond the numeric tolerance.",
    "analysis.fit.lof.no_replicates": "Replicate lack of fit needs repeated X values.",
    "analysis.fit.lof.no_degrees": "Replicate lack of fit needs more distinct X values than free parameters.",
    "analysis.fit.lof.zero_both": "Pure error is zero and lack of fit is zero, so F and p are not available.",
    "analysis.fit.lof.zero_pure": "Pure error is zero while lack of fit is positive, so F and p are not available.",
    "analysis.fit.lof.available": "Comparison of lack of fit with the variation among replicates.",
    "analysis.fit.lof.clamped": "A tiny negative lack-of-fit sum of squares was set to zero.",
    "analysis.fit.lof.note": "The F reference is exact for a regular linear model with independent normal "
                             "homoscedastic errors. For a nonlinear mean it is an approximate diagnostic. "
                             "A p value that is not small does not show that the curve is correct.",
})
_IT.update({
    "analysis.fit.heading.runs": "Test delle sequenze",
    "analysis.fit.heading.replicates": "Mancato adattamento tra repliche",
    "analysis.fit.heading.residuals": "Residui rispetto a X",
    "analysis.fit.note.diagnostics": "Il runs test e il test di lack of fit sulle repliche richiedono un fit senza pesi. "
                                     "Residui contro X mostra i residui grezzi.",
    "analysis.fit.error.unweighted": "Questa diagnostica richiede un fit senza pesi.",
    "analysis.fit.runs.nonfinite": "Il runs test richiede valori di X e residui finiti.",
    "analysis.fit.runs.duplicate": "I valori di X sono ripetuti. Usa il test di lack of fit sulle repliche al posto del runs test.",
    "analysis.fit.runs.order": "I valori di X non sono strettamente crescenti. Riordina le righe di origine e calcola di nuovo.",
    "analysis.fit.runs.budget": "Il runs test usa una distribuzione esatta ed è disponibile fino a 2000 righe del fit.",
    "analysis.fit.runs.domain": "Il runs test richiede più di cinque residui non nulli e almeno due per ciascun segno.",
    "analysis.fit.runs.available": "Coda inferiore esatta condizionata ai conteggi dei segni. Questo non dimostra che gli errori siano indipendenti.",
    "analysis.fit.lof.parameters": "Il lack of fit sulle repliche richiede un numero intero non negativo di parametri liberi.",
    "analysis.fit.lof.nonfinite": "Il lack of fit sulle repliche richiede X, osservazioni e previsioni finite.",
    "analysis.fit.lof.inconsistent": "Le previsioni allo stesso X non coincidono, quindi il lack of fit non è stato calcolato.",
    "analysis.fit.lof.residuals": "I residui salvati non coincidono con il fit, quindi il lack of fit non è stato calcolato.",
    "analysis.fit.lof.negative": "La somma dei quadrati di lack of fit è negativa oltre la tolleranza numerica.",
    "analysis.fit.lof.no_replicates": "Il lack of fit sulle repliche richiede valori di X ripetuti.",
    "analysis.fit.lof.no_degrees": "Il lack of fit sulle repliche richiede più valori distinti di X che parametri liberi.",
    "analysis.fit.lof.zero_both": "L'errore puro è zero e il lack of fit è zero, quindi F e p non sono disponibili.",
    "analysis.fit.lof.zero_pure": "L'errore puro è zero mentre il lack of fit è positivo, quindi F e p non sono disponibili.",
    "analysis.fit.lof.available": "Confronto del lack of fit con la variazione fra le repliche.",
    "analysis.fit.lof.clamped": "Una somma dei quadrati di lack of fit negativa e minuscola è stata posta a zero.",
    "analysis.fit.lof.note": "Il riferimento F è esatto per un modello lineare regolare con errori normali indipendenti "
                             "e omoschedastici. Per una media non lineare è una diagnostica approssimata. "
                             "Un valore p non piccolo non dimostra che la curva sia corretta.",
})

# Independent native arrowheads and hatch fills. Recipe values stay canonical.
_EN.update({
    "shape.arrow_heads": "Line endings", "shape.arrow_style": "Ending style", "shape.arrow_size": "Ending size (pt)",
    "shape.hatch": "Fill pattern", "shape.option.none": "None", "shape.option.start": "At start",
    "shape.option.end": "At end", "shape.option.both": "At both ends", "shape.option.open": "Open",
    "shape.option.filled": "Filled", "shape.option.diagonal": "Diagonal", "shape.option.cross": "Crosshatch",
    "shape.option.dots": "Dots", "shape.option.arrow": "Arrow",
    "shape.error.arrow_heads": "Choose a valid arrowhead direction.",
    "shape.option.capped_line": "Capped line", "shape.option.cap": "Perpendicular cap",
    "shape.error.arrow_style": "Choose open or filled arrowheads, or perpendicular caps.",
    "shape.error.arrow_size": "Enter an arrowhead size between 3 and 40 points.",
    "shape.error.hatch": "Choose a valid fill pattern.",
})
_IT.update({
    "shape.arrow_heads": "Terminali della linea", "shape.arrow_style": "Stile dei terminali", "shape.arrow_size": "Dimensione terminali (pt)",
    "shape.hatch": "Motivo riempimento", "shape.option.none": "Nessuno", "shape.option.start": "All'inizio",
    "shape.option.end": "Alla fine", "shape.option.both": "A entrambe le estremità", "shape.option.open": "Aperte",
    "shape.option.filled": "Piene", "shape.option.diagonal": "Diagonale", "shape.option.cross": "Incrociato",
    "shape.option.dots": "Punti", "shape.option.arrow": "Freccia",
    "shape.error.arrow_heads": "Scegli una direzione valida per le punte della freccia.",
    "shape.option.capped_line": "Linea con terminali", "shape.option.cap": "Barra perpendicolare",
    "shape.error.arrow_style": "Scegli punte aperte o piene, oppure barre perpendicolari.",
    "shape.error.arrow_size": "Inserisci una dimensione delle punte tra 3 e 40 punti.",
    "shape.error.hatch": "Scegli un motivo di riempimento valido.",
})

_EN.update({
    "shape.page.appearance": "Appearance", "shape.page.position": "Position",
    "shape.group.stroke": "Line / border", "shape.group.fill": "Interior",
    "shape.group.endings": "Line endings", "shape.group.order": "Opacity and order",
})
_IT.update({
    "shape.page.appearance": "Aspetto", "shape.page.position": "Posizione",
    "shape.group.stroke": "Linea / contorno", "shape.group.fill": "Interno",
    "shape.group.endings": "Terminali della linea", "shape.group.order": "Opacità e ordine",
})

_EN.update({
    'shape.context.format':'Format object…', 'shape.context.color_line':'Line color…',
    'shape.context.color_area':'Border color…', 'shape.context.width_line':'Line thickness',
    'shape.context.width_area':'Border thickness', 'shape.context.style_line':'Line style',
    'shape.context.style_area':'Border style', 'shape.context.fill_color':'Fill color…',
    'shape.context.no_fill':'No fill', 'shape.context.duplicate':'Duplicate object',
    'shape.context.remove':'Remove object', 'shape.context.front':'Bring drawing to front',
    'shape.context.back':'Send drawing to back', 'shape.context.missing':'The drawing is no longer available.',
    'shape.context.invalid':'Choose a supported drawing action.',
})
_IT.update({
    'shape.context.format':'Formatta oggetto…', 'shape.context.color_line':'Colore linea…',
    'shape.context.color_area':'Colore contorno…', 'shape.context.width_line':'Spessore linea',
    'shape.context.width_area':'Spessore contorno', 'shape.context.style_line':'Stile linea',
    'shape.context.style_area':'Stile contorno', 'shape.context.fill_color':'Colore riempimento…',
    'shape.context.no_fill':'Nessun riempimento', 'shape.context.duplicate':'Duplica oggetto',
    'shape.context.remove':'Elimina oggetto', 'shape.context.front':'Porta il disegno in primo piano',
    'shape.context.back':'Porta il disegno sullo sfondo', 'shape.context.missing':'Il disegno non è più disponibile.',
    'shape.context.invalid':'Scegli un’azione valida per il disegno.',
})

# Direct drawing uses independent explicit plot-coordinate conventions.
_EN.update({
    "shape.canvas.manage": "Manage shapes…", "shape.canvas.select": "Select / move shapes",
    "shape.canvas.line": "Draw line", "shape.canvas.arrow": "Draw arrow",
    "shape.canvas.rectangle": "Draw rectangle", "shape.canvas.ellipse": "Draw ellipse",
    "shape.canvas.stop": "Stop drawing", "shape.canvas.off": "Drawing mode off.",
    "shape.canvas.help": "Drag to move; Ctrl: horizontal, Shift: vertical. Arrows: 1 px, Ctrl+arrows: 10 px. Delete removes, Esc cancels.",
    "shape.canvas.draw_help": "Drag inside the plot to draw. Ctrl makes a square/circle; Shift keeps the tool; Esc cancels.",
    "shape.canvas.invalid": "Keep the shape within its coordinate and axis limits. The change was cancelled.",
    "shape.canvas.changed": "Shape updated. Undo/Redo affects shapes on this graph.",
    "shape.canvas.undo": "Undid shape edit.", "shape.canvas.redo": "Redid shape edit.",
})
_IT.update({
    "shape.canvas.manage": "Gestisci forme…", "shape.canvas.select": "Seleziona / sposta forme",
    "shape.canvas.line": "Disegna linea", "shape.canvas.arrow": "Disegna freccia",
    "shape.canvas.rectangle": "Disegna rettangolo", "shape.canvas.ellipse": "Disegna ellisse",
    "shape.canvas.stop": "Termina disegno", "shape.canvas.off": "Modalità disegno disattivata.",
    "shape.canvas.help": "Trascina per spostare; Ctrl: orizzontale, Maiusc: verticale. Frecce: 1 px, Ctrl+frecce: 10 px. Canc elimina, Esc annulla.",
    "shape.canvas.draw_help": "Trascina nel grafico. Ctrl crea quadrati/cerchi; Maiusc mantiene lo strumento; Esc annulla.",
    "shape.canvas.invalid": "Mantieni la forma entro i limiti delle coordinate e degli assi. Modifica annullata.",
    "shape.canvas.changed": "Forma aggiornata. Annulla/Ripeti agisce sulle forme di questo grafico.",
    "shape.canvas.undo": "Modifica della forma annullata.", "shape.canvas.redo": "Modifica della forma ripristinata.",
})

_EN.update({
    "ttest.field.design": "Design",
    "ttest.field.input": "Sample format",
    "ttest.field.first": "First measurement",
    "ttest.field.second": "Second measurement",
    "ttest.field.level": "Confidence level (%)",
    "ttest.field.alternative": "Alternative for first − second",
    "ttest.field.reverse": "Reverse first and second samples",
    "ttest.field.details": "Show paired t-test details",
    "ttest.input.grouped": "One measurement and a group column",
    "ttest.input.columns": "Two measurement columns",
    "ttest.side.two": "Two-sided",
    "ttest.side.greater": "Difference greater than zero",
    "ttest.side.less": "Difference less than zero",
    "ttest.design.paired": "Paired",
    "ttest.design.one": "One-sample",
    "ttest.ci.caption": "Mean and {level}% CI",
    "ttest.plot.measurements": "Measurements",
    "ttest.plot.pairs": "Matched observations",
    "ttest.plot.differences": "Differences",
    "ttest.plot.pair_number": "Pair number",
    "ttest.plot.correlation": "Pair correlation",
    "ttest.pairs.table": "Paired differences",
    "ttest.pairs.subject": "Subject",
    "ttest.pairs.difference": "Difference",
    "ttest.plot.effect": "Paired effect",
    "ttest.error.design": "Choose a t-test design.",
    "ttest.error.format": "Choose a sample format.",
    "ttest.error.level": "The confidence level must be strictly between 0 and 100.",
    "ttest.error.direction": "Choose the direction of the alternative.",
    "ttest.error.column": "Choose a column for this field.",
    "ttest.error.distinct": "Choose distinct columns for the t-test.",
    "ttest.error.subject": "A subject has more than one complete pair.",
})
_IT.update({
    "ttest.field.design": "Disegno",
    "ttest.field.input": "Disposizione dei campioni",
    "ttest.field.first": "Prima misura",
    "ttest.field.second": "Seconda misura",
    "ttest.field.level": "Livello di confidenza (%)",
    "ttest.field.alternative": "Alternativa per prima − seconda",
    "ttest.field.reverse": "Inverti primo e secondo campione",
    "ttest.field.details": "Mostra i dettagli del t-test appaiato",
    "ttest.input.grouped": "Una colonna di misura e una di gruppo",
    "ttest.input.columns": "Due colonne di misura",
    "ttest.side.two": "Bilaterale",
    "ttest.side.greater": "Differenza maggiore di zero",
    "ttest.side.less": "Differenza minore di zero",
    "ttest.design.paired": "Appaiato",
    "ttest.design.one": "Un campione",
    "ttest.ci.caption": "Media e IC {level}%",
    "ttest.plot.measurements": "Misure",
    "ttest.plot.pairs": "Osservazioni appaiate",
    "ttest.plot.differences": "Differenze",
    "ttest.plot.pair_number": "Numero della coppia",
    "ttest.plot.correlation": "Correlazione delle coppie",
    "ttest.pairs.table": "Differenze appaiate",
    "ttest.pairs.subject": "Soggetto",
    "ttest.pairs.difference": "Differenza",
    "ttest.plot.effect": "Effetto appaiato",
    "ttest.error.design": "Scegli un disegno per il t-test.",
    "ttest.error.format": "Scegli la disposizione dei campioni.",
    "ttest.error.level": "Il livello di confidenza deve essere strettamente compreso tra 0 e 100.",
    "ttest.error.direction": "Scegli la direzione dell’ipotesi alternativa.",
    "ttest.error.column": "Scegli una colonna per questo campo.",
    "ttest.error.distinct": "Scegli colonne distinte per il t-test.",
    "ttest.error.subject": "Un soggetto ha più di una coppia completa.",
})

# Lognormal t-test: captions and choices on screen; recipes keep the English field names and values.
_EN.update({
    "ratio_t.tab.data": "Data", "ratio_t.tab.test": "Test and graph",
    "ratio_t.field.design": "Design", "ratio_t.field.first": "First column", "ratio_t.field.second": "Second column",
    "ratio_t.field.report": "Report ratio", "ratio_t.field.null": "Null ratio",
    "ratio_t.field.reference": "Hypothetical geometric mean", "ratio_t.field.level": "Confidence level (%)",
    "ratio_t.field.alternative": "Alternative", "ratio_t.field.base": "Log base", "ratio_t.field.graph": "Graph",
    "ratio_t.field.pairing": "Pairing correlation",
    "ratio_t.field.response": "Measurement", "ratio_t.field.group": "Group",
    "ratio_t.field.subject": "Subject", "ratio_t.field.first_group": "First group",
    "ratio_t.error.column": "Choose a column for {role}.",
    "ratio_t.error.existing_column": 'Choose an existing column for {role}: "{name}" is not in the worksheet.',
    "ratio_t.error.unique_columns": "Worksheet column names must be unique.",
    "ratio_t.error.distinct_columns": "Choose distinct columns for the lognormal t-test.",
    "ratio_t.error.levels": "The grouping column must contain exactly two levels.",
    "ratio_t.error.labels": "The two group labels must have different text.",
    "ratio_t.error.first_group": "Choose the first group from the two worksheet levels.",
    "ratio_t.error.duplicate": "Found duplicate subject/group measurements.",
    "ratio_t.error.pairs": "A paired test needs at least two complete pairs; {count} found.",
    "ratio_t.error.group_count": 'Group "{name}" needs at least two positive observations; {count} found.',
    "ratio_t.error.positive": 'Column "{name}" must hold finite positive numbers in the rows used. Source row {row} is not.',
    "ratio_t.choice.paired": "Paired", "ratio_t.choice.welch": "Welch", "ratio_t.choice.student": "Student",
    "ratio_t.choice.one_sample": "One-sample", "ratio_t.choice.first_second": "First / Second",
    "ratio_t.choice.second_first": "Second / First", "ratio_t.choice.two_sided": "Two-sided",
    "ratio_t.choice.greater": "Greater", "ratio_t.choice.less": "Less", "ratio_t.choice.natural": "e (natural)",
    "ratio_t.choice.estimation": "Ratio estimation", "ratio_t.choice.observations": "Log observations",
    "ratio_t.choice.ratios": "Log ratios", "ratio_t.choice.none": "None",
})
_IT.update({
    "ratio_t.tab.data": "Dati", "ratio_t.tab.test": "Test e grafico",
    "ratio_t.field.design": "Disegno", "ratio_t.field.first": "Prima colonna", "ratio_t.field.second": "Seconda colonna",
    "ratio_t.field.report": "Rapporto riportato", "ratio_t.field.null": "Rapporto nullo",
    "ratio_t.field.reference": "Media geometrica ipotetica", "ratio_t.field.level": "Livello di confidenza (%)",
    "ratio_t.field.alternative": "Ipotesi alternativa", "ratio_t.field.base": "Base del logaritmo",
    "ratio_t.field.graph": "Grafico", "ratio_t.field.pairing": "Correlazione di appaiamento",
    "ratio_t.field.response": "Misura", "ratio_t.field.group": "Gruppo",
    "ratio_t.field.subject": "Soggetto", "ratio_t.field.first_group": "Primo gruppo",
    "ratio_t.error.column": "Scegli una colonna per «{role}».",
    "ratio_t.error.existing_column": 'Scegli una colonna per «{role}»: "{name}" non è nel foglio.',
    "ratio_t.error.unique_columns": "I nomi delle colonne del foglio devono essere univoci.",
    "ratio_t.error.distinct_columns": "Scegli colonne distinte per il test t lognormale.",
    "ratio_t.error.levels": "La colonna del gruppo deve contenere esattamente due livelli.",
    "ratio_t.error.labels": "Le etichette dei due gruppi devono avere un testo diverso.",
    "ratio_t.error.first_group": "Scegli il primo gruppo tra i due livelli del foglio.",
    "ratio_t.error.duplicate": "Sono presenti più misure per lo stesso soggetto e gruppo.",
    "ratio_t.error.pairs": "Il test appaiato richiede almeno due coppie complete. Coppie trovate: {count}.",
    "ratio_t.error.group_count": 'Il gruppo "{name}" richiede almeno due osservazioni positive. Trovate: {count}.',
    "ratio_t.error.positive": 'La colonna "{name}" richiede valori finiti e positivi nelle righe usate. Valore non valido alla riga {row}.',
    "ratio_t.choice.paired": "Appaiato", "ratio_t.choice.welch": "Welch", "ratio_t.choice.student": "Student",
    "ratio_t.choice.one_sample": "Un campione", "ratio_t.choice.first_second": "Primo / Secondo",
    "ratio_t.choice.second_first": "Secondo / Primo", "ratio_t.choice.two_sided": "Bilaterale",
    "ratio_t.choice.greater": "Maggiore", "ratio_t.choice.less": "Minore", "ratio_t.choice.natural": "e (naturale)",
    "ratio_t.choice.estimation": "Stima del rapporto", "ratio_t.choice.observations": "Osservazioni logaritmiche",
    "ratio_t.choice.ratios": "Rapporti logaritmici", "ratio_t.choice.none": "Nessuno",
})

# Equivalence test (TOST): captions, choices and validation messages; recipes keep the English names and values.
# The "tost.error." entries match the English text raised by the engine (see translate_message).
_EN.update({
    "tost.tab.data": "Data", "tost.tab.zone": "Equivalence zone",
    "tost.field.design": "Design", "tost.field.response": "Response", "tost.field.reference": "Reference",
    "tost.field.first": "First column", "tost.field.second": "Second column",
    "tost.field.lower": "Lower margin", "tost.field.upper": "Upper margin", "tost.field.alpha": "Alpha",
    "tost.choice.one_sample": "One-sample", "tost.choice.paired": "Paired", "tost.choice.student": "Student",
    "tost.choice.welch": "Welch",
    "tost.hint": "Declare the zone before looking at the data, in the units of the difference "
                 "(First − Second; Sample − Reference for One-sample). Equivalence is concluded only when both "
                 "one-sided tests are below Alpha, that is, when the whole interval lies inside the zone.",
    "tost.error.design": "Design: choose One-sample, Paired, Student or Welch.",
    "tost.error.number": "{field} must be a finite number.",
    "tost.error.lower": "Lower margin must be below zero.",
    "tost.error.upper": "Upper margin must be above zero.",
    "tost.error.alpha": "Alpha must be greater than 0 and less than 0.5.",
    "tost.error.choose": "Choose a column for {field}.",
    "tost.error.exists": 'Choose an existing column for {field}: "{column}" is not in the worksheet.',
    "tost.error.unique": "Worksheet column names must be unique.",
    "tost.error.different": "Choose different columns for First and Second.",
    "tost.error.cell": 'Column "{column}" must hold finite numbers in the rows used. '
                       "Source row {row} is not a finite number.",
    "tost.error.cells": 'Column "{column}" must hold finite numbers in the rows used. '
                        "Source row {row} is not a finite number ({count} cells are unusable).",
    "tost.error.few": 'Column "{column}" needs at least two finite values; {count} found.',
    "tost.error.pairs": "A paired test needs at least two complete pairs; {count} found.",
})
_IT.update({
    "tost.tab.data": "Dati", "tost.tab.zone": "Zona di equivalenza",
    "tost.field.design": "Disegno", "tost.field.response": "Risposta", "tost.field.reference": "Valore di riferimento",
    "tost.field.first": "Prima colonna", "tost.field.second": "Seconda colonna",
    "tost.field.lower": "Margine inferiore", "tost.field.upper": "Margine superiore", "tost.field.alpha": "Alfa",
    "tost.choice.one_sample": "Un campione", "tost.choice.paired": "Appaiato", "tost.choice.student": "Student",
    "tost.choice.welch": "Welch",
    "tost.hint": "Dichiara la zona prima di guardare i dati, nelle unità della differenza "
                 "(Prima − Seconda; Campione − Riferimento per Un campione). L’equivalenza si conclude solo se "
                 "entrambi i test unilaterali sono sotto Alfa, cioè se l’intero intervallo sta dentro la zona.",
    "tost.error.design": "Disegno: scegli Un campione, Appaiato, Student o Welch.",
    "tost.error.number": "Il campo {field} deve essere un numero finito.",
    "tost.error.lower": "Margine inferiore: deve essere minore di zero.",
    "tost.error.upper": "Margine superiore: deve essere maggiore di zero.",
    "tost.error.alpha": "Alfa: deve essere maggiore di 0 e minore di 0,5.",
    "tost.error.choose": "Scegli una colonna nel campo {field}.",
    "tost.error.exists": 'Scegli una colonna esistente nel campo {field}: "{column}" non è nel foglio.',
    "tost.error.unique": "I nomi delle colonne del foglio devono essere univoci.",
    "tost.error.different": "Scegli colonne diverse per la prima e la seconda.",
    "tost.error.cell": 'La colonna "{column}" deve contenere numeri finiti nelle righe usate. '
                       "La riga origine {row} non è un numero finito.",
    "tost.error.cells": 'La colonna "{column}" deve contenere numeri finiti nelle righe usate. '
                        "La riga origine {row} non è un numero finito ({count} celle non utilizzabili).",
    "tost.error.few": 'La colonna "{column}" richiede almeno due valori finiti; ne risultano {count}.',
    "tost.error.pairs": "Un test appaiato richiede almeno due coppie complete; ne risultano {count}.",
})

# Compare independent ROC curves: validation messages. The "iroc.error." entries match the English text raised by the
# engine (see translate_message); the field names inside them are the dialog captions, and worksheet names stay literal.
_EN.update({
    "iroc.hint": "The four samples must be independent, with different people in each. To compare two markers measured "
                 "on the same people use Compare paired ROC curves. A partial area needs the percentile bootstrap.",
    "iroc.error.choose": "Choose a column for {field}.",
    "iroc.error.used": 'Column "{column}" is already used for {first}. Choose four distinct columns.',
    "iroc.error.unique": "Worksheet column names must be unique.",
    "iroc.error.few": 'Column "{column}" needs at least 2 valid values; {count} found.',
    "iroc.error.text": 'Column "{column}" contains text or infinite values.',
    "iroc.error.complex": 'Column "{column}" contains complex or unsupported data.',
    "iroc.error.precision": 'Column "{column}" contains integers outside the supported precision.',
    "iroc.error.total": "The four columns hold {total} values; at most 100,000 are allowed.",
    "iroc.error.budget": "Bootstrap replicates × observations = {replicates} × {total} = {work} exceeds the limit of "
                         "5,000,000. Use fewer replicates or smaller samples.",
    "iroc.error.direction": "Choose Higher in patients or Lower in patients.",
    "iroc.error.area": "Choose Full, Partial or Standardized partial.",
    "iroc.error.cutoff": "Maximum FPR must be a number greater than 0 and less than 1.",
    "iroc.error.inference": "Choose DeLong or Percentile bootstrap.",
    "iroc.error.partial": "A partial area has no DeLong variance. Choose Percentile bootstrap.",
    "iroc.error.level": "Confidence level (%) must be greater than 0 and less than 100.",
    "iroc.error.replicates": "Bootstrap replicates must be a whole number from 200 to 10,000.",
    "iroc.error.seed": "Bootstrap seed must be a whole number from 0 to 4,294,967,295.",
    "iroc.error.save": "Save bootstrap must be on or off.",
    "iroc.error.cancelled": "The update was cancelled.",
    "iroc.cancelled": "Independent ROC comparison cancelled. {kept}",
    "iroc.kept_new": "No analysis was added.",
    "iroc.kept_result": "The last completed results are kept.",
    "iroc.kept_none": "Open the analysis to calculate again.",
})
_IT.update({
    "iroc.hint": "I quattro campioni devono essere indipendenti, con persone diverse in ciascuno. Per confrontare "
                 "due marcatori misurati sulle stesse persone usa Confronta curve ROC appaiate. Un'area parziale "
                 "richiede il bootstrap percentile.",
    "iroc.error.choose": "Scegli una colonna nel campo {field}.",
    "iroc.error.used": 'La colonna "{column}" è già usata per {first}. Scegli quattro colonne diverse.',
    "iroc.error.unique": "I nomi delle colonne del foglio devono essere univoci.",
    "iroc.error.few": 'La colonna "{column}" richiede almeno 2 valori validi; ne risultano {count}.',
    "iroc.error.text": 'La colonna "{column}" contiene testo o valori infiniti.',
    "iroc.error.complex": 'La colonna "{column}" contiene numeri complessi o dati non supportati.',
    "iroc.error.precision": 'La colonna "{column}" contiene interi fuori dalla precisione supportata.',
    "iroc.error.total": "Le quattro colonne contengono {total} valori; il massimo consentito è 100.000.",
    "iroc.error.budget": "Repliche bootstrap × osservazioni = {replicates} × {total} = {work} supera il limite di "
                         "5.000.000. Usa meno repliche o campioni più piccoli.",
    "iroc.error.direction": "Scegli Maggiore nei pazienti o Minore nei pazienti.",
    "iroc.error.area": "Scegli Completa, Parziale o Parziale standardizzata.",
    "iroc.error.cutoff": "FPR massimo deve essere un numero maggiore di 0 e minore di 1.",
    "iroc.error.inference": "Scegli DeLong o Bootstrap percentile.",
    "iroc.error.partial": "Un'area parziale non ha la varianza di DeLong. Scegli Bootstrap percentile.",
    "iroc.error.level": "Livello di confidenza (%) deve essere maggiore di 0 e minore di 100.",
    "iroc.error.replicates": "Repliche bootstrap deve essere un numero intero da 200 a 10.000.",
    "iroc.error.seed": "Seme del bootstrap deve essere un numero intero da 0 a 4.294.967.295.",
    "iroc.error.save": "Salva le repliche bootstrap deve essere attivo o disattivo.",
    "iroc.error.cancelled": "L'aggiornamento è stato annullato.",
    "iroc.cancelled": "Confronto ROC indipendente annullato. {kept}",
    "iroc.kept_new": "Nessuna analisi è stata aggiunta.",
    "iroc.kept_result": "Restano gli ultimi risultati completati.",
    "iroc.kept_none": "Apri l'analisi per calcolare di nuovo.",
})

# Paired proportions (McNemar): captions, choices, the orientation notes and the validation messages. Recipes keep the
# English names and values; the "paired.error." entries match the English text raised by the engine (translate_message).
_EN.update({
    "paired.tab.data": "Data", "paired.tab.test": "Test and graph",
    "paired.field.format": "Input format", "paired.field.before": "Before", "paired.field.after": "After",
    "paired.field.negative": "Negative value", "paired.field.positive": "Positive value",
    "paired.field.after_negative": "After negative counts", "paired.field.after_positive": "After positive counts",
    "paired.field.test": "Test", "paired.field.level": "Confidence level (%)", "paired.field.graph": "Graph",
    "paired.choice.observations": "Observations", "paired.choice.count_matrix": "Count matrix",
    "paired.choice.exact": "Exact", "paired.choice.mid_p": "Mid-p",
    "paired.choice.chi_square": "Chi-square with continuity correction",
    "paired.note.observations": "One pair per row. A pair with an empty or excluded cell is discarded as a whole. "
                                "Codes are compared as written: numbers by value (1, 1.0 and 1,0 are the same), "
                                "text exactly, with capitals. Booleans are not converted to 0 and 1.",
    "paired.note.matrix": "Row 1 is Before negative and row 2 is Before positive; the two columns are After negative "
                          "and After positive. Gain (negative to positive) is row 1, column 2; Loss (positive to "
                          "negative) is row 2, column 1. Swapping Before and After swaps those two counts. Only "
                          "the first two rows are read.",
    "paired.hint": "Orientation: Before → After. Gain = negative before and positive after (b); Loss = positive "
                   "before and negative after (c). Difference = positive fraction after − positive fraction "
                   "before = (b − c) / N, with no interval. McNemar's test uses only the discordant pairs b + c "
                   "(two-sided p). The matched odds ratio is b / c, with the exact Clopper–Pearson interval of b "
                   "out of b + c; it is the same for all three tests and is infinite without losses, 0 without gains.",
    "paired.error.format": "Input format: choose Observations or Count matrix.",
    "paired.error.test": "Test: choose Exact, Mid-p or Chi-square with continuity correction.",
    "paired.error.level": "Confidence level (%) must be a number greater than 0 and less than 100.",
    "paired.error.graph": "Graph must be on or off.",
    "paired.error.choose": "Choose a column for {field}.",
    "paired.error.exists": 'Choose an existing column for {field}: "{column}" is not in the worksheet.',
    "paired.error.unique": "Worksheet column names must be unique.",
    "paired.error.different": "Choose different columns for Before and After.",
    "paired.error.different_counts": "Choose different columns for After negative counts and After positive counts.",
    "paired.error.code_type": "Enter {field} as text or as a number.",
    "paired.error.code_empty": "Enter a code for {field}.",
    "paired.error.same_code": 'Negative value and Positive value must be different: "{negative}" and "{positive}" '
                              "are the same code.",
    "paired.error.boolean": 'Column "{column}" holds a Boolean value in source row {row}; use text or numeric codes.',
    "paired.error.unknown": 'Column "{column}" holds "{value}" in source row {row}, which is neither the negative '
                            'code "{negative}" nor the positive code "{positive}".',
    "paired.error.no_pairs": "No complete pair of Before and After values was found.",
    "paired.error.two_rows": "The count matrix needs two rows: Before negative and Before positive.",
    "paired.error.extra_row": "Only the first two rows (Before negative and Before positive) hold counts, but row "
                              '{row} of "{column}" is not empty.',
    "paired.error.blank": 'Enter a count for {row} in column "{column}".',
    "paired.error.counts": '"{column}" must contain whole, nonnegative counts.',
    "paired.error.range": "A count exceeds the supported exact integer range.",
    "paired.error.zero": "The total count is zero: enter at least one pair.",
    "paired.error.limit": "The total number of pairs cannot exceed 10,000,000.",
})
_IT.update({
    "paired.tab.data": "Dati", "paired.tab.test": "Test e grafico",
    "paired.field.format": "Formato dei dati", "paired.field.before": "Prima", "paired.field.after": "Dopo",
    "paired.field.negative": "Valore negativo", "paired.field.positive": "Valore positivo",
    "paired.field.after_negative": "Conteggi dopo negativi", "paired.field.after_positive": "Conteggi dopo positivi",
    "paired.field.test": "Test", "paired.field.level": "Livello di confidenza (%)", "paired.field.graph": "Grafico",
    "paired.choice.observations": "Osservazioni", "paired.choice.count_matrix": "Matrice dei conteggi",
    "paired.choice.exact": "Esatto", "paired.choice.mid_p": "Mid-p",
    "paired.choice.chi_square": "Chi-quadro con correzione di continuità",
    "paired.note.observations": "Una coppia per riga. Una coppia con una cella vuota o esclusa viene scartata per "
                                "intero. I codici si confrontano come scritti: i numeri per valore (1, 1.0 e 1,0 "
                                "sono lo stesso), il testo esattamente, maiuscole comprese. I valori booleani non "
                                "vengono convertiti in 0 e 1.",
    "paired.note.matrix": "La riga 1 è Prima negativo e la riga 2 è Prima positivo; le due colonne sono Dopo "
                          "negativo e Dopo positivo. Il passaggio a positivo (negativo → positivo) è riga 1, "
                          "colonna 2; il passaggio a negativo (positivo → negativo) è riga 2, colonna 1. "
                          "Scambiare Prima e Dopo scambia questi due conteggi. Si leggono solo le prime due righe.",
    "paired.hint": "Orientamento: Prima → Dopo. Passaggio a positivo = negativo prima e positivo dopo (b); passaggio "
                   "a negativo = positivo prima e negativo dopo (c). Differenza = frazione positiva dopo − frazione "
                   "positiva prima = (b − c) / N, senza intervallo. Il test di McNemar usa solo le coppie "
                   "discordanti b + c (p bilaterale). L’odds ratio appaiato è b / c, con l’intervallo esatto di "
                   "Clopper–Pearson di b su b + c; è lo stesso per tutti e tre i test, infinito senza passaggi a "
                   "negativo e 0 senza passaggi a positivo.",
    "paired.error.format": "Formato dei dati: scegli Osservazioni o Matrice dei conteggi.",
    "paired.error.test": "Test: scegli Esatto, Mid-p o Chi-quadro con correzione di continuità.",
    "paired.error.level": "Il livello di confidenza (%) deve essere un numero maggiore di 0 e minore di 100.",
    "paired.error.graph": "Grafico: scegli se mostrarlo o no.",
    "paired.error.choose": "Scegli una colonna nel campo {field}.",
    "paired.error.exists": 'Scegli una colonna esistente nel campo {field}: "{column}" non è nel foglio.',
    "paired.error.unique": "I nomi delle colonne del foglio devono essere univoci.",
    "paired.error.different": "Scegli colonne diverse per Prima e Dopo.",
    "paired.error.different_counts": "Scegli colonne diverse per i conteggi dopo negativi e dopo positivi.",
    "paired.error.code_type": "Inserisci {field} come testo o come numero.",
    "paired.error.code_empty": "Inserisci un codice per {field}.",
    "paired.error.same_code": 'Valore negativo e Valore positivo devono essere diversi: "{negative}" e "{positive}" '
                              "sono lo stesso codice.",
    "paired.error.boolean": 'La colonna "{column}" contiene un valore booleano nella riga origine {row}; usa codici '
                           "di testo o numerici.",
    "paired.error.unknown": 'La colonna "{column}" contiene "{value}" nella riga origine {row}, che non è né il '
                            'codice negativo "{negative}" né il codice positivo "{positive}".',
    "paired.error.no_pairs": "Non c’è nessuna coppia completa di valori Prima e Dopo.",
    "paired.error.two_rows": "La matrice dei conteggi richiede due righe: Before negative e Before positive.",
    "paired.error.extra_row": "Solo le prime due righe (Before negative e Before positive) contengono conteggi, ma "
                              'la riga {row} di "{column}" non è vuota.',
    "paired.error.blank": 'Inserisci un conteggio per {row} nella colonna "{column}".',
    "paired.error.counts": '"{column}" deve contenere conteggi interi non negativi.',
    "paired.error.range": "Un conteggio supera l’intervallo di interi esatti supportato.",
    "paired.error.zero": "Il conteggio totale è zero: inserisci almeno una coppia.",
    "paired.error.limit": "Il numero totale di coppie non può superare 10.000.000.",
})

# Tolerance intervals (0.93): captions, choices, the explanation under the fields and the validation messages.
# The "tolerance.error." entries are the exact English messages of the engine and the dialog with placeholders (see
# translate_message). Recipes keep the English field names and values; group and column names stay literal.
_EN.update({
    "tolerance.tab.data": "Data", "tolerance.tab.interval": "Interval",
    "tolerance.field.variables": "Variables", "tolerance.field.group": "Group",
    "tolerance.field.distribution": "Distribution", "tolerance.field.sides": "Sides",
    "tolerance.field.coverage": "Population coverage (%)", "tolerance.field.confidence": "Confidence level (%)",
    "tolerance.field.graph": "Show graph",
    "tolerance.choice.normal": "Normal", "tolerance.choice.free": "Distribution-free",
    "tolerance.choice.two_sided": "Two-sided", "tolerance.choice.lower": "Lower", "tolerance.choice.upper": "Upper",
    "tolerance.hint": "Two percentages describe the result. Population coverage is the share of all values the "
                      "interval should contain; the confidence level is how sure you want to be that it does. "
                      "Repeating the sampling, about 95% of the intervals built at 95% confidence would hold at "
                      "least the stated coverage. A confidence interval of the mean only locates the average and "
                      "narrows as the sample grows; a tolerance interval describes individual values, so it stays wide.",
    "tolerance.error.distribution": "Distribution: choose Normal or Distribution-free.",
    "tolerance.error.sides": "Sides: choose Two-sided, Lower or Upper.",
    "tolerance.error.percentage": "{field} must be a finite number greater than 0 and less than 100.",
    "tolerance.error.graph": "Show graph: choose on or off.",
    "tolerance.error.select": "Select at least one column for {field}.",
    "tolerance.error.too_many": "Choose up to {limit} columns for {field}; {count} selected.",
    "tolerance.error.once": "Choose each variable once.",
    "tolerance.error.choose": "Choose a column for {field}.",
    "tolerance.error.exists": 'Choose an existing column for {field}: "{column}" is not in the worksheet.',
    "tolerance.error.unique": "Worksheet column names must be unique.",
    "tolerance.error.group_variable": "Choose a Group column that is not one of the variables.",
    "tolerance.error.groups": "{field} has more than {limit} groups; choose a column with fewer groups.",
    "tolerance.error.labels": "Group labels must stay distinct when written as text.",
    "tolerance.error.cell": 'Column "{column}" must hold finite numbers. Source row {row} is not a finite number.',
    "tolerance.error.pairs": "The analysis needs {count} variable-group pairs; the limit is {limit}.",
    "tolerance.error.observations": 'Column "{column}" has {count} observations; the limit is {limit} per variable.',
    "tolerance.error.number": "{field} must be a number.",
    "tolerance.error.finite": "{field} must be finite.",
})
_IT.update({
    "tolerance.tab.data": "Dati", "tolerance.tab.interval": "Intervallo",
    "tolerance.field.variables": "Variabili", "tolerance.field.group": "Gruppo",
    "tolerance.field.distribution": "Distribuzione", "tolerance.field.sides": "Lati",
    "tolerance.field.coverage": "Copertura della popolazione (%)", "tolerance.field.confidence": "Livello di confidenza (%)",
    "tolerance.field.graph": "Mostra grafico",
    "tolerance.choice.normal": "Normale", "tolerance.choice.free": "Senza distribuzione",
    "tolerance.choice.two_sided": "Bilaterale", "tolerance.choice.lower": "Inferiore",
    "tolerance.choice.upper": "Superiore",
    "tolerance.hint": "Il risultato è descritto da due percentuali. La copertura della popolazione è la quota di tutti "
                      "i valori che l’intervallo deve contenere; il livello di confidenza è quanto vuoi essere "
                      "sicuro che la contenga. Ripetendo il campionamento, circa il 95% degli intervalli costruiti "
                      "con confidenza 95% conterrebbe almeno la copertura indicata. L’intervallo di confidenza della "
                      "media individua solo la media e si restringe al crescere del campione; l’intervallo di "
                      "tolleranza descrive i singoli valori, quindi resta largo.",
    "tolerance.error.distribution": "Distribuzione: scegli Normale o Senza distribuzione.",
    "tolerance.error.sides": "Lati: scegli Bilaterale, Inferiore o Superiore.",
    "tolerance.error.percentage": "Il campo {field} deve essere un numero finito maggiore di 0 e minore di 100.",
    "tolerance.error.graph": "Mostra grafico: scegli sì o no.",
    "tolerance.error.select": "Seleziona almeno una colonna nel campo {field}.",
    "tolerance.error.too_many": "Scegli al massimo {limit} colonne nel campo {field}; ne hai selezionate {count}.",
    "tolerance.error.once": "Scegli ogni variabile una sola volta.",
    "tolerance.error.choose": "Scegli una colonna nel campo {field}.",
    "tolerance.error.exists": 'Scegli una colonna esistente nel campo {field}: "{column}" non è nel foglio.',
    "tolerance.error.unique": "I nomi delle colonne del foglio devono essere univoci.",
    "tolerance.error.group_variable": "Scegli per il gruppo una colonna diversa dalle variabili.",
    "tolerance.error.groups": "Il campo {field} ha più di {limit} gruppi; scegli una colonna con meno gruppi.",
    "tolerance.error.labels": "Le etichette dei gruppi devono restare distinte quando scritte come testo.",
    "tolerance.error.cell": 'La colonna "{column}" deve contenere numeri finiti. '
                            "La riga origine {row} non è un numero finito.",
    "tolerance.error.pairs": "L’analisi richiede {count} coppie variabile-gruppo; il limite è {limit}.",
    "tolerance.error.observations": 'La colonna "{column}" ha {count} osservazioni; il limite è {limit} per variabile.',
    "tolerance.error.number": "Il campo {field} deve essere un numero.",
    "tolerance.error.finite": "Il campo {field} deve essere finito.",
})

# Robust curve fit (0.73): captions, choices, editor and validation messages. The "analysis.robust_curve.error."
# entries are the exact English messages of the engine with placeholders (see translate_message). Recipes keep the
# English field names and values.
_EN.update({
    "analysis.robust_curve.tab.variables": "Variables", "analysis.robust_curve.tab.loss": "Loss and scale",
    "analysis.robust_curve.tab.output": "Output",
    "analysis.robust_curve.field.X": "X", "analysis.robust_curve.field.Y columns": "Y columns",
    "analysis.robust_curve.field.Group": "Group", "analysis.robust_curve.field.Model": "Model",
    "analysis.robust_curve.field.Loss": "Loss", "analysis.robust_curve.field.Scale method": "Scale method",
    "analysis.robust_curve.field.Residual scale": "Residual scale",
    "analysis.robust_curve.field.Initial parameters": "Initial parameters",
    "analysis.robust_curve.field.Maximum evaluations": "Maximum evaluations",
    "analysis.robust_curve.field.Low weight threshold": "Low weight threshold",
    "analysis.robust_curve.field.Compare ordinary fit": "Compare ordinary fit",
    "analysis.robust_curve.field.Graph display": "Graph display",
    "analysis.robust_curve.choice.cauchy": "Cauchy", "analysis.robust_curve.choice.huber": "Huber",
    "analysis.robust_curve.choice.soft_l1": "Soft L1", "analysis.robust_curve.choice.fixed": "Fixed",
    "analysis.robust_curve.choice.pilot_mad": "Pilot MAD", "analysis.robust_curve.choice.curve": "Curve",
    "analysis.robust_curve.choice.residuals": "Residuals", "analysis.robust_curve.choice.weights": "Weights",
    "analysis.robust_curve.hint.scale": "Fixed uses one residual scale for the whole fit. Pilot MAD first fits "
                                        "ordinary least squares and takes the scale from the median absolute "
                                        "deviation of its residuals.",
    "analysis.robust_curve.hint.output": "Influence weights are diagnostics, not an outlier test: every point "
                                         "stays in the fit and in the graph. A point with an extreme X can still "
                                         "pull the curve.",
    "analysis.robust_curve.initial.catalog": "Catalog starting values",
    "analysis.robust_curve.initial.custom": "Custom: {values}", "analysis.robust_curve.initial.edit": "Edit…",
    "analysis.robust_curve.editor.title": "Initial parameters", "analysis.robust_curve.editor.model": "Model: {model}",
    "analysis.robust_curve.editor.note": "The catalog values are proposed from the data of the first fit. Reset "
                                         "returns to the catalog; Apply stores every value shown.",
    "analysis.robust_curve.editor.parameter": "Parameter", "analysis.robust_curve.editor.start": "Starting value",
    "analysis.robust_curve.editor.catalog": "Catalog", "analysis.robust_curve.editor.limits": "Limits",
    "analysis.robust_curve.editor.reset": "Reset", "analysis.robust_curve.editor.apply": "Apply",
    "analysis.robust_curve.editor.cancel": "Cancel",
    "analysis.robust_curve.error.choose": "Choose a column for {field}.",
    "analysis.robust_curve.error.select": "Select at least one column for {field}.",
    "analysis.robust_curve.error.exists": 'Choose an existing column for {field}: "{column}" is not in the worksheet.',
    "analysis.robust_curve.error.unique": "Worksheet column names must be unique.",
    "analysis.robust_curve.error.y_empty": "Choose at least one Y column.",
    "analysis.robust_curve.error.y_duplicate": 'Y columns must be distinct: "{column}" is chosen more than once.',
    "analysis.robust_curve.error.x_in_y": 'X and Y columns must be different: "{column}" is both.',
    "analysis.robust_curve.error.group_role": 'Group must differ from X and the Y columns: "{column}" is already used.',
    "analysis.robust_curve.error.model": "Model: choose a supported model of the catalog.",
    "analysis.robust_curve.error.loss": "Loss: choose Cauchy, Huber or Soft L1.",
    "analysis.robust_curve.error.scale_method": "Scale method: choose Fixed or Pilot MAD.",
    "analysis.robust_curve.error.scale": "Residual scale must be a finite number greater than 0.",
    "analysis.robust_curve.error.evaluations": "Maximum evaluations must be a whole number from {low} to {high}.",
    "analysis.robust_curve.error.threshold": "Low weight threshold must be a finite number greater than 0 and less "
                                             "than 1.",
    "analysis.robust_curve.error.compare": "Compare ordinary fit must be true or false.",
    "analysis.robust_curve.error.display": "Graph display: choose Curve, Residuals or Weights.",
    "analysis.robust_curve.error.initial_type": "Initial parameters must list parameter names and values; leave it "
                                                "empty to use the catalog values.",
    "analysis.robust_curve.error.initial_missing": "Initial parameters must give every parameter of the model; "
                                                   "missing: {names}.",
    "analysis.robust_curve.error.initial_unknown": "Initial parameters name unknown parameters for this model: "
                                                   "{names}.",
    "analysis.robust_curve.error.initial_number": "Initial parameter {name} must be a finite number.",
    "analysis.robust_curve.error.initial_bounds": "Initial parameter {name} = {value} lies outside its limits "
                                                  "({low} to {high}).",
    "analysis.robust_curve.error.complex": 'Column "{column}" contains complex values.',
    "analysis.robust_curve.error.text": 'Column "{column}" contains non-numeric values (first at source row {row}).',
    "analysis.robust_curve.error.infinite": 'Column "{column}" contains infinite values (first at source row {row}).',
    "analysis.robust_curve.error.no_pairs": "No complete X and Y pairs.",
    "analysis.robust_curve.error.no_pairs_column": 'Column "{column}" has no complete X and Y pairs.',
    "analysis.robust_curve.error.too_many_pairs": "The analysis supports up to {limit} complete pairs; found {count}.",
    "analysis.robust_curve.error.too_many_fits": "The analysis supports up to {limit} fits (Y columns × groups); "
                                                 "found {count}.",
    "analysis.robust_curve.error.too_many_parameters": "{model} has more than {limit} parameters.",
    "analysis.robust_curve.error.too_few": "{series}: {count} complete pairs cannot estimate {parameters} "
                                           "parameters; the model needs more pairs than parameters.",
    "analysis.robust_curve.error.distinct": "{series}: {count} distinct X values cannot estimate {parameters} "
                                            "parameters.",
    "analysis.robust_curve.error.positive": "{model} requires positive X values; {series} has X = {x} at source "
                                            "row {row}.",
    "analysis.robust_curve.error.nonnegative": "{model} requires nonnegative X values; {series} has X = {x} at "
                                               "source row {row}.",
    "analysis.robust_curve.error.catalog_start": "The catalog starting values cannot be calculated from these data "
                                                 "({series}); enter starting values.",
    "analysis.robust_curve.error.undefined_start": "The model is not defined at the starting values for {series} at "
                                                   "X = {x} (source row {row}). Change the starting values.",
    "analysis.robust_curve.error.pilot_converge": "{series}: the ordinary pilot fit did not converge within {limit} "
                                                  "evaluations.",
    "analysis.robust_curve.error.pilot_identifiable": "{series}: the ordinary pilot fit is not identifiable from "
                                                      "these data.",
    "analysis.robust_curve.error.pilot_estimate": "{series}: the ordinary pilot fit could not be estimated "
                                                  "reliably.",
    "analysis.robust_curve.error.pilot_scale": "{series}: the pilot residual scale is not finite.",
    "analysis.robust_curve.error.robust_estimate": "{series}: the robust fit could not be estimated reliably.",
    "analysis.robust_curve.error.converge": "{series}: the optimizer did not converge within {limit} evaluations. "
                                            "Increase Maximum evaluations or change the starting values.",
    "analysis.robust_curve.error.identifiable": "{series}: the model is not identifiable from these data (the "
                                                "parameters cannot be estimated separately). Choose a simpler "
                                                "model.",
    "analysis.robust_curve.error.overflow": "{series}: the loss exceeds the numerical range; check the residual "
                                            "scale and the units.",
    "analysis.robust_curve.error.number": "{field} must be a number.",
    "analysis.robust_curve.error.whole": "{field} must be a whole number.",
    "analysis.robust_curve.error.finite": "{field} must be finite.",
    "analysis.robust_curve.error.range": "{field} exceeds the supported integer range.",
})
_IT.update({
    "analysis.robust_curve.tab.variables": "Variabili", "analysis.robust_curve.tab.loss": "Perdita e scala",
    "analysis.robust_curve.tab.output": "Risultati",
    "analysis.robust_curve.field.X": "X", "analysis.robust_curve.field.Y columns": "Colonne Y",
    "analysis.robust_curve.field.Group": "Gruppo", "analysis.robust_curve.field.Model": "Modello",
    "analysis.robust_curve.field.Loss": "Perdita", "analysis.robust_curve.field.Scale method": "Metodo di scala",
    "analysis.robust_curve.field.Residual scale": "Scala dei residui",
    "analysis.robust_curve.field.Initial parameters": "Parametri iniziali",
    "analysis.robust_curve.field.Maximum evaluations": "Valutazioni massime",
    "analysis.robust_curve.field.Low weight threshold": "Soglia di peso basso",
    "analysis.robust_curve.field.Compare ordinary fit": "Confronta con il fit ordinario",
    "analysis.robust_curve.field.Graph display": "Visualizzazione del grafico",
    "analysis.robust_curve.choice.cauchy": "Cauchy", "analysis.robust_curve.choice.huber": "Huber",
    "analysis.robust_curve.choice.soft_l1": "Soft L1", "analysis.robust_curve.choice.fixed": "Fissa",
    "analysis.robust_curve.choice.pilot_mad": "MAD pilota", "analysis.robust_curve.choice.curve": "Curva",
    "analysis.robust_curve.choice.residuals": "Residui", "analysis.robust_curve.choice.weights": "Pesi",
    "analysis.robust_curve.hint.scale": "Fissa usa una sola scala dei residui per tutto il fit. MAD pilota adatta "
                                        "prima i minimi quadrati ordinari e ricava la scala dalla deviazione "
                                        "assoluta mediana dei suoi residui.",
    "analysis.robust_curve.hint.output": "I pesi di influenza sono diagnostica, non un test di outlier: ogni punto "
                                         "resta nel fit e nel grafico. Un punto con X estremo può comunque "
                                         "trascinare la curva.",
    "analysis.robust_curve.initial.catalog": "Valori iniziali del catalogo",
    "analysis.robust_curve.initial.custom": "Personalizzati: {values}", "analysis.robust_curve.initial.edit": "Modifica…",
    "analysis.robust_curve.editor.title": "Parametri iniziali", "analysis.robust_curve.editor.model": "Modello: {model}",
    "analysis.robust_curve.editor.note": "I valori del catalogo sono proposti dai dati del primo fit. Ripristina "
                                         "torna al catalogo; Applica memorizza tutti i valori mostrati.",
    "analysis.robust_curve.editor.parameter": "Parametro", "analysis.robust_curve.editor.start": "Valore iniziale",
    "analysis.robust_curve.editor.catalog": "Catalogo", "analysis.robust_curve.editor.limits": "Limiti",
    "analysis.robust_curve.editor.reset": "Ripristina", "analysis.robust_curve.editor.apply": "Applica",
    "analysis.robust_curve.editor.cancel": "Annulla",
    "analysis.robust_curve.error.choose": "Scegli una colonna per {field}.",
    "analysis.robust_curve.error.select": "Seleziona almeno una colonna per {field}.",
    "analysis.robust_curve.error.exists": 'Scegli una colonna esistente per {field}: "{column}" non è nel foglio.',
    "analysis.robust_curve.error.unique": "I nomi delle colonne del foglio devono essere univoci.",
    "analysis.robust_curve.error.y_empty": "Scegli almeno una colonna Y.",
    "analysis.robust_curve.error.y_duplicate": 'Le colonne Y devono essere distinte: "{column}" è scelta più volte.',
    "analysis.robust_curve.error.x_in_y": 'X e le colonne Y devono essere diverse: "{column}" è entrambe.',
    "analysis.robust_curve.error.group_role": 'Il gruppo deve essere diverso da X e dalle colonne Y: "{column}" è '
                                              "già usata.",
    "analysis.robust_curve.error.model": "Modello: scegli un modello supportato del catalogo.",
    "analysis.robust_curve.error.loss": "Perdita: scegli Cauchy, Huber o Soft L1.",
    "analysis.robust_curve.error.scale_method": "Metodo di scala: scegli Fissa o MAD pilota.",
    "analysis.robust_curve.error.scale": "La scala dei residui deve essere un numero finito maggiore di 0.",
    "analysis.robust_curve.error.evaluations": "Le valutazioni massime devono essere un numero intero da {low} a "
                                               "{high}.",
    "analysis.robust_curve.error.threshold": "La soglia di peso basso deve essere un numero finito maggiore di 0 e "
                                             "minore di 1.",
    "analysis.robust_curve.error.compare": "Il confronto con il fit ordinario deve essere attivo o disattivo.",
    "analysis.robust_curve.error.display": "Visualizzazione del grafico: scegli Curva, Residui o Pesi.",
    "analysis.robust_curve.error.initial_type": "I parametri iniziali devono elencare nomi e valori dei parametri; "
                                                "lasciali vuoti per usare i valori del catalogo.",
    "analysis.robust_curve.error.initial_missing": "I parametri iniziali devono indicare ogni parametro del "
                                                   "modello; mancano: {names}.",
    "analysis.robust_curve.error.initial_unknown": "I parametri iniziali nominano parametri sconosciuti per questo "
                                                   "modello: {names}.",
    "analysis.robust_curve.error.initial_number": "Il parametro iniziale {name} deve essere un numero finito.",
    "analysis.robust_curve.error.initial_bounds": "Il parametro iniziale {name} = {value} è fuori dai suoi limiti "
                                                  "({low} … {high}).",
    "analysis.robust_curve.error.complex": 'La colonna "{column}" contiene valori complessi.',
    "analysis.robust_curve.error.text": 'La colonna "{column}" contiene valori non numerici (il primo alla riga '
                                        "origine {row}).",
    "analysis.robust_curve.error.infinite": 'La colonna "{column}" contiene valori infiniti (il primo alla riga '
                                            "origine {row}).",
    "analysis.robust_curve.error.no_pairs": "Nessuna coppia X e Y completa.",
    "analysis.robust_curve.error.no_pairs_column": 'La colonna "{column}" non ha coppie X e Y complete.',
    "analysis.robust_curve.error.too_many_pairs": "L’analisi supporta fino a {limit} coppie complete; ne risultano "
                                                  "{count}.",
    "analysis.robust_curve.error.too_many_fits": "L’analisi supporta fino a {limit} fit (colonne Y × gruppi); ne "
                                                 "risultano {count}.",
    "analysis.robust_curve.error.too_many_parameters": "{model} ha più di {limit} parametri.",
    "analysis.robust_curve.error.too_few": "{series}: {count} coppie complete non bastano per stimare {parameters} "
                                           "parametri; servono più coppie che parametri.",
    "analysis.robust_curve.error.distinct": "{series}: {count} valori X distinti non bastano per stimare "
                                            "{parameters} parametri.",
    "analysis.robust_curve.error.positive": "{model} richiede valori X positivi; {series} ha X = {x} alla riga "
                                            "origine {row}.",
    "analysis.robust_curve.error.nonnegative": "{model} richiede valori X non negativi; {series} ha X = {x} alla "
                                               "riga origine {row}.",
    "analysis.robust_curve.error.catalog_start": "I valori iniziali del catalogo non si possono calcolare da questi "
                                                 "dati ({series}); inserisci i valori iniziali.",
    "analysis.robust_curve.error.undefined_start": "Il modello non è definito ai valori iniziali per {series} in "
                                                   "X = {x} (riga origine {row}). Cambia i valori iniziali.",
    "analysis.robust_curve.error.pilot_converge": "{series}: il fit ordinario pilota non converge entro {limit} "
                                                  "valutazioni.",
    "analysis.robust_curve.error.pilot_identifiable": "{series}: il fit ordinario pilota non è identificabile da "
                                                      "questi dati.",
    "analysis.robust_curve.error.pilot_estimate": "{series}: il fit ordinario pilota non si può stimare in modo "
                                                  "affidabile.",
    "analysis.robust_curve.error.pilot_scale": "{series}: la scala dei residui del pilota non è finita.",
    "analysis.robust_curve.error.robust_estimate": "{series}: il fit robusto non si può stimare in modo affidabile.",
    "analysis.robust_curve.error.converge": "{series}: l’ottimizzatore non converge entro {limit} valutazioni. "
                                            "Aumenta le valutazioni massime o cambia i valori iniziali.",
    "analysis.robust_curve.error.identifiable": "{series}: il modello non è identificabile da questi dati (i "
                                                "parametri non si possono stimare separatamente). Scegli un modello "
                                                "più semplice.",
    "analysis.robust_curve.error.overflow": "{series}: la perdita supera l’intervallo numerico; controlla la scala "
                                            "dei residui e le unità.",
    "analysis.robust_curve.error.number": "{field} deve essere un numero.",
    "analysis.robust_curve.error.whole": "{field} deve essere un numero intero.",
    "analysis.robust_curve.error.finite": "{field} deve essere finito.",
    "analysis.robust_curve.error.range": "{field} supera l’intervallo intero supportato.",
})

# Heat map 0.72 colors and legends: editor texts and the engine messages (matched by their English text, see
# translate_message). Recipes keep the English field names, choices and level texts.
_EN.update({
    "graph.inspector.heat_hint": "A heat map is a single color mesh. Its colors, gradient and legend are set in "
                                 "the heat-map settings.",
    "graph.inspector.heat_colors": "Colors and legend…",
    "heat.cat.title": "Category colors", "heat.cat.level": "Category", "heat.cat.color": "Color",
    "heat.cat.edit": "Edit category colors…", "heat.cat.reset": "Use palette colors",
    "heat.cat.note": "Colors follow the category text: upper and lower case and leading zeros are different "
                     "categories. Leave a color blank to use the palette color. Colors of categories that are not "
                     "in the data now are kept for when they return.",
    "heat.cat.empty": "No categories to list.",
    "heat.cat.more": "Only the first {count} categories are listed.",
    "heat.cat.summary": "{custom} of {total} categories have a chosen color.",
    "heat.cat.choose": "Choose the X, Y and value columns to list the categories.",
    "heat.cat.invalid": "{level}: choose a valid color name or hexadecimal color.",
    "heat.note.colors": "Gradients use the color limits above. The palette and its scale apply only to Palette.",
    "heat.note.legend": "Leave the interval blank for automatic ticks. The first tick applies only with an interval.",
    "heat.legend_number.format": "Color legend number format",
    "heat.legend_number.decimals": "Color legend decimals",
    "heat.legend_number.choice.Automatic": "Automatic",
    "heat.legend_number.choice.Fixed": "Fixed",
    "heat.legend_number.choice.Scientific": "Scientific",
    "heat.legend_number.error.decimals": "{field} must be a whole number from 0 to 8.",
    "heat.cell_label.number_format": "Cell label number format",
    "heat.cell_label.decimals": "Cell label decimals",
    "heat.cell_label.font_size": "Cell label font size",
    "heat.cell_label.color_mode": "Cell label color mode",
    "heat.cell_label.color": "Cell label color",
    "heat.cell_label.prefix": "Cell label prefix",
    "heat.cell_label.suffix": "Cell label suffix",
    "heat.cell_label.choice.Automatic": "Automatic",
    "heat.cell_label.choice.Fixed": "Fixed",
    "heat.cell_label.choice.Scientific": "Scientific",
    "heat.cell_label.choice.Auto contrast": "Auto contrast",
    "heat.cell_label.choice.Custom": "Custom",
    "heat.cell_label.error.decimals": "{field} must be a whole number from 0 to 8.",
    "heat.cell_label.error.font_size": "{field} must be blank or a number from 6 to 36.",
    "heat.cell_label.error.affix_text": "{field} must be text.",
    "heat.cell_label.error.affix_length": "{field} must be at most 80 characters.",
    "heat.error.color": "Choose a valid color name or hexadecimal color.",
    "heat.error.level_color": "Choose a valid color for the category {level}.",
    "heat.error.choice": "Choose a valid {field}.",
    "heat.error.finite": "{field} must be a finite number.",
    "heat.error.unit": "{field} must be a number from 0 to 1.",
    "heat.error.flag": "{field} must be on or off.",
    "heat.error.between": "{field} must be between 0 and 1.",
    "heat.error.mapping": "Category colors must be a mapping from each level to a color.",
    "heat.error.count": "Use at most {count} category colors.",
    "heat.error.name": "Each category name must be text of 1 to 1000 characters.",
    "heat.error.positive": "{field} must be greater than zero.",
    "heat.error.start": "{field} must lie between the color limits.",
    "heat.error.ticks": "{field} would draw {count} ticks; use at most {limit}.",
    "heat.error.text": "{field} must be text.",
    "heat.error.limits": "Choose finite color limits with the maximum greater than the minimum.",
    "heat.error.midpoint": "The midpoint must be strictly between the color limits.",
    "heat.error.number": "{field} must be a number.",
    "heat.error.finite_only": "{field} must be finite.",
    "heat.layout.tab": "Layout",
    "heat.layout.row_gap_mode": "Row gap mode",
    "heat.layout.row_gap_size": "Row gap size",
    "heat.layout.row_gaps_after": "Row gaps after",
    "heat.layout.column_gap_mode": "Column gap mode",
    "heat.layout.column_gap_size": "Column gap size",
    "heat.layout.column_gaps_after": "Column gaps after",
    "heat.layout.show_row_labels": "Show row labels",
    "heat.layout.row_label_frequency": "Row label frequency",
    "heat.layout.row_label_every": "Row label every",
    "heat.layout.row_label_side": "Row label side",
    "heat.layout.row_label_font_size": "Row label font size",
    "heat.layout.show_column_labels": "Show column labels",
    "heat.layout.column_label_frequency": "Column label frequency",
    "heat.layout.column_label_every": "Column label every",
    "heat.layout.column_label_rotation": "Column label rotation",
    "heat.layout.column_label_side": "Column label side",
    "heat.layout.column_label_font_size": "Column label font size",
    "heat.layout.choice.None": "None",
    "heat.layout.choice.Every boundary": "Every boundary",
    "heat.layout.choice.Selected boundaries": "Selected boundaries",
    "heat.layout.choice.Automatic": "Automatic",
    "heat.layout.choice.Every Nth": "Every Nth",
    "heat.layout.choice.Legacy": "Legacy",
    "heat.layout.choice.Horizontal": "Horizontal",
    "heat.layout.choice.Diagonal": "Diagonal",
    "heat.layout.choice.Vertical": "Vertical",
    "heat.layout.choice.Left": "Left",
    "heat.layout.choice.Right": "Right",
    "heat.layout.choice.Bottom": "Bottom",
    "heat.layout.choice.Top": "Top",
    "heat.layout.note.gaps": "Gap sizes are in cell units (0 to 2). Positions start at 1 after Transpose and Reverse, separated by commas (for example: 2, 4).",
    "heat.layout.note.labels": "Blank font size keeps the default axis font. Automatic keeps about 25 labels; Every Nth shows every Nth label.",
    "heat.layout.error.gap_size": "{field} must be a number from 0 to 2.",
    "heat.layout.error.min_items": "{field} requires at least 2 items on the axis.",
    "heat.layout.error.boundaries_syntax": "{field} must list whole positions separated by commas.",
    "heat.layout.error.boundaries_duplicate": "{field} cannot repeat the same boundary position.",
    "heat.layout.error.boundaries_range": "{field} must use positions from 1 to {max}.",
    "heat.layout.error.label_every": "{field} must be a whole number from 1 to 10000.",
    "heat.layout.error.font_size": "{field} must be blank or a number from 6 to 36.",
})
_IT.update({
    "graph.inspector.heat_hint": "Una mappa di calore è un’unica griglia di colori. Colori, gradiente e legenda si "
                                 "impostano nelle impostazioni della mappa.",
    "graph.inspector.heat_colors": "Colori e legenda…",
    "heat.cat.title": "Colori delle categorie", "heat.cat.level": "Categoria", "heat.cat.color": "Colore",
    "heat.cat.edit": "Modifica i colori delle categorie…", "heat.cat.reset": "Usa i colori della tavolozza",
    "heat.cat.note": "I colori seguono il testo della categoria: maiuscole, minuscole e zeri iniziali distinguono "
                     "categorie diverse. Lascia vuoto il colore per usare quello della tavolozza. I colori delle "
                     "categorie che ora non sono nei dati restano salvati per quando tornano.",
    "heat.cat.empty": "Nessuna categoria da elencare.",
    "heat.cat.more": "Sono elencate solo le prime {count} categorie.",
    "heat.cat.summary": "{custom} categorie su {total} hanno un colore scelto.",
    "heat.cat.choose": "Scegli le colonne X, Y e dei valori per elencare le categorie.",
    "heat.cat.invalid": "{level}: scegli un nome di colore o un colore esadecimale valido.",
    "heat.note.colors": "I gradienti usano i limiti dei colori qui sopra. La tavolozza e la sua scala valgono solo "
                        "per Tavolozza.",
    "heat.note.legend": "Lascia vuoto l’intervallo per i tick automatici. Il primo tick vale solo con un intervallo.",
    "heat.legend_number.format": "Formato numerico della legenda",
    "heat.legend_number.decimals": "Decimali della legenda",
    "heat.legend_number.choice.Automatic": "Automatico",
    "heat.legend_number.choice.Fixed": "Decimali fissi",
    "heat.legend_number.choice.Scientific": "Scientifico",
    "heat.legend_number.error.decimals": "{field} deve essere un numero intero da 0 a 8.",
    "heat.cell_label.number_format": "Formato numerico etichette",
    "heat.cell_label.decimals": "Decimali etichette",
    "heat.cell_label.font_size": "Dimensione font etichette",
    "heat.cell_label.color_mode": "Modalità colore etichette",
    "heat.cell_label.color": "Colore etichette",
    "heat.cell_label.prefix": "Prefisso etichette",
    "heat.cell_label.suffix": "Suffisso etichette",
    "heat.cell_label.choice.Automatic": "Automatico",
    "heat.cell_label.choice.Fixed": "Decimali fissi",
    "heat.cell_label.choice.Scientific": "Scientifico",
    "heat.cell_label.choice.Auto contrast": "Contrasto automatico",
    "heat.cell_label.choice.Custom": "Personalizzato",
    "heat.cell_label.error.decimals": "{field} deve essere un numero intero da 0 a 8.",
    "heat.cell_label.error.font_size": "{field} deve essere vuoto o un numero da 6 a 36.",
    "heat.cell_label.error.affix_text": "{field} deve essere un testo.",
    "heat.cell_label.error.affix_length": "{field} può contenere al massimo 80 caratteri.",
    "heat.error.color": "Scegli un nome di colore o un colore esadecimale valido.",
    "heat.error.level_color": "Scegli un colore valido per la categoria {level}.",
    "heat.error.choice": "Scegli un valore valido per {field}.",
    "heat.error.finite": "{field} deve essere un numero finito.",
    "heat.error.unit": "{field} deve essere un numero da 0 a 1.",
    "heat.error.flag": "{field} deve essere attivo o disattivo.",
    "heat.error.between": "{field} deve essere compreso tra 0 e 1.",
    "heat.error.mapping": "I colori delle categorie devono associare un colore a ogni livello.",
    "heat.error.count": "Usa al massimo {count} colori di categoria.",
    "heat.error.name": "Il nome di ogni categoria deve essere un testo di 1–1000 caratteri.",
    "heat.error.positive": "{field} deve essere maggiore di zero.",
    "heat.error.start": "{field} deve stare tra i limiti dei colori.",
    "heat.error.ticks": "{field} disegnerebbe {count} tick; usane al massimo {limit}.",
    "heat.error.text": "{field} deve essere un testo.",
    "heat.error.limits": "Scegli limiti dei colori finiti con il massimo maggiore del minimo.",
    "heat.error.midpoint": "Il punto centrale deve stare strettamente tra i limiti dei colori.",
    "heat.error.number": "{field} deve essere un numero.",
    "heat.error.finite_only": "{field} deve essere finito.",
    "heat.layout.tab": "Layout",
    "heat.layout.row_gap_mode": "Modalità separazione righe",
    "heat.layout.row_gap_size": "Ampiezza separazione righe",
    "heat.layout.row_gaps_after": "Separazioni righe dopo",
    "heat.layout.column_gap_mode": "Modalità separazione colonne",
    "heat.layout.column_gap_size": "Ampiezza separazione colonne",
    "heat.layout.column_gaps_after": "Separazioni colonne dopo",
    "heat.layout.show_row_labels": "Mostra etichette righe",
    "heat.layout.row_label_frequency": "Frequenza etichette righe",
    "heat.layout.row_label_every": "Passo etichette righe",
    "heat.layout.row_label_side": "Lato etichette righe",
    "heat.layout.row_label_font_size": "Dimensione font etichette righe",
    "heat.layout.show_column_labels": "Mostra etichette colonne",
    "heat.layout.column_label_frequency": "Frequenza etichette colonne",
    "heat.layout.column_label_every": "Passo etichette colonne",
    "heat.layout.column_label_rotation": "Rotazione etichette colonne",
    "heat.layout.column_label_side": "Lato etichette colonne",
    "heat.layout.column_label_font_size": "Dimensione font etichette colonne",
    "heat.layout.choice.None": "Nessuno",
    "heat.layout.choice.Every boundary": "Ogni separazione",
    "heat.layout.choice.Selected boundaries": "Selezionate",
    "heat.layout.choice.Automatic": "Automatica",
    "heat.layout.choice.Every Nth": "Ogni N",
    "heat.layout.choice.Legacy": "Predefinita (40°)",
    "heat.layout.choice.Horizontal": "Orizzontale",
    "heat.layout.choice.Diagonal": "Diagonale",
    "heat.layout.choice.Vertical": "Verticale",
    "heat.layout.choice.Left": "Sinistra",
    "heat.layout.choice.Right": "Destra",
    "heat.layout.choice.Bottom": "Sotto",
    "heat.layout.choice.Top": "Sopra",
    "heat.layout.note.gaps": "Le ampiezze delle separazioni sono in unità cella (da 0 a 2). Le posizioni partono da 1 dopo Trasponi e Inverti, separate da virgola (esempio: 2, 4).",
    "heat.layout.note.labels": "Lasciando vuota la dimensione del font resta il font predefinito dell’asse. Automatica mostra circa 25 etichette; Ogni N mostra ogni N-esima etichetta.",
    "heat.layout.error.gap_size": "{field} deve essere un numero da 0 a 2.",
    "heat.layout.error.min_items": "{field} richiede almeno 2 elementi sull’asse.",
    "heat.layout.error.boundaries_syntax": "{field} deve elencare posizioni intere separate da virgola.",
    "heat.layout.error.boundaries_duplicate": "{field} non può ripetere la stessa posizione.",
    "heat.layout.error.boundaries_range": "{field} deve usare posizioni da 1 a {max}.",
    "heat.layout.error.label_every": "{field} deve essere un numero intero da 1 a 10000.",
    "heat.layout.error.font_size": "{field} deve essere vuoto o un numero da 6 a 36.",
})

_EN.update({
    "analysis.linear.estimates.forward": "Y confidence interval at X",
    "analysis.linear.estimates.inverse": "X confidence interval at Y",
    "analysis.linear.estimates.x": "X value",
    "analysis.linear.estimates.y": "Y value",
    "analysis.linear.estimates.level": "Confidence level (%)",
    "analysis.linear.estimates.finite": "Enter a finite numeric value for {axis}.",
    "analysis.linear.estimates.range": "The requested estimate or confidence limit exceeds the supported numeric range.",
})
_IT.update({
    "analysis.linear.estimates.forward": "IC della media Y per X",
    "analysis.linear.estimates.inverse": "IC di X per Y",
    "analysis.linear.estimates.x": "Valore X",
    "analysis.linear.estimates.y": "Valore Y",
    "analysis.linear.estimates.level": "Livello di confidenza (%)",
    "analysis.linear.estimates.finite": "Inserisci un valore numerico finito per {axis}.",
    "analysis.linear.estimates.range": "La stima o il limite di confidenza richiesto supera l'intervallo numerico supportato.",
})

# Multiple regression (Linear family): fixed Gaussian observation weights, their dialog fields and their errors.
_MLR_WEIGHT_EN = {
    "analysis.mlr.mode": "Gaussian weighting", "analysis.mlr.exponent": "Weight exponent K",
    "analysis.mlr.sd": "Gaussian SD column", "analysis.mlr.weight": "Gaussian weight column",
    "analysis.mlr.future": "Weighted prediction intervals",
    "analysis.mlr.profile_weight": "Weight",
    "analysis.mlr.profile_weight_error": "The weight needs a finite number greater than 0, in the units of the "
                                         "training weights.",
    "analysis.mlr.choice.unweighted": "Unweighted", "analysis.mlr.choice.sd": "Inverse variance (SD column)",
    "analysis.mlr.choice.weight": "Weight column",
    "analysis.mlr.note.unweighted": "Every row counts equally: ordinary least squares, as before.",
    "analysis.mlr.note.abs_y": "Fixed weights 1/|Y| from the observed response: weighted least squares, no "
                               "iterations. A Y of zero is not allowed.",
    "analysis.mlr.note.y_squared": "Fixed weights 1/Y² from the observed response: weighted least squares, no "
                                   "iterations. A Y of zero is not allowed.",
    "analysis.mlr.note.power": "Fixed weights 1/|Y|^K from the observed response. K = 0 gives equal weights; any other "
                               "K does not allow a Y of zero.",
    "analysis.mlr.note.sd": "Fixed weights 1/SD² from the SD column. Rows without an SD leave the fit; an SD that is "
                            "present must be a finite number above 0.",
    "analysis.mlr.note.weight": "Fixed weights from the column. Rows without a weight leave the fit; a weight that is "
                                "present must be a finite number above 0.",
    "mlr.error.mode": "Choose Unweighted, 1/abs(Y), 1/Y², 1/abs(Y)^K, Inverse variance (SD column) or Weight column.",
    "mlr.error.exponent": "Weight exponent K must be a finite number.",
    "mlr.error.flag": "{name} must be yes or no.",
    "mlr.error.choose": "Choose a column for {field}.",
    "mlr.error.exists": "Choose an existing column for {field}.",
    "mlr.error.distinct": "{field} must be a column distinct from the response and the predictors.",
    "mlr.error.complex": 'Column "{column}" contains complex data.',
    "mlr.error.sd": 'Column "{column}" needs finite SD values greater than 0 (source row {row}: {value}).',
    "mlr.error.weights": 'Column "{column}" needs finite weights greater than 0 (source row {row}: {value}).',
    "mlr.error.zero": "The {choice} weighting cannot be used with a Y value of zero (source row {row}).",
    "mlr.error.range": "The {choice} weights are outside the numeric range.",
    "mlr.error.ratio": "The ratio between the largest and the smallest weight is outside the numeric range: a weight "
                       "would be zero relative to the largest one.",
    "mlr.error.profile_weight": 'Profile "{label}" needs a finite weight greater than 0 in the units of the training '
                                "weights.",
    "mlr.error.profile_range": "A profile weight puts the future observation variance outside the numeric range.",
    "mlr.error.profile_scale": "The raw weight scale of the training data is outside the numeric range, so profile "
                               "weights in raw units cannot be compared with it.",
    "mlr.error.rank": "The model is rank deficient after weighting. Remove redundant predictors or check the weights.",
    "mlr.lof.field": "Replicate lack-of-fit test",
    "mlr.lof.tab": "Diagnostics and predictions",
    "mlr.lof.sheet": "Lack of fit on replicates",
    "mlr.lof.weights": "The replicate lack-of-fit test needs an unweighted ordinary least squares fit. "
                       "With weights it is not calculated.",
    "mlr.lof.column.component": "Component",
    "mlr.lof.column.ss": "SS",
    "mlr.lof.column.df": "df",
    "mlr.lof.column.ms": "MS",
    "mlr.lof.column.f": "F",
    "mlr.lof.column.p": "p",
    "mlr.lof.column.n": "N",
    "mlr.lof.column.combinations": "Distinct combinations",
    "mlr.lof.column.rank": "Rank",
    "mlr.lof.column.groups": "Replicate groups",
    "mlr.lof.column.note": "Note",
    "mlr.lof.component.residual": "Residual",
    "mlr.lof.component.pure": "Pure error",
    "mlr.lof.component.lack": "Lack of fit",
    "mlr.lof.note.weights": "The replicate lack-of-fit test needs an unweighted ordinary least squares fit. "
                            "With weights it is not calculated.",
    "mlr.lof.note.nonfinite": "The replicate lack-of-fit test needs finite predictors, observations and residuals.",
    "mlr.lof.note.residuals": "The stored residuals do not agree with the fit, so lack of fit was not calculated.",
    "mlr.lof.note.predictions": "Predictions for the same predictor combination do not agree, so lack of fit was not calculated.",
    "mlr.lof.note.negative": "The lack-of-fit sum of squares is negative beyond the numeric tolerance, "
                             "so F and p were not calculated.",
    "mlr.lof.note.no_replicates": "The replicate lack-of-fit test needs repeated predictor combinations.",
    "mlr.lof.note.no_degrees": "The replicate lack-of-fit test needs more distinct predictor combinations than the rank of the fit.",
    "mlr.lof.note.zero_both": "Pure error is zero and lack of fit is zero, so F and p are not available.",
    "mlr.lof.note.zero_pure": "Pure error is zero while lack of fit is positive, so F and p are not available.",
    "mlr.lof.note.clamped": "A tiny negative lack-of-fit sum of squares was set to zero. "
                            "Comparison of lack of fit with the variation among replicates that share every predictor.",
    "mlr.lof.note.available": "Comparison of lack of fit with the variation among replicates that share every predictor.",
}
_MLR_WEIGHT_IT = {
    "analysis.mlr.mode": "Pesatura gaussiana", "analysis.mlr.exponent": "Esponente del peso K",
    "analysis.mlr.sd": "Colonna SD gaussiana", "analysis.mlr.weight": "Colonna dei pesi gaussiana",
    "analysis.mlr.future": "Intervalli di predizione pesati",
    "analysis.mlr.profile_weight": "Peso",
    "analysis.mlr.profile_weight_error": "Il peso deve essere un numero finito maggiore di 0, nelle unità dei pesi "
                                         "di stima.",
    "analysis.mlr.choice.unweighted": "Senza pesi", "analysis.mlr.choice.sd": "Varianza inversa (colonna SD)",
    "analysis.mlr.choice.weight": "Colonna dei pesi",
    "analysis.mlr.note.unweighted": "Ogni riga conta allo stesso modo: minimi quadrati ordinari, come prima.",
    "analysis.mlr.note.abs_y": "Pesi fissi 1/|Y| dalla risposta osservata: minimi quadrati pesati, senza "
                               "iterazioni. Non è ammesso Y uguale a zero.",
    "analysis.mlr.note.y_squared": "Pesi fissi 1/Y² dalla risposta osservata: minimi quadrati pesati, senza "
                                   "iterazioni. Non è ammesso Y uguale a zero.",
    "analysis.mlr.note.power": "Pesi fissi 1/|Y|^K dalla risposta osservata. Con K = 0 i pesi sono uguali; con ogni "
                               "altro K non è ammesso Y uguale a zero.",
    "analysis.mlr.note.sd": "Pesi fissi 1/SD² dalla colonna SD. Le righe senza SD escono dal fit; una SD presente deve "
                            "essere un numero finito maggiore di 0.",
    "analysis.mlr.note.weight": "Pesi fissi dalla colonna. Le righe senza peso escono dal fit; un peso presente deve "
                                "essere un numero finito maggiore di 0.",
    "mlr.error.mode": "Scegli Senza pesi, 1/abs(Y), 1/Y², 1/abs(Y)^K, Varianza inversa (colonna SD) o Colonna dei pesi.",
    "mlr.error.exponent": "L'esponente del peso K deve essere un numero finito.",
    "mlr.error.flag": "{name} deve essere sì o no.",
    "mlr.error.choose": "Scegli una colonna per {field}.",
    "mlr.error.exists": "Scegli una colonna esistente per {field}.",
    "mlr.error.distinct": "{field} deve essere una colonna diversa dalla risposta e dai predittori.",
    "mlr.error.complex": 'La colonna "{column}" contiene numeri complessi.',
    "mlr.error.sd": 'La colonna "{column}" richiede valori SD finiti maggiori di 0 (riga sorgente {row}: {value}).',
    "mlr.error.weights": 'La colonna "{column}" richiede pesi finiti maggiori di 0 (riga sorgente {row}: {value}).',
    "mlr.error.zero": "La pesatura {choice} non è utilizzabile con un valore Y uguale a zero (riga sorgente {row}).",
    "mlr.error.range": "I pesi {choice} sono fuori dall'intervallo numerico.",
    "mlr.error.ratio": "Il rapporto fra il peso maggiore e il minore è fuori dall'intervallo numerico: un peso "
                       "sarebbe zero rispetto al maggiore.",
    "mlr.error.profile_weight": 'Il profilo "{label}" richiede un peso finito maggiore di 0 nelle unità dei pesi di '
                                "stima.",
    "mlr.error.profile_range": "Il peso di un profilo porta la varianza della futura osservazione fuori "
                               "dall'intervallo numerico.",
    "mlr.error.profile_scale": "La scala dei pesi grezzi dei dati di stima è fuori dall'intervallo numerico: i pesi "
                               "dei profili in unità grezze non possono essere confrontati con essa.",
    "mlr.error.rank": "Il modello è a rango deficiente dopo la pesatura. Rimuovi i predittori ridondanti o controlla "
                      "i pesi.",
    "mlr.lof.field": "Test di mancato adattamento sulle repliche",
    "mlr.lof.tab": "Diagnostica e previsioni",
    "mlr.lof.sheet": "Mancato adattamento sulle repliche",
    "mlr.lof.weights": "Il test di mancato adattamento sulle repliche richiede un fit ai minimi quadrati ordinari senza pesi. "
                       "Con i pesi non viene calcolato.",
    "mlr.lof.column.component": "Componente",
    "mlr.lof.column.ss": "SS",
    "mlr.lof.column.df": "gdl",
    "mlr.lof.column.ms": "MS",
    "mlr.lof.column.f": "F",
    "mlr.lof.column.p": "p",
    "mlr.lof.column.n": "N",
    "mlr.lof.column.combinations": "Combinazioni distinte",
    "mlr.lof.column.rank": "Rango",
    "mlr.lof.column.groups": "Gruppi con repliche",
    "mlr.lof.column.note": "Nota",
    "mlr.lof.component.residual": "Residuo",
    "mlr.lof.component.pure": "Errore puro",
    "mlr.lof.component.lack": "Mancato adattamento",
    "mlr.lof.note.weights": "Il test di mancato adattamento sulle repliche richiede un fit ai minimi quadrati ordinari senza pesi. "
                            "Con i pesi non viene calcolato.",
    "mlr.lof.note.nonfinite": "Il test di mancato adattamento sulle repliche richiede predittori, osservazioni e residui finiti.",
    "mlr.lof.note.residuals": "I residui salvati non coincidono con il fit, quindi il mancato adattamento non è stato calcolato.",
    "mlr.lof.note.predictions": "Le previsioni della stessa combinazione di predittori non coincidono, quindi il mancato adattamento non è stato calcolato.",
    "mlr.lof.note.negative": "La somma dei quadrati di mancato adattamento è negativa oltre la tolleranza numerica, "
                             "quindi F e p non sono stati calcolati.",
    "mlr.lof.note.no_replicates": "Il test di mancato adattamento sulle repliche richiede combinazioni di predittori ripetute.",
    "mlr.lof.note.no_degrees": "Il test di mancato adattamento sulle repliche richiede più combinazioni distinte di predittori del rango del fit.",
    "mlr.lof.note.zero_both": "L'errore puro è zero e il mancato adattamento è zero, quindi F e p non sono disponibili.",
    "mlr.lof.note.zero_pure": "L'errore puro è zero mentre il mancato adattamento è positivo, quindi F e p non sono disponibili.",
    "mlr.lof.note.clamped": "Una somma dei quadrati di mancato adattamento negativa e minuscola è stata posta a zero. "
                            "Confronto del mancato adattamento con la variazione fra le repliche che condividono tutti i predittori.",
    "mlr.lof.note.available": "Confronto del mancato adattamento con la variazione fra le repliche che condividono tutti i predittori.",
}
_EN.update(_MLR_WEIGHT_EN)
_IT.update(_MLR_WEIGHT_IT)

# Multiple regression (Linear family): comparison with a second model on a common sample.
_MLR_COMPARE_EN = {
    "mlr.cmp.tab": "Compare", "mlr.cmp.field": "Compare with a second model",
    "mlr.cmp.predictors": "Second model predictors", "mlr.cmp.categorical": "Second model categorical predictors",
    "mlr.cmp.interactions": "Second model interactions", "mlr.cmp.intercept_only": "Second model intercept only",
    "mlr.cmp.too_many_pairs": "Too many predictors to list every pair of interactions.",
    "mlr.cmp.weights": "Comparing two models needs an unweighted ordinary least squares fit. With weights it is not "
                       "calculated and the fit is unchanged.",
    "mlr.cmp.sheet.comparison": "Model comparison", "mlr.cmp.sheet.test": "Comparison test",
    "mlr.cmp.sheet.sample": "Comparison sample", "mlr.cmp.sheet.second": "Second model coefficients",
    "mlr.cmp.sheet.first_common": "First model on the common sample",
    "mlr.cmp.sheet.levels": "Comparison reference levels",
    "mlr.cmp.role.first": "First model", "mlr.cmp.role.second": "Second model",
    "mlr.cmp.role.unavailable": "Unavailable", "mlr.cmp.test.partial": "Partial F test",
    "mlr.cmp.sample.rows": "Worksheet rows", "mlr.cmp.sample.n": "Common sample N",
    "mlr.cmp.sample.excluded": "Excluded rows", "mlr.cmp.sample.main": "Rows of the main fit",
    "mlr.cmp.column.model": "Model", "mlr.cmp.column.test": "Test", "mlr.cmp.column.quantity": "Quantity",
    "mlr.cmp.column.terms": "Terms", "mlr.cmp.column.n": "N", "mlr.cmp.column.rank": "Rank",
    "mlr.cmp.column.residual_df": "Residual df", "mlr.cmp.column.sse": "SSE",
    "mlr.cmp.column.loglik": "Log likelihood", "mlr.cmp.column.aicc": "AICc", "mlr.cmp.column.bic": "BIC",
    "mlr.cmp.column.note": "Note", "mlr.cmp.column.reduced": "Reduced model", "mlr.cmp.column.full": "Full model",
    "mlr.cmp.column.df1": "Numerator df", "mlr.cmp.column.df2": "Denominator df", "mlr.cmp.column.f": "F",
    "mlr.cmp.column.p": "p",
    "mlr.cmp.note.aliased": "The design is rank deficient: some columns are combinations of earlier ones and their "
                            "coefficients are not estimated.",
    "mlr.cmp.note.aicc": "AICc is not defined because N − K − 1 is not positive.",
    "mlr.cmp.note.zero": "The residual sum of squares is zero: the log-likelihood, AICc and BIC are not defined.",
    "mlr.cmp.note.partial": "Partial F test of the terms that the full model adds to the reduced one.",
    "mlr.cmp.note.not_nested": "The designs are not nested, because neither column space contains the other. F and p "
                               "are not available; compare the information criteria.",
    "mlr.cmp.note.identical": "The two designs span the same column space, so the fits are identical and there is "
                              "nothing to test.",
    "mlr.cmp.note.no_df": "The full model has no residual degrees of freedom, so F and p are not available.",
    "mlr.cmp.note.zero_full": "The residual sum of squares of the full model is zero, so F and p are not available.",
    "mlr.cmp.note.weights": "Comparing two models needs an unweighted ordinary least squares fit. With weights it is "
                            "not calculated and the fit above is unchanged.",
    "mlr.error.cmp_list": "{name} must be a list of columns.",
    "mlr.error.cmp_twice": "{name} lists a column twice.",
    "mlr.error.cmp_pairs": "Interactions must be a list of column pairs.",
    "mlr.error.cmp_pair": "Each interaction must name two columns.",
    "mlr.error.cmp_same": 'An interaction needs two different columns, not "{column}" twice.',
    "mlr.error.cmp_unknown_pair": 'The interaction uses "{column}", which is not a predictor of the second model.',
    "mlr.error.cmp_only": "Intercept only excludes predictors and interactions: clear them or turn it off.",
    "mlr.error.cmp_none": "Choose at least one predictor for the second model, or select intercept only.",
    "mlr.error.cmp_response": "The response cannot be a predictor of the second model.",
    "mlr.error.cmp_categories": "Identify the categorical predictors from the second model predictors.",
    "mlr.error.cmp_missing": 'Choose existing columns for the second model ("{column}" is not in the worksheet).',
    "mlr.error.cmp_levels": 'Categorical predictor "{column}" needs 2 to 100 levels on the rows shared by both '
                            "models; it has {count}.",
    "mlr.error.cmp_duplicate": 'Duplicate model term "{column}". Rename the source column.',
    "mlr.error.cmp_size": "Model has too many parameters for these data.",
    "mlr.error.cmp_no_rows": "No row is complete for the response and the columns of both models.",
    "mlr.error.cmp_response_missing": "Choose an existing column for the response.",
    "mlr.error.cmp_range": "The design contains values outside the numeric range.",
}
_MLR_COMPARE_IT = {
    "mlr.cmp.tab": "Confronta", "mlr.cmp.field": "Confronta con un secondo modello",
    "mlr.cmp.predictors": "Predittori del secondo modello",
    "mlr.cmp.categorical": "Predittori categorici del secondo modello",
    "mlr.cmp.interactions": "Interazioni del secondo modello",
    "mlr.cmp.intercept_only": "Secondo modello con la sola intercetta",
    "mlr.cmp.too_many_pairs": "Troppi predittori per elencare tutte le coppie di interazioni.",
    "mlr.cmp.weights": "Il confronto fra due modelli richiede un fit ai minimi quadrati ordinari senza pesi. Con i "
                       "pesi non viene calcolato e il fit resta invariato.",
    "mlr.cmp.sheet.comparison": "Confronto dei modelli", "mlr.cmp.sheet.test": "Test del confronto",
    "mlr.cmp.sheet.sample": "Campione del confronto", "mlr.cmp.sheet.second": "Coefficienti del secondo modello",
    "mlr.cmp.sheet.first_common": "Primo modello sul campione comune",
    "mlr.cmp.sheet.levels": "Livelli di riferimento del confronto",
    "mlr.cmp.role.first": "Primo modello", "mlr.cmp.role.second": "Secondo modello",
    "mlr.cmp.role.unavailable": "Non disponibile", "mlr.cmp.test.partial": "Test F parziale",
    "mlr.cmp.sample.rows": "Righe del foglio", "mlr.cmp.sample.n": "N del campione comune",
    "mlr.cmp.sample.excluded": "Righe escluse", "mlr.cmp.sample.main": "Righe del fit principale",
    "mlr.cmp.column.model": "Modello", "mlr.cmp.column.test": "Test", "mlr.cmp.column.quantity": "Grandezza",
    "mlr.cmp.column.terms": "Termini", "mlr.cmp.column.n": "N", "mlr.cmp.column.rank": "Rango",
    "mlr.cmp.column.residual_df": "gdl residui", "mlr.cmp.column.sse": "SSE",
    "mlr.cmp.column.loglik": "Log-verosimiglianza", "mlr.cmp.column.aicc": "AICc", "mlr.cmp.column.bic": "BIC",
    "mlr.cmp.column.note": "Nota", "mlr.cmp.column.reduced": "Modello ridotto",
    "mlr.cmp.column.full": "Modello completo", "mlr.cmp.column.df1": "gdl numeratore",
    "mlr.cmp.column.df2": "gdl denominatore", "mlr.cmp.column.f": "F", "mlr.cmp.column.p": "p",
    "mlr.cmp.note.aliased": "Il disegno è a rango deficiente: alcune colonne sono combinazioni di quelle precedenti e "
                            "i loro coefficienti non sono stimati.",
    "mlr.cmp.note.aicc": "L'AICc non è definito perché N − K − 1 non è positivo.",
    "mlr.cmp.note.zero": "La somma dei quadrati dei residui è zero: log-verosimiglianza, AICc e BIC non sono definiti.",
    "mlr.cmp.note.partial": "Test F parziale dei termini che il modello completo aggiunge a quello ridotto.",
    "mlr.cmp.note.not_nested": "I disegni non sono annidati, perché nessuno dei due spazi delle colonne contiene "
                               "l'altro. F e p non sono disponibili; confronta gli indici di informazione.",
    "mlr.cmp.note.identical": "I due disegni generano lo stesso spazio delle colonne: i fit sono identici e non c'è "
                              "nulla da verificare.",
    "mlr.cmp.note.no_df": "Il modello completo non ha gradi di libertà residui: F e p non sono disponibili.",
    "mlr.cmp.note.zero_full": "La somma dei quadrati dei residui del modello completo è zero: F e p non sono "
                              "disponibili.",
    "mlr.cmp.note.weights": "Il confronto fra due modelli richiede un fit ai minimi quadrati ordinari senza pesi. Con "
                            "i pesi non viene calcolato e il fit qui sopra resta invariato.",
    "mlr.error.cmp_list": "{name} deve essere un elenco di colonne.",
    "mlr.error.cmp_twice": "{name} elenca due volte la stessa colonna.",
    "mlr.error.cmp_pairs": "Le interazioni devono essere un elenco di coppie di colonne.",
    "mlr.error.cmp_pair": "Ogni interazione deve indicare due colonne.",
    "mlr.error.cmp_same": 'Un\'interazione richiede due colonne diverse, non "{column}" due volte.',
    "mlr.error.cmp_unknown_pair": 'L\'interazione usa "{column}", che non è un predittore del secondo modello.',
    "mlr.error.cmp_only": "Con la sola intercetta non si usano predittori né interazioni: svuotali oppure disattiva "
                          "l'opzione.",
    "mlr.error.cmp_none": "Scegli almeno un predittore per il secondo modello, oppure seleziona la sola intercetta.",
    "mlr.error.cmp_response": "La risposta non può essere un predittore del secondo modello.",
    "mlr.error.cmp_categories": "Indica i predittori categorici fra i predittori del secondo modello.",
    "mlr.error.cmp_missing": 'Scegli colonne esistenti per il secondo modello ("{column}" non è nel foglio).',
    "mlr.error.cmp_levels": 'Il predittore categorico "{column}" richiede da 2 a 100 livelli sulle righe comuni ai '
                            "due modelli; ne ha {count}.",
    "mlr.error.cmp_duplicate": 'Termine duplicato "{column}" nel modello. Rinomina la colonna sorgente.',
    "mlr.error.cmp_size": "Il modello ha troppi parametri per questi dati.",
    "mlr.error.cmp_no_rows": "Nessuna riga è completa per la risposta e per le colonne di entrambi i modelli.",
    "mlr.error.cmp_response_missing": "Scegli una colonna esistente per la risposta.",
    "mlr.error.cmp_range": "Il disegno contiene valori fuori dall'intervallo numerico.",
}
_EN.update(_MLR_COMPARE_EN)
_IT.update(_MLR_COMPARE_IT)

# Negative binomial regression (NB2, 0.93): dialog captions, choices, the hint and the engine messages.
# Error texts match the English strings of analisi/nb2_regression.py exactly; recipes and sheets stay English.
_EN.update({
    "nb2.field.response": "Response", "nb2.field.predictors": "Predictors",
    "nb2.field.categories": "Categorical predictors", "nb2.field.exposure": "Exposure",
    "nb2.field.mode": "Dispersion mode", "nb2.field.alpha": "Dispersion alpha",
    "nb2.field.level": "Confidence level (%)", "nb2.field.plot": "Residual plot",
    "nb2.choice.estimated": "Estimated ML", "nb2.choice.fixed": "Fixed",
    "nb2.hint": "NB2 model: log μ = Xβ + log(exposure), Var(Y) = μ + αμ². Estimated ML fits α with the "
                "coefficients; Fixed uses the α you enter. Coefficients and IRR use Wald intervals.",
    "nb2.reason.not finite": "not finite", "nb2.reason.not positive definite": "not positive definite",
    "nb2.reason.nearly singular": "nearly singular",
    "nb2.error.choose": "Choose a column for {field}.",
    "nb2.error.select": "Select at least one column for {field}.",
    "nb2.error.column": 'Column "{column}" is not in the table.',
    "nb2.error.columns": "{field}: choose columns of the table.",
    "nb2.error.once": "{field}: choose each column once.",
    "nb2.error.number": "{field} must be a number.",
    "nb2.error.finite": "{field} must be finite.",
    "nb2.error.predictors": "Choose from 1 to 8 predictors.",
    "nb2.error.response_predictor": "The response cannot also be a predictor.",
    "nb2.error.categories": "Categorical predictors must be chosen among the predictors.",
    "nb2.error.exposure_distinct": "Exposure must be a column distinct from the response and the predictors.",
    "nb2.error.mode": "Choose Estimated ML or Fixed.",
    "nb2.error.alpha": "Dispersion alpha must be from 0.000001 to 1000.",
    "nb2.error.level": "Confidence level (%) must be strictly between 0 and 100.",
    "nb2.error.plot": "Residual plot must be on or off.",
    "nb2.error.complex": 'Column "{column}" contains complex data.',
    "nb2.error.counts": 'Response "{column}" needs whole counts of 0 or more (row {row}: {value}).',
    "nb2.error.numbers": 'Predictor "{column}" needs finite numbers (row {row}: {value}).',
    "nb2.error.exposure": 'Exposure "{column}" needs finite values greater than 0 (row {row}: {value}).',
    "nb2.error.no_rows": "No row has a response, every predictor and the exposure.",
    "nb2.error.rows": "The model would use {rows} complete rows; the limit is 50,000.",
    "nb2.error.event": "Negative binomial regression needs at least one observed event (a count above 0).",
    "nb2.error.levels": 'Categorical predictor "{column}" must have 2 to 100 levels among the complete rows.',
    "nb2.error.coefficients": "The model has {count} coefficients; the limit is 32.",
    "nb2.error.too_few": "The model has {count} coefficients for {rows} complete rows. Use fewer predictors or "
                         "more rows.",
    "nb2.error.rank": "The model is rank deficient. Remove redundant predictors.",
    "nb2.error.duplicate": 'Duplicate model term "{term}". Rename the source column.',
    "nb2.error.parameters": "Model has too many parameters for these data.",
    "nb2.error.converge": "The regression did not converge. Check categories or predictor ranges whose counts are "
                          "all zero.",
    "nb2.error.ml_converge": "Estimated ML did not converge: the coefficients do not settle. Check categories or "
                             "predictor ranges whose counts are all zero.",
    "nb2.error.ml_finite": "Estimated ML did not converge: the likelihood is not finite over the range of alpha.",
    "nb2.error.poisson": "Estimated ML has no interior maximum: the likelihood keeps increasing toward alpha = 0, "
                         "the Poisson boundary (the counts are not overdispersed). Use Fixed dispersion or Poisson "
                         "regression.",
    "nb2.error.upper": "Estimated ML has no interior maximum: the likelihood keeps increasing beyond alpha = 1000. "
                       "Use Fixed dispersion.",
    "nb2.error.solve": "Estimated ML did not converge while solving for alpha.",
    "nb2.error.limit": "Estimated ML stopped at alpha = {alpha}, a limit of the supported range, so it is not an "
                       "estimate. Use Fixed dispersion.",
    "nb2.error.fisher": "The Fisher information is {reason} at the estimate, so the standard errors are not "
                        "identifiable for these data.",
    "nb2.error.hessian": "Estimated ML: the Hessian is {reason} at the estimate, so alpha and the standard errors "
                         "are not identifiable for these data.",
    "nb2.error.range": "The estimates or their exponentials are outside the supported numeric range. Rescale the "
                       "predictors.",
    "nb2.error.fitted": "The fitted values are outside the supported numeric range. Rescale the predictors or the "
                        "exposure.",
})
_IT.update({
    "nb2.field.response": "Risposta", "nb2.field.predictors": "Predittori",
    "nb2.field.categories": "Predittori categorici", "nb2.field.exposure": "Esposizione",
    "nb2.field.mode": "Dispersione", "nb2.field.alpha": "Alfa di dispersione",
    "nb2.field.level": "Livello di confidenza (%)", "nb2.field.plot": "Grafico dei residui",
    "nb2.choice.estimated": "Stimata (ML)", "nb2.choice.fixed": "Fissa",
    "nb2.hint": "Modello NB2: log μ = Xβ + log(esposizione), Var(Y) = μ + αμ². Stimata (ML) stima α insieme ai "
                "coefficienti; Fissa usa l’α indicato. Coefficienti e IRR hanno intervalli di Wald.",
    "nb2.reason.not finite": "non finita", "nb2.reason.not positive definite": "non definita positiva",
    "nb2.reason.nearly singular": "quasi singolare",
    "nb2.error.choose": "Scegli una colonna per {field}.",
    "nb2.error.select": "Seleziona almeno una colonna per {field}.",
    "nb2.error.column": 'La colonna "{column}" non è nella tabella.',
    "nb2.error.columns": "{field}: scegli colonne della tabella.",
    "nb2.error.once": "{field}: scegli ogni colonna una sola volta.",
    "nb2.error.number": "{field}: inserisci un numero.",
    "nb2.error.finite": "{field}: inserisci un numero finito.",
    "nb2.error.predictors": "Scegli da 1 a 8 predittori.",
    "nb2.error.response_predictor": "La risposta non può essere anche un predittore.",
    "nb2.error.categories": "I predittori categorici vanno scelti fra i predittori.",
    "nb2.error.exposure_distinct": "L’esposizione deve essere una colonna diversa dalla risposta e dai predittori.",
    "nb2.error.mode": "Scegli Stimata (ML) o Fissa.",
    "nb2.error.alpha": "L’alfa di dispersione deve essere compreso fra 0,000001 e 1000.",
    "nb2.error.level": "Il livello di confidenza (%) deve essere strettamente compreso fra 0 e 100.",
    "nb2.error.plot": "Il grafico dei residui deve essere attivo o disattivo.",
    "nb2.error.complex": 'La colonna "{column}" contiene numeri complessi.',
    "nb2.error.counts": 'La risposta "{column}" richiede conteggi interi pari ad almeno 0 (riga {row}: {value}).',
    "nb2.error.numbers": 'Il predittore "{column}" richiede numeri finiti (riga {row}: {value}).',
    "nb2.error.exposure": 'L’esposizione "{column}" richiede valori finiti maggiori di 0 (riga {row}: {value}).',
    "nb2.error.no_rows": "Nessuna riga ha la risposta, tutti i predittori e l’esposizione.",
    "nb2.error.rows": "Il modello userebbe {rows} righe complete; il limite è 50.000.",
    "nb2.error.event": "La regressione binomiale negativa richiede almeno un evento osservato (un conteggio "
                       "maggiore di 0).",
    "nb2.error.levels": 'Il predittore categorico "{column}" deve avere da 2 a 100 livelli nelle righe complete.',
    "nb2.error.coefficients": "Il modello ha {count} coefficienti; il limite è 32.",
    "nb2.error.too_few": "Il modello ha {count} coefficienti per {rows} righe complete. Usa meno predittori o più "
                         "righe.",
    "nb2.error.rank": "Il modello è a rango deficiente. Rimuovi i predittori ridondanti.",
    "nb2.error.duplicate": 'Termine del modello duplicato "{term}". Rinomina la colonna sorgente.',
    "nb2.error.parameters": "Il modello ha troppi parametri per questi dati.",
    "nb2.error.converge": "La regressione non converge. Controlla le categorie o gli intervalli dei predittori con "
                          "conteggi tutti nulli.",
    "nb2.error.ml_converge": "La stima ML non converge: i coefficienti non si stabilizzano. Controlla le categorie o "
                             "gli intervalli dei predittori con conteggi tutti nulli.",
    "nb2.error.ml_finite": "La stima ML non converge: la verosimiglianza non è finita nell’intervallo di alfa.",
    "nb2.error.poisson": "La stima ML non ha un massimo interno: la verosimiglianza continua a crescere verso "
                         "alfa = 0, il bordo di Poisson (i conteggi non sono sovradispersi). Usa la dispersione Fissa "
                         "o la regressione di Poisson.",
    "nb2.error.upper": "La stima ML non ha un massimo interno: la verosimiglianza continua a crescere oltre "
                       "alfa = 1000. Usa la dispersione Fissa.",
    "nb2.error.solve": "La stima ML non converge nella ricerca di alfa.",
    "nb2.error.limit": "La stima ML si è fermata ad alfa = {alpha}, un limite dell’intervallo supportato, quindi non "
                       "è una stima. Usa la dispersione Fissa.",
    "nb2.error.fisher": "L’informazione di Fisher è {reason} nella stima, quindi gli errori standard non sono "
                        "identificabili per questi dati.",
    "nb2.error.hessian": "Stima ML: l’Hessiana è {reason} nella stima, quindi alfa e gli errori standard non sono "
                         "identificabili per questi dati.",
    "nb2.error.range": "Le stime o i loro esponenziali sono fuori dall’intervallo numerico supportato. Riscala i "
                       "predittori.",
    "nb2.error.fitted": "I valori stimati sono fuori dall’intervallo numerico supportato. Riscala i predittori o "
                        "l’esposizione.",
})

# Inverse intervals on a nonlinear standard curve. Error texts match the engine strings.
_EN.update({
    "calib.inverse_nonlinear.note": (
        "Pointwise asymptotic approximation from the fitted curve and its covariance. "
        "Not a likelihood profile, a simultaneous band or a bootstrap, and not an extrapolation."),
    "calib.inverse_nonlinear.association": (
        "Inverse intervals are not available for One-phase association. Choose None."),
    "calib.inverse_nonlinear.forward_models": "Y from X supports the Linear curve, One-phase decay, 4PL and 5PL.",
    "calib.inverse_nonlinear.5pl_plateaus": (
        "The 5PL model could not estimate the regression reliably. "
        "Include standards with responses between the two plateaus."),
    "calib.inverse_nonlinear.queries": "Inverse intervals accept at most 256 unknown responses.",
    "calib.inverse_nonlinear.level": "Choose a confidence level strictly between 0 and 100.",
    "calib.inverse_nonlinear.uncertainty": "Select None, Mean response or Prediction.",
    "calib.inverse_nonlinear.unknown": "Choose a column of unknown response values.",
    "calib.inverse_nonlinear.replicates": (
        "Choose a column of replicate counts, or leave the field empty for k = 1."),
    "calib.inverse_nonlinear.replicates_distinct": (
        "Choose a replicate count column distinct from X, Y and the unknown values."),
    "calib.inverse_nonlinear.replicates_row": (
        'Column "{column}" needs a whole number of replicates between 1 and {maximum} on row {row}.'),
    "calib.inverse_nonlinear.field.uncertainty": "Uncertainty",
    "calib.inverse_nonlinear.field.level": "Confidence level (%)",
    "calib.inverse_nonlinear.field.replicates": "Replicate count column",
    "calib.inverse_nonlinear.field.responses": "Unknown responses",
    "calib.inverse_nonlinear.field.model": "Model",
    "calib.inverse_nonlinear.field.model_log10": "Model (log10 X)",
    "calib.inverse_nonlinear.field.model_concentration": "Model (concentration X)",
    "calib.inverse_nonlinear.field.curve": "Curve",
    "calib.inverse_nonlinear.field.direction": "Direction",
})
_IT.update({
    "calib.inverse_nonlinear.note": (
        "Approssimazione asintotica puntuale dalla curva stimata e dalla sua covarianza. "
        "Non è un profilo di verosimiglianza, una banda simultanea o un bootstrap, e non è un'estrapolazione."),
    "calib.inverse_nonlinear.association": (
        "Gli intervalli inversi non sono disponibili per One-phase association. Scegli None."),
    "calib.inverse_nonlinear.forward_models": (
        "Y da X supporta la curva lineare, il decadimento monofase e i modelli 4PL e 5PL."),
    "calib.inverse_nonlinear.5pl_plateaus": (
        "Il modello 5PL non riesce a stimare la regressione in modo affidabile. "
        "Includi standard con risposte comprese tra i due plateau."),
    "calib.inverse_nonlinear.queries": "Gli intervalli inversi accettano al massimo 256 risposte incognite.",
    "calib.inverse_nonlinear.level": "Scegli un livello di confidenza strettamente compreso tra 0 e 100.",
    "calib.inverse_nonlinear.uncertainty": "Scegli None, Mean response o Prediction.",
    "calib.inverse_nonlinear.unknown": "Scegli una colonna di risposte incognite.",
    "calib.inverse_nonlinear.replicates": (
        "Scegli una colonna con il numero di repliche, oppure lascia il campo vuoto per k = 1."),
    "calib.inverse_nonlinear.replicates_distinct": (
        "Scegli una colonna del numero di repliche diversa da X, Y e dai valori incogniti."),
    "calib.inverse_nonlinear.replicates_row": (
        'La colonna "{column}" richiede un numero intero di repliche tra 1 e {maximum} alla riga {row}.'),
    "calib.inverse_nonlinear.field.uncertainty": "Incertezza",
    "calib.inverse_nonlinear.field.level": "Livello di confidenza (%)",
    "calib.inverse_nonlinear.field.replicates": "Colonna del numero di repliche",
    "calib.inverse_nonlinear.field.responses": "Risposte incognite",
    "calib.inverse_nonlinear.field.model": "Modello",
    "calib.inverse_nonlinear.field.model_log10": "Modello (log10 X)",
    "calib.inverse_nonlinear.field.model_concentration": "Modello (concentrazione X)",
    "calib.inverse_nonlinear.field.curve": "Curva",
    "calib.inverse_nonlinear.field.direction": "Direzione",
})

# Rational Padé (1,1) standard curve. Error texts match the engine strings.
_EN.update({
    "calib.pade.note": (
        "Normalized abscissa z = (X − X min) / (X max − X min); "
        "Y = (A0 + A1·z) / (1 + B1·z). Point estimates only."),
    "calib.pade.intervals": "Intervals are not available for {model}. Choose None.",
    "calib.pade.forward_models": "Y from X supports the Linear curve, One-phase decay, 4PL, 5PL and Padé (1,1).",
    "calib.pade.min_standards": "Padé (1,1) requires at least four observations and three distinct X values.",
    "calib.pade.x_interval": "The calibration standards do not define an X interval.",
    "calib.pade.constant_y": "Response values have zero variation.",
    "calib.pade.distinct_xy": "Select distinct columns for X and Y.",
    "calib.pade.unknown_x": "Choose a column of unknown X values.",
    "calib.pade.empty_unknown_x": "Enter one or more unknown X values.",
    "calib.pade.empty_unknown_y": "Enter one or more unknown response values.",
    "calib.pade.non_finite_x": "The calibration standards contain non-finite X values.",
    "calib.pade.non_finite_y": "The calibration standards contain non-finite Y values.",
    "calib.pade.y_range": "Response values exceed the numerical range.",
    "calib.pade.unestimable": "Could not estimate a finite Padé (1,1) calibration curve.",
    "calib.pade.denom": "Padé (1,1) denominator constraint could not be satisfied.",
    "calib.pade.pole": "Padé (1,1) denominator approaches zero inside the calibration domain.",
    "calib.pade.nonnumeric": 'Column "{column}" contains non-numeric or infinite data.',
    "calib.pade.field.unknown_x": "Unknown X",
})
_IT.update({
    "calib.pade.note": (
        "Ascissa normalizzata z = (X − X min) / (X max − X min); "
        "Y = (A0 + A1·z) / (1 + B1·z). Solo stime puntuali."),
    "calib.pade.intervals": "Gli intervalli non sono disponibili per {model}. Scegli Nessuno.",
    "calib.pade.forward_models": "Y da X supporta la curva Lineare, il decadimento monofase, 4PL, 5PL e Padé (1,1).",
    "calib.pade.min_standards": "Padé (1,1) richiede almeno quattro osservazioni e tre valori distinti di X.",
    "calib.pade.x_interval": "Gli standard di calibrazione non definiscono un intervallo di X.",
    "calib.pade.constant_y": "I valori di risposta hanno variazione nulla.",
    "calib.pade.distinct_xy": "Scegli colonne distinte per X e Y.",
    "calib.pade.unknown_x": "Scegli una colonna di X incognite.",
    "calib.pade.empty_unknown_x": "Inserisci uno o più valori incogniti di X.",
    "calib.pade.empty_unknown_y": "Inserisci uno o più valori di risposta incogniti.",
    "calib.pade.non_finite_x": "Gli standard di calibrazione contengono valori X non finiti.",
    "calib.pade.non_finite_y": "Gli standard di calibrazione contengono valori Y non finiti.",
    "calib.pade.y_range": "I valori di risposta superano l’intervallo numerico.",
    "calib.pade.unestimable": "Impossibile stimare una curva di calibrazione Padé (1,1) finita.",
    "calib.pade.denom": "Impossibile soddisfare il vincolo sul denominatore di Padé (1,1).",
    "calib.pade.pole": "Il denominatore di Padé (1,1) si avvicina a zero nell’intervallo di calibrazione.",
    "calib.pade.nonnumeric": 'La colonna "{column}" contiene dati non numerici o infiniti.',
    "calib.pade.field.unknown_x": "X incognite",
})

# ANCOVA with adjusted means. The "ancova.error." entries match the English text raised by the engine.
_EN.update({
    'ancova.error.unique': 'Worksheet column names must be unique.',
    'ancova.error.choose': 'Choose a column for {field}.',
    'ancova.error.exists': 'Choose an existing column for {field}: "{column}" is not in the worksheet.',
    'ancova.error.different': 'Choose three different columns for Response, Covariate and Group. {field} repeats "{column}".',
    'ancova.error.slope_model': 'Slope model must be Common or By group.',
    'ancova.error.domain': 'Reference domain must be Common range or Allow extrapolation.',
    'ancova.error.comparisons': 'Comparisons must be All pairs, Against control or None.',
    'ancova.error.adjustment': 'Adjustment must be Holm, Bonferroni or None.',
    'ancova.error.graph': 'Graph must be Fitted lines, Adjusted means or Residuals.',
    'ancova.error.level': 'Confidence level (%) must be a number greater than 0 and less than 100.',
    'ancova.error.reference': 'Reference X must be a finite number, or empty to use the mean of the Covariate.',
    'ancova.error.complex': 'Column "{column}" contains complex data.',
    'ancova.error.text': 'Column "{column}" contains text or infinite values.',
    'ancova.error.precision': 'Column "{column}" contains integers outside the supported precision.',
    'ancova.error.few_groups': 'ANCOVA needs at least {minimum} groups with complete values; the selected data contain {count}.',
    'ancova.error.many_groups': 'ANCOVA compares at most {maximum} groups; the selected data contain {count}.',
    'ancova.error.few_rows': 'Group "{group}" has {count} complete observations. Each group needs at least {minimum}.',
    'ancova.error.many_rows': 'ANCOVA fits at most {maximum} complete observations; the selected data contain {count}.',
    'ancova.error.constant': 'Group "{group}" needs at least two Covariate values that differ enough to be told apart.',
    'ancova.error.empty_range': 'The groups share no Covariate range: the largest group minimum {low} is above the smallest group maximum {high}. Choose Allow extrapolation, or other data.',
    'ancova.error.outside': 'Reference X {reference} is outside the common Covariate range {low} to {high}. Enter a value inside it, or choose Allow extrapolation.',
    'ancova.error.outside_auto': 'The mean Covariate {reference}, used as the Reference X, is outside the common range {low} to {high}. Enter a Reference X inside it, or choose Allow extrapolation.',
    'ancova.error.unstable': 'Reference X {reference} is too far from the observed Covariate values for a stable calculation. Enter a Reference X closer to the data.',
    'ancova.error.rank': 'The model cannot be identified from these data. Every group needs Covariate values that vary.',
    'ancova.error.control_missing': 'Choose the control group for Against control.',
    'ancova.error.control_unknown': 'Control group "{control}" is not one of the groups with complete data.',
    'ancova.error.control_ambiguous': 'Control group "{control}" matches more than one group. Choose one of: {choices}.',
    'ancova.error.range': 'These values cannot be represented: the estimates leave the range of numbers the calculation supports. Check the scale of the Response and the Covariate.',
    'ancova.error.nested': 'The nested models could not be compared reliably. Check the Covariate and the Reference X.',
    'ancova.note.model': 'Common: every group shares one slope. By group: each group has its own slope, so the groups differ at the Reference X only. The equal-slopes test is a diagnostic; the choice of estimator is yours.',
    'ancova.note.comparisons': 'The adjusted p values correct the contrasts for the number of comparisons; the intervals are pointwise. Observations are assumed independent with one error variance for all groups.',
    'ancova.note.reference': 'Leave Reference X empty to use the mean of every complete Covariate value.',
})
_IT.update({
    'ancova.error.unique': 'I nomi delle colonne del foglio devono essere univoci.',
    'ancova.error.choose': 'Scegli una colonna nel campo {field}.',
    'ancova.error.exists': 'Scegli una colonna esistente nel campo {field}: "{column}" non è nel foglio.',
    'ancova.error.different': 'Scegli tre colonne diverse per Risposta, Covariata e Gruppo. {field} ripete "{column}".',
    'ancova.error.slope_model': 'Modello delle pendenze: scegli Comune o Per gruppo.',
    'ancova.error.domain': 'Dominio del riferimento: scegli Intervallo comune o Consenti estrapolazione.',
    'ancova.error.comparisons': 'Confronti: scegli Tutte le coppie, Contro il controllo o Nessuno.',
    'ancova.error.adjustment': 'Correzione: scegli Holm, Bonferroni o Nessuno.',
    'ancova.error.graph': 'Grafico: scegli Rette adattate, Medie aggiustate o Residui.',
    'ancova.error.level': 'Livello di confidenza (%): deve essere un numero maggiore di 0 e minore di 100.',
    'ancova.error.reference': 'X di riferimento: deve essere un numero finito, oppure vuoto per usare la media della covariata.',
    'ancova.error.complex': 'La colonna "{column}" contiene dati complessi.',
    'ancova.error.text': 'La colonna "{column}" contiene testo o valori infiniti.',
    'ancova.error.precision': 'La colonna "{column}" contiene interi fuori dalla precisione supportata.',
    'ancova.error.few_groups': 'L’ANCOVA richiede almeno {minimum} gruppi con valori completi; i dati selezionati ne contengono {count}.',
    'ancova.error.many_groups': 'L’ANCOVA confronta al massimo {maximum} gruppi; i dati selezionati ne contengono {count}.',
    'ancova.error.few_rows': 'Il gruppo "{group}" ha {count} osservazioni complete. Ogni gruppo ne richiede almeno {minimum}.',
    'ancova.error.many_rows': 'L’ANCOVA adatta al massimo {maximum} osservazioni complete; i dati selezionati ne contengono {count}.',
    'ancova.error.constant': 'Il gruppo "{group}" richiede almeno due valori della covariata che differiscano abbastanza da essere distinti.',
    'ancova.error.empty_range': 'I gruppi non condividono alcun intervallo della covariata: il minimo più alto dei gruppi, {low}, supera il massimo più basso, {high}. Scegli Consenti estrapolazione oppure altri dati.',
    'ancova.error.outside': 'L’X di riferimento {reference} è fuori dall’intervallo comune della covariata, da {low} a {high}. Inserisci un valore al suo interno oppure scegli Consenti estrapolazione.',
    'ancova.error.outside_auto': 'La media della covariata {reference}, usata come X di riferimento, è fuori dall’intervallo comune da {low} a {high}. Inserisci un’X di riferimento al suo interno oppure scegli Consenti estrapolazione.',
    'ancova.error.unstable': 'L’X di riferimento {reference} è troppo lontano dai valori osservati della covariata per un calcolo stabile. Inserisci un’X di riferimento più vicina ai dati.',
    'ancova.error.rank': 'Il modello non è identificabile da questi dati. Ogni gruppo richiede valori della covariata che variano.',
    'ancova.error.control_missing': 'Scegli il gruppo di controllo: il confronto è Contro il controllo.',
    'ancova.error.control_unknown': 'Il gruppo di controllo "{control}" non è tra i gruppi con dati completi.',
    'ancova.error.control_ambiguous': 'Il gruppo di controllo "{control}" corrisponde a più gruppi. Scegline uno tra: {choices}.',
    'ancova.error.range': 'Questi valori non sono rappresentabili: le stime escono dall’intervallo di numeri supportato dal calcolo. Controlla la scala della risposta e della covariata.',
    'ancova.error.nested': 'Non è stato possibile confrontare i modelli annidati in modo affidabile. Controlla la covariata e l’X di riferimento.',
    'ancova.note.model': 'Comune: tutti i gruppi condividono una sola pendenza. Per gruppo: ogni gruppo ha la propria pendenza, quindi i gruppi differiscono solo all’X di riferimento. Il test di uguaglianza delle pendenze è diagnostico; la scelta dello stimatore è tua.',
    'ancova.note.comparisons': 'I p corretti tengono conto del numero di confronti; gli intervalli sono puntuali. Le osservazioni sono considerate indipendenti, con un’unica varianza dell’errore per tutti i gruppi.',
    'ancova.note.reference': 'Lascia vuoto l’X di riferimento per usare la media di tutti i valori completi della covariata.',
})

# Axis breaks: the editor, and the engine messages (they match analisi/axis_breaks.py word for word).
_AXIS_BREAKS_EN = {
    "axis_breaks.button": "Axis breaks…",
    "axis_breaks.title": "Axis breaks",
    "axis_breaks.summary_none": "None",
    "axis_breaks.summary": "{axis} axis, {count} segments",
    "axis_breaks.axis.none": "No breaks",
    "axis_breaks.axis.x": "X axis",
    "axis_breaks.axis.y": "Y axis (left)",
    "axis_breaks.field.axis": "Axis",
    "axis_breaks.field.count": "Segments",
    "axis_breaks.field.gap": "Gap",
    "axis_breaks.count.2": "2 segments",
    "axis_breaks.count.3": "3 segments",
    "axis_breaks.hint.gap": "fraction of the band (0.01 to 0.10)",
    "axis_breaks.col.low": "Low",
    "axis_breaks.col.high": "High",
    "axis_breaks.col.share": "Share (%)",
    "axis_breaks.col.major_step": "Major interval",
    "axis_breaks.col.major_step_short": "Major step",
    "axis_breaks.col.major_origin": "Tick origin",
    "axis_breaks.col.minor_ticks": "Minor ticks",
    "axis_breaks.hint.major_origin": "Origin of the major tick grid. Leave blank to start at the lower limit.",
    "axis_breaks.hint.minor_ticks": "Minor ticks between major ticks. Use 0 for none or leave blank to inherit.",
    "axis_breaks.row": "Segment {row}",
    "axis_breaks.total": "The shares add up to {total}.",
    "axis_breaks.btn.suggest": "Suggest from the data",
    "axis_breaks.btn.preview": "Preview",
    "axis_breaks.btn.cancel": "Cancel",
    "axis_breaks.btn.ok": "Apply",
    "axis_breaks.note.scale": (
        "Panels can have a different physical scale even when they show the same unit: the share of a segment is "
        "the space you give it, not its length in data units."),
    "axis_breaks.note.limits": (
        "Available for XY series, XY error bars, global nonlinear fits and Kaplan–Meier survival curves with a linear "
        "X or left Y axis (X axis only with zero or positive limits for Kaplan–Meier). Not available with a right Y "
        "axis, a logarithmic or inverted broken axis, multiple panels, or drawings placed in plot fractions. A saved "
        "setting that a later change makes impossible is kept and ignored, and the reason appears in the status bar."),
    "axis_breaks.note.survival": (
        "Kaplan–Meier survival graphs allow breaks on the linear X axis with limits of 0 or greater. At-risk counts "
        "and estimates continue to include all events and censorings, even in omitted intervals."),
    "axis_breaks.note.numbers": (
        "Leave the major interval empty for automatic ticks. Both limits belong to their segment. Points between "
        "segments are not shown, but they stay in the worksheets and in the calculations. You can type a decimal "
        "comma."),
    "axis_breaks.axis_note": (
        "Axis breaks are on: the segments set the {axis} range. The limits above come back when you remove them."),
    "axis_breaks.status.ignored": "Axis breaks are saved but not drawn: {reason}",
    "axis_breaks.canvas_note": (
        "Drawing shapes with the mouse is off while axis breaks are on. Use Graph shapes… to edit them, or remove "
        "the breaks."),
    "axis_breaks.error.no_suggestion": "The data cannot be cut into this many segments.",
    "axis_breaks.error.busy": "Wait for the current calculation to finish.",
    "axis_breaks.error.m_type": "Axis breaks need an axis, a gap and two or three segments.",
    "axis_breaks.error.m_axis": "Choose the X axis or the left Y axis for the breaks.",
    "axis_breaks.error.m_gap": "The gap must be a number from 0.01 to 0.10 of the band reserved for the panels.",
    "axis_breaks.error.m_count": "Use two or three segments.",
    "axis_breaks.error.m_segment": "Segment {row} needs a low limit, a high limit, a share and a major interval.",
    "axis_breaks.error.m_finite": "Segment {row}: enter finite numbers for the low and high limits.",
    "axis_breaks.error.m_order": "Segment {row}: the low limit must be smaller than the high limit.",
    "axis_breaks.error.m_separate": (
        "Segment {row}: the low limit must be at least the high limit of segment {previous}."),
    "axis_breaks.error.m_share": "Segment {row}: enter a share greater than 0.",
    "axis_breaks.error.m_total": "The shares must add up to 100. They add up to {total}.",
    "axis_breaks.error.m_step": (
        "Segment {row}: enter a major interval greater than 0, or leave it blank for automatic ticks."),
    "axis_breaks.error.m_ticks": "Segment {row}: the major interval would place more than 200 ticks.",
    "axis_breaks.error.m_origin": (
        "Segment {row}: enter a finite tick origin and a major interval, or leave the origin blank."),
    "axis_breaks.error.m_labels": "Segment {row}: tick labels need distinct numeric positions and short printable text.",
    "axis_breaks.error.m_minor": (
        "Segment {row}: enter 0 to 10 minor ticks per interval, or leave it blank to inherit the axis setting."),
    "axis_breaks.error.m_tick_budget": "Segment {row}: the intervals would place more than 200 major and minor ticks.",
    "axis_breaks.error.m_nonnegative": "Segment {row}: Kaplan–Meier time limits must be zero or positive.",
    "axis_breaks.error.p_support": (
        "Axis breaks are available for XY series, XY error bars, global nonlinear fits, Kaplan–Meier survival "
        "curves and vertical column or grouped bar graphs."),
    "axis_breaks.error.p_native": "Axis breaks need a native graph, not an imported picture.",
    "axis_breaks.error.p_panels": "Axis breaks need a graph with a single plot panel.",
    "axis_breaks.error.p_right": (
        "Axis breaks cannot be combined with a right Y axis. Move every series to the left axis first."),
    "axis_breaks.error.p_layout": "Axis breaks need the standard graph layout.",
    "axis_breaks.error.p_horizontal": "Axis breaks are only available for vertical bar graphs, not horizontal bars.",
    "axis_breaks.error.p_stacked": "Axis breaks are not available for stacked or 100% stacked bar graphs.",
    "axis_breaks.error.p_artists": "This graph has drawing elements that axis breaks cannot repeat on every panel.",
    "axis_breaks.error.p_km_axis": "On Kaplan–Meier survival graphs, axis breaks are available for the X axis only.",
    "axis_breaks.error.p_km_nonnegative": "Kaplan–Meier time segments require limits greater than or equal to zero.",
    "axis_breaks.error.p_other": "Axis breaks need a linear or logarithmic {axis} axis.",
    "axis_breaks.error.p_linear": "Axis breaks need a linear {axis} axis.",
    "axis_breaks.error.p_numeric": "Axis breaks need a numeric {axis} axis.",
    "axis_breaks.error.p_inverted": "Axis breaks need an {axis} axis that increases.",
    "axis_breaks.error.p_plot_fractions": (
        "Drawings and annotations placed in plot fractions cannot be combined with axis breaks. "
        "Place them in data coordinates or remove them."),
    "axis_breaks.error.p_failed": "The axis breaks could not be drawn ({kind}: {message}).",
}
_AXIS_BREAKS_IT = {
    "axis_breaks.button": "Interruzioni asse…",
    "axis_breaks.title": "Interruzioni asse",
    "axis_breaks.summary_none": "Nessuna",
    "axis_breaks.summary": "Asse {axis}, {count} segmenti",
    "axis_breaks.axis.none": "Nessuna interruzione",
    "axis_breaks.axis.x": "Asse X",
    "axis_breaks.axis.y": "Asse Y (sinistro)",
    "axis_breaks.field.axis": "Asse",
    "axis_breaks.field.count": "Segmenti",
    "axis_breaks.field.gap": "Spazio",
    "axis_breaks.count.2": "2 segmenti",
    "axis_breaks.count.3": "3 segmenti",
    "axis_breaks.hint.gap": "frazione della fascia (da 0,01 a 0,10)",
    "axis_breaks.col.low": "Da",
    "axis_breaks.col.high": "A",
    "axis_breaks.col.share": "Quota (%)",
    "axis_breaks.col.major_step": "Intervallo principale",
    "axis_breaks.col.major_step_short": "Passo",
    "axis_breaks.col.major_origin": "Origine",
    "axis_breaks.col.minor_ticks": "Secondarie",
    "axis_breaks.hint.major_origin": (
        "Origine della griglia delle tacche principali. Lascia vuoto per usare il limite inferiore."),
    "axis_breaks.hint.minor_ticks": (
        "Tacche secondarie tra due tacche principali. Usa 0 per nasconderle o lascia vuoto per ereditare l’impostazione."),
    "axis_breaks.row": "Segmento {row}",
    "axis_breaks.total": "Le quote sommano {total}.",
    "axis_breaks.btn.suggest": "Proponi dai dati",
    "axis_breaks.btn.preview": "Anteprima",
    "axis_breaks.btn.cancel": "Annulla",
    "axis_breaks.btn.ok": "Applica",
    "axis_breaks.note.scale": (
        "I pannelli possono avere una scala fisica diversa anche quando mostrano la stessa unità: la quota di un "
        "segmento è lo spazio che gli assegni, non la sua lunghezza in unità dei dati."),
    "axis_breaks.note.limits": (
        "Disponibile per Serie XY, Barre di errore XY, fit non lineari globali e curve di sopravvivenza Kaplan–Meier "
        "con asse X o Y sinistro lineare (solo asse X non negativo per Kaplan–Meier). Non è disponibile con un asse Y "
        "destro, con pannelli multipli, con l'asse interrotto logaritmico o invertito, né con disegni posti in "
        "frazioni del grafico. Un'impostazione salvata che una modifica successiva rende impossibile viene conservata "
        "e ignorata, e il motivo compare nella barra di stato."),
    "axis_breaks.note.survival": (
        "Nei grafici Kaplan–Meier le interruzioni sono ammesse sull'asse X lineare con limiti maggiori o uguali a 0. "
        "Conteggi dei soggetti a rischio e stime continuano a considerare tutti gli eventi e le censure, anche nei "
        "tratti omessi."),
    "axis_breaks.note.numbers": (
        "Lascia vuoto l'intervallo principale per tacche automatiche. Entrambi i limiti appartengono al proprio "
        "segmento. I punti tra i segmenti non sono mostrati, ma restano nei fogli e nei calcoli. Puoi scrivere la "
        "virgola decimale."),
    "axis_breaks.axis_note": (
        "Le interruzioni sono attive: i segmenti definiscono l'intervallo dell'asse {axis}. I limiti qui sopra "
        "tornano quando le rimuovi."),
    "axis_breaks.status.ignored": "Le interruzioni sono salvate ma non disegnate: {reason}",
    "axis_breaks.canvas_note": (
        "Con le interruzioni dell'asse attive non si possono disegnare forme col mouse. Usa Forme del grafico… "
        "per modificarle, oppure togli le interruzioni."),
    "axis_breaks.error.no_suggestion": "I dati non si possono dividere in tanti segmenti.",
    "axis_breaks.error.busy": "Attendi il completamento del calcolo corrente.",
    "axis_breaks.error.m_type": "Le interruzioni richiedono un asse, uno spazio e due o tre segmenti.",
    "axis_breaks.error.m_axis": "Scegli l'asse X o l'asse Y sinistro per le interruzioni.",
    "axis_breaks.error.m_gap": (
        "Lo spazio deve essere un numero da 0,01 a 0,10 della fascia riservata ai pannelli."),
    "axis_breaks.error.m_count": "Usa due o tre segmenti.",
    "axis_breaks.error.m_segment": (
        "Segmento {row}: servono un limite inferiore, un limite superiore, una quota e un intervallo principale."),
    "axis_breaks.error.m_finite": "Segmento {row}: inserisci numeri finiti per i limiti inferiore e superiore.",
    "axis_breaks.error.m_order": "Segmento {row}: il limite inferiore deve essere minore del limite superiore.",
    "axis_breaks.error.m_separate": (
        "Segmento {row}: il limite inferiore deve essere almeno pari al limite superiore del segmento {previous}."),
    "axis_breaks.error.m_share": "Segmento {row}: inserisci una quota maggiore di 0.",
    "axis_breaks.error.m_total": "Le quote devono sommare 100. La somma è {total}.",
    "axis_breaks.error.m_step": (
        "Segmento {row}: inserisci un intervallo principale maggiore di 0, oppure lascia vuoto per tacche automatiche."),
    "axis_breaks.error.m_ticks": "Segmento {row}: l'intervallo principale metterebbe più di 200 tacche.",
    "axis_breaks.error.m_origin": (
        "Segmento {row}: inserisci un’origine finita e un intervallo principale, oppure lascia vuota l’origine."),
    "axis_breaks.error.m_labels": "Segmento {row}: ogni etichetta richiede una posizione numerica distinta e un testo breve e leggibile.",
    "axis_breaks.error.m_minor": (
        "Segmento {row}: inserisci da 0 a 10 tacche secondarie per intervallo o lascia vuoto per ereditare l’impostazione."),
    "axis_breaks.error.m_tick_budget": "Segmento {row}: gli intervalli genererebbero più di 200 tacche.",
    "axis_breaks.error.m_nonnegative": (
        "Segmento {row}: i limiti temporali Kaplan–Meier devono essere maggiori o uguali a 0."),
    "axis_breaks.error.p_support": (
        "Le interruzioni sono disponibili per Serie XY, Barre di errore XY, fit non lineari globali, curve di "
        "sopravvivenza Kaplan–Meier e grafici verticali a colonne o a barre raggruppate."),
    "axis_breaks.error.p_native": "Le interruzioni richiedono un grafico nativo, non un'immagine importata.",
    "axis_breaks.error.p_panels": "Le interruzioni richiedono un grafico con un solo pannello di tracciamento.",
    "axis_breaks.error.p_right": (
        "Le interruzioni non si combinano con un asse Y destro. Sposta prima tutte le serie sull'asse sinistro."),
    "axis_breaks.error.p_layout": "Le interruzioni richiedono il layout standard del grafico.",
    "axis_breaks.error.p_horizontal": (
        "Le interruzioni asse sono disponibili solo per i grafici a barre verticali, non per le barre orizzontali."),
    "axis_breaks.error.p_stacked": (
        "Le interruzioni asse non sono disponibili per i grafici a barre impilate o impilate al 100%."),
    "axis_breaks.error.p_artists": (
        "Il grafico contiene elementi che le interruzioni non possono ripetere su ogni pannello."),
    "axis_breaks.error.p_km_axis": (
        "Nei grafici di sopravvivenza Kaplan–Meier le interruzioni sono disponibili solo per l'asse X."),
    "axis_breaks.error.p_km_nonnegative": (
        "I segmenti temporali Kaplan–Meier richiedono limiti maggiori o uguali a zero."),
    "axis_breaks.error.p_linear": "Le interruzioni richiedono un asse {axis} lineare.",
    "axis_breaks.error.p_other": "Le interruzioni richiedono un asse {axis} lineare o logaritmico.",
    "axis_breaks.error.p_numeric": "Le interruzioni richiedono un asse {axis} numerico.",
    "axis_breaks.error.p_inverted": "Le interruzioni richiedono un asse {axis} crescente.",
    "axis_breaks.error.p_plot_fractions": (
        "Disegni e annotazioni posti in frazioni del grafico non si combinano con le interruzioni. "
        "Posizionali in coordinate dei dati oppure rimuovili."),
    "axis_breaks.error.p_failed": "Le interruzioni dell'asse non si sono potute disegnare ({kind}: {message}).",
}
_EN.update(_AXIS_BREAKS_EN)
_IT.update(_AXIS_BREAKS_IT)

# Linked coefficients of Fit custom equation and Global fit custom equation (0.117). The links.error.* texts are
# the exact English messages of analisi.coefficient_links, global_custom_fit and custom_fit, with placeholders.
_LINKS_EN = {
    "links.source": "Linked to",
    "links.factor": "Factor",
    "links.offset": "Offset",
    "links.none": "(not linked)",
    "links.scope.local": "Linked (per series)",
    "links.scope.shared": "Linked (shared)",
    "links.title": "Linked coefficients",
    "links.help": ("Choose a source in Linked to: the coefficient becomes Factor × source + Offset at every step "
                   "of the fit and is not estimated on its own. Its limits are carried onto the source."),
    "links.order": "Order: {order}.",
    "links.limits": "Limits used for {name}: {low} to {high}.",
    "links.start": "Starting value {name} = {value} (from the link).",
    "links.default_start": "Default starting value {name} = {value}. Each series can set its own source value.",
    "links.error.range": "{name}: the combined link exceeds numerical precision. Rescale the coefficients or shorten the chain.",
    "links.constant": "{name} is constant: {value}.",
    "links.removed_parent": "{names}: the source no longer exists, so the link was removed and the coefficient is free again.",
    "links.renamed": "Links now follow {new} (was {old}).",
    "links.problem": "Links: {message}",
    "links.tag": "Linked · {formula}",
    "links.series_tip": "Linked: the value follows its link; only limits can be set per series.",
    "links.error.both": "{name}: a coefficient cannot be both Fixed and Linked. Choose one of the two.",
    "links.error.source_missing": ("{name}: the link source {source} is not a coefficient of this equation. "
                                   "Choose another source or remove the link."),
    "links.error.cycle": "The links form a cycle: {path}. Remove one of the links.",
    "links.error.keys": "{name}: a link needs only a source coefficient, a factor and an offset.",
    "links.error.source": "{name}: choose the source coefficient of the link.",
    "links.error.factor": "{name}: the factor of the link must be a finite number.",
    "links.error.offset": "{name}: the offset of the link must be a finite number.",
    "links.error.constant": ("{name}: the link {formula} gives {target} = {value}, outside its limits "
                             "({range}). Change the link, the limits or the fixed value of {root}."),
    "links.error.empty": ("{name}: its limits ({range}) and the link {formula} leave no admissible value "
                          "for {root} within its limits ({root_range}). Widen a limit or change the link."),
    "links.error.start": ("{root}: the starting value {value} lies outside the range allowed by the links "
                          "of {names} ({range}). Change the starting value of {root2}."),
    "links.error.condition": ("{names} appears in a condition of if(...) and follows a free coefficient through its "
                              "link: this fit uses known thresholds and does not estimate change points. Fix "
                              "the source of the link or remove the link."),
    "links.error.condition_series": ("{names} appears in a condition of if(...) and follows a free coefficient "
                                     "through its link in series {series}: this fit uses known thresholds and does "
                                     "not estimate change points. Fix the source of the link or remove the link."),
    "links.error.shared_source": ("{name}: a shared linked coefficient needs a source with the same value in every "
                                  "series, but {root} is local (estimated separately in series {series}). Share "
                                  "{root2}, or make the link of {name2} local (per series)."),
    "links.error.shared_values": ("{name}: a shared linked coefficient needs a source with the same value in every "
                                  "series, but {root} is local (fixed to different values in the series). Share "
                                  "{root2}, or make the link of {name2} local (per series)."),
    "links.error.series_override": ("{name}: a linked coefficient takes its value from its link "
                                    "({formula}). Remove the fixed or starting value of this series, or remove the "
                                    "link."),
}
_LINKS_IT = {
    "links.source": "Collegato a",
    "links.factor": "Fattore",
    "links.offset": "Scostamento",
    "links.none": "(non collegato)",
    "links.scope.local": "Collegato (per serie)",
    "links.scope.shared": "Collegato (condiviso)",
    "links.title": "Coefficienti collegati",
    "links.help": ("Scegli una sorgente in Collegato a: il coefficiente diventa Fattore × sorgente + Scostamento a "
                   "ogni passo del fit e non viene stimato da solo. I suoi limiti passano alla sorgente."),
    "links.order": "Ordine: {order}.",
    "links.limits": "Limiti usati per {name}: da {low} a {high}.",
    "links.start": "Valore iniziale {name} = {value} (dal legame).",
    "links.default_start": "Valore iniziale predefinito {name} = {value}. Ogni serie può impostare il valore della sorgente.",
    "links.error.range": "{name}: il legame composto supera la precisione numerica. Cambia la scala dei coefficienti o accorcia la catena.",
    "links.constant": "{name} è costante: {value}.",
    "links.removed_parent": "{names}: la sorgente non esiste più, quindi il legame è stato tolto e il coefficiente torna libero.",
    "links.renamed": "I legami ora seguono {new} (prima {old}).",
    "links.problem": "Legami: {message}",
    "links.tag": "Collegato · {formula}",
    "links.series_tip": "Collegato: il valore segue il legame; per serie si possono impostare solo i limiti.",
    "links.error.both": "{name}: un coefficiente non può essere sia Fisso sia Collegato. Scegline uno.",
    "links.error.source_missing": ("{name}: la sorgente del legame {source} non è un coefficiente di questa "
                                   "equazione. Scegli un'altra sorgente o togli il legame."),
    "links.error.cycle": "I legami formano un ciclo: {path}. Togli uno dei legami.",
    "links.error.keys": "{name}: un legame richiede solo un coefficiente sorgente, un fattore e uno scostamento.",
    "links.error.source": "{name}: scegli il coefficiente sorgente del legame.",
    "links.error.factor": "{name}: il fattore del legame deve essere un numero finito.",
    "links.error.offset": "{name}: lo scostamento del legame deve essere un numero finito.",
    "links.error.constant": ("{name}: il legame {formula} dà {target} = {value}, fuori dai suoi limiti "
                             "({range}). Cambia il legame, i limiti o il valore fisso di {root}."),
    "links.error.empty": ("{name}: i suoi limiti ({range}) e il legame {formula} non lasciano valori ammessi "
                          "per {root} entro i suoi limiti ({root_range}). Allarga un limite o cambia il legame."),
    "links.error.start": ("{root}: il valore iniziale {value} è fuori dall'intervallo ammesso dai legami di "
                          "{names} ({range}). Cambia il valore iniziale di {root2}."),
    "links.error.condition": ("{names} compare in una condizione di if(...) e segue un coefficiente libero tramite il "
                              "legame: questo fit usa soglie note e non stima punti di cambio. Fissa la "
                              "sorgente del legame o togli il legame."),
    "links.error.condition_series": ("{names} compare in una condizione di if(...) e segue un coefficiente libero "
                                     "tramite il legame nella serie {series}: questo fit usa soglie note e non stima "
                                     "punti di cambio. Fissa la sorgente del legame o togli il legame."),
    "links.error.shared_source": ("{name}: un coefficiente collegato condiviso richiede una sorgente con lo stesso "
                                  "valore in tutte le serie, ma {root} è locale (stimato a parte nella serie {series}). "
                                  "Condividi {root2}, oppure rendi locale (per serie) il legame di {name2}."),
    "links.error.shared_values": ("{name}: un coefficiente collegato condiviso richiede una sorgente con lo stesso "
                                  "valore in tutte le serie, ma {root} è locale (fissato a valori diversi nelle "
                                  "serie). Condividi {root2}, oppure rendi locale (per serie) il legame di {name2}."),
    "links.error.series_override": ("{name}: un coefficiente collegato prende il valore dal legame "
                                    "({formula}). Togli il valore fisso o iniziale di questa serie, oppure togli il "
                                    "legame."),
}
_EN.update(_LINKS_EN)
_IT.update(_LINKS_IT)

CATALOGS = {"en": _EN, "it": _IT}
_PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
_active = DEFAULT_LANGUAGE


def canonical(code):
    """Return a supported language code, or English for anything unknown."""
    return code if isinstance(code, str) and code in CATALOGS else DEFAULT_LANGUAGE


def placeholders(text):
    return set(_PLACEHOLDER.findall(text))


def translate(locale, key, **values):
    """Look up key in locale, falling back to English and then to the key itself.

    Named placeholders are replaced in a single pass, so braces or accents inside a value
    (a project called "Misurazioni {A}") are inserted literally and never formatted again.
    """
    catalog = CATALOGS[canonical(locale)]
    template = catalog.get(key, _EN.get(key, key))
    if not values:
        return template
    return _PLACEHOLDER.sub(lambda match: str(values[match.group(1)]) if match.group(1) in values
                            else match.group(0), template)


def set_language(code):
    global _active
    _active = canonical(code)
    return _active


def active_language():
    return _active


def localized_count(text):
    """Localize a count with English group separators in a translated message."""
    if active_language() != DEFAULT_LANGUAGE and re.fullmatch(r"\d{1,3}(?:,\d{3})+", text):
        return text.replace(",", ".")
    return text


def tr(key, **values):
    """Translate for the language chosen at startup."""
    return translate(_active, key, **values)


_MESSAGE_PATTERNS = {}


def _message_patterns(prefix):
    if prefix not in _MESSAGE_PATTERNS:
        patterns = []
        for key, text in _EN.items():
            if key.startswith(prefix):
                # split() alternates literal text and placeholder names.
                parts = _PLACEHOLDER.split(text)
                regex = "".join(re.escape(part) if index % 2 == 0 else f"(?P<{part}>.+?)"
                                for index, part in enumerate(parts))
                patterns.append((key, re.compile(regex + r"\Z", re.DOTALL)))
        _MESSAGE_PATTERNS[prefix] = patterns
    return _MESSAGE_PATTERNS[prefix]


def translate_message(text, prefix="graph.error.", convert=None):
    """Show an English message raised by an engine module in the active language.

    Engine modules keep raising English text. A message that matches a catalog entry under ``prefix``
    is translated with its placeholder values copied literally; any other message is returned unchanged.
    ``convert`` maps a placeholder name to a function applied to that value (for field names that are
    fixed identifiers, never for worksheet text).
    """
    text = str(text)
    if _active == DEFAULT_LANGUAGE:
        return text
    for key, pattern in _message_patterns(prefix):
        match = pattern.match(text)
        if match:
            values = match.groupdict()
            for name, function in (convert or {}).items():
                if name in values:
                    values[name] = function(values[name])
            return tr(key, **values)
    return text


# Existing English labels stay the dispatch keys of menus and ribbon; this maps them to catalog keys.
_SURVIVAL_UI = {
    "tab": ("Pairwise tests", "Confronti a coppie"),
    "correction": ("Pairwise correction", "Correzione per confronti multipli"),
    "scope": ("Pairwise scope", "Coppie da confrontare"),
    "control": ("Pairwise control group", "Gruppo di controllo"),
    "pairs": ("Selected survival pairs", "Coppie selezionate"),
    "adjusted": ("Show adjusted pairwise p", "Mostra i valori p corretti"),
    "alpha": ("Pairwise alpha", "Alfa dei confronti"),
    "fdr_level": ("Desired FDR (%)", "FDR desiderato (%)"),
    "bky": ("Two-stage Benjamini–Krieger–Yekutieli", "Benjamini–Krieger–Yekutieli a due stadi"),
    "fdr_error": ("Enter a finite number strictly between 0 and 100.", "Inserisci un numero finito tra 0 e 100, estremi esclusi."),
    "all": ("All pairs", "Tutte le coppie"),
    "versus": ("Versus control", "Contro un controllo"),
    "selected": ("Selected pairs", "Coppie selezionate"),
    "unadjusted": ("Unadjusted", "Senza correzione"),
    "missing_pair": ("Unavailable pair", "Coppia non disponibile"),
    "remove_missing": ("Remove unavailable pairs and choose groups in the current data.",
                       "Rimuovi le coppie non disponibili e scegli i gruppi presenti nei dati."),
    "distinct": ("Choose two different groups.", "Scegli due gruppi diversi."),
    "duplicate": ("This pair is already in the list.", "Questa coppia è già nell’elenco."),
    "empty": ("Add at least one pair of groups.", "Aggiungi almeno una coppia di gruppi."),
    "family": ("Choose a comparison family.", "Scegli quali coppie confrontare."),
    "ambiguous": ("Choose two observed groups with unambiguous labels for each pair.",
                  "Per ogni coppia scegli due gruppi presenti con nomi univoci."),
    "repeat": ("Choose distinct groups and add each pair only once.",
               "Scegli gruppi diversi e aggiungi ogni coppia una sola volta."),
    "error_alpha": ("Pairwise alpha must be between zero and one.", "L’alfa dei confronti deve essere tra zero e uno."),
    "error_limit": ("Pairwise survival tests support up to twelve groups.", "Puoi confrontare fino a dodici gruppi."),
    "error_correction": ("Choose a supported correction for the pairwise tests.",
                         "Scegli una correzione prevista per i confronti a coppie."),
    "error_control": ("Choose a control from at least two observed groups.",
                      "Scegli un controllo fra almeno due gruppi osservati."),
}
_EN.update({f"survival.ui.{key}": en for key, (en, _) in _SURVIVAL_UI.items()})
_IT.update({f"survival.ui.{key}": it for key, (_, it) in _SURVIVAL_UI.items()})

# Worksheet appearance shared by both desktop frontends.
_WORKSHEET_APPEARANCE = {
    "command.table_font": ("Table font…", "Carattere delle tabelle…"),
    "command.cell_background": ("Cell background color…", "Colore sfondo celle…"),
    "command.clear_cell_background": ("Clear cell backgrounds", "Rimuovi sfondo celle"),
    "command.sheet_zoom_in": ("Zoom in on table", "Ingrandisci tabella"),
    "command.sheet_zoom_out": ("Zoom out on table", "Riduci tabella"),
    "command.sheet_zoom_reset": ("Reset table zoom", "Ripristina zoom tabella"),
    "worksheet.font_family": ("Font", "Carattere"),
    "worksheet.font_size": ("Size (pt)", "Dimensione (pt)"),
    "worksheet.font_default": ("System default", "Predefinito di sistema"),
    "worksheet.zoom_status": ("Table zoom {percent}%", "Zoom tabella {percent}%"),
}
_EN.update({key: en for key, (en, _) in _WORKSHEET_APPEARANCE.items()})
_IT.update({key: it for key, (_, it) in _WORKSHEET_APPEARANCE.items()})

# Change → Number format… on worksheets and result tables (display only).
_WORKSHEET_NUMBER_FORMAT = {
    "analysis.output.significant_error": ("Choose 0 for automatic display or 1 to 15 significant digits.",
                                          "Scegli 0 per il formato automatico o da 1 a 15 cifre significative."),
    "analysis.output.style_error": ("Choose a p-value display format.", "Scegli un formato per i valori p."),
    "analysis.output.decimals_error": ("Choose 1 to 12 decimal places for p values.",
                                       "Scegli da 1 a 12 cifre decimali per i valori p."),
    "command.number_format": ("Number format…", "Formato numerico…"),
    "number_format.title": ("Number format", "Formato numerico"),
    "number_format.mode": ("Show numbers as", "Mostra i numeri con"),
    "number_format.mode_automatic": ("Automatic", "Automatico"),
    "number_format.mode_fixed": ("Fixed decimals", "Decimali fissi"),
    "number_format.mode_significant": ("Significant digits", "Cifre significative"),
    "number_format.mode_scientific": ("Scientific notation", "Notazione scientifica"),
    "number_format.digits_automatic": ("Digits", "Cifre"),
    "number_format.digits_fixed": ("Decimal places (0–12)", "Cifre decimali (0–12)"),
    "number_format.digits_significant": ("Significant digits (1–15)", "Cifre significative (1–15)"),
    "number_format.digits_scientific": ("Decimals in the mantissa (0–12)", "Decimali della mantissa (0–12)"),
    "number_format.automatic_note": ("As before: up to 10 significant digits.",
                                     "Come prima: fino a 10 cifre significative."),
    "number_format.changing": ("Columns that change: {columns}", "Colonne che cambiano: {columns}"),
    "number_format.unchanged": ("Unchanged: {reasons}", "Restano invariate: {reasons}"),
    "number_format.reason_text": ("{columns} (text)", "{columns} (testo)"),
    "number_format.reason_row_titles": ("{columns} (row titles)", "{columns} (titoli di riga)"),
    "number_format.reason_codes": ("{columns} (whole numbers and status codes)", "{columns} (interi e codici di stato)"),
    "number_format.reason_counts": ("{columns} (contingency counts)", "{columns} (conteggi di contingenza)"),
    "number_format.reason_method": ("{columns} (format set by the analysis)", "{columns} (formato scelto dall’analisi)"),
    "number_format.more": ("{names} and {count} more", "{names} e altre {count}"),
    "number_format.preview": ("Preview", "Anteprima"),
    "number_format.stored": ("Stored value", "Valore memorizzato"),
    "number_format.shown": ("Shown as", "Mostrato come"),
    "number_format.sample": ("The selection holds no number: the preview uses an example.",
                             "La selezione non contiene numeri: l’anteprima usa un esempio."),
    "number_format.display_only": ("Only the display changes: formulas, analyses, editing, copy and export keep "
                                   "every stored digit.",
                                   "Cambia solo la visualizzazione: formule, analisi, modifica, copia ed export "
                                   "conservano tutte le cifre memorizzate."),
    "number_format.apply": ("OK", "Conferma"),
    "number_format.reset": ("Reset", "Ripristina"),
    "number_format.reset_tip": ("Return these columns to Automatic", "Riporta queste colonne ad Automatico"),
    "number_format.cancel": ("Cancel", "Annulla"),
    "number_format.no_sheet_columns": ("This sheet has no numeric columns to format.",
                                       "Questo foglio non ha colonne numeriche da formattare."),
    "number_format.no_selected_columns": ("The selection holds no numeric column. Select cells in a column of numbers.",
                                          "La selezione non contiene colonne numeriche. Seleziona celle in una "
                                          "colonna di numeri."),
    "number_format.contingency": ("Contingency tables keep their whole counts: the number format does not apply.",
                                  "Le tabelle di contingenza mostrano i conteggi interi: il formato numerico non "
                                  "si applica."),
}
_EN.update({key: en for key, (en, _) in _WORKSHEET_NUMBER_FORMAT.items()})
_IT.update({key: it for key, (_, it) in _WORKSHEET_NUMBER_FORMAT.items()})

_WORKSHEET_CONDITIONAL_FORMATTING = {
    "command.conditional_formatting": ("Conditional formatting…", "Formattazione condizionale…"),
    "cond_fmt.title": ("Conditional formatting", "Formattazione condizionale"),
    "cond_fmt.subtitle": (
        "The first active matching rule sets the background of each cell in the selected columns.",
        "La prima regola attiva corrispondente imposta lo sfondo di ciascuna cella nelle colonne selezionate.",
    ),
    "cond_fmt.rules_heading": (
        "Rules (first active match applies)",
        "Regole (si applica la prima regola attiva corrispondente)",
    ),
    "cond_fmt.col.name": ("Rule", "Regola"),
    "cond_fmt.col.columns": ("Columns", "Colonne"),
    "cond_fmt.col.condition": ("Condition", "Condizione"),
    "cond_fmt.col.color": ("Color", "Colore"),
    "cond_fmt.col.status": ("Status", "Stato"),
    "cond_fmt.status.active": ("Active", "Attiva"),
    "cond_fmt.status.disabled": ("Disabled", "Disattivata"),
    "cond_fmt.status.missing_col": ("Missing column", "Colonna mancante"),
    "cond_fmt.status.disabled_missing": ("Disabled · Missing col.", "Disattivata · Col. mancante"),
    "cond_fmt.missing_badge": ("{name} (missing)", "{name} (mancante)"),
    "cond_fmt.missing_tooltip": ("Column missing from worksheet: {names}", "Colonna assente dal foglio: {names}"),
    "cond_fmt.empty_rules": (
        "No conditional formatting rules on this sheet yet. Choose Add… to create one.",
        "Nessuna regola di formattazione condizionale in questo foglio. Scegli Aggiungi… per crearne una.",
    ),
    "cond_fmt.btn.add": ("Add…", "Aggiungi…"),
    "cond_fmt.btn.duplicate": ("Duplicate", "Duplica"),
    "cond_fmt.btn.edit": ("Edit…", "Modifica…"),
    "cond_fmt.btn.enable": ("Enable", "Attiva"),
    "cond_fmt.btn.disable": ("Disable", "Disattiva"),
    "cond_fmt.btn.up": ("Move up", "Sposta su"),
    "cond_fmt.btn.down": ("Move down", "Sposta giù"),
    "cond_fmt.btn.remove": ("Remove", "Rimuovi"),
    "cond_fmt.btn.apply": ("Apply", "Applica"),
    "cond_fmt.btn.cancel": ("Cancel", "Annulla"),
    "cond_fmt.btn.ok": ("OK", "Conferma"),
    "cond_fmt.preview_heading": ("Live worksheet preview", "Anteprima dal vivo del foglio"),
    "cond_fmt.preview_note": (
        "Showing representative rows ({shown} of {total}). Manual backgrounds prevail over rules; excluded cells keep their status look.",
        "Righe rappresentative del foglio ({shown} di {total}). Gli sfondi manuali prevalgono sulle regole; le celle escluse mantengono il loro aspetto.",
    ),
    "cond_fmt.preview_empty": (
        "The sheet has no data rows yet. Rules will apply automatically as values are entered.",
        "Il foglio non contiene ancora righe di dati. Le regole si applicheranno appena inserisci dei valori.",
    ),
    "cond_fmt.help_hint": (
        "Press F1 for help on rule order, precedence, and full-precision comparisons.",
        "Premi F1 per la guida su ordine delle regole, precedenza e confronti a piena precisione.",
    ),
    "cond_fmt.help_text": (
        "• Rules run top-to-bottom: the first active matching rule sets the cell background.\n"
        "• Numeric rules compare stored or computed values at full precision, independent of display rounding.\n"
        "• Manual cell backgrounds prevail; excluded cells and formula errors never match rules (including «Is empty»).",
        "• Le regole vengono valutate dall’alto verso il basso: la prima regola attiva corrispondente imposta lo sfondo della cella.\n"
        "• Le regole numeriche confrontano i valori memorizzati o calcolati a piena precisione, indipendentemente dagli arrotondamenti visivi.\n"
        "• Gli sfondi manuali prevalgono; celle escluse ed errori di formula non vengono mai evidenziati dalle regole (incluso «È vuota»).",
    ),
    "cond_fmt.editor.title_add": ("Add conditional rule", "Aggiungi regola condizionale"),
    "cond_fmt.editor.title_edit": ("Edit conditional rule", "Modifica regola condizionale"),
    "cond_fmt.editor.name": ("Rule name", "Nome regola"),
    "cond_fmt.editor.name_placeholder": ("e.g. Low dose highlight", "es. Evidenzia dose bassa"),
    "cond_fmt.editor.default_name": ("Rule {index}", "Regola {index}"),
    "cond_fmt.editor.columns": ("Target columns", "Colonne di destinazione"),
    "cond_fmt.editor.columns_hint": (
        "Checked columns keep the rule across renames, moves, and newly added rows.",
        "Le colonne selezionate mantengono la regola dopo rinomina, spostamento e nuove righe aggiunte.",
    ),
    "cond_fmt.editor.condition": ("Condition", "Condizione"),
    "cond_fmt.editor.threshold": ("Threshold", "Soglia"),
    "cond_fmt.editor.low": ("Minimum", "Minimo"),
    "cond_fmt.editor.high": ("Maximum", "Massimo"),
    "cond_fmt.editor.text": ("Text to match", "Testo da cercare"),
    "cond_fmt.editor.text_hint": (
        "Case-insensitive literal substring (symbols such as $ match literally).",
        "Sottostringa letterale senza distinzione tra maiuscole e minuscole (simboli come $ sono cercati letteralmente).",
    ),
    "cond_fmt.editor.color": ("Highlight color", "Colore evidenziatore"),
    "cond_fmt.editor.choose_color": ("Pick color…", "Scegli colore…"),
    "cond_fmt.editor.preset_colors": ("Preset colors", "Colori predefiniti"),
    "cond_fmt.editor.enabled": ("Rule enabled", "Regola attiva"),
    "cond_fmt.cond.lt": ("Less than (<)", "Minore di (<)"),
    "cond_fmt.cond.ge": ("Greater than or equal to (≥)", "Maggiore o uguale a (≥)"),
    "cond_fmt.cond.between": ("Between (inclusive)", "Compreso tra (estremi inclusi)"),
    "cond_fmt.cond.is_empty": ("Is empty", "È vuota"),
    "cond_fmt.cond.contains_text": ("Contains text", "Contiene testo"),
    "cond_fmt.summary.lt": ("< {a}", "< {a}"),
    "cond_fmt.summary.ge": ("≥ {a}", "≥ {a}"),
    "cond_fmt.summary.between": ("{a} ≤ x ≤ {b}", "{a} ≤ x ≤ {b}"),
    "cond_fmt.summary.is_empty": ("Empty cell", "Cella vuota"),
    "cond_fmt.summary.contains_text": ("Contains «{text}»", "Contiene «{text}»"),
    "cond_fmt.err.no_name": ("Enter a rule name.", "Inserisci un nome per la regola."),
    "cond_fmt.err.no_columns": ("Select at least one column.", "Seleziona almeno una colonna."),
    "cond_fmt.err.bad_number": ("Enter a valid finite number.", "Inserisci un numero finito valido."),
    "cond_fmt.err.bad_bounds": ("The minimum must be less than or equal to the maximum.", "Il minimo deve essere minore o uguale al massimo."),
    "cond_fmt.err.empty_text": ("Enter the text to search for.", "Inserisci il testo da cercare."),
    "cond_fmt.err.bad_color": ("Enter a valid hex color such as #FDE68A.", "Inserisci un colore esadecimale valido come #FDE68A."),
    "cond_fmt.err.stale": (
        "The worksheet structure changed while the dialog was open (missing column or locked sheet). Review the rules before applying.",
        "La struttura del foglio è cambiata mentre la finestra era aperta (colonna mancante o foglio protetto). Controlla le regole prima di applicare.",
    ),
    "cond_fmt.info.revalidated": (
        "The worksheet changed while editing: column names and preview were refreshed.",
        "Il foglio è cambiato durante la modifica: nomi delle colonne e anteprima aggiornati.",
    ),
    "cond_fmt.preset.amber": ("Warm Amber", "Ambra calda"),
    "cond_fmt.preset.rose": ("Soft Rose", "Rosa tenue"),
    "cond_fmt.preset.mint": ("Mint Green", "Verde menta"),
    "cond_fmt.preset.sky": ("Sky Blue", "Azzurro cielo"),
    "cond_fmt.preset.lavender": ("Soft Lavender", "Lavanda tenue"),
    "cond_fmt.preset.peach": ("Peach", "Pesca"),
}
_EN.update({key: en for key, (en, _) in _WORKSHEET_CONDITIONAL_FORMATTING.items()})
_IT.update({key: it for key, (_, it) in _WORKSHEET_CONDITIONAL_FORMATTING.items()})

# Text group: font, size, color, bold, italic, underline, alignment, subscript and superscript.
from .text_format_catalog import MESSAGES as _TEXT_FORMAT  # noqa: E402

_EN.update({key: en for key, (en, _) in _TEXT_FORMAT.items()})
_IT.update({key: it for key, (_, it) in _TEXT_FORMAT.items()})

# Linked tables: Insert → Linked table…, and the states a table draws when it cannot read its source.
from .linked_table_catalog import MESSAGES as _LINKED_TABLES  # noqa: E402

_EN.update({key: en for key, (en, _) in _LINKED_TABLES.items()})
_IT.update({key: it for key, (_, it) in _LINKED_TABLES.items()})

_UI_PREFIXES = ("menu.", "command.", "ribbon.", "bar.", "nav.", "ttest.field.", "survival.ui.")
KEY_BY_LABEL = {}
for _key, _text in _EN.items():
    if _key.startswith(_UI_PREFIXES):
        KEY_BY_LABEL.setdefault(_text, _key)


def ui(label):
    """Display text for an English interface label; unknown labels are shown unchanged."""
    key = KEY_BY_LABEL.get(label)
    return tr(key) if key else label


def config_dir(environ=None, platform=None):
    # Keep legacy preference locations when the product is renamed to Trama.
    environ = os.environ if environ is None else environ
    platform = sys.platform if platform is None else platform
    if platform.startswith("win"):
        base = environ.get("APPDATA")
        return Path(base) / "TramaStat" if base else Path.home() / "AppData" / "Roaming" / "TramaStat"
    base = environ.get("XDG_CONFIG_HOME")
    return (Path(base) if base else Path.home() / ".config") / "tramastat"


def config_path(environ=None, platform=None):
    return config_dir(environ, platform) / PREFERENCES_FILE


def load_preferences(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError):
        return {}
    return data if isinstance(data, dict) else {}


def load_language(path):
    """Read the preferred language; anything missing, unreadable or unknown means English."""
    return canonical(load_preferences(path).get("language"))


def save_language(path, locale):
    """Write the preference atomically, keeping other settings already in the file."""
    if not isinstance(locale, str) or locale not in CATALOGS:
        raise ValueError(f"Unsupported language: {locale!r}")
    return save_preferences(path, language=locale)


def save_preferences(path, **changes):
    path = Path(path)
    data = load_preferences(path)
    data.update(changes)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=".preferences-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    return path


# Cox regression: messages of the scaled Schoenfeld and Cox–Snell diagnostics. The engine raises the English text.
_EN.update({
    "cox.error.scaled_covariance": "The covariance matrix of the coefficients is not finite or has a "
                                   "non-positive variance, so the scaled Schoenfeld residuals cannot be "
                                   "calculated. Check the predictors for collinearity, complete separation or "
                                   "extreme scales.",
    "cox.error.scaled_values": "The scaled Schoenfeld residuals are not finite for these data. Center or rescale "
                               "the continuous predictors.",
    "cox.error.scaled_shape": "The Schoenfeld residuals do not match the coefficient covariance of the fit.",
    "cox.error.snell_values": "A Cox–Snell residual is not finite, or is too small to be represented, for these "
                              "data. Center or rescale the continuous predictors.",
    "cox.error.x_axis": "Choose Event time or Source row for the Schoenfeld x axis.",
    "cox.error.graph_choose": "Choose a graph to display.",
    "cox.error.graph_requires": "Turn on {output} to display {view}.",
    "cox.error.term_choose": "Choose one of the model terms: {terms}.",
})
_IT.update({
    "cox.error.scaled_covariance": "La matrice di covarianza dei coefficienti non è finita o ha una varianza "
                                   "non positiva: i residui di Schoenfeld scalati non si possono calcolare. "
                                   "Controlla collinearità, separazione completa e scale estreme dei predittori.",
    "cox.error.scaled_values": "I residui di Schoenfeld scalati non sono finiti per questi dati. Centra o riscala "
                               "i predittori continui.",
    "cox.error.scaled_shape": "I residui di Schoenfeld non corrispondono alla covarianza dei coefficienti del "
                              "modello.",
    "cox.error.snell_values": "Un residuo di Cox–Snell non è finito, oppure è troppo piccolo per essere "
                              "rappresentato, per questi dati. Centra o riscala i predittori continui.",
    "cox.error.x_axis": "Scegli Tempo dell’evento o Riga di origine per l’asse X di Schoenfeld.",
    "cox.error.graph_choose": "Scegli il grafico da mostrare.",
    "cox.error.graph_requires": "Attiva {output} per mostrare {view}.",
    "cox.error.term_choose": "Scegli uno dei termini del modello: {terms}.",
})

# Cox regression with strata: the roles of the stratification column, its limits and the outputs it does not build.
_EN.update({
    "cox.error.strata_missing": "Choose an existing column for Strata.",
    "cox.error.strata_time": "The Strata column cannot also be the Time column.",
    "cox.error.strata_event": "The Strata column cannot also be the Event column.",
    "cox.error.strata_predictor": "The Strata column cannot also be a predictor. Strata give a baseline hazard to "
                                  "each level and no coefficient.",
    "cox.error.strata_levels": "The Strata column has {count} levels; use at most {limit}. A continuous column is "
                               "not a stratification.",
    "cox.error.strata_output": "{output} are not available with Strata. Turn it off or set Strata to none.",
    "cox.exact.error.strata": "Exact (conditional) ties give no stratified fit. Set {field} to none or choose Efron "
                              "or Breslow.",
    "cox.strata.limits": "With Strata the coefficients are common and every stratum has its own baseline hazard "
                         "(Breslow jumps, also with Efron). Scaled Schoenfeld residuals and Cox–Snell diagnostics "
                         "are not available; the other outputs are calculated inside each stratum. A survival "
                         "profile takes its stratum as one more value.",
})
_IT.update({
    "cox.error.strata_missing": "Scegli una colonna esistente per gli strati.",
    "cox.error.strata_time": "La colonna degli strati non può essere anche la colonna del tempo.",
    "cox.error.strata_event": "La colonna degli strati non può essere anche la colonna dell’evento.",
    "cox.error.strata_predictor": "La colonna degli strati non può essere anche un predittore. Gli strati danno a "
                                  "ogni livello un rischio di base e nessun coefficiente.",
    "cox.error.strata_levels": "La colonna degli strati ha {count} livelli; usane al massimo {limit}. Una colonna "
                               "continua non è una stratificazione.",
    "cox.error.strata_output": "{output} non sono disponibili con gli strati. Disattivali oppure imposta gli strati "
                               "su Nessuna.",
    "cox.exact.error.strata": "I pari merito esatti (condizionali) non danno un fit stratificato. Imposta {field} "
                              "su nessuno oppure scegli Efron o Breslow.",
    "cox.strata.limits": "Con gli strati i coefficienti sono comuni e ogni strato ha il proprio rischio di base "
                         "(salti di Breslow, anche con Efron). I residui di Schoenfeld scalati e la diagnostica "
                         "Cox–Snell non sono disponibili; gli altri risultati sono calcolati dentro ogni strato. "
                         "Un profilo di sopravvivenza indica lo strato come un valore in più.",
})

_EN.update({
    "anova.intervals.title": "Comparison intervals",
    "anova.intervals.difference": "Mean difference",
    "anova.intervals.missing": "The source analysis does not provide comparison intervals.",
    "anova.intervals.invalid": "The source comparison intervals are undefined or invalid.",
    "anova.intervals.limit": "Plot up to {count} comparison intervals at once.",
})
_IT.update({
    "anova.intervals.title": "Intervalli dei confronti",
    "anova.intervals.difference": "Differenza tra le medie",
    "anova.intervals.missing": "L’analisi di origine non fornisce gli intervalli dei confronti.",
    "anova.intervals.invalid": "Gli intervalli dei confronti non sono definiti o non sono validi.",
    "anova.intervals.limit": "Il grafico può mostrare fino a {count} intervalli dei confronti.",
})

# Multifactor ANOVA residual diagnostics. Canonical recipe values stay English.
_ANOVA_DIAG_EN = {
    "anova.diag.tab": "Diagnostics",
    "anova.diag.field.diagnostics": "ANOVA residual diagnostics",
    "anova.diag.field.assumptions": "ANOVA assumption tests",
    "anova.diag.field.test_set": "ANOVA assumption tests included",
    "anova.diag.tests.all": "All assumption tests",
    "anova.diag.tests.normality": "Normality tests only",
    "anova.diag.tests.variance": "Variance test only",
    "anova.diag.field.alpha": "ANOVA diagnostic alpha",
    "anova.diag.field.graph": "ANOVA diagnostic graph",
    "anova.diag.field.linked_plots": "Add linked diagnostic graphs",
    "anova.diag.field.qq_line": "ANOVA Q–Q reference line",
    "anova.diag.field.qq_scale": "Q–Q axes",
    "anova.diag.qq.normal": "Standard normal quantiles",
    "anova.diag.qq.response": "Response units",
    "anova.diag.qq.observed_axis": "Observed residual",
    "anova.diag.qq.expected_axis": "Expected residual",
    "anova.diag.graph.none": "None",
    "anova.diag.graph.residuals": "Residuals vs fitted",
    "anova.diag.graph.homo": "Homoscedasticity",
    "anova.diag.graph.qq": "Normal Q–Q",
    "anova.diag.axis.quantile": "Theoretical normal quantile",
    "anova.diag.axis.residual_units": "Residual (raw response units)",
    "anova.diag.axis.absolute": "|Residual| (raw response units)",
    "anova.diag.axis.fitted": "Fitted",
    "anova.diag.axis.residual": "Residual",
    "anova.diag.legend.observations": "Observations",
    "anova.diag.legend.line": "Mean + SD (N−1) × theoretical quantile",
    "anova.diag.sheet.qq": "ANOVA Q–Q coordinates",
    "anova.diag.sheet.summary": "ANOVA diagnostic summary",
    "anova.diag.sheet.assumptions": "ANOVA assumptions",
    "anova.diag.error.yes_no": "Choose yes or no.",
    "anova.diag.error.test_set": "Choose which assumption tests to include.",
    "anova.diag.error.graph": "Choose a diagnostic graph.",
    "anova.diag.error.qq_axes": "Choose the axes of the ANOVA Q–Q plot.",
    "anova.diag.error.linked_plots": "Choose distinct diagnostic graphs.",
    "anova.diag.error.graph_requires": "Turn on ANOVA residual diagnostics before choosing a diagnostic graph.",
    "anova.diag.error.alpha_number": "Alpha must be a number between 0 and 1.",
    "anova.diag.error.alpha_range": "Alpha must be a finite number greater than 0 and less than 1.",
    "anova.diag.error.budget": "A diagnostic graph accepts at most 60,000 points.",
}
_ANOVA_DIAG_IT = {
    "anova.diag.tab": "Diagnostica",
    "anova.diag.field.diagnostics": "Diagnostica dei residui ANOVA",
    "anova.diag.field.assumptions": "Test delle assunzioni ANOVA",
    "anova.diag.field.test_set": "Test delle assunzioni da eseguire",
    "anova.diag.tests.all": "Tutti i test delle assunzioni",
    "anova.diag.tests.normality": "Solo test di normalità",
    "anova.diag.tests.variance": "Solo test di omoschedasticità",
    "anova.diag.field.alpha": "Alfa diagnostico ANOVA",
    "anova.diag.field.graph": "Grafico diagnostico ANOVA",
    "anova.diag.field.linked_plots": "Aggiungi grafici diagnostici collegati",
    "anova.diag.field.qq_line": "Retta di riferimento Q–Q ANOVA",
    "anova.diag.field.qq_scale": "Assi del Q–Q",
    "anova.diag.qq.normal": "Quantili normali standard",
    "anova.diag.qq.response": "Unità della risposta",
    "anova.diag.qq.observed_axis": "Residuo osservato",
    "anova.diag.qq.expected_axis": "Residuo atteso",
    "anova.diag.graph.none": "Nessuno",
    "anova.diag.graph.residuals": "Residui contro valori stimati",
    "anova.diag.graph.homo": "Omoschedasticità",
    "anova.diag.graph.qq": "Q–Q normale",
    "anova.diag.axis.quantile": "Quantile normale teorico",
    "anova.diag.axis.residual_units": "Residuo (unità originali della risposta)",
    "anova.diag.axis.absolute": "|Residuo| (unità originali della risposta)",
    "anova.diag.axis.fitted": "Valore stimato",
    "anova.diag.axis.residual": "Residuo",
    "anova.diag.legend.observations": "Osservazioni",
    "anova.diag.legend.line": "Media + DS (N−1) × quantile teorico",
    "anova.diag.sheet.qq": "Coordinate Q–Q ANOVA",
    "anova.diag.sheet.summary": "Riepilogo della diagnostica ANOVA",
    "anova.diag.sheet.assumptions": "Assunzioni dell’ANOVA",
    "anova.diag.error.yes_no": "Scegli sì o no.",
    "anova.diag.error.test_set": "Scegli quali test delle assunzioni eseguire.",
    "anova.diag.error.graph": "Scegli un grafico diagnostico.",
    "anova.diag.error.qq_axes": "Scegli gli assi del grafico Q–Q dell’ANOVA.",
    "anova.diag.error.linked_plots": "Scegli grafici diagnostici distinti.",
    "anova.diag.error.graph_requires": "Attiva la diagnostica dei residui ANOVA prima di scegliere un grafico diagnostico.",
    "anova.diag.error.alpha_number": "Alfa deve essere un numero compreso tra 0 e 1.",
    "anova.diag.error.alpha_range": "Alfa deve essere un numero finito maggiore di 0 e minore di 1.",
    "anova.diag.error.budget": "Un grafico diagnostico accetta al massimo 60,000 punti.",
}
_EN.update(_ANOVA_DIAG_EN)
_IT.update(_ANOVA_DIAG_IT)

# Multifactor ANOVA term selection (0.83). Saved option values stay the English names.
_ANOVA_TERMS_EN = {
    "anova.terms.field.selection": "Term selection",
    "anova.terms.field.terms": "Model terms",
    "anova.terms.choice.full": "Full hierarchy",
    "anova.terms.choice.selected": "Selected terms",
    "anova.terms.allow_nonhierarchical": "Allow nonhierarchical terms",
    "anova.terms.nonhierarchical_note": "Only the selected terms are fitted. An interaction can be estimated without "
                                        "its lower-order terms; interpret its test for this sum-coded model.",
    "anova.terms.omitted_lower_terms": "Omitted lower-order terms",
    "anova.terms.error.nonhierarchical": "The option to allow nonhierarchical terms must be on or off.",
    "anova.terms.group.main": "Main effects",
    "anova.terms.group.two": "Two-way interactions",
    "anova.terms.group.three": "Three-way interactions",
    "anova.terms.group_toggle": "Whole group",
    "anova.terms.group_toggle_name": "Select all terms in {group}",
    "anova.terms.select_all": "Select all",
    "anova.terms.clear": "Clear",
    "anova.terms.add_required": "Add required terms",
    "anova.terms.summary": "Model: {model}",
    "anova.terms.summary_none": "No terms are selected.",
    "anova.terms.outside": "Not in the model: {factors}",
    "anova.terms.needs": "{term} needs {missing}.",
    "anova.terms.full_note": "Full hierarchy fits every main effect and every interaction up to the Interaction order.",
    "anova.terms.selected_note": "The model has an intercept and only the terms ticked here. An interaction needs all of its "
                                 "lower-order terms. A factor with no term is not used.",
    "anova.terms.no_factors": "Choose the Factors on the Variables tab first.",
    "anova.terms.error.empty": "Select at least one model term.",
    "anova.terms.error.empty_term": "A model term needs at least one factor.",
    "anova.terms.error.type": "Model terms must be a list of terms, and each term a list of factor names.",
    "anova.terms.error.unknown": "Model term {term} uses {factor}, which is not among the selected Factors.",
    "anova.terms.error.repeat": "Model term {term} repeats a factor.",
    "anova.terms.error.order": "Model term {term} has more than three factors. Interactions go up to order 3.",
    "anova.terms.error.duplicate": "Model term {term} is listed more than once.",
    "anova.terms.error.hierarchy": "Model term {term} needs {missing} in the model (strong hierarchy).",
    "anova.terms.error.factors": "Select from one to eight Factors.",
    "anova.terms.error.selection": "Choose Full hierarchy or Selected terms.",
    "anova.terms.error.levels": "Factor {factor} must have between 2 and 128 levels in the rows used by the model.",
    "anova.terms.error.size": "The selected model is too large or has no residual degrees of freedom.",
    "anova.terms.error.rank": "The selected model cannot be identified. Check empty cells and redundant terms.",
    "anova.terms.error.variance": "The fitted model has no measurable residual variance.",
    "anova.terms.error.absent": "{factor} is not in the model terms, so it cannot be used here.",
    "anova.terms.error.absent_many": "{factor} are not in the model terms, so they cannot be used here.",
    "anova.terms.error.confidence": "Enter a confidence level strictly between 0 and 100.",
    "anova.terms.error.range_scope": "Newman–Keuls requires all pairs and a separate family for each stratum.",
    "anova.terms.error.range_structure": "Newman–Keuls requires a family of means with independent difference structure.",
}
_ANOVA_TERMS_IT = {
    "anova.terms.field.selection": "Selezione dei termini",
    "anova.terms.field.terms": "Termini del modello",
    "anova.terms.choice.full": "Gerarchia completa",
    "anova.terms.choice.selected": "Termini scelti",
    "anova.terms.allow_nonhierarchical": "Consenti termini non gerarchici",
    "anova.terms.nonhierarchical_note": "Si stimano solo i termini scelti. Puoi includere un’interazione senza i suoi "
                                        "termini di ordine inferiore. Interpreta il test nel modello con contrasti a somma zero.",
    "anova.terms.omitted_lower_terms": "Termini di ordine inferiore omessi",
    "anova.terms.error.nonhierarchical": "Attiva o disattiva l’opzione per consentire i termini non gerarchici.",
    "anova.terms.group.main": "Effetti principali",
    "anova.terms.group.two": "Interazioni a due fattori",
    "anova.terms.group.three": "Interazioni a tre fattori",
    "anova.terms.group_toggle": "Tutto il gruppo",
    "anova.terms.group_toggle_name": "Seleziona tutti i termini in {group}",
    "anova.terms.select_all": "Seleziona tutto",
    "anova.terms.clear": "Deseleziona",
    "anova.terms.add_required": "Aggiungi i termini richiesti",
    "anova.terms.summary": "Modello: {model}",
    "anova.terms.summary_none": "Nessun termine selezionato.",
    "anova.terms.outside": "Fuori dal modello: {factors}",
    "anova.terms.needs": "{term} richiede {missing}.",
    "anova.terms.full_note": "La gerarchia completa stima ogni effetto principale e ogni interazione fino all’Ordine delle interazioni.",
    "anova.terms.selected_note": "Il modello ha l’intercetta e solo i termini spuntati qui. Un’interazione richiede tutti i suoi "
                                 "termini di ordine inferiore. Un fattore senza termini non viene usato.",
    "anova.terms.no_factors": "Scegli prima i Fattori nella scheda Variabili.",
    "anova.terms.error.empty": "Seleziona almeno un termine del modello.",
    "anova.terms.error.empty_term": "Un termine del modello richiede almeno un fattore.",
    "anova.terms.error.type": "I termini del modello devono essere un elenco di termini, ciascuno un elenco di nomi di fattori.",
    "anova.terms.error.unknown": "Il termine {term} usa {factor}, che non è tra i Fattori selezionati.",
    "anova.terms.error.repeat": "Il termine {term} ripete un fattore.",
    "anova.terms.error.order": "Il termine {term} ha più di tre fattori. Le interazioni arrivano fino all’ordine 3.",
    "anova.terms.error.duplicate": "Il termine {term} è elencato più di una volta.",
    "anova.terms.error.hierarchy": "Il termine {term} richiede {missing} nel modello (gerarchia forte).",
    "anova.terms.error.factors": "Seleziona da uno a otto Fattori.",
    "anova.terms.error.selection": "Scegli Gerarchia completa o Termini scelti.",
    "anova.terms.error.levels": "Il fattore {factor} deve avere da 2 a 128 livelli nelle righe usate dal modello.",
    "anova.terms.error.size": "Il modello scelto è troppo grande o non ha gradi di libertà residui.",
    "anova.terms.error.rank": "Il modello scelto non è identificabile. Controlla le celle vuote e i termini ridondanti.",
    "anova.terms.error.variance": "Il modello stimato non ha varianza residua misurabile.",
    "anova.terms.error.absent": "{factor} non è nei termini del modello, quindi non si può usare qui.",
    "anova.terms.error.absent_many": "{factor} non sono nei termini del modello, quindi non si possono usare qui.",
    "anova.terms.error.confidence": "Inserisci un livello di confidenza strettamente compreso tra 0 e 100.",
    "anova.terms.error.range_scope": "Per Newman–Keuls servono tutti i confronti a coppie e una famiglia separata per ogni strato.",
    "anova.terms.error.range_structure": "Per Newman–Keuls le differenze devono avere la struttura di medie indipendenti.",
}
_EN.update(_ANOVA_TERMS_EN)
_IT.update(_ANOVA_TERMS_IT)

# Multifactor ANOVA sums of squares (Type I, II, III). Saved option values stay the English names.
_ANOVA_SS_EN = {
    "anova.ss.field": "Sums of squares",
    "anova.ss.type1": "Type I",
    "anova.ss.type2": "Type II",
    "anova.ss.type3": "Type III",
    "anova.ss.note.1": "Type I adds the terms in the order shown below. Each term is tested after the ones before "
                       "it, so the order of the Factors can change the result when the design is unbalanced.",
    "anova.ss.note.2": "Type II tests each term after the terms that do not contain it. With interactions in the model, "
                       "a main effect is tested without the interactions that contain it, so read it with care "
                       "when one of them matters.",
    "anova.ss.order": "Factor order",
    "anova.ss.order.help": "Select a factor and move it with Up or Down.",
    "anova.ss.preview": "Terms enter in this order: {terms}",
    "anova.ss.error.kind": "Choose Type I, Type II or Type III sums of squares.",
    "anova.ss.error.numeric": "The sums of squares could not be computed reliably for this model. "
                              "Check the scale of the response and the model terms.",
}
_ANOVA_SS_IT = {
    "anova.ss.field": "Somme dei quadrati",
    "anova.ss.type1": "Tipo I",
    "anova.ss.type2": "Tipo II",
    "anova.ss.type3": "Tipo III",
    "anova.ss.note.1": "Il tipo I aggiunge i termini nell’ordine mostrato qui sotto. Ogni termine è verificato dopo "
                       "quelli che lo precedono, quindi l’ordine dei Fattori può cambiare il risultato se il disegno "
                       "è sbilanciato.",
    "anova.ss.note.2": "Il tipo II verifica ogni termine dopo i termini che non lo contengono. Con interazioni nel "
                       "modello, un effetto principale è verificato senza le interazioni che lo contengono: "
                       "leggilo con cautela se una di esse conta.",
    "anova.ss.order": "Ordine dei fattori",
    "anova.ss.order.help": "Seleziona un fattore e spostalo con Su o Giù.",
    "anova.ss.preview": "I termini entrano in quest’ordine: {terms}",
    "anova.ss.error.kind": "Scegli le somme dei quadrati di Tipo I, Tipo II o Tipo III.",
    "anova.ss.error.numeric": "Le somme dei quadrati non si sono potute calcolare in modo affidabile per questo modello. "
                              "Controlla la scala della risposta e i termini del modello.",
}
_EN.update(_ANOVA_SS_EN)
_IT.update(_ANOVA_SS_IT)

# Multifactor ANOVA planned contrasts (0.96). Recipes keep the English keys, names and levels as typed.
_ANOVA_CONTRASTS_EN = {
    "anova.contrasts.field.factors": "Planned contrast factors",
    "anova.contrasts.field.contrasts": "Planned contrasts",
    "anova.contrasts.field.correction": "Planned contrast correction",
    "anova.contrasts.field.alpha": "Planned contrast alpha",
    "anova.contrasts.choice.holm": "Holm",
    "anova.contrasts.choice.bonferroni": "Bonferroni",
    "anova.contrasts.choice.none": "None",
    "anova.contrasts.button": "Planned contrasts…",
    "anova.contrasts.title": "Planned contrasts",
    "anova.contrasts.summary.none": "No planned contrasts. Post hoc comparisons stay available above.",
    "anova.contrasts.summary": "{count} planned contrasts on {factors} · {correction} · intervals at {level}%",
    "anova.contrasts.summary.one": "1 planned contrast on {factors} · {correction} · intervals at {level}%",
    "anova.contrasts.help": "Combine the estimated marginal means of the model with coefficients that add up to 0, "
                            "chosen before looking at the results. Each weight is one cell of the factors ticked "
                            "here; the other factors of the model are averaged with equal weight.",
    "anova.contrasts.factors": "Factors of the contrasts",
    "anova.contrasts.factors.help": "The levels of each weight follow the order of this list.",
    "anova.contrasts.correction": "Correction",
    "anova.contrasts.alpha": "Alpha of the intervals",
    "anova.contrasts.ci_note": "Intervals are pointwise t intervals at 1 − alpha. The correction changes only the "
                               "Adjusted p column, never the intervals.",
    "anova.contrasts.list": "Contrasts",
    "anova.contrasts.add": "Add",
    "anova.contrasts.duplicate": "Duplicate",
    "anova.contrasts.remove": "Remove",
    "anova.contrasts.up": "Up",
    "anova.contrasts.down": "Down",
    "anova.contrasts.name": "Name",
    "anova.contrasts.weights": "Weights",
    "anova.contrasts.coefficient": "Coefficient",
    "anova.contrasts.add_weight": "Add weight",
    "anova.contrasts.remove_weight": "Remove weight",
    "anova.contrasts.sum": "Sum of coefficients: {total}",
    "anova.contrasts.sum.ok": "Sum of coefficients: 0 ✓",
    "anova.contrasts.sum.bad": "Sum of coefficients: {total}. It must be 0.",
    "anova.contrasts.sum.unknown": "Sum of coefficients: type a number in every row.",
    "anova.contrasts.new_name": "Contrast {number}",
    "anova.contrasts.copy_name": "{name} (copy)",
    "anova.contrasts.coefficient.help": "Coefficients can be negative, decimal (0,5 or 0.5) or fractions such as -1/3.",
    "anova.contrasts.empty": "No contrasts yet. Add one to start.",
    "anova.contrasts.level_absent": "{level} (not in the data)",
    "anova.contrasts.factor_absent": "{factor} (not in the model)",
    "anova.contrasts.note.levels": "Some weights use levels that are not in the rows used by the model: {levels}. "
                                   "Choose another level or remove those weights.",
    "anova.contrasts.note.factors": "{factors} are no longer factors of the model. Untick them.",
    "anova.contrasts.note.panel": "Some planned contrasts use levels or factors that the data or the model no longer "
                                  "have. Open Planned contrasts… to correct them.",
    "anova.contrasts.no_factors": "Tick the model factors that the contrasts compare.",
    "anova.contrasts.error.factors_type": "Choose the factors of the planned contrasts.",
    "anova.contrasts.error.factors_repeat": "{factor} is chosen more than once for the planned contrasts.",
    "anova.contrasts.error.factors_absent": "{factor} is not a factor of the model, so planned contrasts cannot use it.",
    "anova.contrasts.error.grid": "Planned contrasts average over {cells} cells of the model factors. The limit is "
                                  "{limit}.",
    "anova.contrasts.error.collision": "Two different categories of {factor} read as the same text, {text}. Make the "
                                       "categories distinct before using planned contrasts.",
    "anova.contrasts.error.list": "Planned contrasts must be a list of contrasts, each with a name and a list of "
                                  "weights.",
    "anova.contrasts.error.count": "Define from 1 to 32 planned contrasts.",
    "anova.contrasts.error.name_empty": "Contrast {index} needs a name.",
    "anova.contrasts.error.name_long": "The name of contrast {index} is longer than 120 characters.",
    "anova.contrasts.error.name_repeat": "The name {name} is used by more than one contrast.",
    "anova.contrasts.error.weights_few": "{name} needs at least two weights.",
    "anova.contrasts.error.weights_many": "{name} has more than 256 weights.",
    "anova.contrasts.error.levels": "{name}, weight {row}: choose one level of each factor ({factors}).",
    "anova.contrasts.error.unknown": "{name}, weight {row}: {factor} has no level {level} in the rows used by the "
                                     "model.",
    "anova.contrasts.error.cell_repeat": "{name}, weight {row}: the cell {cell} is already used by weight {first}.",
    "anova.contrasts.error.coefficient": "{name}, weight {row}: the coefficient must be a finite number.",
    "anova.contrasts.error.zero": "{name}, weight {row}: the coefficient must not be zero.",
    "anova.contrasts.error.sum": "{name}: the coefficients add up to {total}. They must add up to 0.",
    "anova.contrasts.error.overflow": "{name}: the coefficients are too large to add up.",
    "anova.contrasts.error.correction": "Choose Holm, Bonferroni or None.",
    "anova.contrasts.error.alpha": "The level of the intervals must be a finite number greater than 0 and less "
                                   "than 1.",
}
_ANOVA_CONTRASTS_IT = {
    "anova.contrasts.field.factors": "Fattori dei contrasti pianificati",
    "anova.contrasts.field.contrasts": "Contrasti pianificati",
    "anova.contrasts.field.correction": "Correzione dei contrasti pianificati",
    "anova.contrasts.field.alpha": "Alfa dei contrasti pianificati",
    "anova.contrasts.choice.holm": "Holm",
    "anova.contrasts.choice.bonferroni": "Bonferroni",
    "anova.contrasts.choice.none": "Nessuna",
    "anova.contrasts.button": "Contrasti pianificati…",
    "anova.contrasts.title": "Contrasti pianificati",
    "anova.contrasts.summary.none": "Nessun contrasto pianificato. I confronti post hoc restano disponibili sopra.",
    "anova.contrasts.summary": "{count} contrasti pianificati su {factors} · {correction} · intervalli al {level}%",
    "anova.contrasts.summary.one": "1 contrasto pianificato su {factors} · {correction} · intervalli al {level}%",
    "anova.contrasts.help": "Combina le medie marginali stimate del modello con coefficienti che sommano a 0, scelti "
                            "prima di guardare i risultati. Ogni peso è una cella dei fattori spuntati qui; gli altri "
                            "fattori del modello sono mediati con peso uguale.",
    "anova.contrasts.factors": "Fattori dei contrasti",
    "anova.contrasts.factors.help": "I livelli di ogni peso seguono l’ordine di questo elenco.",
    "anova.contrasts.correction": "Correzione",
    "anova.contrasts.alpha": "Alfa degli intervalli",
    "anova.contrasts.ci_note": "Gli intervalli sono intervalli t puntuali al livello 1 − alfa. La correzione cambia "
                               "solo la colonna Adjusted p, mai gli intervalli.",
    "anova.contrasts.list": "Contrasti",
    "anova.contrasts.add": "Aggiungi",
    "anova.contrasts.duplicate": "Duplica",
    "anova.contrasts.remove": "Rimuovi",
    "anova.contrasts.up": "Su",
    "anova.contrasts.down": "Giù",
    "anova.contrasts.name": "Nome",
    "anova.contrasts.weights": "Pesi",
    "anova.contrasts.coefficient": "Coefficiente",
    "anova.contrasts.add_weight": "Aggiungi peso",
    "anova.contrasts.remove_weight": "Rimuovi peso",
    "anova.contrasts.sum": "Somma dei coefficienti: {total}",
    "anova.contrasts.sum.ok": "Somma dei coefficienti: 0 ✓",
    "anova.contrasts.sum.bad": "Somma dei coefficienti: {total}. Deve essere 0.",
    "anova.contrasts.sum.unknown": "Somma dei coefficienti: scrivi un numero in ogni riga.",
    "anova.contrasts.new_name": "Contrasto {number}",
    "anova.contrasts.copy_name": "{name} (copia)",
    "anova.contrasts.coefficient.help": "I coefficienti possono essere negativi, decimali (0,5 o 0.5) o frazioni come "
                                        "-1/3.",
    "anova.contrasts.empty": "Ancora nessun contrasto. Aggiungine uno per iniziare.",
    "anova.contrasts.level_absent": "{level} (non nei dati)",
    "anova.contrasts.factor_absent": "{factor} (non nel modello)",
    "anova.contrasts.note.levels": "Alcuni pesi usano livelli che non sono nelle righe usate dal modello: {levels}. "
                                   "Scegli un altro livello o rimuovi quei pesi.",
    "anova.contrasts.note.factors": "{factors} non sono più fattori del modello. Togli la spunta.",
    "anova.contrasts.note.panel": "Alcuni contrasti pianificati usano livelli o fattori che i dati o il modello non "
                                  "hanno più. Apri Contrasti pianificati… per correggerli.",
    "anova.contrasts.no_factors": "Spunta i fattori del modello che i contrasti confrontano.",
    "anova.contrasts.error.factors_type": "Scegli i fattori dei contrasti pianificati.",
    "anova.contrasts.error.factors_repeat": "{factor} è scelto più di una volta per i contrasti pianificati.",
    "anova.contrasts.error.factors_absent": "{factor} non è un fattore del modello, quindi i contrasti pianificati "
                                            "non possono usarlo.",
    "anova.contrasts.error.grid": "I contrasti pianificati mediano su {cells} celle dei fattori del modello. Il limite "
                                  "è {limit}.",
    "anova.contrasts.error.collision": "Due categorie diverse di {factor} si leggono come lo stesso testo, {text}. "
                                       "Rendi distinte le categorie prima di usare i contrasti pianificati.",
    "anova.contrasts.error.list": "I contrasti pianificati devono essere un elenco di contrasti, ognuno con un nome e "
                                  "un elenco di pesi.",
    "anova.contrasts.error.count": "Definisci da 1 a 32 contrasti pianificati.",
    "anova.contrasts.error.name_empty": "Il contrasto {index} ha bisogno di un nome.",
    "anova.contrasts.error.name_long": "Il nome del contrasto {index} supera i 120 caratteri.",
    "anova.contrasts.error.name_repeat": "Il nome {name} è usato da più di un contrasto.",
    "anova.contrasts.error.weights_few": "{name} ha bisogno di almeno due pesi.",
    "anova.contrasts.error.weights_many": "{name} ha più di 256 pesi.",
    "anova.contrasts.error.levels": "{name}, peso {row}: scegli un livello di ogni fattore ({factors}).",
    "anova.contrasts.error.unknown": "{name}, peso {row}: {factor} non ha il livello {level} nelle righe usate dal "
                                     "modello.",
    "anova.contrasts.error.cell_repeat": "{name}, peso {row}: la cella {cell} è già usata dal peso {first}.",
    "anova.contrasts.error.coefficient": "{name}, peso {row}: il coefficiente deve essere un numero finito.",
    "anova.contrasts.error.zero": "{name}, peso {row}: il coefficiente non può essere zero.",
    "anova.contrasts.error.sum": "{name}: i coefficienti sommano a {total}. Devono sommare a 0.",
    "anova.contrasts.error.overflow": "{name}: i coefficienti sono troppo grandi per essere sommati.",
    "anova.contrasts.error.correction": "Scegli Holm, Bonferroni o Nessuna.",
    "anova.contrasts.error.alpha": "Il livello degli intervalli deve essere un numero finito maggiore di 0 e minore "
                                   "di 1.",
}
_EN.update(_ANOVA_CONTRASTS_EN)
_IT.update(_ANOVA_CONTRASTS_IT)

# Estimated marginal means of Multifactor ANOVA. The error values are the English sentences the
# engine raises, so translate_message can match them. The dialog shows a percent; the recipe stores
# a proportion.
_ANOVA_MEANS_EN = {
    "anova.means.field.enabled": "Estimated marginal means",
    "anova.means.field.factors": "Marginal mean factors",
    "anova.means.field.overall": "Include overall mean",
    "anova.means.field.confidence": "Marginal mean confidence",
    "anova.means.help": "One row for every combination of the ticked factors. Factors left unticked are averaged "
                        "with equal weight on each cell of the model, so an unbalanced margin is not the raw mean "
                        "of the rows.",
    "anova.means.factors": "Factors",
    "anova.means.overall": "Include the overall mean",
    "anova.means.confidence": "Confidence (%)",
    "anova.means.weighting": "Each mean uses the same weight on every cell of the reference grid. Intervals are "
                             "two-sided t intervals on the residual degrees of freedom of this fit.",
    "anova.means.note.absent": "{factors} are no longer factors of the model. Untick them.",
    "anova.means.error.enabled": "Choose whether to report estimated marginal means.",
    "anova.means.error.factors_type": "Choose the factors of the estimated marginal means.",
    "anova.means.error.factors_repeat": "{factor} is chosen more than once for the estimated marginal means.",
    "anova.means.error.factors_absent": "{factor} is not a factor of the model, so estimated marginal means cannot use it.",
    "anova.means.error.factors_empty": "Choose at least one factor, or include the overall mean.",
    "anova.means.error.overall": "Choose whether to include the overall mean.",
    "anova.means.error.confidence": "The confidence level must be a finite number greater than 0 and less than 1.",
    "anova.means.error.percent": "Enter a confidence percentage greater than 0 and less than 100.",
    "anova.means.error.grid": "Estimated marginal means average over {cells} cells of the model factors. The limit is {limit}.",
    "anova.means.error.collision": "Two different categories of {factor} read as the same text, {text}. Make the categories "
                                   "distinct before using estimated marginal means.",
}
_ANOVA_MEANS_IT = {
    "anova.means.field.enabled": "Medie marginali stimate",
    "anova.means.field.factors": "Fattori delle medie marginali",
    "anova.means.field.overall": "Includi la media complessiva",
    "anova.means.field.confidence": "Confidenza delle medie marginali",
    "anova.means.help": "Una riga per ogni combinazione dei fattori spuntati. I fattori non spuntati sono mediati "
                        "con lo stesso peso su ogni cella del modello, quindi una media marginale sbilanciata non è "
                        "la media grezza delle righe.",
    "anova.means.factors": "Fattori",
    "anova.means.overall": "Includi la media complessiva",
    "anova.means.confidence": "Confidenza (%)",
    "anova.means.weighting": "Ogni media usa lo stesso peso su ogni cella della griglia di riferimento. Gli intervalli "
                             "sono t bilaterali sui gradi di libertà residui di questo adattamento.",
    "anova.means.note.absent": "{factors} non sono più fattori del modello. Togli la spunta.",
    "anova.means.error.enabled": "Scegli se riportare le medie marginali stimate.",
    "anova.means.error.factors_type": "Scegli i fattori delle medie marginali stimate.",
    "anova.means.error.factors_repeat": "{factor} è scelto più di una volta per le medie marginali stimate.",
    "anova.means.error.factors_absent": "{factor} non è un fattore del modello, quindi le medie marginali stimate non possono usarlo.",
    "anova.means.error.factors_empty": "Scegli almeno un fattore, oppure includi la media complessiva.",
    "anova.means.error.overall": "Scegli se includere la media complessiva.",
    "anova.means.error.confidence": "Il livello di confidenza deve essere un numero finito maggiore di 0 e minore di 1.",
    "anova.means.error.percent": "Inserisci una percentuale di confidenza maggiore di 0 e minore di 100.",
    "anova.means.error.grid": "Le medie marginali stimate mediano su {cells} celle dei fattori del modello. Il limite è {limit}.",
    "anova.means.error.collision": "Due categorie diverse di {factor} si leggono come lo stesso testo, {text}. Rendi distinte "
                                   "le categorie prima di usare le medie marginali stimate.",
}
_EN.update(_ANOVA_MEANS_EN)
_IT.update(_ANOVA_MEANS_IT)

# Repeated measures ANOVA: Greenhouse–Geisser correction for one or two within-subject factors (0.93).
# The recipe keeps the English choice names; these texts only change what the dialog shows.
_RM_SPHERICITY_EN = {
    "rm.title.mixed": "Mixed-effects model (REML)",
    "rm.title.anova": "Repeated measures ANOVA",
    "rm.title.pending": "Repeated measures",
    "rm.result.missing_hint": "Measurements used: {used}. Missing: {missing}. If missingness depends on the "
                              "unobserved response even after accounting for the observed data, estimates may be biased.",
    "rm.result.zero_intercept_hint": "The estimated variance of the subject intercept is zero. "
                                     "See Fixed effects for the test of differences between conditions.",
    "rm.result.complete": "All repeated measurements are present. Geisser–Greenhouse ANOVA was used.",
    "rm.result.incomplete": "Some repeated measurements are missing. A mixed-effects model was fitted by REML to the available observations.",
    "rm.result.mixed": "A mixed-effects model was fitted by REML.",
    "rm.result.df": "Degrees of freedom: {method}.",
    "rm.result.df_unavailable": "Degrees of freedom for the fixed effects could not be estimated.",
    "rm.sphericity.choice.legacy": "Geisser–Greenhouse (one-way, saved recipe)",
    "rm.sphericity.error.denominator": "Choose Kenward–Roger or Satterthwaite degrees of freedom.",
    "rm.sphericity.error.summary_factor": "The one-factor summary requires one within-subject factor.",
    "rm.sphericity.error.method": "Choose a repeated measures method from the list.",
    "rm.sphericity.note.auto": "Complete observations use Geisser–Greenhouse ANOVA. A missing measurement switches the fit to REML with Kenward–Roger degrees of freedom.",
    "rm.sphericity.note.mixed": "Fit by REML using all available measurements from each subject.",
    "rm.sphericity.note.none": "No correction: the F tests use the unadjusted degrees of freedom and assume sphericity.",
    "rm.sphericity.note.gg": "Each effect gets its own Greenhouse–Geisser epsilon from the contrast scores of that effect. "
                             "Epsilon shrinks the degrees of freedom of its F test, so they can be fractional. "
                             "The corrected p values are for the omnibus tests. This choice adds no post-hoc "
                             "correction, no Mauchly test and no REML mixed model. "
                             "It needs a complete design: one numeric Response from every subject in every cell of "
                             "one or two within-subject Factors.",
    "rm.sphericity.note.hf": "Huynh–Feldt estimates the epsilon of each effect from its Greenhouse–Geisser epsilon, "
                             "which is biased downwards in small samples. It is limited to the interval from 1/d to "
                             "1 and shrinks the degrees of freedom of the F test, so they can be fractional. "
                             "It estimates epsilon; it does not test sphericity, and there is no Mauchly test. "
                             "The Sphericity sheet reports both epsilons, the corrected degrees of freedom and "
                             "p, and says when the estimate was limited or could not be computed. It needs a "
                             "complete design: one numeric Response from every subject in every cell of one or "
                             "two within-subject Factors.",
    "rm.sphericity.note.lower": "Lower bound uses the smallest possible epsilon, 1/d for an effect with d contrasts, "
                                "for the most conservative F test. The F ratios do not change. It does not estimate "
                                "the sphericity of the data and does not test it. The Sphericity sheet reports the "
                                "epsilon applied, the corrected degrees of freedom and p. It needs a complete "
                                "design: one numeric Response from every subject in every cell of one or two "
                                "within-subject Factors.",
    "rm.sphericity.note.legacy": "Saved recipe: the one-way Geisser–Greenhouse correction for a single Factor. "
                                 "Choose Geisser–Greenhouse to correct one or two Factors.",
    "rm.sphericity.error.choice": "Choose None, Geisser–Greenhouse, Huynh-Feldt or Lower bound.",
    "rm.sphericity.error.legacy_two": "The one-way Geisser–Greenhouse choice applies to a single Factor. "
                                      "Choose Geisser–Greenhouse to correct two Factors.",
    "rm.sphericity.error.factors": "Choose one or two within-subject Factors.",
    "rm.sphericity.error.roles": "Column {column} is chosen for more than one role. Response, Factors and Subject "
                                 "need different columns.",
    "rm.sphericity.error.empty": "There are no rows with data in the selected columns.",
    "rm.sphericity.error.subject_blank": "Rows without a Subject: {count}. Every measurement needs a subject.",
    "rm.sphericity.error.factor_empty": "{factor} has no levels: the column is empty in every row.",
    "rm.sphericity.error.factor_blank": "Rows without a level of {factor}: {count}. Every measurement needs a "
                                        "level of each Factor.",
    "rm.sphericity.error.nonnumeric": "Response must be numeric and finite, but {value} was found for subject "
                                      "{subject} (non-numeric or infinite values in all: {count}).",
    "rm.sphericity.error.blank": "Response is empty for subject {subject} in {cell} (empty values in all: {count}). "
                                 "Each subject needs one numeric Response in each of the {cells} combinations of "
                                 "{factors}; nothing is imputed or excluded pairwise.",
    "rm.sphericity.error.levels": "{factor} needs at least two levels, but the data have {count}.",
    "rm.sphericity.error.subjects": "At least two subjects are needed, but the data have {count}.",
    "rm.sphericity.error.duplicate": "Subject {subject} has {count} measurements for {cell}. Each subject needs "
                                     "exactly one Response in each of the {cells} combinations of {factors}.",
    "rm.sphericity.error.incomplete": "Subject {subject} has no measurement for {cell} (subjects with missing "
                                      "cells: {count}). Each subject needs one Response in each of the {cells} "
                                      "combinations of {factors}. Between-subject and mixed designs are not "
                                      "supported.",
    "rm.sphericity.error.structure": "Every subject lacks some of the {cells} combinations of {factors}; for "
                                     "example subject {subject} has no measurement for {cell}. Each subject needs "
                                     "one Response in each combination, so check the Factors for levels that occur "
                                     "only for some subjects. Between-subject and mixed designs are not supported.",
    "rm.sphericity.error.scale": "Response values are too large to analyse reliably (largest magnitude {value}). "
                                 "Divide the Response by a constant, for example by changing the units, and run "
                                 "the analysis again.",
    "rm.sphericity.error.small": "Differences between the measurements of a subject are too small to analyse "
                                 "reliably (largest difference {value}). Multiply the Response by a constant, for "
                                 "example by changing the units, and run the analysis again.",
    "rm.sphericity.error.residual": "No measurable subject-by-effect residual variance for \"{term}\". Every "
                                    "subject shows the same pattern for this effect, so its F ratio has no error "
                                    "term.",
}
_RM_SPHERICITY_IT = {
    "rm.title.mixed": "Modello a effetti misti (REML)",
    "rm.title.anova": "ANOVA a misure ripetute",
    "rm.title.pending": "Misure ripetute",
    "rm.result.missing_hint": "Misure utilizzate: {used}. Misure mancanti: {missing}. Se la probabilità che una "
                              "misura manchi dipende dal suo valore anche tenendo conto dei dati osservati, "
                              "le stime possono essere distorte.",
    "rm.result.zero_intercept_hint": "La varianza stimata dell’intercetta dei soggetti è zero. "
                                     "Il test delle differenze fra condizioni si trova nella tabella degli effetti fissi.",
    "rm.result.complete": "Tutte le misure sono presenti. È stata usata l’ANOVA con correzione Geisser–Greenhouse.",
    "rm.result.incomplete": "Mancano alcune misure. Il modello a effetti misti è stato stimato con REML sulle osservazioni disponibili.",
    "rm.result.mixed": "Il modello a effetti misti è stato stimato con REML.",
    "rm.result.df": "Gradi di libertà: {method}.",
    "rm.result.df_unavailable": "Non è stato possibile stimare i gradi di libertà degli effetti fissi.",
    "rm.sphericity.choice.legacy": "Geisser–Greenhouse (una via, ricetta salvata)",
    "rm.sphericity.error.denominator": "Scegli i gradi di libertà Kenward–Roger o Satterthwaite.",
    "rm.sphericity.error.summary_factor": "Il riepilogo a un fattore richiede un solo fattore entro i soggetti.",
    "rm.sphericity.error.method": "Scegli un metodo per misure ripetute dall’elenco.",
    "rm.sphericity.note.auto": "Con misure complete si usa l’ANOVA con correzione Geisser–Greenhouse. Se manca una misura si passa al modello misto REML con gradi di libertà Kenward–Roger.",
    "rm.sphericity.note.mixed": "Il modello misto REML usa tutte le misure disponibili per ciascun soggetto.",
    "rm.sphericity.note.none": "Nessuna correzione: i test F usano i gradi di libertà non corretti e presuppongono "
                               "la sfericità.",
    "rm.sphericity.note.gg": "Ogni effetto ha un proprio epsilon di Greenhouse–Geisser, calcolato dai punteggi dei "
                             "suoi contrasti. L’epsilon riduce i gradi di libertà del test F, che possono quindi "
                             "essere frazionari. I valori p corretti sono quelli dei test omnibus. Questa scelta "
                             "non aggiunge correzioni post-hoc, test di Mauchly né un modello misto REML. "
                             "Richiede un disegno completo: una Risposta numerica di ogni "
                             "soggetto in ogni cella di uno o due Fattori entro soggetto.",
    "rm.sphericity.note.hf": "Huynh–Feldt stima l’epsilon di ogni effetto a partire dal suo epsilon di "
                             "Greenhouse–Geisser, che nei campioni piccoli è distorto verso il basso. È limitato "
                             "all’intervallo da 1/d a 1 e riduce i gradi di libertà del test F, che possono quindi "
                             "essere frazionari. Stima epsilon, non verifica la sfericità: non c’è il test di "
                             "Mauchly. Il foglio Sphericity riporta i due epsilon, i gradi di libertà corretti e "
                             "p, e segnala quando la stima è stata limitata o non si è potuta calcolare. Richiede "
                             "un disegno completo: una Risposta numerica di ogni soggetto in ogni cella di uno o "
                             "due Fattori entro soggetto.",
    "rm.sphericity.note.lower": "Il limite inferiore usa il minimo epsilon possibile, 1/d per un effetto con d "
                                "contrasti, per il test F più prudente. I rapporti F non cambiano. Non stima la "
                                "sfericità dei dati e non la verifica. Il foglio Sphericity riporta l’epsilon "
                                "applicato, i gradi di libertà corretti e p. Richiede un disegno completo: una "
                                "Risposta numerica di ogni soggetto in ogni cella di uno o due Fattori entro "
                                "soggetto.",
    "rm.sphericity.note.legacy": "Ricetta salvata: correzione di Geisser–Greenhouse a una via per un solo Fattore. "
                                 "Scegli Geisser–Greenhouse per correggere uno o due Fattori.",
    "rm.sphericity.error.choice": "Scegli Nessuno, Geisser–Greenhouse, Huynh–Feldt o Limite inferiore.",
    "rm.sphericity.error.legacy_two": "La scelta Geisser–Greenhouse a una via vale per un solo Fattore. "
                                      "Scegli Geisser–Greenhouse per correggere due Fattori.",
    "rm.sphericity.error.factors": "Scegli uno o due Fattori entro soggetto.",
    "rm.sphericity.error.roles": "La colonna {column} è scelta per più di un ruolo. Risposta, Fattori e Soggetto "
                                 "richiedono colonne diverse.",
    "rm.sphericity.error.empty": "Non ci sono righe con dati nelle colonne scelte.",
    "rm.sphericity.error.subject_blank": "Righe senza Soggetto: {count}. Ogni misura richiede un soggetto.",
    "rm.sphericity.error.factor_empty": "{factor} non ha livelli: la colonna è vuota in ogni riga.",
    "rm.sphericity.error.factor_blank": "Righe senza un livello di {factor}: {count}. Ogni misura richiede un "
                                        "livello per ogni Fattore.",
    "rm.sphericity.error.nonnumeric": "La Risposta deve essere numerica e finita, ma per il soggetto {subject} è "
                                      "stato trovato {value} (valori non numerici o infiniti in tutto: {count}).",
    "rm.sphericity.error.blank": "La Risposta è vuota per il soggetto {subject} in {cell} (valori vuoti in tutto: "
                                 "{count}). Ogni soggetto richiede una Risposta numerica in ciascuna delle {cells} "
                                 "combinazioni di {factors}; non si imputa nulla e non si esclude a coppie.",
    "rm.sphericity.error.levels": "{factor} richiede almeno due livelli, ma i dati ne hanno {count}.",
    "rm.sphericity.error.subjects": "Servono almeno due soggetti, ma i dati ne hanno {count}.",
    "rm.sphericity.error.duplicate": "Il soggetto {subject} ha {count} misure per {cell}. Ogni soggetto richiede "
                                     "esattamente una Risposta in ciascuna delle {cells} combinazioni di {factors}.",
    "rm.sphericity.error.incomplete": "Il soggetto {subject} non ha una misura per {cell} (soggetti con celle "
                                      "mancanti: {count}). Ogni soggetto richiede una Risposta in ciascuna delle "
                                      "{cells} combinazioni di {factors}. I disegni fra soggetti e quelli misti "
                                      "non sono supportati.",
    "rm.sphericity.error.structure": "Ogni soggetto manca di alcune delle {cells} combinazioni di {factors}; per "
                                     "esempio il soggetto {subject} non ha una misura per {cell}. Ogni soggetto "
                                     "richiede una Risposta in ogni combinazione: controlla i Fattori per livelli "
                                     "presenti solo per alcuni soggetti. I disegni fra soggetti e quelli misti non "
                                     "sono supportati.",
    "rm.sphericity.error.scale": "I valori della Risposta sono troppo grandi per un’analisi affidabile (massima "
                                 "grandezza {value}). Dividi la Risposta per una costante, per esempio cambiando "
                                 "l’unità di misura, e riesegui l’analisi.",
    "rm.sphericity.error.small": "Le differenze fra le misure di un soggetto sono troppo piccole per un’analisi "
                                 "affidabile (differenza massima {value}). Moltiplica la Risposta per una "
                                 "costante, per esempio cambiando l’unità di misura, e riesegui l’analisi.",
    "rm.sphericity.error.residual": "Nessuna varianza residua misurabile soggetto per effetto per \"{term}\". "
                                    "Ogni soggetto mostra lo stesso andamento per questo effetto, quindi il suo "
                                    "rapporto F non ha un termine d’errore.",
}
_EN.update(_RM_SPHERICITY_EN)
_IT.update(_RM_SPHERICITY_IT)

# One-way variance homogeneity. Saved option keys stay the English names.
_VARIANCE_ASSUMPTIONS_EN = {
    "variance.assumptions.tab": "Diagnostics/Assumptions",
    "variance.assumptions.brown": "Brown–Forsythe variance test",
    "variance.assumptions.bartlett": "Bartlett variance test",
    "variance.assumptions.fligner": "Fligner–Killeen variance test",
    "variance.assumptions.alpha": "Variance test alpha",
    "variance.assumptions.note": "Brown–Forsythe here is Levene’s test centered on each group median. "
                                 "It checks homogeneity of variance. It is not the Brown–Forsythe F* test of means. "
                                 "The result does not change Method to Welch. Bartlett’s test is sensitive to non-normal data. "
                                 "Fligner–Killeen compares dispersion between groups after centering each group on its median.",
    "variance.assumptions.error.bool": "Choose yes or no.",
    "variance.assumptions.error.alpha_number": "Alpha must be a number between 0 and 1.",
    "variance.assumptions.error.alpha_range": "Alpha must be a finite number greater than 0 and less than 1.",
    "variance.assumptions.reason.few": "Group {groups} has fewer than 2 complete observations.",
    "variance.assumptions.reason.few_many": "Groups {groups} have fewer than 2 complete observations.",
    "variance.assumptions.reason.zero": "Group {groups} has zero variance.",
    "variance.assumptions.reason.zero_many": "Groups {groups} have zero variance.",
    "variance.assumptions.reason.constant": "Brown–Forsythe is undefined because the absolute deviations are constant within every group.",
    "variance.assumptions.reason.fligner_flat": "The Fligner–Killeen scores have no variance.",
}
_VARIANCE_ASSUMPTIONS_IT = {
    "variance.assumptions.tab": "Diagnostica/Assunzioni",
    "variance.assumptions.brown": "Test di Brown–Forsythe sulle varianze",
    "variance.assumptions.bartlett": "Test di Bartlett sulle varianze",
    "variance.assumptions.fligner": "Fligner–Killeen (omogeneità delle varianze)",
    "variance.assumptions.alpha": "Alfa del test delle varianze",
    "variance.assumptions.note": "Brown–Forsythe qui è il test di Levene centrato sulla mediana di ogni gruppo. "
                                 "Controlla l’omogeneità delle varianze. Non è il test F* di Brown–Forsythe sulle medie. "
                                 "Il risultato non cambia il metodo in Welch. Il test di Bartlett è sensibile a dati non normali. "
                                 "Fligner–Killeen confronta la dispersione fra i gruppi dopo aver centrato ogni gruppo sulla propria mediana.",
    "variance.assumptions.error.bool": "Scegli sì o no.",
    "variance.assumptions.error.alpha_number": "Alfa deve essere un numero compreso tra 0 e 1.",
    "variance.assumptions.error.alpha_range": "Alfa deve essere un numero finito maggiore di 0 e minore di 1.",
    "variance.assumptions.reason.few": "Il gruppo {groups} ha meno di 2 osservazioni complete.",
    "variance.assumptions.reason.few_many": "I gruppi {groups} hanno meno di 2 osservazioni complete.",
    "variance.assumptions.reason.zero": "Il gruppo {groups} ha varianza zero.",
    "variance.assumptions.reason.zero_many": "I gruppi {groups} hanno varianza zero.",
    "variance.assumptions.reason.constant": "Brown–Forsythe non è definito perché le deviazioni assolute sono costanti dentro ogni gruppo.",
    "variance.assumptions.reason.fligner_flat": "I punteggi di Fligner–Killeen non hanno varianza.",
}
_EN.update(_VARIANCE_ASSUMPTIONS_EN)
_IT.update(_VARIANCE_ASSUMPTIONS_IT)
KEY_BY_LABEL.setdefault(_VARIANCE_ASSUMPTIONS_EN["variance.assumptions.fligner"], "variance.assumptions.fligner")

# Normalize to references. Recipes keep the English field names; these strings are the engine messages.
_REFERENCE_EN = {
    "reference.field.zero_rows": "Zero rows, numbered from 1",
    "reference.field.one_rows": "One rows, numbered from 1",
    "reference.note.rows": "Row numbers start at 1 and follow the table from top to bottom. Example: 1,3-5,8.",
    "reference.note.row_means": "Each series is the row mean of its replicates. One pair of references defines that series, and the result is a single column.",
    "reference.note.each": "The zero and one references come from the row means and are applied to every replicate.",
    "reference.note.uncertainty": "Zero and one references are fixed observed values. Their uncertainty is not propagated into the normalized results.",
    "reference.error.choice": "Choose a {field} option.",
    "reference.error.yes_no": "{field} must be yes or no.",
    "reference.error.number": "{field} must be a number.",
    "reference.error.finite": "{field} must be finite.",
    "reference.error.column": "Choose a column for {field}.",
    "reference.error.missing_column": 'Column "{name}" is not in the table.',
    "reference.error.complex": 'Column "{name}" contains complex data.',
    "reference.error.text": 'Column "{name}" contains text or infinite values.',
    "reference.error.precision": 'Column "{name}" contains integers outside the supported precision.',
    "reference.error.used": '"{name}" is already used as {role}.',
    "reference.error.size": "The table exceeds the size limit.",
    "reference.error.series": "Select at most 24 series.",
    "reference.error.rows_empty": "Enter at least one row, numbered from 1.",
    "reference.error.rows_syntax": "Use whole row numbers and increasing ranges, such as 1,3-5.",
    "reference.error.rows_range": "Row numbers must run from 1 through the last row of the table.",
    "reference.error.rows_cap": "Select at most 100000 rows.",
    "reference.error.rows_values": "The selected rows have no values.",
    "reference.error.columns": "Choose columns with at least one value.",
    "reference.error.equal": "The zero and one references are equal.",
    "reference.error.reversed": "The one reference is below the zero reference. Allow reversed references to keep this order.",
    "reference.error.blank": "Blank reference values would remove every value that defines a sum or a mean.",
    "reference.error.range": "A normalized value is outside the numeric range.",
    "reference.error.sign": "Error values must be zero or greater.",
    "reference.error.lower": "The lower limit must be at or below the mean.",
    "reference.error.upper": "The upper limit must be at or above the mean.",
    "reference.error.n": "N must be a whole number of at least 1.",
    "reference.error.select": "Select at least one column for {field}.",
    "reference.error.anchor_range": "{field} is outside the supported numeric range.",
    "reference.stale_result": "Last successful result: the current data could not be recalculated. Recalculate successfully before exporting or using these results as data. {error}",
    "reference.stale_export": "Recalculate all layout panels successfully before exporting; a panel retains an earlier result.",
}
_REFERENCE_IT = {
    "reference.field.zero_rows": "Righe dello zero, numerate da 1",
    "reference.field.one_rows": "Righe dell’uno, numerate da 1",
    "reference.note.rows": "I numeri di riga partono da 1 e seguono la tabella dall’alto verso il basso. Esempio: 1,3-5,8.",
    "reference.note.row_means": "Ogni serie è la media di riga delle sue repliche. Una coppia di riferimenti definisce quella serie e il risultato è una sola colonna.",
    "reference.note.each": "I riferimenti zero e uno sono quelli delle medie di riga e si applicano a ogni replica.",
    "reference.note.uncertainty": "I riferimenti zero e uno sono valori osservati fissi. La loro incertezza non è propagata nei risultati normalizzati.",
    "reference.error.choice": "Scegli un’opzione per {field}.",
    "reference.error.yes_no": "{field} deve essere sì o no.",
    "reference.error.number": "{field} deve essere un numero.",
    "reference.error.finite": "{field} deve essere un numero finito.",
    "reference.error.column": "Scegli una colonna per {field}.",
    "reference.error.missing_column": 'La colonna "{name}" non è nella tabella.',
    "reference.error.complex": 'La colonna "{name}" contiene dati complessi.',
    "reference.error.text": 'La colonna "{name}" contiene testo o valori infiniti.',
    "reference.error.precision": 'La colonna "{name}" contiene interi fuori dalla precisione supportata.',
    "reference.error.used": '"{name}" è già usato come {role}.',
    "reference.error.size": "La tabella supera il limite di dimensione.",
    "reference.error.series": "Seleziona al massimo 24 serie.",
    "reference.error.rows_empty": "Indica almeno una riga, con numerazione da 1.",
    "reference.error.rows_syntax": "Usa numeri di riga interi e intervalli crescenti, per esempio 1,3-5.",
    "reference.error.rows_range": "I numeri di riga devono andare da 1 fino all’ultima riga della tabella.",
    "reference.error.rows_cap": "Seleziona al massimo 100000 righe.",
    "reference.error.rows_values": "Le righe scelte non hanno valori.",
    "reference.error.columns": "Scegli colonne con almeno un valore.",
    "reference.error.equal": "I riferimenti zero e uno sono uguali.",
    "reference.error.reversed": "Il riferimento uno è sotto il riferimento zero. Consenti riferimenti invertiti per mantenere questo ordine.",
    "reference.error.blank": "Nascondere i valori di riferimento toglierebbe tutti i valori che definiscono una somma o una media.",
    "reference.error.range": "Un valore normalizzato è fuori dall’intervallo numerico.",
    "reference.error.sign": "I valori di errore devono essere zero o maggiori.",
    "reference.error.lower": "Il limite inferiore deve essere minore o uguale alla media.",
    "reference.error.upper": "Il limite superiore deve essere maggiore o uguale alla media.",
    "reference.error.n": "N deve essere un numero intero di almeno 1.",
    "reference.error.select": "Seleziona almeno una colonna per {field}.",
    "reference.error.anchor_range": "{field} supera l’intervallo numerico supportato.",
    "reference.stale_result": "Ultimo risultato riuscito: non è stato possibile ricalcolare i dati attuali. Completa il ricalcolo prima di esportare o usare questi risultati come dati. {error}",
    "reference.stale_export": "Completa il ricalcolo di tutti i pannelli prima di esportare: un pannello conserva un risultato precedente.",
}
_EN.update(_REFERENCE_EN)
_IT.update(_REFERENCE_IT)

# Detailed correlation, control correlations and independent Pearson comparisons.
# Result sheets keep these English terms; the dialog translates notes and errors.
_CORR_EN = {
    "corr.details.note.single": "Confidence intervals are always two-sided at the chosen level, including when the test is one-sided. Extended exact Spearman supports up to 17 complete pairs within resource limits. Saved recipes keep their selected budget.",
    "corr.details.note.control": "Intervals are pointwise, not simultaneous, even when p values are adjusted. A response that is constant or too short stays in the table and does not remove the others.",
    "corr.details.note.independent": "The groups must be experimentally independent; Trama does not check that. The comparison interval is a Fisher z difference, not an interval for the difference of the coefficients. The graph shows each coefficient on the scale from −1 to 1.",
    "corr.details.error.storage": "The exact dense storage budget is exceeded. Choose Automatic or a smaller analysis.",
    "corr.details.error.family": "The exact family work budget is exceeded. Choose Automatic or a smaller analysis.",
    "corr.details.error.choice": "Choose a valid {field}.",
    "corr.details.error.level": "Confidence level (%) must be a finite number strictly between 0 and 100.",
    "corr.details.error.column": "Choose a column for {field}.",
    "corr.details.error.missing_column": 'Column "{name}" is not in the table.',
    "corr.details.error.text": 'Column "{name}" contains text or infinite values.',
    "corr.details.error.complex": 'Column "{name}" contains complex data.',
    "corr.details.error.precision": 'Column "{name}" contains integers outside the supported precision.',
    "corr.details.error.distinct": "Select different columns for X and Y.",
    "corr.details.error.pairs": "At least three complete pairs are required; {n} were found.",
    "corr.details.error.constant_x": "X has no variation in the complete pairs.",
    "corr.details.error.constant_y": "Y has no variation in the complete pairs.",
    "corr.details.error.exact": "Exact Spearman p values support at most {limit} complete pairs; {n} were found.",
    "corr.details.error.variables": "Choose 1 to 24 distinct response columns, all different from X.",
    "corr.details.error.none": "No selected response has at least three complete pairs and variation in both variables.",
    "corr.details.error.flag": "{field} must be yes or no.",
    "corr.details.error.group_role": "Choose a grouping column that is not X or Y.",
    "corr.details.error.groups": "Exactly two non-missing groups are required; {n} were found.",
    "corr.details.error.group_pairs": "Group {name} needs at least four complete pairs; {n} were found.",
    "corr.details.error.group_constant": "Group {name} has no variation in X or Y.",
}
_CORR_IT = {
    "corr.details.note.single": "Gli intervalli di confidenza sono sempre bilaterali al livello scelto, anche se il test è unilaterale. Spearman esatto esteso accetta fino a 17 coppie complete entro i limiti di risorse. Le ricette salvate mantengono il limite scelto.",
    "corr.details.note.control": "Gli intervalli sono puntuali, non simultanei, anche quando i valori p sono corretti. Una risposta costante o troppo corta resta in tabella e non elimina le altre.",
    "corr.details.note.independent": "I gruppi devono essere indipendenti sul piano sperimentale; Trama non lo verifica. L’intervallo del confronto è una differenza di z di Fisher, non un intervallo per la differenza dei coefficienti. Il grafico mostra ogni coefficiente sulla scala da −1 a 1.",
    "corr.details.error.storage": "Il limite di memoria per il calcolo esatto è superato. Scegli Automatico o un’analisi più piccola.",
    "corr.details.error.family": "Il limite di lavoro della famiglia esatta è superato. Scegli Automatico o un’analisi più piccola.",
    "corr.details.error.choice": "Scegli un valore valido per {field}.",
    "corr.details.error.level": "Il livello di confidenza (%) deve essere un numero finito strettamente compreso tra 0 e 100.",
    "corr.details.error.column": "Scegli una colonna per {field}.",
    "corr.details.error.missing_column": 'La colonna "{name}" non è nella tabella.',
    "corr.details.error.text": 'La colonna "{name}" contiene testo o valori infiniti.',
    "corr.details.error.complex": 'La colonna "{name}" contiene dati complessi.',
    "corr.details.error.precision": 'La colonna "{name}" contiene interi fuori dalla precisione supportata.',
    "corr.details.error.distinct": "Seleziona colonne diverse per X e Y.",
    "corr.details.error.pairs": "Servono almeno tre coppie complete; ne risultano {n}.",
    "corr.details.error.constant_x": "X non varia nelle coppie complete.",
    "corr.details.error.constant_y": "Y non varia nelle coppie complete.",
    "corr.details.error.exact": "I valori p esatti di Spearman accettano al massimo {limit} coppie complete; ne risultano {n}.",
    "corr.details.error.variables": "Scegli da 1 a 24 colonne di risposta distinte, tutte diverse da X.",
    "corr.details.error.none": "Nessuna risposta selezionata ha almeno tre coppie complete e variazione in entrambe le variabili.",
    "corr.details.error.flag": "{field} deve essere sì o no.",
    "corr.details.error.group_role": "Scegli una colonna di gruppo che non sia X né Y.",
    "corr.details.error.groups": "Servono esattamente due gruppi non mancanti; ne risultano {n}.",
    "corr.details.error.group_pairs": "Il gruppo {name} richiede almeno quattro coppie complete; ne risultano {n}.",
    "corr.details.error.group_constant": "Il gruppo {name} non ha variazione in X o in Y.",
}
_CORR_EN.update({
    "corr.details.error.storage": "The exact dense storage budget is exceeded. Choose Automatic or a smaller analysis.",
    "corr.details.error.work": "The exact family work budget is exceeded. Choose Automatic or a smaller analysis.",
    "corr.details.error.extended_n": "n = {n} exceeds the exact budget of 17 pairs. Choose Automatic or a smaller analysis.",
})
_CORR_IT.update({
    "corr.details.error.storage": "Le risorse di memoria previste per il calcolo esatto sono insufficienti. Scegli Automatico o riduci l’analisi.",
    "corr.details.error.work": "Il limite di lavoro per i confronti esatti è superato. Scegli Automatico o riduci l’analisi.",
    "corr.details.error.extended_n": "Le {n} coppie superano il limite di 17 per il calcolo esatto. Scegli Automatico o riduci l’analisi.",
})
_EN.update(_CORR_EN)
_IT.update(_CORR_IT)

# Repeated-measures correlation (0.93). Recipes keep the English field names and choices; engine messages are
# translated by pattern, so every placeholder name is unique within its message.
_RMCORR_EN = {
    "rmcorr.field.subject": "Subject", "rmcorr.field.x": "X", "rmcorr.field.y": "Y",
    "rmcorr.field.interval": "Confidence interval", "rmcorr.field.level": "Confidence level (%)",
    "rmcorr.field.replicates": "Bootstrap replicates", "rmcorr.field.seed": "Seed",
    "rmcorr.field.graph": "Show graph",
    "rmcorr.choice.none": "None", "rmcorr.choice.bootstrap": "Subject bootstrap",
    "rmcorr.note.model": "Long data: one row per measurement, with the subject in its own column. The coefficient "
                         "measures the association within subjects: every subject keeps its own intercept and all "
                         "subjects share one slope (common-slope assumption). It is not Pearson's r of the pooled "
                         "rows or of the subject means, which mix the differences between subjects into the "
                         "coefficient. A subject with a single complete pair stays in the sheets but not in the fit.",
    "rmcorr.note.bootstrap": "Subject bootstrap resamples whole subjects with their pairs. The percentile interval "
                             "is approximate; the level and seed are saved with the results. 100 to 10,000 "
                             "replicates, at most 2,000,000 subjects × replicates. A style change never repeats "
                             "the resampling.",
    "rmcorr.error.column": "Choose a column for {field}.",
    "rmcorr.error.missing_column": 'Column "{name}" is not in the table.',
    "rmcorr.error.distinct": "Choose three different columns for Subject, X and Y.",
    "rmcorr.error.choice": "Choose a valid {field}.",
    "rmcorr.error.flag": "{field} must be on or off.",
    "rmcorr.error.whole": "{field} must be a whole number from {low} to {high}.",
    "rmcorr.error.level": "{field} must be a finite number strictly between 0 and 100.",
    "rmcorr.error.numbers": 'Column "{name}" must contain numbers.',
    "rmcorr.error.value": 'Column "{name}" has a value that is not a finite number in row {row}.',
    "rmcorr.error.range": 'Column "{name}" has a value outside −1e100 to 1e100 in row {row}.',
    "rmcorr.error.precision_integer": 'Column "{name}" contains integers outside the supported precision.',
    "rmcorr.error.subject": "Row {row} has an X or Y value but no subject.",
    "rmcorr.error.pairs_limit": "At most {limit} complete pairs are supported; {count} were found.",
    "rmcorr.error.subjects_limit": "At most {limit} subjects with two or more complete pairs are supported; "
                                   "{count} were found.",
    "rmcorr.error.subjects": "At least two subjects with two or more complete pairs are required; {count} were found.",
    "rmcorr.error.df": "The fit needs N − S − 1 > 0; N = {pairs} and S = {subjects}.",
    "rmcorr.error.constant": 'Column "{name}" does not vary within any subject with two or more complete pairs.',
    "rmcorr.error.precision": 'Column "{name}" varies within subjects by less than the precision of its values. '
                              "Subtract a constant or change the unit.",
    "rmcorr.error.budget": "Subjects × replicates is {work}; the limit is {limit}. Use fewer replicates.",
    # Typed-entry checks of the shared dialog, before the engine reads the recipe.
    "rmcorr.error.dialog_whole": "{field} must be a whole number.",
    "rmcorr.error.dialog_number": "{field} must be a number.",
    "rmcorr.error.dialog_finite": "{field} must be finite.",
}
_RMCORR_IT = {
    "rmcorr.field.subject": "Soggetto", "rmcorr.field.x": "X", "rmcorr.field.y": "Y",
    "rmcorr.field.interval": "Intervallo di confidenza", "rmcorr.field.level": "Livello di confidenza (%)",
    "rmcorr.field.replicates": "Repliche bootstrap", "rmcorr.field.seed": "Seme casuale",
    "rmcorr.field.graph": "Mostra grafico",
    "rmcorr.choice.none": "Nessuno", "rmcorr.choice.bootstrap": "Bootstrap per soggetti",
    "rmcorr.note.model": "Dati in formato lungo: una riga per misura, con il soggetto in una colonna propria. Il "
                         "coefficiente misura l’associazione entro i soggetti: ogni soggetto mantiene la propria "
                         "intercetta e tutti condividono la stessa pendenza (assunzione di pendenza comune). Non è la "
                         "r di Pearson sulle righe aggregate né sulle medie dei soggetti, che mescolano nel "
                         "coefficiente le differenze tra soggetti. Un soggetto con una sola coppia completa resta nei "
                         "fogli ma non entra nell’adattamento.",
    "rmcorr.note.bootstrap": "Il bootstrap per soggetti ricampiona soggetti interi con le loro coppie. L’intervallo "
                             "percentile è approssimato; livello e seme sono salvati con i risultati. Da 100 a 10.000 "
                             "repliche, al massimo 2.000.000 di soggetti × repliche. Un cambio di stile non ripete "
                             "il ricampionamento.",
    "rmcorr.error.column": "Scegli una colonna per {field}.",
    "rmcorr.error.missing_column": 'La colonna "{name}" non è nella tabella.',
    "rmcorr.error.distinct": "Scegli tre colonne diverse per Soggetto, X e Y.",
    "rmcorr.error.choice": "Scegli un valore valido per {field}.",
    "rmcorr.error.flag": "{field} deve essere attivo o disattivo.",
    "rmcorr.error.whole": "{field} deve essere un numero intero da {low} a {high}.",
    "rmcorr.error.level": "{field} deve essere un numero finito strettamente compreso tra 0 e 100.",
    "rmcorr.error.numbers": 'La colonna "{name}" deve contenere numeri.',
    "rmcorr.error.value": 'La colonna "{name}" ha un valore che non è un numero finito alla riga {row}.',
    "rmcorr.error.range": 'La colonna "{name}" ha un valore fuori da −1e100…1e100 alla riga {row}.',
    "rmcorr.error.precision_integer": 'La colonna "{name}" contiene interi fuori dalla precisione supportata.',
    "rmcorr.error.subject": "La riga {row} ha un valore di X o Y ma nessun soggetto.",
    "rmcorr.error.pairs_limit": "Sono supportate al massimo {limit} coppie complete; ne risultano {count}.",
    "rmcorr.error.subjects_limit": "Sono supportati al massimo {limit} soggetti con due o più coppie complete; ne "
                                   "risultano {count}.",
    "rmcorr.error.subjects": "Servono almeno due soggetti con due o più coppie complete; ne risultano {count}.",
    "rmcorr.error.df": "L’adattamento richiede N − S − 1 > 0; N = {pairs} e S = {subjects}.",
    "rmcorr.error.constant": 'La colonna "{name}" non varia all’interno di nessun soggetto con due o più coppie '
                             "complete.",
    "rmcorr.error.precision": 'La colonna "{name}" varia all’interno dei soggetti meno della precisione dei suoi '
                              "valori. Sottrai una costante o cambia unità di misura.",
    "rmcorr.error.budget": "Soggetti × repliche vale {work}; il limite è {limit}. Usa meno repliche.",
    "rmcorr.error.dialog_whole": "{field} deve essere un numero intero.",
    "rmcorr.error.dialog_number": "{field} deve essere un numero.",
    "rmcorr.error.dialog_finite": "{field} deve essere un numero finito.",
}
_EN.update(_RMCORR_EN)
_IT.update(_RMCORR_IT)

_EN["normality.lognormal.note"] = "Lognormal tests require positive observations and test their logarithms. Relative weights compare only the normal and lognormal fits; they are not p values or probabilities that a model is true."
_IT["normality.lognormal.note"] = "I test lognormali richiedono osservazioni positive e ne analizzano i logaritmi. I pesi relativi confrontano solo i due modelli; non sono valori p né probabilità che un modello sia vero."

# Curve pipeline (0.93): the dialog notes and the engine messages; the captions are in the interface catalog.
from .curve_pipeline_text import EN as _CURVE_PIPELINE_EN, IT as _CURVE_PIPELINE_IT
_EN.update(_CURVE_PIPELINE_EN)
_IT.update(_CURVE_PIPELINE_IT)

# Lognormal one-way ANOVA. Recipes keep the English field names and choice values.
_EN.update({
    "anova.lognormal.field.distribution": "Distribution",
    "anova.lognormal.field.direction": "Ratio direction",
    "anova.lognormal.choice.normal": "Normal",
    "anova.lognormal.choice.lognormal": "Lognormal",
    "anova.lognormal.choice.first_second": "First / Second",
    "anova.lognormal.choice.second_first": "Second / First",
    "anova.lognormal.note": "Lognormal fits one common offset to the natural logarithms of the observations that are actually used. "
                            "Geometric means and ratios are on the original scale. A linear trend is not available for Lognormal.",
    "anova.lognormal.error.distribution": "Choose Normal or Lognormal.",
    "anova.lognormal.error.repeated": "Repeated measures ANOVA does not support a lognormal distribution.",
    "anova.lognormal.error.posthoc": "Choose a post-hoc test offered for one-way ANOVA.",
    "anova.lognormal.error.direction": "Choose First / Second or Second / First.",
    "anova.lognormal.error.trend": "A lognormal linear trend is not available. Turn Linear trend off or choose Normal.",
    "anova.lognormal.error.positive": "Used observations in {response} must be finite and strictly positive.",
    "anova.lognormal.error.level": "Confidence level (%) must be finite and strictly between 0 and 100.",
})
_IT.update({
    "anova.lognormal.field.distribution": "Distribuzione",
    "anova.lognormal.field.direction": "Direzione del rapporto",
    "anova.lognormal.choice.normal": "Normale",
    "anova.lognormal.choice.lognormal": "Lognormale",
    "anova.lognormal.choice.first_second": "Primo / Secondo",
    "anova.lognormal.choice.second_first": "Secondo / Primo",
    "anova.lognormal.note": "Lognormale applica un unico offset ai logaritmi naturali delle osservazioni effettivamente usate. "
                            "Medie geometriche e rapporti restano sulla scala originale. Il trend lineare non è disponibile per Lognormale.",
    "anova.lognormal.error.distribution": "Scegli Normale o Lognormale.",
    "anova.lognormal.error.repeated": "L’ANOVA per misure ripetute non supporta una distribuzione lognormale.",
    "anova.lognormal.error.posthoc": "Scegli un test post-hoc previsto per l’ANOVA a una via.",
    "anova.lognormal.error.direction": "Scegli Primo / Secondo o Secondo / Primo.",
    "anova.lognormal.error.trend": "Il trend lineare lognormale non è disponibile. Disattiva Trend lineare oppure scegli Normale.",
    "anova.lognormal.error.positive": "Le osservazioni usate in {response} devono essere finite e strettamente positive.",
    "anova.lognormal.error.level": "Il livello di confidenza (%) deve essere un numero finito strettamente compreso tra 0 e 100.",
})

# Variance-ratio messages stay English in the engine. translate_message applies the active language.
_EN.update({
    "variance.ratio.method": "Compare two variances",
    "variance.ratio.field.first": "First",
    "variance.ratio.field.second": "Second",
    "variance.ratio.field.level": "Confidence level (%)",
    "variance.ratio.field.distribution": "Distribution",
    "variance.ratio.field.graph": "Graph",
    "variance.ratio.field.show": "Show variance comparison",
    "variance.ratio.choice.normal": "Normal",
    "variance.ratio.choice.lognormal": "Lognormal",
    "variance.ratio.choice.none": "None",
    "variance.ratio.choice.variance": "Variance ratio",
    "variance.ratio.choice.sd": "SD ratio",
    "variance.ratio.note": "The variance comparison does not choose Student's t test or Welch's t test. The means stay those of the test you selected.",
    "variance.ratio.axis.variance": "Variance ratio (First / Second), logarithmic axis",
    "variance.ratio.axis.sd": "SD ratio (First / Second), logarithmic axis",
    "variance.ratio.figure.title": "{method} · {distribution} · {first} / {second} · {level}% CI",
    "variance.ratio.reference": "Reference = 1",
    "variance.ratio.estimate": "{estimate} ({level}% CI {lower} to {upper})",
    "variance.ratio.error.level": "Confidence level (%) must be a finite number greater than 0 and less than 100.",
    "variance.ratio.error.distribution": "Choose Normal or Lognormal.",
    "variance.ratio.error.graph": "Choose None, Variance ratio, or SD ratio.",
    "variance.ratio.error.column": "Choose a column.",
    "variance.ratio.error.different": "Choose different columns for First and Second.",
    "variance.ratio.error.missing": 'Column "{column}" is not in the worksheet.',
    "variance.ratio.error.unique": "Worksheet column names must be unique.",
    "variance.ratio.error.short_column": 'Column "{column}" needs at least two finite observations.',
    "variance.ratio.error.bad_column": 'Column "{column}" contains non-numeric or infinite data.',
    "variance.ratio.error.positive_column": 'Column "{column}" must contain strictly positive values for a lognormal comparison.',
    "variance.ratio.error.flat_column": 'Column "{column}" has zero variance.',
    "variance.ratio.error.short_first": "The first sample needs at least two finite observations.",
    "variance.ratio.error.short_second": "The second sample needs at least two finite observations.",
    "variance.ratio.error.bad_first": "The first sample contains non-numeric or infinite data.",
    "variance.ratio.error.bad_second": "The second sample contains non-numeric or infinite data.",
    "variance.ratio.error.positive_first": "The first sample must contain strictly positive values for a lognormal comparison.",
    "variance.ratio.error.positive_second": "The second sample must contain strictly positive values for a lognormal comparison.",
    "variance.ratio.error.flat_first": "The first sample has zero variance.",
    "variance.ratio.error.flat_second": "The second sample has zero variance.",
    "variance.ratio.error.ratio": "The variance ratio is outside the range floating-point numbers can represent.",
    "variance.ratio.error.interval": "The confidence interval is outside the range floating-point numbers can represent.",
    "variance.ratio.error.flag": "Choose yes or no.",
})
_IT.update({
    "variance.ratio.method": "Confronta due varianze",
    "variance.ratio.field.first": "Prima variabile",
    "variance.ratio.field.second": "Seconda variabile",
    "variance.ratio.field.level": "Livello di confidenza (%)",
    "variance.ratio.field.distribution": "Distribuzione",
    "variance.ratio.field.graph": "Grafico",
    "variance.ratio.field.show": "Mostra il confronto delle varianze",
    "variance.ratio.choice.normal": "Normale",
    "variance.ratio.choice.lognormal": "Lognormale",
    "variance.ratio.choice.none": "Nessuno",
    "variance.ratio.choice.variance": "Rapporto tra le varianze",
    "variance.ratio.choice.sd": "Rapporto tra le DS",
    "variance.ratio.note": "Il confronto delle varianze non sceglie il test t di Student o di Welch. Le medie restano quelle del test scelto.",
    "variance.ratio.axis.variance": "Rapporto tra le varianze (Prima / Seconda), asse logaritmico",
    "variance.ratio.axis.sd": "Rapporto tra le DS (Prima / Seconda), asse logaritmico",
    "variance.ratio.figure.title": "{method} · {distribution} · {first} / {second} · IC {level}%",
    "variance.ratio.reference": "Riferimento = 1",
    "variance.ratio.estimate": "{estimate} (IC {level}% da {lower} a {upper})",
    "variance.ratio.error.level": "Il livello di confidenza (%) deve essere un numero finito maggiore di 0 e minore di 100.",
    "variance.ratio.error.distribution": "Scegli Normale o Lognormale.",
    "variance.ratio.error.graph": "Scegli Nessuno, Rapporto tra le varianze oppure Rapporto tra le DS.",
    "variance.ratio.error.column": "Scegli una colonna.",
    "variance.ratio.error.different": "Scegli colonne diverse per Prima e Seconda.",
    "variance.ratio.error.missing": 'La colonna "{column}" non è nel foglio.',
    "variance.ratio.error.unique": "I nomi delle colonne del foglio devono essere univoci.",
    "variance.ratio.error.short_column": 'La colonna "{column}" richiede almeno due osservazioni finite.',
    "variance.ratio.error.bad_column": 'La colonna "{column}" contiene dati non numerici o infiniti.',
    "variance.ratio.error.positive_column": 'La colonna "{column}" deve contenere valori strettamente positivi per un confronto lognormale.',
    "variance.ratio.error.flat_column": 'La colonna "{column}" ha varianza zero.',
    "variance.ratio.error.short_first": "Il primo campione richiede almeno due osservazioni finite.",
    "variance.ratio.error.short_second": "Il secondo campione richiede almeno due osservazioni finite.",
    "variance.ratio.error.bad_first": "Il primo campione contiene dati non numerici o infiniti.",
    "variance.ratio.error.bad_second": "Il secondo campione contiene dati non numerici o infiniti.",
    "variance.ratio.error.positive_first": "Il primo campione deve contenere valori strettamente positivi per un confronto lognormale.",
    "variance.ratio.error.positive_second": "Il secondo campione deve contenere valori strettamente positivi per un confronto lognormale.",
    "variance.ratio.error.flat_first": "Il primo campione ha varianza zero.",
    "variance.ratio.error.flat_second": "Il secondo campione ha varianza zero.",
    "variance.ratio.error.ratio": "Il rapporto tra le varianze è fuori dall'intervallo rappresentabile con i numeri in virgola mobile.",
    "variance.ratio.error.interval": "L'intervallo di confidenza è fuori dall'intervallo rappresentabile con i numeri in virgola mobile.",
    "variance.ratio.error.flag": "Scegli sì o no.",
})

# Competing risks: captions, choices, hints and validation messages. The "cr.error." entries are the exact
# English messages of the engine and the workbench with placeholders (see translate_message); field names inside
# them are converted to the captions below, and worksheet text is copied literally. Recipes keep the English keys.
_EN.update({
    "cr.tab.data": "Data", "cr.tab.estimates": "Estimates", "cr.tab.graph": "Graph",
    "cr.field.time": "Time", "cr.field.status": "Status", "cr.field.group": "Group",
    "cr.field.censor": "Censor code", "cr.field.events": "Event codes", "cr.field.times": "Times",
    "cr.field.level": "Confidence level (%)", "cr.field.gray": "Gray tests", "cr.field.graph": "Graph",
    "cr.field.graph_cause": "Graph cause", "cr.field.display": "Display", "cr.field.bands": "Show confidence bands",
    "cr.choice.off": "Off", "cr.choice.omnibus": "Omnibus", "cr.choice.pairwise": "Omnibus and pairwise",
    "cr.choice.selected": "Selected cause", "cr.choice.all": "All causes", "cr.choice.fraction": "Fraction",
    "cr.choice.percent": "Percent", "cr.choice.first_cause": "First cause",
    "cr.hint.codes": "One code per line, in the order of the tables. A code is read exactly as typed, spaces "
                     "included; the censor code and the event codes must all differ.",
    "cr.hint.times": "Optional. One time per line: the estimates are also reported at these times. Blank lines "
                     "are ignored.",
    "cr.error.choose": "Choose a column for {role}.",
    "cr.error.exists": 'Choose an existing column for {role}: "{name}" is not in the worksheet.',
    "cr.error.unique": "Worksheet column names must be unique.",
    "cr.error.code_text": '{field}: a code is written as text, such as "1".',
    "cr.error.code_empty": "{field}: a code cannot be empty.",
    "cr.error.code_whole": "{field}: {text} must be a whole number for a numeric status column.",
    "cr.error.code_range": "{field}: {text} is outside the 64-bit integer range.",
    "cr.error.status_type": 'Column "{name}" must hold whole-number codes or text, not booleans or complex numbers.',
    "cr.error.status_value": 'Column "{name}" must hold whole-number codes or text; {value} is not allowed.',
    "cr.error.status_mixed": 'Column "{name}" mixes numbers and text. Use one kind of status code.',
    "cr.error.rows": "Competing risks reads up to {limit} rows; this worksheet has {count}.",
    "cr.error.different": "Choose different columns for {first} and {role}.",
    "cr.error.events_count": "{field}: enter 1 to {limit} codes.",
    "cr.error.censor_missing": "{field}: enter a code.",
    "cr.error.no_complete": "No complete rows: every row misses the time, the status or the group.",
    "cr.error.time_numeric": 'Column "{name}" must be numeric.',
    "cr.error.time_precision": 'Column "{name}" contains integers outside the supported precision.',
    "cr.error.time_value": "Source row {row}: time {value} must be a finite number of 0 or more.",
    "cr.error.censor_same": "Censor code and event code {text} are the same status. Use different codes.",
    "cr.error.event_repeat": "{field}: {text} repeats an earlier code (the same status written twice).",
    "cr.error.status_not_allowed": "Status {value} is not allowed.",
    "cr.error.status_unknown": "Source row {row}: status {value} is neither the censor code nor one of the event "
                               "codes.",
    "cr.error.group_distinct": "Group names must stay distinct when written as text.",
    "cr.error.groups": "Competing risks compares up to {limit} groups; column {name} has {count}.",
    "cr.error.curve_rows": "The curve sheet would have {rows} rows (groups × distinct times × causes); the limit is "
                           "{limit}. Round the times or use fewer causes or groups.",
    "cr.error.gray_pairwise": "Pairwise Gray tests need {work} units of work; the limit is {limit}. Use Omnibus only.",
    "cr.error.gray_groups": "The Gray test needs {work} units of work (groups² × distinct times × causes); the "
                            "limit is {limit}. Compare fewer groups.",
    "cr.error.gray_causes": "The Gray test needs {work} units of work (groups² × distinct times × causes); the "
                            "limit is {limit}. Declare fewer causes.",
    "cr.error.gray_times": "The Gray test needs {work} units of work (groups² × distinct times × causes); the "
                           "limit is {limit}. Round the times so that fewer distinct values remain.",
    "cr.error.bands": "{field} must be on or off.",
    "cr.error.level": "{field} must be a number greater than 0 and less than 100.",
    "cr.error.choice": "{field}: choose one of the listed options.",
    "cr.error.times_list": "{field}: enter a list of times.",
    "cr.error.times_many": "{field}: enter at most {limit} times; {count} were given.",
    "cr.error.times_value": "{field}: value {position} ({shown}) must be a finite number of 0 or more.",
    "cr.error.cause": "{field}: {cause} is not one of the event codes.",
})
_IT.update({
    "cr.tab.data": "Dati", "cr.tab.estimates": "Stime", "cr.tab.graph": "Grafico",
    "cr.field.time": "Tempo", "cr.field.status": "Stato", "cr.field.group": "Gruppo",
    "cr.field.censor": "Codice di censura", "cr.field.events": "Codici dell’evento", "cr.field.times": "Tempi richiesti",
    "cr.field.level": "Livello di confidenza (%)", "cr.field.gray": "Test di Gray", "cr.field.graph": "Grafico",
    "cr.field.graph_cause": "Causa nel grafico", "cr.field.display": "Visualizzazione",
    "cr.field.bands": "Mostra le bande di confidenza",
    "cr.choice.off": "Disattivati", "cr.choice.omnibus": "Globale (omnibus)", "cr.choice.pairwise": "Globale e a coppie",
    "cr.choice.selected": "Causa scelta", "cr.choice.all": "Tutte le cause", "cr.choice.fraction": "Frazione",
    "cr.choice.percent": "Percentuale", "cr.choice.first_cause": "Prima causa",
    "cr.hint.codes": "Un codice per riga, nell’ordine delle tabelle. Un codice si legge esattamente come scritto, "
                     "spazi compresi; il codice di censura e i codici dell’evento devono essere tutti diversi.",
    "cr.hint.times": "Facoltativo. Un tempo per riga: le stime sono riportate anche a questi tempi. Le righe vuote "
                     "sono ignorate.",
    "cr.error.choose": "Scegli una colonna per {role}.",
    "cr.error.exists": 'Scegli una colonna esistente per {role}: "{name}" non è nel foglio.',
    "cr.error.unique": "I nomi delle colonne del foglio devono essere univoci.",
    "cr.error.code_text": '{field}: un codice si scrive come testo, per esempio "1".',
    "cr.error.code_empty": "{field}: un codice non può essere vuoto.",
    "cr.error.code_whole": "{field}: {text} deve essere un numero intero per una colonna di stato numerica.",
    "cr.error.code_range": "{field}: {text} è fuori dall’intervallo degli interi a 64 bit.",
    "cr.error.status_type": 'La colonna "{name}" deve contenere codici interi o testo, non valori booleani o '
                            "complessi.",
    "cr.error.status_value": 'La colonna "{name}" deve contenere codici interi o testo; {value} non è ammesso.',
    "cr.error.status_mixed": 'La colonna "{name}" mescola numeri e testo. Usa un solo tipo di codice di stato.',
    "cr.error.rows": "Rischi competitivi legge fino a {limit} righe; questo foglio ne ha {count}.",
    "cr.error.different": "Scegli colonne diverse per {first} e {role}.",
    "cr.error.events_count": "{field}: inserisci da 1 a {limit} codici.",
    "cr.error.censor_missing": "{field}: inserisci un codice.",
    "cr.error.no_complete": "Nessuna riga completa: in ogni riga mancano il tempo, lo stato o il gruppo.",
    "cr.error.time_numeric": 'La colonna "{name}" deve essere numerica.',
    "cr.error.time_precision": 'La colonna "{name}" contiene interi oltre la precisione supportata.',
    "cr.error.time_value": "Riga origine {row}: il tempo {value} deve essere un numero finito pari ad almeno 0.",
    "cr.error.censor_same": "Il codice di censura e il codice dell’evento {text} indicano lo stesso stato. "
                            "Usa codici diversi.",
    "cr.error.event_repeat": "{field}: {text} ripete un codice precedente (lo stesso stato scritto due volte).",
    "cr.error.status_not_allowed": "Lo stato {value} non è ammesso.",
    "cr.error.status_unknown": "Riga origine {row}: lo stato {value} non è né il codice di censura né uno dei "
                               "codici dell’evento.",
    "cr.error.group_distinct": "I nomi dei gruppi devono restare distinti quando sono scritti come testo.",
    "cr.error.groups": "Rischi competitivi confronta fino a {limit} gruppi; la colonna {name} ne ha {count}.",
    "cr.error.curve_rows": "Il foglio delle curve avrebbe {rows} righe (gruppi × tempi distinti × cause); il "
                           "limite è {limit}. Arrotonda i tempi o usa meno cause o gruppi.",
    "cr.error.gray_pairwise": "I test di Gray a coppie richiedono {work} unità di lavoro; il limite è {limit}. "
                              "Usa solo il test globale.",
    "cr.error.gray_groups": "Il test di Gray richiede {work} unità di lavoro (gruppi² × tempi distinti × cause); "
                            "il limite è {limit}. Confronta meno gruppi.",
    "cr.error.gray_causes": "Il test di Gray richiede {work} unità di lavoro (gruppi² × tempi distinti × cause); "
                            "il limite è {limit}. Dichiara meno cause.",
    "cr.error.gray_times": "Il test di Gray richiede {work} unità di lavoro (gruppi² × tempi distinti × cause); "
                           "il limite è {limit}. Arrotonda i tempi in modo che restino meno valori distinti.",
    "cr.error.bands": "{field} deve essere attivo o disattivo.",
    "cr.error.level": "{field} deve essere un numero maggiore di 0 e minore di 100.",
    "cr.error.choice": "{field}: scegli una delle opzioni elencate.",
    "cr.error.times_list": "{field}: inserisci un elenco di tempi.",
    "cr.error.times_many": "{field}: inserisci al massimo {limit} tempi; ne hai dati {count}.",
    "cr.error.times_value": "{field}: il valore {position} ({shown}) deve essere un numero finito pari ad "
                            "almeno 0.",
    "cr.error.cause": "{field}: {cause} non è uno dei codici dell’evento.",
})

# Cox regression, Exact (conditional) ties. Engine messages keep their English text and are translated by pattern
# under "cox.exact.error.", with the field names as placeholders.
_EN.update({
    "cox.exact.choice": "Exact (conditional)",
    "cox.exact.hint": "Exact (conditional) gives the coefficient and model sheets only, for up to 2000 complete rows "
                      "and 8 design columns. Predicted survival, Cox diagnostics, Schoenfeld residuals, the "
                      "proportional hazards test and graphs need Efron or Breslow.",
    "cox.exact.unavailable": "Not available with Exact (conditional) ties. Choose Efron or Breslow, or turn this "
                             "off. Profiles already set are kept.",
    "cox.exact.cancelled.new": "Cox regression cancelled. No analysis was added.",
    "cox.exact.cancelled.kept": "Cox regression cancelled. The last completed results are kept.",
    "cox.exact.cancelled.again": "Cox regression cancelled. Open the analysis to calculate again.",
    "cox.exact.cancelled.recalculation": "Cox regression recalculation cancelled. The previous results are kept; "
                                         "recalculate before exporting them.",
    "cox.exact.error.cancelled": "The exact Cox recalculation was cancelled.",
    "cox.exact.error.output": "Exact (conditional) ties give the coefficient and model sheets only. Turn off {field} "
                              "or choose Efron or Breslow.",
    "cox.exact.error.graph": "Exact (conditional) ties draw no graph. Set {field} to Automatic or choose Efron or "
                             "Breslow.",
    "cox.exact.error.rows": "Exact (conditional) ties accept up to {limit} complete rows; this analysis has {rows}. "
                            "Choose Efron or Breslow, or reduce the data.",
    "cox.exact.error.columns": "Exact (conditional) ties accept up to {limit} design columns after coding; this "
                               "model has {columns}. Choose Efron or Breslow, or remove predictors.",
    "cox.exact.error.units": "Exact (conditional) ties accept a work budget of {limit} units per evaluation; this "
                             "analysis needs {units}. Choose Efron or Breslow, or reduce the data.",
    "cox.exact.error.maximum": "The exact conditional likelihood has no finite maximum for these data: a predictor "
                               "separates the events from the rest of their risk sets. Remove or recode a predictor.",
    "cox.exact.error.singular": "The model cannot be estimated: the information matrix is singular. A predictor may "
                                "be constant within the risk sets of the tied events, or predictors may be "
                                "collinear. Remove or recode a predictor.",
    "cox.exact.error.score": "The exact fit did not reach a small score. Check for extreme or nearly collinear "
                             "predictors.",
    "cox.exact.error.improve": "The exact fit did not converge: the likelihood cannot be improved. Check for extreme "
                               "or nearly collinear predictors.",
    "cox.exact.error.iterations": "The exact fit did not converge in {limit} iterations. Check for extreme or nearly "
                                  "collinear predictors.",
    "cox.exact.error.negative": 'Cox regression needs nonnegative times; row {row} of "{column}" is {value}.',
    "cox.exact.error.events": "The exact fit needs at least two events among the complete rows; {events} found. "
                              "Check the event and censor values.",
    "cox.exact.error.different": "Choose different columns for Time and Event.",
    "cox.exact.error.event_predictor": "The Event column cannot also be a predictor.",
    "cox.exact.error.rank": "The model is rank deficient. Remove redundant predictors.",
    "cox.exact.error.levels": 'Categorical predictor "{name}" must have 2 to 100 levels.',
    "cox.exact.error.roles": "Choose predictors and identify any categorical predictors from that list.",
    "cox.exact.error.duplicate": 'Duplicate model term "{name}". Rename the source column.',
    "cox.exact.error.parameters": "Model has too many parameters for these data.",
    "cox.exact.error.distinct": "Select distinct columns for the analysis.",
    "cox.exact.error.complex": 'Column "{name}" contains complex data.',
    "cox.exact.error.numeric": 'Column "{name}" contains non-numeric or infinite data.',
    "cox.exact.error.estimates": "Could not estimate all model coefficients reliably.",
    "cox.exact.error.range": "Exponentiated estimates are outside the supported range.",
    "cox.exact.error.column": "Choose an existing column for Event.",
    "cox.exact.error.enter": "Enter a value for {field}.",
    "cox.exact.error.number": '{field} must be a number because column "{column}" is numeric.',
    "cox.exact.error.same": "Event and censor values must be different.",
    "cox.exact.error.unknown": 'Column "{column}" contains {value} at row {row}, which is neither the event value '
                               "nor the censor value. Values present: {shown}.",
    "cox.exact.error.absent": 'No row of "{column}" equals the event value {value}. Values present: {shown}.',
})
_IT.update({
    "cox.exact.choice": "Esatto (condizionale)",
    "cox.exact.hint": "Esatto (condizionale) produce solo i fogli dei coefficienti e del modello, fino a 2000 righe "
                      "complete e 8 colonne nel disegno. Stima della sopravvivenza, diagnostica di Cox, residui di "
                      "Schoenfeld, test dei rischi proporzionali e grafici richiedono Efron o Breslow.",
    "cox.exact.unavailable": "Non disponibile con i pari merito esatti (condizionali). Scegli Efron o Breslow, "
                             "oppure disattiva questa opzione. I profili già impostati restano.",
    "cox.exact.cancelled.new": "Regressione di Cox annullata. Nessuna analisi aggiunta.",
    "cox.exact.cancelled.kept": "Regressione di Cox annullata. Restano gli ultimi risultati completati.",
    "cox.exact.cancelled.again": "Regressione di Cox annullata. Apri l’analisi per calcolare di nuovo.",
    "cox.exact.cancelled.recalculation": "Ricalcolo della regressione di Cox annullato. Restano i risultati "
                                         "precedenti: ricalcola prima di esportarli.",
    "cox.exact.error.cancelled": "Il ricalcolo esatto di Cox è stato annullato.",
    "cox.exact.error.output": "I pari merito esatti (condizionali) producono solo i fogli dei coefficienti e del "
                              "modello. Disattiva {field} oppure scegli Efron o Breslow.",
    "cox.exact.error.graph": "I pari merito esatti (condizionali) non producono grafici. Imposta {field} su "
                             "Automatico oppure scegli Efron o Breslow.",
    "cox.exact.error.rows": "I pari merito esatti (condizionali) accettano fino a {limit} righe complete; questa "
                            "analisi ne ha {rows}. Scegli Efron o Breslow, oppure riduci i dati.",
    "cox.exact.error.columns": "I pari merito esatti (condizionali) accettano fino a {limit} colonne nel disegno "
                               "dopo la codifica; questo modello ne ha {columns}. Scegli Efron o Breslow, oppure "
                               "togli dei predittori.",
    "cox.exact.error.units": "I pari merito esatti (condizionali) accettano un costo di calcolo di {limit} unità "
                             "per valutazione; questa analisi ne richiede {units}. Scegli Efron o Breslow, oppure "
                             "riduci i dati.",
    "cox.exact.error.maximum": "La verosimiglianza condizionale esatta non ha un massimo finito per questi dati: un "
                               "predittore separa gli eventi dal resto dei rispettivi insiemi a rischio. Togli o "
                               "ricodifica un predittore.",
    "cox.exact.error.singular": "Il modello non è stimabile: la matrice di informazione è singolare. Un predittore "
                                "può essere costante negli insiemi a rischio degli eventi con pari tempo, oppure i "
                                "predittori sono collineari. Togli o ricodifica un predittore.",
    "cox.exact.error.score": "Il fit esatto non ha raggiunto uno score abbastanza piccolo. Controlla predittori "
                             "estremi o quasi collineari.",
    "cox.exact.error.improve": "Il fit esatto non è arrivato a convergenza: la verosimiglianza non migliora più. "
                               "Controlla predittori estremi o quasi collineari.",
    "cox.exact.error.iterations": "Il fit esatto non è arrivato a convergenza in {limit} iterazioni. Controlla "
                                  "predittori estremi o quasi collineari.",
    "cox.exact.error.negative": 'La regressione di Cox richiede tempi non negativi: la riga {row} di "{column}" '
                                "vale {value}.",
    "cox.exact.error.events": "Il fit esatto richiede almeno due eventi tra le righe complete; ne risultano "
                              "{events}. Controlla i valori di evento e di censura.",
    "cox.exact.error.different": "Scegli colonne diverse per Tempo ed Evento.",
    "cox.exact.error.event_predictor": "La colonna dell’evento non può essere anche un predittore.",
    "cox.exact.error.rank": "Il modello ha rango incompleto. Togli i predittori ridondanti.",
    "cox.exact.error.levels": 'Il predittore categorico "{name}" deve avere da 2 a 100 livelli.',
    "cox.exact.error.roles": "Scegli i predittori e indica quali sono categorici tra quelli scelti.",
    "cox.exact.error.duplicate": 'Termine del modello duplicato "{name}". Rinomina la colonna di origine.',
    "cox.exact.error.parameters": "Il modello ha troppi parametri per questi dati.",
    "cox.exact.error.distinct": "Seleziona colonne distinte per l’analisi.",
    "cox.exact.error.complex": 'La colonna "{name}" contiene dati complessi.',
    "cox.exact.error.numeric": 'La colonna "{name}" contiene dati non numerici o infiniti.',
    "cox.exact.error.estimates": "Non è stato possibile stimare in modo affidabile tutti i coefficienti.",
    "cox.exact.error.range": "Le stime esponenziate sono fuori dall’intervallo supportato.",
    "cox.exact.error.column": "Scegli una colonna esistente per Evento.",
    "cox.exact.error.enter": "Inserisci un valore per {field}.",
    "cox.exact.error.number": '{field} deve essere un numero perché la colonna "{column}" è numerica.',
    "cox.exact.error.same": "I valori di evento e di censura devono essere diversi.",
    "cox.exact.error.unknown": 'La colonna "{column}" contiene {value} alla riga {row}, che non è né il valore '
                               "dell’evento né quello di censura. Valori presenti: {shown}.",
    "cox.exact.error.absent": 'Nessuna riga di "{column}" è uguale al valore dell’evento {value}. Valori presenti: '
                              "{shown}.",
})

# Weibull AFT regression (0.93): captions, choices, hints and the engine messages, kept in a leaf module.
from .weibull_aft_text import EN as _WEIBULL_AFT_EN, IT as _WEIBULL_AFT_IT

_EN.update(_WEIBULL_AFT_EN)
_IT.update(_WEIBULL_AFT_IT)

# Ordinal logistic regression keeps its captions and messages in a module of its own.
from .ordinal_logit_catalog import EN as _ORD_EN, IT as _ORD_IT
_EN.update(_ORD_EN)
_IT.update(_ORD_IT)
# Restricted mean survival time (0.93): captions, hints and the engine messages, kept in a leaf module.
from .rmst_text import EN as _RMST_EN, IT as _RMST_IT

_EN.update(_RMST_EN)
_IT.update(_RMST_IT)

# Common dialog captions and analysis selectors are translated only at explicit
# rendering boundaries. No widget hooks touch user titles, columns or data.
from .interface_catalog import CAPTIONS as _INTERFACE_CAPTIONS, MESSAGES as _INTERFACE_MESSAGES
from .power_plan_text import CAPTIONS as _POWER_CAPTIONS, EN as _POWER_EN, IT as _POWER_IT
from .mcnemar_power_text import CAPTIONS as _MCNEMAR_POWER_CAPTIONS, EN as _MCNEMAR_POWER_EN, IT as _MCNEMAR_POWER_IT

# Power and sample size planning (0.93): dialog captions that no other control already translates, notes, messages.
for _english, _italian in _POWER_CAPTIONS.items():
    _INTERFACE_CAPTIONS.setdefault(_english, _italian)
_EN.update(_POWER_EN)
_IT.update(_POWER_IT)
# Exact McNemar power: the method name and the percent fields. Goal, Design and Curve already have captions.
for _english, _italian in _MCNEMAR_POWER_CAPTIONS.items():
    _INTERFACE_CAPTIONS.setdefault(_english, _italian)
_EN.update(_MCNEMAR_POWER_EN)
_IT.update(_MCNEMAR_POWER_IT)

# The extended-ANCOVA keys must never replace a sentence that another module already shows.
from .ancova_catalog import MESSAGES as _ANCOVA_EXTENDED

_ANCOVA_CLASH = sorted(_key for _key in _ANCOVA_EXTENDED if _key in _EN)
if _ANCOVA_CLASH:
    raise RuntimeError("Extended ANCOVA catalog keys already in use: " + ", ".join(_ANCOVA_CLASH))

for _key, (_english, _italian) in _INTERFACE_MESSAGES.items():
    _EN[_key], _IT[_key] = _english, _italian

for _english, _italian in _INTERFACE_CAPTIONS.items():
    _key = "interface." + _english
    _EN[_key], _IT[_key] = _english, _italian
    KEY_BY_LABEL.setdefault(_english, _key)

# Reuse the established terminology for specialist fields and fixed choices.
# These labels are only requested by UI-owned controls, never inferred from data.
for _key, _english in _EN.items():
    if ".error." not in _key and not placeholders(_english):
        KEY_BY_LABEL.setdefault(_english, _key)
# The one-way field is new. English on screen must stay exactly this string.
KEY_BY_LABEL.setdefault("Ratio direction", "anova.lognormal.field.direction")

# Cohen's kappa (0.93): captions, choices, hints and the engine messages, kept in a leaf module. Merged after the
# label map above, so its generic captions (Linear, None, Up) do not change how other dialogs translate them; only
# the method name and the four field captions no other method uses join the map.
from .cohen_kappa_text import EN as _KAPPA_EN, IT as _KAPPA_IT

_EN.update(_KAPPA_EN)
_IT.update(_KAPPA_IT)
KEY_BY_LABEL.setdefault("Cohen's kappa", "interface.Cohen's kappa")
for _english, _key in (("First rating", "kappa.field.first"), ("Second rating", "kappa.field.second"),
                       ("Category order", "kappa.field.order"), ("Resamples", "kappa.field.resamples")):
    KEY_BY_LABEL.setdefault(_english, _key)

# Multinomial logistic regression: captions, hints, result labels and engine messages, kept in a leaf module. Merged
# after the label map above so that its generic words (Class, Term, Value) do not change how other dialogs translate
# them; only the method name joins the map.
from .multinomial_logit_catalog import EN as _MNL_EN, IT as _MNL_IT

_EN.update(_MNL_EN)
_IT.update(_MNL_IT)
for _key in ("mnl.method", "mnl.field.order", "mnl.field.reference", "mnl.field.base_levels",
             "mnl.field.intercept_only", "mnl.field.sheet", "mnl.field.columns", "mnl.field.graph_predictor",
             "mnl.field.graph_values"):
    KEY_BY_LABEL.setdefault(_MNL_EN[_key], _key)

# Validation of a multinomial logistic model (cross-validation or an external worksheet): the Validation page, its
# sheets, the linked calibration graph and the exact engine messages. Only its own field names join the label map.
from .multinomial_validation_text import EN as _MNLVAL_EN, IT as _MNLVAL_IT  # noqa: E402

_MNLVAL_CLASH = sorted(_key for _key in _MNLVAL_EN if _key in _EN)
if _MNLVAL_CLASH:
    raise RuntimeError("Multinomial validation catalog keys already in use: " + ", ".join(_MNLVAL_CLASH))
_EN.update(_MNLVAL_EN)
_IT.update(_MNLVAL_IT)
for _key in ("mnlval.field.mode", "mnlval.field.folds", "mnlval.field.seed", "mnlval.field.fold_column",
             "mnlval.field.columns", "mnlval.field.calibration_graph"):
    KEY_BY_LABEL.setdefault(_MNLVAL_EN[_key], _key)

# Firth logistic regression: captions, hints, result labels and engine messages in a leaf module, merged like the
# multinomial ones; only the method name and its own field names join the label map.
from .firth_logit_catalog import EN as _FIRTH_EN, IT as _FIRTH_IT

_EN.update(_FIRTH_EN)
_IT.update(_FIRTH_IT)
for _key in ("firth.method", "firth.field.event", "firth.field.inference"):
    KEY_BY_LABEL.setdefault(_FIRTH_EN[_key], _key)

# Cox regression on intervals (start, stop]: captions, result labels and engine messages in a leaf module.
from .cox_intervals_catalog import EN as _COXINT_EN, IT as _COXINT_IT

_EN.update(_COXINT_EN)
_IT.update(_COXINT_IT)
# Only the two captions no other dialog has join the label map (Subject ID and Start keep the keys they have; the
# Cox dialog translates its own fields through cox_intervals_catalog.LABEL_KEYS).
for _key in ("coxint.field.format", "coxint.field.variance"):
    KEY_BY_LABEL.setdefault(_COXINT_EN[_key], _key)

# Quantile regression: captions, hints, result labels and engine messages in a leaf module, merged like the Firth
# ones; only the method name and its own field names join the label map.
from .quantile_regression_catalog import EN as _QR_EN, IT as _QR_IT

_EN.update(_QR_EN)
_IT.update(_QR_IT)
for _key in ("qr.method", "qr.field.quantiles", "qr.field.labels", "qr.field.bootstrap", "qr.field.replicates",
             "qr.field.seed", "qr.field.predict_labels", "qr.field.band"):
    KEY_BY_LABEL.setdefault(_QR_EN[_key], _key)
# Canonical correlation: captions, hints, result labels and engine messages in a leaf module, merged like the
# quantile regression ones; the method name and its recipe fields join the label map so that ui() translates them.
from .canonical_correlation_text import EN as _CCA_EN, IT as _CCA_IT

_EN.update(_CCA_EN)
_IT.update(_CCA_IT)
for _key in ("cca.method", "cca.field.x", "cca.field.y", "cca.field.pairs", "cca.field.scores", "cca.field.sheet",
             "cca.field.columns", "cca.field.sheet_labels", "cca.field.graph_pair"):
    KEY_BY_LABEL.setdefault(_CCA_EN[_key], _key)
# Hurdle count regression: captions, hints, result labels and engine messages in a leaf module, merged like the
# Firth ones; the method name and the recipe fields join the label map so that ui() translates them.
from .hurdle_count_catalog import EN as _HURDLE_EN, IT as _HURDLE_IT

_EN.update(_HURDLE_EN)
_IT.update(_HURDLE_IT)
for _key in ("hurdle.method", "hurdle.field.count", "hurdle.field.zero_predictors", "hurdle.field.zero_categorical",
             "hurdle.field.zero_intercept_only", "hurdle.field.count_predictors", "hurdle.field.count_categorical",
             "hurdle.field.count_intercept_only", "hurdle.field.distribution", "hurdle.field.labels",
             "hurdle.field.graph_row", "hurdle.field.graph_k"):
    KEY_BY_LABEL.setdefault(_HURDLE_EN[_key], _key)

# Repeat analysis on other sheets…: the feature keeps its texts in a leaf module; only the menu command joins the
# table, so the classic menu translates it through ui() like its neighbours.
from .repeat_analysis_text import _TEXT as _REPEAT_TEXT

_EN["command.repeat_analysis"], _IT["command.repeat_analysis"] = _REPEAT_TEXT["command"]
KEY_BY_LABEL.setdefault(_REPEAT_TEXT["command"][0], "command.repeat_analysis")


def fixed_choice_keys(values):
    """Catalog keys for a control's fixed canonical choices; unknown values stay literal.

    Call only for application-defined choices, never column/series/group selectors.
    ChoiceBinding keeps these English values in recipes and variable traces.
    """
    return {value: KEY_BY_LABEL[value] for value in values if value in KEY_BY_LABEL}

# Deming regression (0.93): known SDs, several Y series and projections. Recipes keep the English keys.
_EN.update({
    "deming.note.series": "Each Y series is fitted on its own against X, with the same uncertainty settings. "
                          "A shared ratio only makes sense when the responses can share units and measurement "
                          "precision. With no series selected, the Y column above is used.",
    "deming.note.sds": "Enter the measurement-error SD of each axis in that axis's own units, not the spread of "
                       "your data. The fit uses lambda = (Y error SD / X error SD)².",
    "deming.error.positive": "{field} must be finite and greater than 0.",
    "deming.error.number": "{field} must be a number.",
    "deming.error.finite": "{field} must be finite.",
    "deming.error.sd_required": "{field} is required with Known SDs.",
    "deming.error.ratio_required": "Y / X error variance is required.",
    "deming.error.ratio_range": "The squared ratio of the error SDs cannot be represented. "
                                "Check Y error SD against X error SD.",
    "deming.error.uncertainty": "Uncertainty input must be Variance ratio or Known SDs.",
    "deming.error.projections": "Show projections must be on or off.",
    "deming.error.intervals": 'Parameter intervals must be "None" or "Jackknife (t)".',
    "deming.error.level": "Confidence level (%) must be finite and strictly between 0 and 100.",
    "deming.error.series_type": "Y series must be a list of column names.",
    "deming.error.series_limit": "Y series accepts at most {limit} columns.",
    "deming.error.series_repeated": 'Y series lists "{name}" more than once.',
    "deming.error.series_x": 'Y series cannot include the X column "{name}".',
    "deming.error.series_missing": 'Y series column "{name}" is not in the worksheet.',
    "deming.error.x_missing": 'X column "{name}" is not in the worksheet.',
    "deming.error.series_few": 'Series "{name}" has {count} complete pairs of X and Y; at least 3 are needed.',
    "deming.error.series_degenerate": 'Series "{name}" cannot be fitted: X and Y must both vary, with a nonzero '
                                      "covariance.",
    "deming.error.series_range": 'Series "{name}" has values outside the range the Deming fit can represent.',
    "deming.error.series_data": 'Series "{name}" contains non-numeric or infinite data.',
    "deming.error.series_projected": 'The projected points of series "{name}" are outside the representable range.',
    "deming.error.projected": "The projected points are outside the representable range.",
    "deming.error.pairs": "Deming regression requires at least three pairs and a positive error variance ratio.",
    "deming.error.vary": "Deming regression needs varying variables with nonzero covariance.",
    "deming.note.paired": "Paired by row: each row is the same unit measured in both series. The second selected "
                          "series is compared with the first, on the rows where X and both series are valid.",
    "deming.error.paired_flag": "Compare paired series must be on or off.",
    "deming.error.paired_two": "The paired comparison needs exactly two Y series. The second is compared with the first.",
    "passing.error.level": "Confidence level (%) must be finite and strictly between 0 and 100.",
    "passing.error.identity": "Identity line must be on or off.",
    "passing.error.columns": "Select two different columns for X and Y.",
    "passing.error.pairs": "Passing–Bablok regression needs at least {count} finite pairs; {available} are available.",
    "passing.error.limit": "Passing–Bablok regression stops before allocating pairwise slopes: "
                           "{count} complete pairs would need {slopes} slopes, above the limit of {limit}.",
    "passing.error.x_missing": 'X column "{name}" is not in the worksheet.',
    "passing.error.y_missing": 'Y column "{name}" is not in the worksheet.',
})
_IT.update({
    "deming.note.series": "Ogni serie Y viene adattata da sola contro X, con le stesse impostazioni di "
                          "incertezza. Un rapporto condiviso ha senso solo se le risposte possono condividere "
                          "unità e precisione di misura. Senza serie selezionate si usa la colonna Y indicata "
                          "sopra.",
    "deming.note.sds": "Inserisci la SD dell’errore di misura di ciascun asse, nelle unità di quell’asse e non la "
                       "dispersione dei dati. Il fit usa lambda = (SD errore Y / SD errore X)².",
    "deming.error.positive": "{field}: deve essere un numero finito maggiore di 0.",
    "deming.error.number": "{field}: deve essere un numero.",
    "deming.error.finite": "{field}: deve essere finito.",
    "deming.error.sd_required": "{field}: è obbligatoria con SD note.",
    "deming.error.ratio_required": "La varianza dell’errore Y / X è obbligatoria.",
    "deming.error.ratio_range": "Il quadrato del rapporto tra le SD degli errori non è rappresentabile. "
                                "Controlla SD dell’errore Y rispetto a SD dell’errore X.",
    "deming.error.uncertainty": "La specifica dell’incertezza deve essere Rapporto tra le varianze oppure SD note.",
    "deming.error.projections": "Mostra le proiezioni deve essere attivo o disattivo.",
    "deming.error.intervals": "Gli intervalli dei parametri devono essere Nessuno oppure Jackknife (t).",
    "deming.error.level": "Il livello di confidenza (%) deve essere finito e compreso tra 0 e 100, estremi esclusi.",
    "deming.error.series_type": "Le serie Y devono essere un elenco di nomi di colonna.",
    "deming.error.series_limit": "Le serie Y ammettono al massimo {limit} colonne.",
    "deming.error.series_repeated": 'Le serie Y elencano "{name}" più di una volta.',
    "deming.error.series_x": 'Le serie Y non possono includere la colonna X "{name}".',
    "deming.error.series_missing": 'La colonna "{name}" delle serie Y non è nel foglio dati.',
    "deming.error.x_missing": 'La colonna X "{name}" non è nel foglio dati.',
    "deming.error.series_few": 'La serie "{name}" ha {count} coppie complete di X e Y; ne servono almeno 3.',
    "deming.error.series_degenerate": 'La serie "{name}" non può essere adattata: X e Y devono variare entrambe, '
                                      "con covarianza diversa da zero.",
    "deming.error.series_range": 'La serie "{name}" ha valori fuori dall’intervallo che il fit di Deming può '
                                 "rappresentare.",
    "deming.error.series_data": 'La serie "{name}" contiene dati non numerici o infiniti.',
    "deming.error.series_projected": 'I punti proiettati della serie "{name}" sono fuori dall’intervallo '
                                     "rappresentabile.",
    "deming.error.projected": "I punti proiettati sono fuori dall’intervallo rappresentabile.",
    "deming.error.pairs": "La regressione di Deming richiede almeno tre coppie e un rapporto positivo tra le "
                          "varianze degli errori.",
    "deming.error.vary": "La regressione di Deming richiede variabili che variano, con covarianza diversa da zero.",
    "deming.note.paired": "Confronto appaiato per riga: ogni riga è la stessa unità misurata in entrambe le serie. "
                          "La seconda serie selezionata è confrontata con la prima, sulle righe in cui X e le due "
                          "serie sono valide.",
    "deming.error.paired_flag": "Confronta le serie appaiate deve essere attivo o disattivo.",
    "deming.error.paired_two": "Il confronto appaiato richiede esattamente due serie Y. La seconda è confrontata "
                               "con la prima.",
    "passing.error.level": "Il livello di confidenza (%) deve essere finito e strettamente compreso tra 0 e 100.",
    "passing.error.identity": "La retta di identità deve essere attiva o disattiva.",
    "passing.error.columns": "Scegli due colonne diverse per X e Y.",
    "passing.error.pairs": "La regressione di Passing–Bablok richiede almeno {count} coppie finite; "
                           "ne sono disponibili {available}.",
    "passing.error.limit": "La regressione di Passing–Bablok si ferma prima di allocare le pendenze a coppie: "
                           "{count} coppie complete richiederebbero {slopes} pendenze, oltre il limite di {limit}.",
    "passing.error.x_missing": 'La colonna X "{name}" non è nel foglio dati.',
    "passing.error.y_missing": 'La colonna Y "{name}" non è nel foglio dati.',
})

# Interface themes are local preferences, never translated recipe values.
_EN.update({
    "theme.settings": "Settings", "theme.title": "Theme", "theme.command": "Theme…",
    "theme.standard": "Standard theme", "theme.modern": "Modern theme",
    "theme.standard.description": "Compact ribbon and the familiar Trama interface.",
    "theme.modern.description": "A tabbed command bar with compact and expanded views.",
    "theme.note": "The theme applies at the next start. Your open projects stay unchanged.",
    "theme.saved": "Theme saved. It applies at the next start.", "theme.more": "More",
})
_IT.update({
    "theme.settings": "Impostazioni", "theme.title": "Tema", "theme.command": "Tema…",
    "theme.standard": "Tema standard", "theme.modern": "Tema Moderno",
    "theme.standard.description": "Barra compatta e interfaccia abituale di Trama.",
    "theme.modern.description": "Barra a schede con vista compatta ed estesa.",
    "theme.note": "Il tema si applica al prossimo avvio. I progetti aperti rimangono invariati.",
    "theme.saved": "Tema salvato. Si applicherà al prossimo avvio.", "theme.more": "Altro",
})

_EN["theme.project"] = "PROJECT"
_IT["theme.project"] = "PROGETTO"

_EN.update({
    "ribbon.modern.file": "File", "ribbon.modern.home": "Home", "ribbon.modern.insert": "Insert",
    "ribbon.modern.analyze": "Analyze", "ribbon.modern.graph": "Graph", "ribbon.modern.arrange": "Arrange",
    "ribbon.modern.family": "Family", "ribbon.modern.tools": "Tools", "ribbon.modern.view": "View",
    "ribbon.modern.format": "Graph format", "ribbon.modern.annotations": "Annotations",
    "ribbon.modern.commands": "Actions", "ribbon.modern.expand": "Expand", "ribbon.modern.collapse": "Collapse",
    "ribbon.modern.search": "Search commands…", "ribbon.modern.search_empty": "No matching commands",
    "ribbon.modern.run": "Run",
})
_IT.update({
    "ribbon.modern.file": "File", "ribbon.modern.home": "Home", "ribbon.modern.insert": "Inserisci",
    "ribbon.modern.analyze": "Analisi", "ribbon.modern.graph": "Grafico", "ribbon.modern.arrange": "Disponi",
    "ribbon.modern.family": "Famiglia", "ribbon.modern.tools": "Strumenti", "ribbon.modern.view": "Visualizza",
    "ribbon.modern.format": "Formato grafico", "ribbon.modern.annotations": "Annotazioni",
    "ribbon.modern.commands": "Azioni", "ribbon.modern.expand": "Espandi", "ribbon.modern.collapse": "Comprimi",
    "ribbon.modern.search": "Cerca comandi…", "ribbon.modern.search_empty": "Nessun comando trovato",
    "ribbon.modern.run": "Esegui",
})

_EN.update({
 "modern.preview":"Graph preview", "modern.format":"Format", "modern.open_graph":"Open graph",
 "modern.table":"Table", "modern.table_type":"Type", "modern.table_size":"{rows} rows · {columns} columns",
 "modern.no_graph":"Create a linked graph to preview it alongside your data.",
 "modern.create_graph":"Create graph…", "modern.calculating":"Calculation in progress…",
 "modern.not_calculated":"Calculate the linked analysis to display its graph.", "modern.calculate":"Calculate",
 "modern.preview_unavailable":"Open the graph sheet to view this figure.",
 "modern.preview_failed":"The graph preview is unavailable: {error}",
})
_IT.update({
 "modern.preview":"Anteprima del grafico", "modern.format":"Formato", "modern.open_graph":"Apri grafico",
 "modern.table":"Tabella", "modern.table_type":"Tipo", "modern.table_size":"{rows} righe · {columns} colonne",
 "modern.no_graph":"Crea un grafico collegato per visualizzarlo accanto ai dati.",
 "modern.create_graph":"Crea grafico…", "modern.calculating":"Calcolo in corso…",
 "modern.not_calculated":"Calcola l’analisi collegata per visualizzare il grafico.", "modern.calculate":"Calcola",
 "modern.preview_unavailable":"Apri il foglio del grafico per visualizzare questa figura.",
 "modern.preview_failed":"Anteprima del grafico non disponibile: {error}",
})

# Parameter inference is distinct from curve bands; recipe values stay canonical.
_EN.update({
    "custom.profile.hint": "Profile intervals refit the other free coefficients while respecting fixed values and limits. Supplied relative SDs stay fixed. You can cancel; unavailable endpoints carry a reason.",
    "custom.field.Parameter intervals": "Parameter intervals",
    "custom.error.profile_parameters": "Profile intervals support at most {count} free parameters per fit.",
    "custom.error.profile_points": "Profile intervals support at most {count} complete observations per fit.",
    "parameter_ci.tab": "Confidence intervals",
    "parameter_ci.method": "Parameter intervals",
    "parameter_ci.level": "Parameter confidence level (%)",
    "parameter_ci.wald": "Symmetric (Wald)",
    "parameter_ci.profile": "Profile likelihood",
    "parameter_ci.hint": "Parameter intervals describe coefficient uncertainty, not a curve band. Weighted profiles keep the confirmed observation scales fixed. IRLS intervals are conditional on final frozen weights. You can cancel the calculation; unresolved limits carry a reason.",
    "parameter_ci.error.method": "Choose Symmetric (Wald) or Profile likelihood.",
    "parameter_ci.error.level": "Choose a finite parameter confidence level strictly between 0 and 100.",
    "parameter_ci.error.weighting": "Parameter profile intervals currently require Unweighted regression.",
})
_IT.update({
    "custom.profile.hint": "I profili ristimano gli altri coefficienti liberi rispettando valori fissi e vincoli. Le SD relative inserite restano fisse. Puoi annullare; i limiti non determinati riportano il motivo.",
    "custom.field.Parameter intervals": "Intervalli dei parametri",
    "custom.error.profile_parameters": "I profili supportano al massimo {count} coefficienti liberi per fit.",
    "custom.error.profile_points": "I profili supportano al massimo {count} osservazioni complete per fit.",
    "parameter_ci.tab": "Intervalli di confidenza",
    "parameter_ci.method": "Intervalli dei parametri",
    "parameter_ci.level": "Livello di confidenza dei parametri (%)",
    "parameter_ci.wald": "Simmetrici (Wald)",
    "parameter_ci.profile": "Profilo di verosimiglianza",
    "parameter_ci.hint": "Gli intervalli descrivono l’incertezza dei coefficienti, non una banda intorno alla curva. I profili pesati mantengono fisse le scale del fit confermato. Con IRLS gli intervalli sono condizionati ai pesi finali congelati. Puoi annullare il calcolo; i limiti non determinati riportano il motivo.",
    "parameter_ci.error.method": "Scegli Simmetrici (Wald) o Profilo di verosimiglianza.",
    "parameter_ci.error.level": "Scegli un livello di confidenza finito, strettamente compreso tra 0 e 100.",
    "parameter_ci.error.weighting": "Gli intervalli con profilo di verosimiglianza richiedono per ora una regressione non pesata.",
})
KEY_BY_LABEL[_EN["parameter_ci.level"]] = "parameter_ci.level"

_BREAKPOINT_LABELS = {
    "sheet": ("Breakpoint confidence set", "Insieme di confidenza del punto di cambio"),
    "component": ("Component", "Componente"),
    "lower_limit": ("Lower limit", "Limite inferiore"),
    "upper_limit": ("Upper limit", "Limite superiore"),
    "contains_estimate": ("Contains estimate", "Stima inclusa"),
    "lower_status": ("Lower status", "Stato inferiore"),
    "upper_status": ("Upper status", "Stato superiore"),
    "root": ("Profile root", "Radice del profilo"),
    "data_bound": ("Data bound", "Limite dai dati"),
    "parameter_bound": ("Parameter bound", "Vincolo del parametro"),
    "bound_reason": ("The confidence set reaches the limit of the estimable X range.",
                     "L’insieme di confidenza raggiunge il limite dell’intervallo stimabile di X."),
    "multiple": ("See Breakpoint confidence set for all components.",
                 "Tutte le componenti sono nel foglio Insieme di confidenza del punto di cambio."),
    "insufficient_precision": ("Breakpoint profile uncertainty is below the available numerical precision.",
                               "L’incertezza del punto di cambio è sotto la precisione numerica disponibile."),
    "unresolved": ("Breakpoint profile could not be resolved across the estimable X range.",
                   "Impossibile determinare il profilo del punto di cambio in tutto l’intervallo stimabile di X."),
}
for _id, (_english, _italian) in _BREAKPOINT_LABELS.items():
    _key = f"breakpoint_ci.{_id}"
    _EN[_key], _IT[_key] = _english, _italian
    KEY_BY_LABEL[_english] = _key
_EN.update({"breakpoint_ci.yes": "Yes", "breakpoint_ci.no": "No"})
_IT.update({"breakpoint_ci.yes": "Sì", "breakpoint_ci.no": "No"})
_EN["breakpoint_ci.short_root"] = "Profile root"
_IT["breakpoint_ci.short_root"] = "Radice"

_EN.update({
    "gfit.profile.hint": "Parameter profiles refit all series jointly, counting each shared coefficient once. The confidence level on this page applies to parameters; response bands use their separate level. Bounds and unavailable limits are reported explicitly. You can cancel the calculation.",
    "gfit.error.profile_parameters": "Global profile intervals support at most {count} free coordinates.",
    "gfit.error.profile_rows": "Global profile intervals support at most {count} complete observations in total.",
})
_IT.update({
    "gfit.profile.hint": "I profili ricalcolano tutte le serie insieme, contando una sola volta ogni coefficiente condiviso. Il livello di questa pagina riguarda i parametri; le bande della risposta hanno un livello separato. Vincoli e limiti non determinati sono indicati esplicitamente. Puoi annullare il calcolo.",
    "gfit.error.profile_parameters": "I profili globali supportano al massimo {count} coordinate libere.",
    "gfit.error.profile_rows": "I profili globali supportano al massimo {count} osservazioni complete complessive.",
})

_EN.update({
    "parameter_ci.error.weighting_choice": "Choose a supported regression weighting.",
    "parameter_ci.error.sd_column": "Choose a separate column of positive relative standard deviations.",
    "parameter_ci.error.sd_values": "Choose positive finite SDs for every complete observation.",
})
_IT.update({
    "parameter_ci.error.weighting_choice": "Scegli un metodo di pesatura supportato.",
    "parameter_ci.error.sd_column": "Scegli una colonna distinta di deviazioni standard relative positive.",
    "parameter_ci.error.sd_values": "Scegli SD positive e finite per ogni osservazione completa.",
})

# False-discovery messages stay English in the engine. The active language is applied here.
_EN.update({
    "fdr.error.p_count": "Select between 1 and 24 distinct p columns.",
    "fdr.error.family_count": "Select at most 4 distinct family columns.",
    "fdr.error.overlap": "A p column cannot also be a family column.",
    "fdr.error.missing": "Column {column} is not in the table.",
    "fdr.error.duplicate": "Column {column} occurs more than once in the table.",
    "fdr.error.reserved": "Family column {column} uses a reserved result name.",
    "fdr.error.scope": "Choose Each column separately or Pool selected columns.",
    "fdr.error.method": "Choose Benjamini–Hochberg, Benjamini–Yekutieli, or Two-stage Benjamini–Krieger–Yekutieli.",
    "fdr.error.level": "Enter a finite number strictly between 0 and 100.",
    "fdr.error.plot": "Choose whether to show the diagnostic plot.",
    "fdr.error.p": "Column {column} contains a value that is not a finite p in [0, 1].",
    "fdr.error.cells": "Use at most 200000 p values.",
    "fdr.error.families": "Use at most 200 nonempty families.",
    "fdr.error.plot_families": "A diagnostic plot shows at most 12 families.",
    "fdr.note": (
        "BH and two-stage BKY control the false discovery rate only under their dependence conditions. "
        "BY is more conservative. Trama does not test independence. BH/BY adjusted p values do not depend on the level; "
        "two-stage BKY adjusted values must be recalculated when the requested FDR changes. The decision rejects every rank through the last one that satisfies "
        "p <= alpha × rank / m."
    ),
    "fdr.legend.threshold": "{method} at {level}%",
    "fdr.legend.discovery": "Discovery",
    "fdr.legend.not": "Not a discovery",
    "fdr.axis.rank": "Rank",
    "fdr.axis.p": "p",
    "fdr.figure.title": "{method}, FDR {level}%",
})
_IT.update({
    "fdr.error.p_count": "Seleziona da 1 a 24 colonne dei valori p, tutte diverse.",
    "fdr.error.family_count": "Seleziona al massimo 4 colonne della famiglia, tutte diverse.",
    "fdr.error.overlap": "Una colonna dei valori p non può essere anche una colonna della famiglia.",
    "fdr.error.missing": "La colonna {column} non è nella tabella.",
    "fdr.error.duplicate": "La colonna {column} compare più di una volta nella tabella.",
    "fdr.error.reserved": "La colonna della famiglia {column} usa un nome riservato ai risultati.",
    "fdr.error.scope": "Scegli Ogni colonna separatamente oppure Accorpa le colonne selezionate.",
    "fdr.error.method": "Scegli Benjamini–Hochberg, Benjamini–Yekutieli o Benjamini–Krieger–Yekutieli a due stadi.",
    "fdr.error.level": "Inserisci un numero finito strettamente compreso tra 0 e 100.",
    "fdr.error.plot": "Scegli se mostrare il grafico diagnostico.",
    "fdr.error.p": "La colonna {column} contiene un valore che non è un p finito in [0, 1].",
    "fdr.error.cells": "Usa al massimo 200000 valori p.",
    "fdr.error.families": "Usa al massimo 200 famiglie non vuote.",
    "fdr.error.plot_families": "Un grafico diagnostico mostra al massimo 12 famiglie.",
    "fdr.note": (
        "BH e BKY a due stadi controllano il tasso di false scoperte solo alle condizioni di dipendenza dichiarate. "
        "BY è più conservativo. Trama non verifica l’indipendenza. I p aggiustati BH/BY non dipendono dal livello; "
        "quelli BKY a due stadi vanno ricalcolati quando cambia l’FDR desiderato. La decisione rifiuta ogni rango fino all’ultimo che soddisfa "
        "p <= alpha × rango / m."
    ),
    "fdr.legend.threshold": "Soglia {method} al {level}%",
    "fdr.legend.discovery": "Scoperta",
    "fdr.legend.not": "Non è una scoperta",
    "fdr.axis.rank": "Rango",
    "fdr.axis.p": "p",
    "fdr.figure.title": "{method}, FDR {level}%",
})

CATALOGS['en'].update({
    'chain.analyze_result': 'Analyze this result…',
    'chain.change_input': 'Change input result…',
    'chain.source_analysis': 'Source analysis',
    'chain.result_table': 'Result table',
    'chain.original_data': 'Data table: {title}',
    'chain.input_label': 'Input: {analysis} · {table}',
    'chain.review_note': 'Next, review the analysis parameters for the new input. Cancel keeps the confirmed source and settings.',
    'chain.current_unavailable': 'The current input is not calculated. Choose an available source or calculate it first.',
    'chain.choose_source': 'Choose a source analysis or the original data table.',
    'chain.choose_table': 'Choose a result table provided by the source analysis.',
    'chain.invalid_source': 'This input cannot be used: {error}',
    'chain.error.cycle': 'The selected source would create a cycle of analyses.',
    'chain.select_result': 'Open a calculated result table first.',
    'chain.calculate_source': 'Calculate the source analysis before analyzing its results.',
    'chain.missing_source': 'The source analysis is unavailable.',
    'chain.wait': 'Wait for the current calculation to finish.',
    'chain.node_budget': 'The project supports at most 65,536 analysis nodes.',
    'chain.cancel': 'Cancel',
    'chain.continue': 'Continue',
    'chain.pending': 'The linked results await recalculation from the current source data.',
    'chain.progress': 'Linked analyses',
    'chain.cancelled_stale': 'Recalculation was cancelled; the source data have changed.',
    'chain.cancelled': 'Linked recalculation cancelled.',
    'chain.failed': '{count} linked analyses need attention.',
    'chain.updated': 'Updated {count} linked analysis result(s).',
})
CATALOGS['it'].update({
    'chain.analyze_result': 'Analizza questo risultato…',
    'chain.change_input': 'Cambia risultato di ingresso…',
    'chain.source_analysis': 'Analisi sorgente',
    'chain.result_table': 'Tabella dei risultati',
    'chain.original_data': 'Tabella dati: {title}',
    'chain.input_label': 'Ingresso: {analysis} · {table}',
    'chain.review_note': 'Poi rivedi i parametri dell’analisi per il nuovo ingresso. Annulla mantiene la sorgente e le impostazioni confermate.',
    'chain.current_unavailable': 'L’ingresso attuale non è calcolato. Scegli una sorgente disponibile oppure calcolalo prima.',
    'chain.choose_source': 'Scegli un’analisi sorgente oppure la tabella dati originale.',
    'chain.choose_table': 'Scegli una tabella dei risultati fornita dall’analisi sorgente.',
    'chain.invalid_source': 'Questo ingresso non è utilizzabile: {error}',
    'chain.error.cycle': 'La sorgente scelta creerebbe un ciclo di analisi.',
    'chain.select_result': 'Apri prima una tabella dei risultati calcolata.',
    'chain.calculate_source': 'Calcola l’analisi sorgente prima di analizzarne i risultati.',
    'chain.missing_source': 'L’analisi sorgente non è disponibile.',
    'chain.wait': 'Attendi che il calcolo in corso termini.',
    'chain.node_budget': 'Il progetto supporta al massimo 65.536 nodi di analisi.',
    'chain.cancel': 'Annulla',
    'chain.continue': 'Continua',
    'chain.pending': 'I risultati collegati attendono il ricalcolo dai dati sorgente attuali.',
    'chain.progress': 'Analisi collegate',
    'chain.cancelled_stale': 'Il ricalcolo è stato annullato; i dati sorgente sono cambiati.',
    'chain.cancelled': 'Ricalcolo delle analisi collegate annullato.',
    'chain.failed': '{count} analisi collegate richiedono attenzione.',
    'chain.updated': 'Aggiornati i risultati di {count} analisi collegate.',
})


# Experiment families: Duplicate family… and Save family as… (analisi/family_workflow*.py).
CATALOGS['en'].update({
    'family.duplicate_title': 'Duplicate family',
    'family.save_title': 'Save family as…',
    'family.name_label': 'Name of the new data table',
    'family.prefix_label': 'Prefix for the copied sheets',
    'family.prefix_hint': 'The prefix is used literally and keeps a trailing space: "Repeat " turns "A" into "Repeat A".',
    'family.include_layouts': 'Include layouts',
    'family.blank.x': 'Clear X values',
    'family.blank.values': 'Clear other data values',
    'family.blank.row_titles': 'Clear row titles',
    'family.blank.graph_titles': 'Clear graph titles',
    'family.layout_required': 'A layout always travels with all its panels.',
    'family.layout_not_applicable': 'A recovered layout is copied with the graphs it shows.',
    'family.duplicate_button': 'Duplicate',
    'family.choose_file': 'Choose file…',
    'family.cancel': 'Cancel',
    'family.contents_copy': 'The copy will contain',
    'family.contents_export': 'The new project will contain',
    'family.counts': 'Data tables: {tables} · Analyses: {analyses} · Layouts: {layouts} · Info sheets: {infos}',
    'family.section.tables': 'Data tables',
    'family.section.analyses': 'Analyses',
    'family.section.layouts': 'Layouts',
    'family.section.infos': 'Info sheets',
    'family.section.constants': 'Project-wide constants carried along',
    'family.more': '… and {count} more',
    'family.note.shared_panels': '{count} layout panel(s) show graphs outside this family and keep referring to the originals.',
    'family.note.global_info': 'Project-wide Info sheets stay shared with the original sheets.',
    'family.note.snapshot': 'The only Info sheet is project-wide: each copied table receives its own local snapshot, so editing a copy leaves the original unchanged.',
    'family.note.export_layouts': 'Layouts bring along the other panels they show and everything those panels need.',
    'family.note.export_standalone': 'The file opens on its own: it does not refer to the current project.',
    'family.error.name-empty.name': 'Enter a name for the new data table.',
    'family.error.name-empty.prefix': 'Enter a prefix.',
    'family.error.name-invalid': 'Use one line of text without control characters.',
    'family.error.name-long': 'Use at most {limit} characters.',
    'family.error.name-taken': 'A data table named "{name}" already exists.',
    'family.error.name-too-long': 'The prefix makes the name of "{table}" too long.',
    'family.error.budget-tables': 'A project supports up to {limit} data tables.',
    'family.error.budget-layouts': 'A project supports up to {limit} layouts.',
    'family.error.budget-infos': 'A project supports up to {limit} Info sheets.',
    'family.error.budget-analyses': 'A project supports up to {limit} analysis nodes.',
    'family.error.selection': 'Select a data table, result, graph, layout or Info sheet first.',
    'family.error.global-info': 'A project-wide Info sheet does not identify one family of data. Open a data table, result, graph, layout or an Info sheet linked to a table.',
    'family.error.layout-panel': 'A layout panel refers to an analysis that is not in the project.',
    'family.error.identity': 'Two analyses share one persistent identity.',
    'family.error.missing-source': 'An analysis refers to a source analysis that is not in the project.',
    'family.error.ambiguous-panel': 'A recovered layout panel matches more than one graph, so its family is ambiguous.',
    'family.error.file-name': 'Choose a file name ending in .alab.',
    'family.error.current-path': 'Choose a new file: the current project cannot be replaced by a subset of itself.',
    'family.wait': 'Wait for the current calculation to finish before copying or saving a family.',
    'family.select': 'Select a data table, result, graph, layout or Info sheet first.',
    'family.copying': 'Copying the family…',
    'family.saving': 'Saving the family…',
    'family.cancelled': 'Copy cancelled. Nothing was added to the project.',
    'family.save_cancelled': 'Saving cancelled. No file was written.',
    'family.duplicated': 'Family duplicated. Data tables: {tables} · Analyses: {analyses} · Layouts: {layouts} · Info sheets: {infos}. Results are calculated when opened.',
    'family.saved': 'Family saved to {name}. Data tables: {tables} · Analyses: {analyses} · Layouts: {layouts} · Info sheets: {infos}.',
    'family.failed': 'The family could not be copied: {error}',
    'family.save_failed': 'The family could not be saved: {error}',
    'family.default_name': '{title} copy',
    'family.default_prefix': 'Copy of ',
    'family.default_file': 'family.alab',
})
CATALOGS['it'].update({
    'family.duplicate_title': 'Duplica famiglia',
    'family.save_title': 'Salva famiglia come…',
    'family.name_label': 'Nome della nuova tabella dati',
    'family.prefix_label': 'Prefisso dei fogli copiati',
    'family.prefix_hint': 'Il prefisso è usato alla lettera e conserva lo spazio finale: "Ripeti " trasforma "A" in "Ripeti A".',
    'family.include_layouts': 'Includi i layout',
    'family.blank.x': 'Svuota i valori X',
    'family.blank.values': 'Svuota gli altri valori',
    'family.blank.row_titles': 'Svuota i titoli di riga',
    'family.blank.graph_titles': 'Svuota i titoli dei grafici',
    'family.layout_required': 'Un layout viene sempre copiato con tutti i suoi pannelli.',
    'family.layout_not_applicable': 'Un layout recuperato viene copiato insieme ai grafici che mostra.',
    'family.duplicate_button': 'Duplica',
    'family.choose_file': 'Scegli il file…',
    'family.cancel': 'Annulla',
    'family.contents_copy': 'La copia conterrà',
    'family.contents_export': 'Il nuovo progetto conterrà',
    'family.counts': 'Tabelle dati: {tables} · Analisi: {analyses} · Layout: {layouts} · Fogli Info: {infos}',
    'family.section.tables': 'Tabelle dati',
    'family.section.analyses': 'Analisi',
    'family.section.layouts': 'Layout',
    'family.section.infos': 'Fogli Info',
    'family.section.constants': 'Costanti di progetto portate con la famiglia',
    'family.more': '… e altri {count}',
    'family.note.shared_panels': '{count} pannelli di layout mostrano grafici esterni a questa famiglia e restano riferiti agli originali.',
    'family.note.global_info': 'I fogli Info di progetto restano condivisi con i fogli originali.',
    'family.note.snapshot': 'L’unico foglio Info è di progetto: ogni tabella copiata riceve un proprio snapshot locale, così modificare una copia non cambia l’originale.',
    'family.note.export_layouts': 'I layout portano con sé gli altri pannelli che mostrano e tutto ciò che questi richiedono.',
    'family.note.export_standalone': 'Il file si apre da solo: non fa riferimento al progetto corrente.',
    'family.error.name-empty.name': 'Inserisci un nome per la nuova tabella dati.',
    'family.error.name-empty.prefix': 'Inserisci un prefisso.',
    'family.error.name-invalid': 'Usa una sola riga di testo, senza caratteri di controllo.',
    'family.error.name-long': 'Usa al massimo {limit} caratteri.',
    'family.error.name-taken': 'Esiste già una tabella dati chiamata "{name}".',
    'family.error.name-too-long': 'Con questo prefisso il nome di "{table}" diventa troppo lungo.',
    'family.error.budget-tables': 'Un progetto supporta al massimo {limit} tabelle dati.',
    'family.error.budget-layouts': 'Un progetto supporta al massimo {limit} layout.',
    'family.error.budget-infos': 'Un progetto supporta al massimo {limit} fogli Info.',
    'family.error.budget-analyses': 'Un progetto supporta al massimo {limit} nodi di analisi.',
    'family.error.selection': 'Seleziona prima una tabella dati, un risultato, un grafico, un layout o un foglio Info.',
    'family.error.global-info': 'Un foglio Info di progetto non identifica una famiglia di dati. Apri una tabella dati, un risultato, un grafico, un layout oppure un foglio Info collegato a una tabella.',
    'family.error.layout-panel': 'Un pannello del layout fa riferimento a un’analisi che non è nel progetto.',
    'family.error.identity': 'Due analisi condividono la stessa identità persistente.',
    'family.error.missing-source': 'Un’analisi fa riferimento a un’analisi sorgente che non è nel progetto.',
    'family.error.ambiguous-panel': 'Un pannello di un layout recuperato corrisponde a più di un grafico: la famiglia è ambigua.',
    'family.error.file-name': 'Scegli un nome di file che termini con .alab.',
    'family.error.current-path': 'Scegli un nuovo file: il progetto corrente non può essere sostituito da un suo sottoinsieme.',
    'family.wait': 'Attendi la fine del calcolo in corso prima di copiare o salvare una famiglia.',
    'family.select': 'Seleziona prima una tabella dati, un risultato, un grafico, un layout o un foglio Info.',
    'family.copying': 'Copia della famiglia in corso…',
    'family.saving': 'Salvataggio della famiglia in corso…',
    'family.cancelled': 'Copia annullata. Nel progetto non è stato aggiunto nulla.',
    'family.save_cancelled': 'Salvataggio annullato. Nessun file scritto.',
    'family.duplicated': 'Famiglia duplicata. Tabelle dati: {tables} · Analisi: {analyses} · Layout: {layouts} · Fogli Info: {infos}. I risultati si calcolano all’apertura.',
    'family.saved': 'Famiglia salvata in {name}. Tabelle dati: {tables} · Analisi: {analyses} · Layout: {layouts} · Fogli Info: {infos}.',
    'family.failed': 'Non è stato possibile copiare la famiglia: {error}',
    'family.save_failed': 'Non è stato possibile salvare la famiglia: {error}',
    'family.default_name': '{title} copia',
    'family.default_prefix': 'Copia di ',
    'family.default_file': 'famiglia.alab',
})

# Mixed XY series (Step and Bars): messages of analisi/xy_series.py, matched by their English text.
# Format Graph and Change parameters translate them with the "xy.error." prefix.
_EN.update({
    "xy.error.draw_style": "Choose a draw style of Points, Line, Line and points, Step, Bars.",
    "xy.error.bars_left_scale": "{column} is drawn as bars, which need a linear left Y axis.",
    "xy.error.bars_right_scale": "{column} is drawn as bars, which need a linear right Y axis.",
    "xy.error.bars_repeated_x": ("{column} is drawn as bars and repeats X = {x} among its valid points. Bars are "
                                 "not summed or stacked: keep one Y per X, or choose another draw style."),
    "xy.error.bar_width": "Enter a finite positive bar cluster width in X units, or leave it blank for Auto.",
    "xy.error.bar_geometry": ("The bars cannot be drawn at these X values with this cluster width: the rectangles "
                              "would collapse or overflow. Enter another bar cluster width in X units."),
    "xy.error.missing_sheet": "Missing source sheet: {sheet} ({x}, {y}).",
    "xy.error.missing_column": "Missing source column '{column}' in sheet '{sheet}'.",
    "xy.error.same_column": "Incompatible source in '{sheet}': X and Y cannot be the same column '{column}'.",
    "xy.error.incompatible": "Incompatible non-numeric column '{column}' in sheet '{sheet}'.",
})
_IT.update({
    "xy.error.draw_style": "Scegli uno stile di disegno tra Punti, Linea, Linea e punti, Gradini, Barre.",
    "xy.error.bars_left_scale": "{column} è disegnata a barre, che richiedono un asse Y sinistro lineare.",
    "xy.error.bars_right_scale": "{column} è disegnata a barre, che richiedono un asse Y destro lineare.",
    "xy.error.bars_repeated_x": ("{column} è disegnata a barre e ripete X = {x} fra i suoi punti validi. Le barre "
                                 "non vengono sommate né impilate: tieni una sola Y per ogni X, oppure scegli un "
                                 "altro stile di disegno."),
    "xy.error.bar_width": ("Inserisci una larghezza del gruppo di barre finita e positiva, in unità di X, oppure "
                           "lasciala vuota per Automatica."),
    "xy.error.bar_geometry": ("Con questa larghezza del gruppo le barre non si possono disegnare a questi valori "
                              "di X: i rettangoli collasserebbero o andrebbero in overflow. Inserisci un'altra "
                              "larghezza del gruppo di barre in unità di X."),
    "xy.error.missing_sheet": "Foglio sorgente mancante: {sheet} ({x}, {y}).",
    "xy.error.missing_column": "Colonna sorgente mancante '{column}' nel foglio '{sheet}'.",
    "xy.error.same_column": "Sorgente incompatibile in '{sheet}': X e Y non possono essere la stessa colonna '{column}'.",
    "xy.error.incompatible": "Colonna non numerica incompatibile '{column}' nel foglio '{sheet}'.",
})

_EN.update({
    "hierarchy.linkage.centroid-linear": "Centroid (linear distances)",
    "hierarchy.linkage.median-linear": "Median (linear distances)",
    "hierarchy.linkage.ward-linear": "Ward.D (linear distances)",
    "hierarchy.cut_rule.help": "Subtree below threshold requires every merge in a branch to be below the cut. "
                               "Merge order includes all merges through the last one at or below the cut.",
})
_IT.update({
    "hierarchy.linkage.centroid-linear": "Centroide (distanze lineari)",
    "hierarchy.linkage.median-linear": "Mediana (distanze lineari)",
    "hierarchy.linkage.ward-linear": "Ward.D (distanze lineari)",
    "hierarchy.cut_rule.help": "Sottoalbero sotto soglia richiede che ogni fusione del ramo sia sotto il taglio. "
                               "Ordine fusioni include tutte le fusioni fino all’ultima entro la soglia.",
})


# Hierarchical clustering presentation. Keys stay hierarchy.style.*; recipes keep canonical values.
_EN.update({
    "hierarchy.style.button": "Dendrograms and heat map…",
    "hierarchy.style.title": "Dendrograms and heat map",
    "hierarchy.style.preview": "Preview",
    "hierarchy.style.apply": "Apply",
    "hierarchy.style.cancel": "Cancel",
    "hierarchy.style.pick": "Pick…",
    "hierarchy.style.tab.row": "Row tree",
    "hierarchy.style.tab.column": "Column tree",
    "hierarchy.style.tab.heatmap": "Heat map",
    "hierarchy.style.tab.layout": "Layout",
    "hierarchy.style.group.branches": "Branches",
    "hierarchy.style.tab.clusters": "Per-cluster branches",
    "hierarchy.style.field.cluster_number": "Cluster",
    "hierarchy.style.field.cluster_color": "Branch color",
    "hierarchy.style.cluster_number": "Cluster {number}",
    "hierarchy.style.hint.cluster_branches": "Settings follow the cluster number.",
    "hierarchy.style.choice.inherit": "Use tree style",
    "hierarchy.style.error.cluster_number": "Invalid cluster number.",
    "hierarchy.style.group.labels": "Labels",
    "hierarchy.style.group.row_labels": "Row labels",
    "hierarchy.style.group.column_labels": "Column labels",
    "hierarchy.style.field.labels.family": "Font family",
    "hierarchy.style.field.labels.bold": "Bold",
    "hierarchy.style.group.distance": "Distance axis",
    "hierarchy.style.field.visible": "Show tree",
    "hierarchy.style.field.color_mode": "Branch colors",
    "hierarchy.style.field.color": "Single color",
    "hierarchy.style.field.mixed_color": "Mixed branches",
    "hierarchy.style.field.palette": "Cluster palette",
    "hierarchy.style.field.width": "Branch width",
    "hierarchy.style.field.line_style": "Line style",
    "hierarchy.style.field.alpha": "Opacity",
    "hierarchy.style.field.labels.visible": "Show labels",
    "hierarchy.style.field.labels.rotation": "Rotation",
    "hierarchy.style.field.labels.size": "Size",
    "hierarchy.style.field.labels.color": "Label color",
    "hierarchy.style.field.labels.first": "First label",
    "hierarchy.style.field.labels.interval": "Interval",
    "hierarchy.style.field.distance.visible": "Show distance",
    "hierarchy.style.field.distance.title_visible": "Show distance axis title",
    "hierarchy.style.field.distance.minimum": "Minimum",
    "hierarchy.style.field.distance.maximum": "Maximum",
    "hierarchy.style.field.distance.step": "Step",
    "hierarchy.style.field.distance.reversed": "Reverse distance",
    "hierarchy.style.field.cmap": "Colors",
    "hierarchy.style.field.reverse": "Reverse colors",
    "hierarchy.style.field.minimum": "Minimum",
    "hierarchy.style.field.maximum": "Maximum",
    "hierarchy.style.field.colorbar": "Show color bar",
    "hierarchy.style.field.title": "Color bar title",
    "hierarchy.style.field.title_position": "Title position",
    "hierarchy.style.field.legend_visible": "Show cluster legend",
    "hierarchy.style.field.scale_labels": "Show scale labels",
    "hierarchy.style.field.scale_reverse": "Reverse scale direction",
    "hierarchy.style.field.scale_size": "Scale label size",
    "hierarchy.style.field.scale_font": "Scale font family",
    "hierarchy.style.field.scale_color": "Scale label color",
    "hierarchy.style.choice.side": "Along the bar",
    "hierarchy.style.choice.above": "Above the bar",
    "hierarchy.style.choice.hidden": "Hidden",
    "hierarchy.style.field.orientation": "Orientation",
    "hierarchy.style.field.cell_aspect": "Cell shape",
    "hierarchy.style.field.row_tree_ratio": "Row tree width",
    "hierarchy.style.field.column_tree_ratio": "Column tree height",
    "hierarchy.style.hint.blank": "Leave a box empty to keep the graph’s own value. Apply stores only what you change.",
    "hierarchy.style.hint.hidden": "Hiding a tree keeps its space on the graph.",
    "hierarchy.style.hint.palette": "One to 24 opaque colors, separated by commas. Clusters keep their current ids.",
    "hierarchy.style.hint.labels": "On a heat map, row labels are the matrix rows and column labels are the matrix columns. On a dendrogram they are the leaves.",
    "hierarchy.style.hint.distance": "Distance limits change the axis view. They do not move the branches or rerun the clustering.",
    "hierarchy.style.hint.colorbar": "The color bar belongs to the heat map, not to the graph legend. Hiding it keeps the axis and gives the space back.",
    "hierarchy.style.hint.layout": "Ratios are relative to the heat map. An empty box restores the original ratio.",
    "hierarchy.style.choice.analysis": "Analysis colors",
    "hierarchy.style.choice.single": "One color",
    "hierarchy.style.choice.cluster": "By cluster",
    "hierarchy.style.choice.solid": "Solid",
    "hierarchy.style.choice.dashed": "Dashed",
    "hierarchy.style.choice.dotted": "Dotted",
    "hierarchy.style.choice.dashdot": "Dash-dot",
    "hierarchy.style.choice.vertical": "Vertical",
    "hierarchy.style.choice.horizontal": "Horizontal",
    "hierarchy.style.choice.auto": "Automatic",
    "hierarchy.style.choice.equal": "Equal cells",
    "hierarchy.style.error.object": "Expected an object of presentation settings.",
    "hierarchy.style.error.unknown": "Unknown setting {name}.",
    "hierarchy.style.error.number": "Enter a finite number.",
    "hierarchy.style.error.bool": "Choose yes or no.",
    "hierarchy.style.error.choice": "Choose one of the listed values.",
    "hierarchy.style.error.color": "Enter an opaque color such as #2866ae.",
    "hierarchy.style.error.alpha": "Colors are opaque. Use the opacity setting for transparency.",
    "hierarchy.style.error.text": "Enter one line of up to 160 characters.",
    "hierarchy.style.error.font_family": "Enter a font family.",
    "hierarchy.style.error.palette": "Enter between 1 and 24 opaque colors.",
    "hierarchy.style.error.limit": "Enter a finite limit inside the allowed range.",
    "hierarchy.style.error.angle": "Enter a label angle from −90 to 90 degrees.",
    "hierarchy.style.error.size": "Enter a label size from 4 to 40 points.",
    "hierarchy.style.error.first": "Enter a whole first label of 1 or more.",
    "hierarchy.style.error.interval": "Enter a whole label interval from 0 to 100000.",
    "hierarchy.style.error.distance_order": "The distance maximum must be greater than the minimum.",
    "hierarchy.style.error.step": "The distance step must be greater than zero.",
    "hierarchy.style.error.step_budget": "The distance step would draw more than 200 ticks.",
    "hierarchy.style.error.width": "Enter a branch width greater than 0 and up to 12 points.",
    "hierarchy.style.error.opacity": "Enter an opacity from 0 to 1.",
    "hierarchy.style.error.both_limits": "Enter both color limits, or leave both automatic.",
    "hierarchy.style.error.color_order": "The color maximum must be greater than the minimum.",
    "hierarchy.style.error.ratio": "Enter a ratio from 0.05 to 1.",
    "hierarchy.style.error.figure": "This figure is not a native hierarchical clustering graph.",
    "hierarchy.style.error.whole": "Enter a whole number.",
})
_IT.update({
    "hierarchy.style.button": "Dendrogrammi e mappa di calore…",
    "hierarchy.style.title": "Dendrogrammi e mappa di calore",
    "hierarchy.style.preview": "Anteprima",
    "hierarchy.style.apply": "Applica",
    "hierarchy.style.cancel": "Annulla",
    "hierarchy.style.pick": "Scegli…",
    "hierarchy.style.tab.row": "Albero delle righe",
    "hierarchy.style.tab.column": "Albero delle colonne",
    "hierarchy.style.tab.heatmap": "Mappa di calore",
    "hierarchy.style.tab.layout": "Layout",
    "hierarchy.style.group.branches": "Rami",
    "hierarchy.style.tab.clusters": "Rami per cluster",
    "hierarchy.style.field.cluster_number": "Cluster",
    "hierarchy.style.field.cluster_color": "Colore dei rami",
    "hierarchy.style.cluster_number": "Cluster {number}",
    "hierarchy.style.hint.cluster_branches": "Le impostazioni seguono il numero del cluster.",
    "hierarchy.style.choice.inherit": "Usa lo stile dell’albero",
    "hierarchy.style.error.cluster_number": "Numero di cluster non valido.",
    "hierarchy.style.group.labels": "Etichette",
    "hierarchy.style.group.row_labels": "Etichette delle righe",
    "hierarchy.style.group.column_labels": "Etichette delle colonne",
    "hierarchy.style.field.labels.family": "Carattere",
    "hierarchy.style.field.labels.bold": "Grassetto",
    "hierarchy.style.group.distance": "Asse delle distanze",
    "hierarchy.style.field.visible": "Mostra l’albero",
    "hierarchy.style.field.color_mode": "Colori dei rami",
    "hierarchy.style.field.color": "Colore unico",
    "hierarchy.style.field.mixed_color": "Rami misti",
    "hierarchy.style.field.palette": "Tavolozza dei cluster",
    "hierarchy.style.field.width": "Spessore dei rami",
    "hierarchy.style.field.line_style": "Stile della linea",
    "hierarchy.style.field.alpha": "Opacità",
    "hierarchy.style.field.labels.visible": "Mostra le etichette",
    "hierarchy.style.field.labels.rotation": "Rotazione",
    "hierarchy.style.field.labels.size": "Dimensione",
    "hierarchy.style.field.labels.color": "Colore delle etichette",
    "hierarchy.style.field.labels.first": "Prima etichetta",
    "hierarchy.style.field.labels.interval": "Intervallo",
    "hierarchy.style.field.distance.visible": "Mostra la distanza",
    "hierarchy.style.field.distance.title_visible": "Mostra il titolo dell’asse delle distanze",
    "hierarchy.style.field.distance.minimum": "Minimo",
    "hierarchy.style.field.distance.maximum": "Massimo",
    "hierarchy.style.field.distance.step": "Passo",
    "hierarchy.style.field.distance.reversed": "Inverti la distanza",
    "hierarchy.style.field.cmap": "Colori",
    "hierarchy.style.field.reverse": "Inverti i colori",
    "hierarchy.style.field.minimum": "Minimo",
    "hierarchy.style.field.maximum": "Massimo",
    "hierarchy.style.field.colorbar": "Mostra la barra dei colori",
    "hierarchy.style.field.title": "Titolo della barra",
    "hierarchy.style.field.title_position": "Posizione del titolo",
    "hierarchy.style.field.legend_visible": "Mostra la legenda dei gruppi",
    "hierarchy.style.field.scale_labels": "Mostra i valori della scala",
    "hierarchy.style.field.scale_reverse": "Inverti la direzione della scala",
    "hierarchy.style.field.scale_size": "Dimensione dei valori",
    "hierarchy.style.field.scale_font": "Carattere dei valori",
    "hierarchy.style.field.scale_color": "Colore dei valori",
    "hierarchy.style.choice.side": "Lungo la barra",
    "hierarchy.style.choice.above": "Sopra la barra",
    "hierarchy.style.choice.hidden": "Nascosto",
    "hierarchy.style.field.orientation": "Orientamento",
    "hierarchy.style.field.cell_aspect": "Forma delle celle",
    "hierarchy.style.field.row_tree_ratio": "Larghezza dell’albero delle righe",
    "hierarchy.style.field.column_tree_ratio": "Altezza dell’albero delle colonne",
    "hierarchy.style.hint.blank": "Lascia una casella vuota per mantenere il valore del grafico. Applica registra solo ciò che cambi.",
    "hierarchy.style.hint.hidden": "Nascondere un albero ne conserva lo spazio nel grafico.",
    "hierarchy.style.hint.palette": "Da 1 a 24 colori opachi, separati da virgole. I cluster mantengono gli id attuali.",
    "hierarchy.style.hint.labels": "Nella mappa di calore le etichette di riga sono le righe della matrice e quelle di colonna sono le colonne. In un dendrogramma sono le foglie.",
    "hierarchy.style.hint.distance": "I limiti di distanza cambiano la vista dell’asse. Non spostano i rami e non ricalcolano il clustering.",
    "hierarchy.style.hint.colorbar": "La barra dei colori appartiene alla mappa di calore, non alla legenda del grafico. Nasconderla conserva l’asse e restituisce lo spazio.",
    "hierarchy.style.hint.layout": "I rapporti sono relativi alla mappa di calore. Una casella vuota ripristina il rapporto originale.",
    "hierarchy.style.choice.analysis": "Colori dell’analisi",
    "hierarchy.style.choice.single": "Un colore",
    "hierarchy.style.choice.cluster": "Per cluster",
    "hierarchy.style.choice.solid": "Continuo",
    "hierarchy.style.choice.dashed": "Tratteggiato",
    "hierarchy.style.choice.dotted": "Punteggiato",
    "hierarchy.style.choice.dashdot": "Tratto-punto",
    "hierarchy.style.choice.vertical": "Verticale",
    "hierarchy.style.choice.horizontal": "Orizzontale",
    "hierarchy.style.choice.auto": "Automatico",
    "hierarchy.style.choice.equal": "Celle uguali",
    "hierarchy.style.error.object": "Sono attese impostazioni di presentazione.",
    "hierarchy.style.error.unknown": "Impostazione sconosciuta {name}.",
    "hierarchy.style.error.number": "Inserisci un numero finito.",
    "hierarchy.style.error.bool": "Scegli sì o no.",
    "hierarchy.style.error.choice": "Scegli uno dei valori elencati.",
    "hierarchy.style.error.color": "Inserisci un colore opaco, per esempio #2866ae.",
    "hierarchy.style.error.alpha": "I colori sono opachi. Per la trasparenza usa l’opacità.",
    "hierarchy.style.error.text": "Inserisci una sola riga di al massimo 160 caratteri.",
    "hierarchy.style.error.font_family": "Inserisci il nome di un carattere.",
    "hierarchy.style.error.palette": "Inserisci da 1 a 24 colori opachi.",
    "hierarchy.style.error.limit": "Inserisci un limite finito nell’intervallo consentito.",
    "hierarchy.style.error.angle": "Inserisci un angolo delle etichette tra −90 e 90 gradi.",
    "hierarchy.style.error.size": "Inserisci una dimensione delle etichette tra 4 e 40 punti.",
    "hierarchy.style.error.first": "Inserisci un numero intero di prima etichetta pari almeno a 1.",
    "hierarchy.style.error.interval": "Inserisci un intervallo intero di etichette tra 0 e 100000.",
    "hierarchy.style.error.distance_order": "Il massimo della distanza deve essere maggiore del minimo.",
    "hierarchy.style.error.step": "Il passo della distanza deve essere maggiore di zero.",
    "hierarchy.style.error.step_budget": "Il passo della distanza produrrebbe più di 200 tacche.",
    "hierarchy.style.error.width": "Inserisci uno spessore dei rami maggiore di 0 e fino a 12 punti.",
    "hierarchy.style.error.opacity": "Inserisci un’opacità tra 0 e 1.",
    "hierarchy.style.error.both_limits": "Inserisci entrambi i limiti di colore, oppure lasciali entrambi automatici.",
    "hierarchy.style.error.color_order": "Il massimo del colore deve essere maggiore del minimo.",
    "hierarchy.style.error.ratio": "Inserisci un rapporto tra 0,05 e 1.",
    "hierarchy.style.error.figure": "Questo grafico non è un clustering gerarchico nativo.",
    "hierarchy.style.error.whole": "Inserisci un numero intero.",
})

# Compare observed distribution with expected: the exact binomial test (0.93). The error texts are the
# English sentences of analisi.parts_of_whole and analisi.exact_binomial, matched by translate_message.
_GOODNESS_EN = {
    "goodness.note.exact": "Exact binomial compares the first observed row with the expected proportion of the first row. "
                           "The two-sided p adds every count that is no more probable than the observed one, so it can "
                           "disagree with the equal-tailed Clopper–Pearson interval.",
    "goodness.note.reset": "Estimated parameters was set back to 0: the exact binomial test estimates none.",
    "goodness.error.fitted": "The exact binomial test does not estimate parameters. "
                             "Set Estimated parameters to 0 or choose Pearson chi-square.",
    "goodness.error.two": "The exact binomial test needs exactly two observed categories. "
                          "Fill two rows or choose Pearson chi-square.",
    "goodness.error.total": "The total count must be from 1 to 10,000,000 for the exact binomial test.",
    "goodness.error.p0": "The expected proportion of the first category must be strictly between 0 and 1.",
    "goodness.error.level": "Choose a confidence level strictly between 0 and 100.",
    "goodness.error.method": "Choose a valid test method.",
    "goodness.error.observed": "Choose a column of observed counts.",
    "goodness.error.expected_column": "Choose a column for Expected values.",
    "goodness.error.separate": "Choose a separate column of expected values.",
    "goodness.error.positive": "Enter a positive expected value for every observed category.",
    "goodness.error.positive_total": "The selected values need a positive total within the numeric range.",
    "goodness.error.sum": "Expected counts must sum to the observed total.",
    "goodness.error.uneven": "The expected values are too uneven to resolve at this precision.",
    "goodness.error.whole": '"{name}" must contain whole, nonnegative counts.',
    "goodness.error.range": "A count exceeds the supported exact integer range.",
    "goodness.error.titles": "Choose an existing row title column.",
    "goodness.error.categories": "Use 2 to 128 categories.",
    "goodness.error.pearson_total": "The total count must be positive and within the exact integer range.",
    "goodness.error.parameters": "Choose a nonnegative parameter count that leaves positive degrees of freedom.",
    "goodness.error.statistic": "The test statistic exceeds the numeric range.",
}
_GOODNESS_IT = {
    "goodness.note.exact": "Il test binomiale esatto confronta la prima riga osservata con la proporzione attesa della "
                           "prima riga. Il p bilaterale somma tutti i conteggi non più probabili di quello osservato, "
                           "quindi può non concordare con l’intervallo di Clopper–Pearson a code uguali.",
    "goodness.note.reset": "I parametri stimati sono stati riportati a 0: il test binomiale esatto non ne stima.",
    "goodness.error.fitted": "Il test binomiale esatto non stima parametri. "
                             "Imposta Parametri stimati a 0 oppure scegli il chi quadrato di Pearson.",
    "goodness.error.two": "Il test binomiale esatto richiede esattamente due categorie osservate. "
                          "Compila due righe oppure scegli il chi quadrato di Pearson.",
    "goodness.error.total": "Per il test binomiale esatto il conteggio totale deve essere da 1 a 10.000.000.",
    "goodness.error.p0": "La proporzione attesa della prima categoria deve essere strettamente compresa tra 0 e 1.",
    "goodness.error.level": "Scegli un livello di confidenza strettamente compreso tra 0 e 100.",
    "goodness.error.method": "Scegli un metodo di test valido.",
    "goodness.error.observed": "Scegli una colonna di conteggi osservati.",
    "goodness.error.expected_column": "Scegli una colonna per i valori attesi.",
    "goodness.error.separate": "Scegli una colonna separata di valori attesi.",
    "goodness.error.positive": "Inserisci un valore atteso positivo per ogni categoria osservata.",
    "goodness.error.positive_total": "I valori scelti richiedono un totale positivo nell’intervallo numerico.",
    "goodness.error.sum": "I conteggi attesi devono sommare al totale osservato.",
    "goodness.error.uneven": "I valori attesi sono troppo diversi per essere risolti con questa precisione.",
    "goodness.error.whole": 'La colonna "{name}" deve contenere conteggi interi non negativi.',
    "goodness.error.range": "Un conteggio supera l’intervallo di interi esatti supportato.",
    "goodness.error.titles": "Scegli una colonna di titoli di riga esistente.",
    "goodness.error.categories": "Usa da 2 a 128 categorie.",
    "goodness.error.pearson_total": "Il conteggio totale deve essere positivo e nell’intervallo di interi esatti.",
    "goodness.error.parameters": "Scegli un numero non negativo di parametri che lasci gradi di libertà positivi.",
    "goodness.error.statistic": "La statistica del test supera l’intervallo numerico.",
}
_EN.update(_GOODNESS_EN)
_IT.update(_GOODNESS_IT)

# Meta-analysis of effect estimates (0.93): captions, choices, notes and the exact engine messages.
from .meta_analysis_text import EN as _META_EN, IT as _META_IT  # noqa: E402

_EN.update(_META_EN)
_IT.update(_META_IT)
for _key, _text in _META_EN.items():
    if _key.startswith(("meta.field.", "meta.choice.", "meta.tab.")):
        KEY_BY_LABEL.setdefault(_text, _key)

# Meta-regression (REML) with moderators (0.121): captions, notes, result words and the exact engine messages.
from .meta_regression_text import EN as _METAREG_EN, IT as _METAREG_IT  # noqa: E402

_EN.update(_METAREG_EN)
_IT.update(_METAREG_IT)
for _key, _text in _METAREG_EN.items():
    if _key == "metareg.method" or _key.startswith(("metareg.field.", "metareg.choice.", "metareg.tab.")):
        KEY_BY_LABEL.setdefault(_text, _key)

# Cochran's Q for repeated binary measures (0.121): captions, notes, result words and the exact engine messages.
from .cochran_q_text import EN as _COCHRAN_EN, IT as _COCHRAN_IT  # noqa: E402

_EN.update(_COCHRAN_EN)
_IT.update(_COCHRAN_IT)
for _key in ("cochran.method", "cochran.name.conditions", "cochran.name.pairwise"):
    KEY_BY_LABEL.setdefault(_COCHRAN_EN[_key], _key)

# Missing data patterns (0.121): captions, notes, result words, detail view and exact engine messages.
from .missing_patterns_text import EN as _MISSING_PATTERNS_EN, IT as _MISSING_PATTERNS_IT  # noqa: E402

_EN.update(_MISSING_PATTERNS_EN)
_IT.update(_MISSING_PATTERNS_IT)
for _key in ("missing_patterns.method", "missing_patterns.menu"):
    KEY_BY_LABEL.setdefault(_MISSING_PATTERNS_EN[_key], _key)

# Fleiss' kappa for three or more ratings per subject: captions, notes, result words and the exact engine messages.
from .fleiss_kappa_text import EN as _FLEISS_EN, IT as _FLEISS_IT  # noqa: E402

_EN.update(_FLEISS_EN)
_IT.update(_FLEISS_IT)
for _key in ("fleiss.method", "fleiss.name.raters", "fleiss.name.categories", "fleiss.field.per_category"):
    KEY_BY_LABEL.setdefault(_FLEISS_EN[_key], _key)

# Fine–Gray regression for competing risks: captions, notes, result words and the exact engine messages.
from .fine_gray_text import EN as _FINE_GRAY_EN, IT as _FINE_GRAY_IT  # noqa: E402

_EN.update(_FINE_GRAY_EN)
_IT.update(_FINE_GRAY_IT)
for _key in ("fg.method", "fg.field.cause", "fg.field.level_order"):
    KEY_BY_LABEL.setdefault(_FINE_GRAY_EN[_key], _key)

# Krippendorff's alpha with missing ratings: captions, notes, result words and the exact engine messages.
from .krippendorff_alpha_text import EN as _KRIPP_EN, IT as _KRIPP_IT  # noqa: E402

_KRIPP_CLASH = sorted(_key for _key in _KRIPP_EN if _key in _EN)
if _KRIPP_CLASH:
    raise RuntimeError("Krippendorff catalog keys already in use: " + ", ".join(_KRIPP_CLASH))
_EN.update(_KRIPP_EN)
_IT.update(_KRIPP_IT)
for _key in ("kripp.method", "kripp.name.metric"):
    KEY_BY_LABEL.setdefault(_KRIPP_EN[_key], _key)

# Exploratory factor analysis: captions, notes, result words and the exact engine messages.
from .factor_analysis_text import EN as _EFA_EN, IT as _EFA_IT  # noqa: E402

_EFA_CLASH = sorted(_key for _key in _EFA_EN if _key in _EN)
if _EFA_CLASH:
    raise RuntimeError("Exploratory factor analysis catalog keys already in use: " + ", ".join(_EFA_CLASH))
_EN.update(_EFA_EN)
_IT.update(_EFA_IT)
KEY_BY_LABEL.setdefault(_EFA_EN["efa.method"], "efa.method")

# Lin's concordance correlation coefficient: captions, notes, result words and the exact engine messages.
from .lin_ccc_text import EN as _LIN_EN, IT as _LIN_IT  # noqa: E402

_LIN_CLASH = sorted(_key for _key in _LIN_EN if _key in _EN)
if _LIN_CLASH:
    raise RuntimeError("Lin's CCC catalog keys already in use: " + ", ".join(_LIN_CLASH))
_EN.update(_LIN_EN)
_IT.update(_LIN_IT)
for _key in ("lin.method", "lin.name.x", "lin.name.y"):
    KEY_BY_LABEL.setdefault(_LIN_EN[_key], _key)

# Distance correlation: captions, notes, result words and the exact engine messages, from a leaf module.
from .distance_correlation_text import EN as _DCOR_EN, IT as _DCOR_IT  # noqa: E402

_DCOR_CLASH = sorted(_key for _key in _DCOR_EN if _key in _EN)
if _DCOR_CLASH:
    raise RuntimeError("Distance correlation catalog keys already in use: " + ", ".join(_DCOR_CLASH))
_EN.update(_DCOR_EN)
_IT.update(_DCOR_IT)
for _key in ("dcor.method", "dcor.name.x", "dcor.name.y", "dcor.field.statistic", "dcor.field.test",
             "dcor.field.show_graph"):
    KEY_BY_LABEL.setdefault(_DCOR_EN[_key], _key)

# Exact sign test: captions, notes, result words and the exact engine messages, from a leaf module.
from .sign_test_text import EN as _SIGN_EN, IT as _SIGN_IT  # noqa: E402

_SIGN_CLASH = sorted(_key for _key in _SIGN_EN if _key in _EN)
if _SIGN_CLASH:
    raise RuntimeError("Exact sign test catalog keys already in use: " + ", ".join(_SIGN_CLASH))
_EN.update(_SIGN_EN)
_IT.update(_SIGN_IT)
KEY_BY_LABEL.setdefault(_SIGN_EN["sign.method"], "sign.method")
# Canonical field names that no caption registers yet (the dialog shows "Row detail table").
for _label, _key in (("Threshold δ", "sign.field.threshold"), ("Row detail", "sign.name.detail")):
    KEY_BY_LABEL.setdefault(_label, _key)

# MANOVA: captions, notes, result words, settings and the engine messages, from a leaf module.
from .manova_text import EN as _MANOVA_EN, IT as _MANOVA_IT  # noqa: E402

_MANOVA_CLASH = sorted(_key for _key in _MANOVA_EN if _key in _EN)
if _MANOVA_CLASH:
    raise RuntimeError("MANOVA catalog keys already in use: " + ", ".join(_MANOVA_CLASH))
_EN.update(_MANOVA_EN)
_IT.update(_MANOVA_IT)
KEY_BY_LABEL.setdefault(_MANOVA_EN["manova.method"], "manova.method")
for _key in ("manova.field.factor_a", "manova.label.factor_b", "manova.field.interaction", "manova.field.statistic",
             "manova.field.matrices"):
    KEY_BY_LABEL.setdefault(_MANOVA_EN[_key], _key)  # recipe field names, English text identical to the field

# XY traces per replicate: captions, notes, sheet, headers, notices and engine messages, from a leaf module.
from .replicate_traces_text import EN as _XYTRACES_EN, IT as _XYTRACES_IT  # noqa: E402

_XYTRACES_CLASH = sorted(_key for _key in _XYTRACES_EN if _key in _EN)
if _XYTRACES_CLASH:
    raise RuntimeError("XY traces catalog keys already in use: " + ", ".join(_XYTRACES_CLASH))
_EN.update(_XYTRACES_EN)
_IT.update(_XYTRACES_IT)
KEY_BY_LABEL.setdefault(_XYTRACES_EN["xytraces.method"], "xytraces.method")
for _key in ("xytraces.sheet.Replicate values", "xytraces.choice.points_and_lines",
             "xytraces.field.draw", "xytraces.recipe.x_identity",
             "xytraces.recipe.hidden_replicates", "xytraces.recipe.lines"):
    KEY_BY_LABEL.setdefault(_XYTRACES_EN[_key], _key)

# Shewhart control charts: captions, notes, sheet names, graph text, words and engine messages, from a leaf module.
from .control_chart_text import EN as _SPC_EN, IT as _SPC_IT  # noqa: E402

_SPC_CLASH = sorted(_key for _key in _SPC_EN if _key in _EN)
if _SPC_CLASH:
    raise RuntimeError("Control chart catalog keys already in use: " + ", ".join(_SPC_CLASH))
_EN.update(_SPC_EN)
_IT.update(_SPC_IT)
KEY_BY_LABEL.setdefault(_SPC_EN["spc.method"], "spc.method")
KEY_BY_LABEL.setdefault(_SPC_EN["spc.notice.zero"], "spc.notice.zero")
# Canonical field names of the recipe, as messages and the recipe view name them.
for _label, _key in (("Shewhart control charts", "spc.method"), ("Chart", "spc.field.chart"),
                     ("Measurement", "spc.field.values"), ("Phase column", "spc.field.phase"),
                     ("Reference phase", "spc.field.reference"), ("Monitoring phase", "spc.field.monitoring"),
                     ("Order", "spc.field.order"), ("Subgroup", "spc.field.subgroup"),
                     ("Subgroup size n", "spc.field.size"), ("Eight on one side", "spc.name.rule8"),
                     ("Individuals and moving range (I–MR)", "spc.choice.imr"),
                     ("Subgroup mean and range (X̄–R)", "spc.choice.xbar")):
    KEY_BY_LABEL.setdefault(_label, _key)

# Crossed Gage R&R study: captions, notes, sheet names, graph text, words and engine messages, from a leaf module.
from .gage_rr_text import EN as _GRR_EN, IT as _GRR_IT  # noqa: E402

_GRR_CLASH = sorted(_key for _key in _GRR_EN if _key in _EN)
if _GRR_CLASH:
    raise RuntimeError("Gage R&R catalog keys already in use: " + ", ".join(_GRR_CLASH))
_EN.update(_GRR_EN)
_IT.update(_GRR_IT)
KEY_BY_LABEL.setdefault(_GRR_EN["grr.method"], "grr.method")
# Canonical field names of the recipe, as messages and the recipe view name them.
for _label, _key in (("Measurement system study (Gage R&R)", "grr.method"), ("Part", "grr.field.part"),
                     ("Operator", "grr.field.operator"), ("Replicate", "grr.name.replicate"),
                     ("Gage R&R model", "grr.label.model"), ("Study variation multiplier k", "grr.name.k"),
                     ("Lower specification limit", "grr.name.lsl"), ("Upper specification limit", "grr.name.usl"),
                     ("With part × operator interaction", "grr.choice.interaction"),
                     ("Additive (no interaction)", "grr.choice.additive"),
                     ("Gage R&R components graph", "grr.graph.components_method"),
                     ("Gage R&R interaction graph", "grr.graph.interaction_method"),
                     ("Gage R&R design", "grr.name.design"), ("Crossed", "grr.choice.crossed"),
                     ("Nested", "grr.choice.nested"),
                     ("Part codes are local to each operator", "grr.name.local_codes"),
                     ("Gage R&R nested measurements graph", "grr.graph.nested_method")):
    KEY_BY_LABEL.setdefault(_label, _key)

# Process capability: captions, notes, sheet names, graph text, words and engine messages, from a leaf module.
from .process_capability_text import EN as _PCAP_EN, IT as _PCAP_IT  # noqa: E402

_PCAP_CLASH = sorted(_key for _key in _PCAP_EN if _key in _EN)
if _PCAP_CLASH:
    raise RuntimeError("Process capability catalog keys already in use: " + ", ".join(_PCAP_CLASH))
_EN.update(_PCAP_EN)
_IT.update(_PCAP_IT)
for _key in ("pcap.method", "pcap.graph.method", "pcap.notice.reading", "pcap.notice.no_within",
             "pcap.notice.zero_within", "pcap.notice.zero_overall"):
    KEY_BY_LABEL.setdefault(_PCAP_EN[_key], _key)

# Subgroup mode of Meta-analysis of effect estimates: captions, choices, notes, graph text and engine messages.
from .meta_subgroups_text import EN as _METASUB_EN, IT as _METASUB_IT  # noqa: E402

_METASUB_CLASH = sorted(_key for _key in _METASUB_EN if _key in _EN)
if _METASUB_CLASH:
    raise RuntimeError("Subgroup meta-analysis catalog keys already in use: " + ", ".join(_METASUB_CLASH))
_EN.update(_METASUB_EN)
_IT.update(_METASUB_IT)
for _key, _text in _METASUB_EN.items():
    if _key.startswith(("metasub.field.", "metasub.choice.")):
        KEY_BY_LABEL.setdefault(_text, _key)

# Cumulative mode of Meta-analysis of effect estimates: captions, choices, notes, graph text and engine messages.
from .meta_cumulative_text import EN as _METACUM_EN, IT as _METACUM_IT  # noqa: E402

_METACUM_CLASH = sorted(_key for _key in _METACUM_EN if _key in _EN)
if _METACUM_CLASH:
    raise RuntimeError("Cumulative meta-analysis catalog keys already in use: " + ", ".join(_METACUM_CLASH))
_EN.update(_METACUM_EN)
_IT.update(_METACUM_IT)
for _key, _text in _METACUM_EN.items():
    if _key.startswith(("metacum.field.", "metacum.choice.")) or _key == "metacum.method":
        KEY_BY_LABEL.setdefault(_text, _key)

# PERMANOVA: captions, notes, result words and the exact engine messages, from a leaf module.
from .permanova_text import EN as _PERMANOVA_EN, IT as _PERMANOVA_IT  # noqa: E402

_PERMANOVA_CLASH = sorted(_key for _key in _PERMANOVA_EN if _key in _EN)
if _PERMANOVA_CLASH:
    raise RuntimeError("PERMANOVA catalog keys already in use: " + ", ".join(_PERMANOVA_CLASH))
_EN.update(_PERMANOVA_EN)
_IT.update(_PERMANOVA_IT)
for _key in ("permanova.method", "permanova.name.responses", "permanova.name.factor", "permanova.name.p_value",
             "permanova.field.distance", "permanova.field.permutations", "permanova.field.seed"):
    KEY_BY_LABEL.setdefault(_PERMANOVA_EN[_key], _key)

# Principal coordinates and PERMDISP: captions, notes, words, graph text and the exact engine messages, from a leaf
# module.
from .pcoa_text import EN as _PCOA_EN, IT as _PCOA_IT  # noqa: E402

_PCOA_CLASH = sorted(_key for _key in _PCOA_EN if _key in _EN)
if _PCOA_CLASH:
    raise RuntimeError("PCoA catalog keys already in use: " + ", ".join(_PCOA_CLASH))
_EN.update(_PCOA_EN)
_IT.update(_PCOA_IT)
# The method and the canonical field names of the recipe (English text identical to the field).
for _key in ("pcoa.method", "pcoa.name.variables", "pcoa.name.group", "pcoa.name.block", "pcoa.name.test",
             "pcoa.name.bias", "pcoa.name.center", "pcoa.name.scheme", "pcoa.name.method", "pcoa.name.pairs",
             "pcoa.name.reference",
             "pcoa.name.linked", "pcoa.field.distance", "pcoa.field.permutations", "pcoa.field.seed",
             "pcoa.graph.method_ordination", "pcoa.graph.method_dispersion", "pcoa.graph.field.x", "pcoa.graph.field.y",
             "pcoa.graph.name.centroids", "pcoa.graph.name.segments"):
    KEY_BY_LABEL.setdefault(_PCOA_EN[_key], _key)

# K-medoids (PAM): captions, notes, words, graph text and the exact engine messages, from a leaf module.
from .kmedoids_text import EN as _KMEDOIDS_EN, IT as _KMEDOIDS_IT  # noqa: E402

_KMEDOIDS_CLASH = sorted(_key for _key in _KMEDOIDS_EN if _key in _EN)
if _KMEDOIDS_CLASH:
    raise RuntimeError("K-medoids catalog keys already in use: " + ", ".join(_KMEDOIDS_CLASH))
_EN.update(_KMEDOIDS_EN)
_IT.update(_KMEDOIDS_IT)
# The method, the graphs and the canonical field names of the recipe (English text identical to the field).
for _key in ("kmedoids.method", "kmedoids.name.variables", "kmedoids.name.id", "kmedoids.name.k",
             "kmedoids.name.distance", "kmedoids.name.assignment_graph", "kmedoids.name.silhouette_graph",
             "kmedoids.name.graph_x", "kmedoids.name.graph_y", "kmedoids.graph.method_assignment",
             "kmedoids.graph.method_silhouette", "kmedoids.graph.field.x", "kmedoids.graph.field.y",
             "kmedoids.graph.name.medoids"):
    KEY_BY_LABEL.setdefault(_KMEDOIDS_EN[_key], _key)

# Factorial PERMANOVA: captions, notes, result words and the exact engine messages, from a leaf module.
from .permanova_factorial_text import EN as _PFACT_EN, IT as _PFACT_IT  # noqa: E402

_PFACT_CLASH = sorted(_key for _key in _PFACT_EN if _key in _EN)
if _PFACT_CLASH:
    raise RuntimeError("Factorial PERMANOVA catalog keys already in use: " + ", ".join(_PFACT_CLASH))
_EN.update(_PFACT_EN)
_IT.update(_PFACT_IT)
for _key in ("pfact.method", "pfact.name.factor_a", "pfact.name.factor_b", "pfact.name.model"):
    KEY_BY_LABEL.setdefault(_PFACT_EN[_key], _key)

# HC3 robust inference of the Multifactor ANOVA: field, choices, sheets, headers, words and messages.
from .anova_hc3_text import EN as _HC3_EN, IT as _HC3_IT  # noqa: E402

_HC3_CLASH = sorted(_key for _key in _HC3_EN if _key in _EN)
if _HC3_CLASH:
    raise RuntimeError("HC3 robust inference catalog keys already in use: " + ", ".join(_HC3_CLASH))
_EN.update(_HC3_EN)
_IT.update(_HC3_IT)
KEY_BY_LABEL.setdefault(_HC3_EN["anova.hc3.field"], "anova.hc3.field")

# The recipe names also serve as captions in generic configuration views.
for _key, _en, _it in (
    ("missing_patterns.name.row_id", "Row ID", "Identificativo di riga"),
    ("missing_patterns.name.max_plotted", "Max plotted patterns", "Massimo numero di pattern nel grafico"),
    ("kripp.name.period", "Period", "Periodo"),
    ("lin.name.id", "Row identifier", "Identificativo di riga"),
    ("efa.name.rotation", "Rotation", "Rotazione"),
    ("efa.name.tolerance", "Varimax tolerance", "Tolleranza Varimax"),
    ("efa.name.scores", "Factor scores", "Punteggi fattoriali"),
    ("efa.name.show_graph", "Show scree plot", "Mostra lo scree plot"),
    ("efa.name.power", "Promax power", "Potenza Promax"),
    ("efa.name.parallel", "Parallel analysis", "Analisi parallela"),
    ("efa.name.simulations", "Simulations", "Simulazioni"),
    ("efa.name.percentile", "Percentile", "Percentile"),
    ("efa.name.seed", "Seed", "Seme"),
    ("parallel.name.id", "ID column", "Colonna identificativa"),
    ("parallel.name.display_limit", "Display limit", "Limite di visualizzazione"),
):
    _EN[_key] = _en
    _IT[_key] = _it
    KEY_BY_LABEL.setdefault(_en, _key)

# Time-dependent ROC for survival data: captions, notes, result words and the exact engine messages.
from .time_roc_text import EN as _TIME_ROC_EN, IT as _TIME_ROC_IT  # noqa: E402

_EN.update(_TIME_ROC_EN)
_IT.update(_TIME_ROC_IT)
KEY_BY_LABEL.setdefault(_TIME_ROC_EN["troc.method"], "troc.method")
KEY_BY_LABEL.setdefault("Time-dependent AUC graph", "troc.auc_graph")
for _key in ("troc.field.id", "troc.field.horizons", "troc.field.bootstrap", "troc.direction.higher_word"):
    KEY_BY_LABEL.setdefault(_TIME_ROC_EN[_key], _key)

# Paired comparison of two time-dependent AUCs: captions, notes, result words and the exact engine messages.
from .time_roc_compare_text import EN as _TROC_PAIR_EN, IT as _TROC_PAIR_IT  # noqa: E402

_TROC_PAIR_CLASH = sorted(_key for _key in _TROC_PAIR_EN if _key in _EN)
if _TROC_PAIR_CLASH:
    raise RuntimeError("Time-dependent AUC comparison catalog keys already in use: " + ", ".join(_TROC_PAIR_CLASH))
_EN.update(_TROC_PAIR_EN)
_IT.update(_TROC_PAIR_IT)
for _key in ("trocc.method", "trocc.auc_graph", "trocc.field.score_a", "trocc.field.score_b"):
    KEY_BY_LABEL.setdefault(_TROC_PAIR_EN[_key], _key)

# Heterogeneous REML covariances (CSH, ARH1, UN): dialog notes, result sheets, headers, reasons and messages.
from .mixed_covariance_text import EN as _MIXED_COVARIANCE_EN, IT as _MIXED_COVARIANCE_IT  # noqa: E402

_MIXED_COVARIANCE_CLASH = sorted(_key for _key in _MIXED_COVARIANCE_EN if _key in _EN)
if _MIXED_COVARIANCE_CLASH:
    raise RuntimeError("Mixed covariance catalog keys already in use: " + ", ".join(_MIXED_COVARIANCE_CLASH))
_EN.update(_MIXED_COVARIANCE_EN)
_IT.update(_MIXED_COVARIANCE_IT)

# Analyze → Data Processing → Reshape long and wide (analisi.reshape_long_wide, 0.96).
from .reshape_long_wide_text import EN as _RESHAPE_EN, IT as _RESHAPE_IT  # noqa: E402

_EN.update(_RESHAPE_EN)
_IT.update(_RESHAPE_IT)
for _key, _text in _RESHAPE_EN.items():
    if _key == "reshape.method" or _key.startswith("reshape.field."):
        KEY_BY_LABEL.setdefault(_text, _key)

# Analyze → Data Processing → Pivot table (analisi.pivot_table): captions, sheets, words and engine messages.
from .pivot_table_text import EN as _PIVOT_EN, IT as _PIVOT_IT  # noqa: E402

_PIVOT_CLASH = sorted(_key for _key in _PIVOT_EN if _key in _EN)
if _PIVOT_CLASH:
    raise RuntimeError("Pivot table catalog keys already in use: " + ", ".join(_PIVOT_CLASH))
_EN.update(_PIVOT_EN)
_IT.update(_PIVOT_IT)
for _key in ("pivot.method", "pivot.field.rows", "pivot.field.column", "pivot.field.measures", "pivot.field.missing",
             "pivot.field.total_row", "pivot.field.total_column"):
    KEY_BY_LABEL.setdefault(_PIVOT_EN[_key], _key)

# Linked secondary axes (analisi.linked_axes): the editor captions, notes and the exact engine messages.
from .linked_axes_text import EN as _LINKED_EN, IT as _LINKED_IT  # noqa: E402

_EN.update(_LINKED_EN)
_IT.update(_LINKED_IT)

# Formatting of single points (analisi.point_style): messages, reasons and Inspector captions.
from .point_style_text import EN as _POINT_EN, IT as _POINT_IT  # noqa: E402

_EN.update(_POINT_EN)
_IT.update(_POINT_IT)

# Labels of the observations (analisi.observation_labels): messages, reasons and Inspector captions.
from .observation_label_text import EN as _LABEL_EN, IT as _LABEL_IT  # noqa: E402

_EN.update(_LABEL_EN)
_IT.update(_LABEL_IT)

# Yuen's trimmed-mean test (analisi.yuen): captions, the dialog note and the exact engine messages.
from .yuen_text import EN as _YUEN_EN, IT as _YUEN_IT  # noqa: E402

_EN.update(_YUEN_EN)
_IT.update(_YUEN_IT)
for _key, _text in _YUEN_EN.items():
    if _key == "yuen.method" or _key.startswith(("yuen.field.", "yuen.tab.")):
        KEY_BY_LABEL.setdefault(_text, _key)

# Brunner–Munzel test (analisi.brunner_munzel): captions, the dialog note and the exact engine messages.
from .brunner_munzel_text import EN as _BM_EN, IT as _BM_IT  # noqa: E402

_EN.update(_BM_EN)
_IT.update(_BM_IT)
for _key, _text in _BM_EN.items():
    if _key == "bm.method" or _key.startswith(("bm.field.", "bm.tab.", "bm.choice.")):
        KEY_BY_LABEL.setdefault(_text, _key)

# Mood median test (analisi.mood_median): captions, the dialog note and the exact engine messages.
from .mood_median_text import EN as _MOOD_EN, IT as _MOOD_IT  # noqa: E402

_EN.update(_MOOD_EN)
_IT.update(_MOOD_IT)
for _key, _text in _MOOD_EN.items():
    if _key == "mood.method" or _key.startswith(("mood.field.", "mood.tab.", "mood.choice.")):
        KEY_BY_LABEL.setdefault(_text, _key)

# Rank and paired-difference plots for Mann–Whitney and Wilcoxon signed-rank.
from .rank_graphs_text import EN as _RANK_GRAPH_EN, IT as _RANK_GRAPH_IT  # noqa: E402

_EN.update(_RANK_GRAPH_EN)
_IT.update(_RANK_GRAPH_IT)
for _key, _text in _RANK_GRAPH_EN.items():
    if _key.startswith(("rank.field.", "rank.choice.")):
        KEY_BY_LABEL.setdefault(_text, _key)

# Supplementary observations of a PCA: captions, hints, result labels and engine messages in a leaf module. Only the
# recipe field names join the label map, so ui(field) names them in the active language.
from .pca_supplementary_text import EN as _PCA_SUPP_EN, IT as _PCA_SUPP_IT  # noqa: E402

_EN.update(_PCA_SUPP_EN)
_IT.update(_PCA_SUPP_IT)
for _key in ("pca.supp.field.enable", "pca.supp.field.sheet", "pca.supp.field.columns", "pca.supp.field.label",
             "pca.supp.field.graph"):
    KEY_BY_LABEL.setdefault(_PCA_SUPP_EN[_key], _key)

# New observations of a K-means fit: the same layout as the supplementary observations of a PCA.
from .kmeans_new_observations_text import EN as _KMEANS_NEW_EN, IT as _KMEANS_NEW_IT  # noqa: E402

_EN.update(_KMEANS_NEW_EN)
_IT.update(_KMEANS_NEW_IT)
for _key in ("kmeans.new.field.enable", "kmeans.new.field.sheet", "kmeans.new.field.columns",
             "kmeans.new.field.label", "kmeans.new.field.detail"):
    KEY_BY_LABEL.setdefault(_KMEANS_NEW_EN[_key], _key)

# External validation of a Cox model: the Validation page, its sheets, linked graphs and the exact engine messages.
from .cox_validation_text import EN as _COXVAL_EN, IT as _COXVAL_IT  # noqa: E402

_COXVAL_CLASH = sorted(_key for _key in _COXVAL_EN if _key in _EN)
if _COXVAL_CLASH:
    raise RuntimeError("Cox validation catalog keys already in use: " + ", ".join(_COXVAL_CLASH))
_EN.update(_COXVAL_EN)
_IT.update(_COXVAL_IT)
for _key in _COXVAL_EN:
    if _key.startswith("coxval.field.") and _key != "coxval.field.tab":
        KEY_BY_LABEL.setdefault(_COXVAL_EN[_key], _key)
KEY_BY_LABEL.setdefault(_COXVAL_EN["coxval.calibration_graph"], "coxval.calibration_graph")
KEY_BY_LABEL.setdefault(_COXVAL_EN["coxval.brier_graph"], "coxval.brier_graph")

from .scatter_matrix_catalog import EN as _SCATTER_EN, IT as _SCATTER_IT  # noqa: E402

_EN.update(_SCATTER_EN)
_IT.update(_SCATTER_IT)
for _key, _text in _SCATTER_EN.items():
    if _key.startswith(("scatter_matrix.field.", "scatter_matrix.choice.")):
        KEY_BY_LABEL.setdefault(_text, _key)

# Jonckheere–Terpstra: captions and the exact engine messages. Only the method and its recipe fields join the
# label map, so a shared English word such as Response keeps the caption it already had.
from .jonckheere_terpstra_text import EN as _JT_EN, IT as _JT_IT  # noqa: E402

_EN.update(_JT_EN)
_IT.update(_JT_IT)
for _key in ("jt.method", "jt.field.format", "jt.field.columns", "jt.field.response", "jt.field.group",
             "jt.field.order", "jt.field.alternative", "jt.field.method", "jt.field.permutations", "jt.field.seed"):
    KEY_BY_LABEL.setdefault(_JT_EN[_key], _key)

# Page's test for ordered repeated measures. Only the method and its recipe fields join the label map,
# so a shared English word such as Exact keeps the caption it already had.
from .page_ordered_text import EN as _PAGE_EN, IT as _PAGE_IT  # noqa: E402

_EN.update(_PAGE_EN)
_IT.update(_PAGE_IT)
for _key in ("page.method", "page.field.conditions", "page.field.method"):
    KEY_BY_LABEL.setdefault(_PAGE_EN[_key], _key)

# Paired nominal comparisons: captions and the exact engine messages. Only the method and its recipe
# fields join the label map, so a shared English choice such as Observations keeps the caption it already had.
from .nominal_paired_text import EN as _NOMINAL_EN, IT as _NOMINAL_IT  # noqa: E402

_EN.update(_NOMINAL_EN)
_IT.update(_NOMINAL_IT)
for _key in ("nominal.method", "nominal.field.format", "nominal.field.before", "nominal.field.after",
             "nominal.field.order", "nominal.field.rows", "nominal.field.counts"):
    KEY_BY_LABEL.setdefault(_NOMINAL_EN[_key], _key)

# Skillings–Mack. Only the method and its recipe fields join the label map, so a shared English
# word such as Automatic or Seed keeps the caption it already had.
from .skillings_mack_text import EN as _SM_EN, IT as _SM_IT  # noqa: E402

_EN.update(_SM_EN)
_IT.update(_SM_IT)
for _key in ("sm.method", "sm.field.block", "sm.field.conditions", "sm.field.method",
             "sm.field.permutations", "sm.field.seed"):
    KEY_BY_LABEL.setdefault(_SM_EN[_key], _key)

# Quade's test. Only the method and its recipe fields join the label map, so a shared English
# word such as Automatic or Seed keeps the caption it already had.
from .quade_text import EN as _QUADE_EN, IT as _QUADE_IT  # noqa: E402

_EN.update(_QUADE_EN)
_IT.update(_QUADE_IT)
for _key in ("quade.method", "quade.field.block", "quade.field.conditions", "quade.field.method",
             "quade.field.permutations", "quade.field.seed"):
    KEY_BY_LABEL.setdefault(_QUADE_EN[_key], _key)

# Generalized ESD (Rosner). Only the method and its recipe fields join the label map.
from .rosner_esd_text import EN as _ROSNER_EN, IT as _ROSNER_IT  # noqa: E402

_EN.update(_ROSNER_EN)
_IT.update(_ROSNER_IT)
for _key in ("rosner.method", "rosner.field.columns", "rosner.field.titles", "rosner.field.suspects",
             "rosner.field.alpha", "rosner.action.source", "rosner.note.small_n", "rosner.status.no_source"):
    KEY_BY_LABEL.setdefault(_ROSNER_EN[_key], _key)

# Exact conditional Cochran–Armitage. Normal, Two-sided, Event and Level order keep their captions.
from .trend_text import EN as _TREND_EN, IT as _TREND_IT  # noqa: E402

_EN.update(_TREND_EN)
_IT.update(_TREND_IT)
for _key in ("trend.field.method", "trend.field.alternative"):
    KEY_BY_LABEL.setdefault(_TREND_EN[_key], _key)

# van Elteren. Only the method and the fields that are not already catalogued join the label map.
from .van_elteren_text import EN as _VE_EN, IT as _VE_IT  # noqa: E402

_EN.update(_VE_EN)
_IT.update(_VE_IT)
for _key in ("ve.method", "ve.field.response", "ve.field.group", "ve.field.stratum", "ve.field.first",
             "ve.field.alternative", "ve.field.method"):
    KEY_BY_LABEL.setdefault(_VE_EN[_key], _key)

# Lepage. Shared words such as Response, Group, Seed and Exact keep the caption they already had.
from .lepage_text import EN as _LEPAGE_EN, IT as _LEPAGE_IT  # noqa: E402

_EN.update(_LEPAGE_EN)
_IT.update(_LEPAGE_IT)
for _key in ("lepage.method", "lepage.field.format", "lepage.field.first", "lepage.field.second",
             "lepage.field.response", "lepage.field.group", "lepage.field.first_group",
             "lepage.field.method", "lepage.field.permutations", "lepage.field.seed"):
    KEY_BY_LABEL.setdefault(_LEPAGE_EN[_key], _key)

# Ansari–Bradley. Shared field names and the words Automatic, Exact, Normal and Monte Carlo stay as they are.
from .ansari_bradley_text import EN as _ANSARI_EN, IT as _ANSARI_IT  # noqa: E402

_EN.update(_ANSARI_EN)
_IT.update(_ANSARI_IT)
for _key in ("ansari.method",):
    KEY_BY_LABEL.setdefault(_ANSARI_EN[_key], _key)

# k-sample Anderson–Darling. Shared captions such as Response, Seed and Exact keep their existing keys.
from .anderson_darling_text import EN as _ADK_EN, IT as _ADK_IT  # noqa: E402

_EN.update(_ADK_EN)
_IT.update(_ADK_IT)
for _key, _field in (
    ("adk.method", "adk.method"),
    ("adk.field.format", "adk.field.format"),
    ("adk.field.response", "adk.field.response"),
    ("adk.field.group", "adk.field.group"),
    ("adk.field.variables", "adk.field.variables"),
    ("adk.field.order", "adk.field.order"),
    ("adk.field.method", "adk.field.method"),
    ("adk.field.permutations", "adk.field.permutations"),
    ("adk.field.seed", "adk.field.seed"),
    ("adk.field.pairs", "adk.field.pairs"),
    ("adk.field.selected", "adk.field.selected"),
    ("adk.field.graph", "adk.field.graph"),
    ("adk.field.axis", "adk.field.axis"),
    ("adk.field.band", "adk.field.band"),
    ("adk.field.level", "adk.field.level"),
):
    KEY_BY_LABEL.setdefault(_ADK_EN[_key], _field)

# Plot insets (analisi.plot_insets): editor captions, notes and exact engine messages.
from .plot_insets_text import EN as _INSETS_EN, IT as _INSETS_IT  # noqa: E402

_EN.update(_INSETS_EN)
_IT.update(_INSETS_IT)

# PLS regression: captions, hints, result labels, graph text and engine messages, from a leaf module.
from .pls_regression_text import EN as _PLS_EN, IT as _PLS_IT  # noqa: E402

_PLS_CLASH = sorted(_key for _key in _PLS_EN if _key in _EN)
if _PLS_CLASH:
    raise RuntimeError("PLS catalog keys already in use: " + ", ".join(_PLS_CLASH))
_EN.update(_PLS_EN)
_IT.update(_PLS_IT)
# The method, the recipe fields and their choices join the label map so that ui() translates them (English text
# identical to the label).
for _key in ("pls.method", "pls.field.response", "pls.field.predictors", "pls.field.labels", "pls.field.scaling",
             "pls.field.choice", "pls.field.components", "pls.field.assignment", "pls.field.folds", "pls.field.seed",
             "pls.field.fold_column", "pls.field.loadings", "pls.field.scores", "pls.field.linked",
             "pls.field.sheet", "pls.field.columns", "pls.field.sheet_labels", "pls.graph.observed_method",
             "pls.graph.rmsecv_method", "pls.choice.Centre only", "pls.choice.Standardize", "pls.choice.Fixed number",
             "pls.choice.Random with seed", "pls.choice.X weights (W)", "pls.choice.X loadings (P)",
             "pls.choice.X rotations (W*)"):
    KEY_BY_LABEL.setdefault(_PLS_EN[_key], _key)
KEY_BY_LABEL.setdefault(_PLS_EN["pls.value.Cross-validation"], "pls.value.Cross-validation")

# Ridge regression: captions, hints, result labels, graph text and engine messages, from a leaf module.
from .ridge_regression_text import EN as _RIDGE_EN, IT as _RIDGE_IT  # noqa: E402

_RIDGE_CLASH = sorted(_key for _key in _RIDGE_EN if _key in _EN)
if _RIDGE_CLASH:
    raise RuntimeError("Ridge catalog keys already in use: " + ", ".join(_RIDGE_CLASH))
_EN.update(_RIDGE_EN)
_IT.update(_RIDGE_IT)
# The method, the graph and the recipe fields join the label map so that ui() translates them (English text identical
# to the field).
for _key in ("ridge.method", "ridge.graph.method", "ridge.field.response", "ridge.field.predictors",
             "ridge.field.labels", "ridge.field.standardize", "ridge.field.choice", "ridge.field.lambda",
             "ridge.field.lambdas", "ridge.field.folds", "ridge.field.seed", "ridge.field.linked"):
    KEY_BY_LABEL.setdefault(_RIDGE_EN[_key], _key)

# Mann–Kendall trend: captions, notes, result words and the exact engine messages, from a leaf module.
from .mann_kendall_text import EN as _MK_EN, IT as _MK_IT  # noqa: E402

_MK_CLASH = sorted(_key for _key in _MK_EN if _key in _EN)
if _MK_CLASH:
    raise RuntimeError("Mann–Kendall catalog keys already in use: " + ", ".join(_MK_CLASH))
_EN.update(_MK_EN)
_IT.update(_MK_IT)
KEY_BY_LABEL.setdefault(_MK_EN["mk.method"], "mk.method")
for _label, _key in (("Response", "mk.field.response"), ("Time", "mk.field.time"),
                     ("Row identifier", "mk.field.id"), ("p-value method", "mk.field.method"),
                     ("Alternative", "mk.field.alternative"), ("Sen slope", "mk.field.sen"),
                     ("Automatic", "mk.choice.automatic"), ("Exact", "mk.choice.exact"),
                     ("Normal", "mk.choice.normal"), ("Increasing", "mk.choice.increasing"),
                     ("Decreasing", "mk.choice.decreasing"), ("Two-sided", "mk.choice.two")):
    KEY_BY_LABEL.setdefault(_label, _key)

# Binary ridge logistic regression: captions, hints, result labels, graph text and engine messages, from a leaf module.
from .ridge_logit_text import EN as _RLOGIT_EN, IT as _RLOGIT_IT  # noqa: E402

_RLOGIT_CLASH = sorted(_key for _key in _RLOGIT_EN if _key in _EN)
if _RLOGIT_CLASH:
    raise RuntimeError("Ridge logistic catalog keys already in use: " + ", ".join(_RLOGIT_CLASH))
_EN.update(_RLOGIT_EN)
_IT.update(_RLOGIT_IT)
# The method, the graph and the recipe fields join the label map so that ui() translates them (English text identical
# to the field).
for _key in ("rlogit.method", "rlogit.graph.method", "rlogit.field.response", "rlogit.field.event",
             "rlogit.field.predictors", "rlogit.field.labels", "rlogit.field.standardize", "rlogit.field.choice",
             "rlogit.field.lambda", "rlogit.field.lambdas", "rlogit.field.folds", "rlogit.field.seed",
             "rlogit.field.linked", "rlogit.field.sheet", "rlogit.field.columns", "rlogit.field.sheet_labels"):
    KEY_BY_LABEL.setdefault(_RLOGIT_EN[_key], _key)

# Elastic net regression: captions, hints, result labels, graph text and engine messages, from a leaf module.
from .elastic_net_text import EN as _ENET_EN, IT as _ENET_IT  # noqa: E402

_ENET_CLASH = sorted(_key for _key in _ENET_EN if _key in _EN)
if _ENET_CLASH:
    raise RuntimeError("Elastic net catalog keys already in use: " + ", ".join(_ENET_CLASH))
_EN.update(_ENET_EN)
_IT.update(_ENET_IT)
# The method, the graphs and the recipe fields join the label map so that ui() translates them (English text identical
# to the field).
for _key in ("enet.method", "enet.graph.path_method", "enet.graph.mse_method", "enet.field.response",
             "enet.field.predictors", "enet.field.labels", "enet.field.alpha", "enet.field.standardize",
             "enet.field.choice", "enet.field.lambda", "enet.field.lambdas", "enet.field.assignment",
             "enet.field.folds", "enet.field.seed", "enet.field.fold_column", "enet.field.rule", "enet.field.linked",
             "enet.field.sheet", "enet.field.columns", "enet.field.sheet_labels"):
    KEY_BY_LABEL.setdefault(_ENET_EN[_key], _key)

# Binary elastic net logistic regression: captions, hints, result labels, graph text and engine messages, from a leaf
# module.
from .enet_logit_text import EN as _ELOGIT_EN, IT as _ELOGIT_IT  # noqa: E402

_ELOGIT_CLASH = sorted(_key for _key in _ELOGIT_EN if _key in _EN)
if _ELOGIT_CLASH:
    raise RuntimeError("Elastic net logistic catalog keys already in use: " + ", ".join(_ELOGIT_CLASH))
_EN.update(_ELOGIT_EN)
_IT.update(_ELOGIT_IT)
# The method, the graph and the recipe fields join the label map so that ui() translates them (English text identical
# to the field; a field already mapped by an earlier analysis keeps that caption).
for _key in ("elogit.method", "elogit.graph.method", "elogit.field.response", "elogit.field.event",
             "elogit.field.predictors", "elogit.field.labels", "elogit.field.alpha", "elogit.field.choice",
             "elogit.field.lambda", "elogit.field.lambdas", "elogit.field.assignment", "elogit.field.folds",
             "elogit.field.seed", "elogit.field.fold_column", "elogit.field.linked", "elogit.field.sheet",
             "elogit.field.columns", "elogit.field.sheet_labels"):
    KEY_BY_LABEL.setdefault(_ELOGIT_EN[_key], _key)

# Paired rank permutations on Friedman. Shared words such as Automatic, Exact, Seed and Holm keep their captions.
from .friedman_pairs_text import EN as _FRP_EN, IT as _FRP_IT  # noqa: E402

_FRP_CLASH = sorted(_key for _key in _FRP_EN if _key in _EN)
if _FRP_CLASH:
    raise RuntimeError("Friedman paired-permutation catalog keys already in use: " + ", ".join(_FRP_CLASH))
_EN.update(_FRP_EN)
_IT.update(_FRP_IT)
for _key in ("frp.field.method", "frp.field.calculation", "frp.field.replications", "frp.field.seed",
             "frp.choice.dunn", "frp.choice.paired"):
    KEY_BY_LABEL.setdefault(_FRP_EN[_key], _key)

# Stratified 2×2 tables. Shared words such as Automatic, Two-sided and Group keep their captions.
from .cmh_strata_text import EN as _CMH_EN, IT as _CMH_IT  # noqa: E402

_CMH_CLASH = sorted(_key for _key in _CMH_EN if _key in _EN)
if _CMH_CLASH:
    raise RuntimeError("Stratified 2×2 catalog keys already in use: " + ", ".join(_CMH_CLASH))
_EN.update(_CMH_EN)
_IT.update(_CMH_IT)
for _key in ("cmh.method", "cmh.field.input", "cmh.field.stratum", "cmh.field.a", "cmh.field.b", "cmh.field.c",
             "cmh.field.d", "cmh.field.group", "cmh.field.outcome", "cmh.field.exposed", "cmh.field.event",
             "cmh.field.swap", "cmh.field.homogeneity_label", "cmh.field.homogeneity", "cmh.field.method",
             "cmh.field.alternative"):
    KEY_BY_LABEL.setdefault(_CMH_EN[_key], _key)

# Hodges–Lehmann estimate on Mann–Whitney.
from .hodges_lehmann_text import EN as _HL_EN, IT as _HL_IT  # noqa: E402

_HL_CLASH = sorted(_key for _key in _HL_EN if _key in _EN)
if _HL_CLASH:
    raise RuntimeError("Hodges–Lehmann catalog keys already in use: " + ", ".join(_HL_CLASH))
_EN.update(_HL_EN)
_IT.update(_HL_IT)
for _key in ("hl.field.estimate", "hl.field.level", "hl.choice.90", "hl.choice.95", "hl.choice.99"):
    KEY_BY_LABEL.setdefault(_HL_EN[_key], _key)

# Paired Hodges–Lehmann estimate on Wilcoxon signed-rank.
from .wilcoxon_walsh_text import EN as _WALSH_EN, IT as _WALSH_IT  # noqa: E402

_WALSH_CLASH = sorted(_key for _key in _WALSH_EN if _key in _EN)
if _WALSH_CLASH:
    raise RuntimeError("Paired Hodges–Lehmann catalog keys already in use: " + ", ".join(_WALSH_CLASH))
_EN.update(_WALSH_EN)
_IT.update(_WALSH_IT)
for _key in ("walsh.field.estimate", "walsh.field.level"):
    KEY_BY_LABEL.setdefault(_WALSH_EN[_key], _key)

# Two-sample Cramér–von Mises. Shared words such as Response and Group keep the caption they already had.
from .cramer_von_mises_text import EN as _CVM_EN, IT as _CVM_IT  # noqa: E402

_CVM_CLASH = sorted(_key for _key in _CVM_EN if _key in _EN)
if _CVM_CLASH:
    raise RuntimeError("Cramér–von Mises catalog keys already in use: " + ", ".join(_CVM_CLASH))
_EN.update(_CVM_EN)
_IT.update(_CVM_IT)
for _key in ("cvm.method", "cvm.field.format", "cvm.field.first", "cvm.field.second", "cvm.field.response",
             "cvm.field.group", "cvm.field.first_group", "cvm.field.method", "cvm.field.replications",
             "cvm.field.seed", "cvm.field.graph"):
    KEY_BY_LABEL.setdefault(_CVM_EN[_key], _key)
# Pitman–Morgan paired variances. X, Y and Alternative keep a caption when one was already registered.
from .pitman_morgan_text import EN as _PM_EN, IT as _PM_IT  # noqa: E402

_PM_CLASH = sorted(_key for _key in _PM_EN if _key in _EN)
if _PM_CLASH:
    raise RuntimeError("Pitman–Morgan catalog keys already in use: " + ", ".join(_PM_CLASH))
_EN.update(_PM_EN)
_IT.update(_PM_IT)
for _key in ("pm.method", "pm.field.x", "pm.field.y", "pm.field.id", "pm.field.alternative", "pm.field.graph"):
    KEY_BY_LABEL.setdefault(_PM_EN[_key], _key)

# Huber robust regression. Shared words such as Response, Predictors and Row labels keep their captions.
from .huber_regression_text import EN as _HUBER_EN, IT as _HUBER_IT  # noqa: E402

_HUBER_CLASH = sorted(_key for _key in _HUBER_EN if _key in _EN)
if _HUBER_CLASH:
    raise RuntimeError("Huber regression catalog keys already in use: " + ", ".join(_HUBER_CLASH))
_EN.update(_HUBER_EN)
_IT.update(_HUBER_IT)
for _key in ("huber.method", "huber.graph.method", "huber.field.response", "huber.field.predictors",
             "huber.field.labels", "huber.field.k", "huber.field.linked", "huber.field.sheet", "huber.field.columns",
             "huber.field.sheet_labels"):
    KEY_BY_LABEL.setdefault(_HUBER_EN[_key], _key)

# Linear discriminant analysis. Shared words such as Predictors and Row labels keep their captions.
from .lda_text import EN as _LDA_EN, IT as _LDA_IT  # noqa: E402
from .qda_text import EN as _QDA_EN, IT as _QDA_IT  # noqa: E402

_EN.update(_QDA_EN)
_IT.update(_QDA_IT)
for _key in ("qda.method", "qda.graph.method"):
    KEY_BY_LABEL.setdefault(_QDA_EN[_key], _key)

from .rda_text import EN as _RDA_EN, IT as _RDA_IT  # noqa: E402

_EN.update(_RDA_EN)
_IT.update(_RDA_IT)
for _key in ("rda.method", "rda.graph.method", "rda.field.share", "rda.field.sphere", "rda.field.automatic"):
    KEY_BY_LABEL.setdefault(_RDA_EN[_key], _key)

_LDA_CLASH = sorted(_key for _key in _LDA_EN if _key in _EN)
if _LDA_CLASH:
    raise RuntimeError("Linear discriminant catalog keys already in use: " + ", ".join(_LDA_CLASH))
_EN.update(_LDA_EN)
_IT.update(_LDA_IT)
for _key in ("lda.method", "lda.graph.method", "lda.field.class", "lda.field.predictors", "lda.field.labels",
             "lda.field.priors", "lda.field.validate", "lda.field.fold", "lda.field.linked", "lda.field.sheet",
             "lda.field.columns", "lda.field.sheet_labels"):
    KEY_BY_LABEL.setdefault(_LDA_EN[_key], _key)

# Theil–Sen regression. Shared words such as X, Y and Confidence level keep their captions.
from .theil_sen_text import EN as _THEIL_EN, IT as _THEIL_IT  # noqa: E402

_THEIL_CLASH = sorted(_key for _key in _THEIL_EN if _key in _EN)
if _THEIL_CLASH:
    raise RuntimeError("Theil–Sen catalog keys already in use: " + ", ".join(_THEIL_CLASH))
_EN.update(_THEIL_EN)
_IT.update(_THEIL_IT)
for _key in ("theil.method", "theil.field.x", "theil.field.y", "theil.field.id", "theil.field.intercept",
             "theil.field.level", "theil.field.graph"):
    KEY_BY_LABEL.setdefault(_THEIL_EN[_key], _key)
