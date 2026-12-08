"""Options and field messages shared by the interface and the scatter engine."""

EN = {
    "scatter_matrix.field.graph": "Graph",
    "scatter_matrix.choice.heatmap": "R² heat map",
    "scatter_matrix.choice.scatter": "Scatter matrix",
    "scatter_matrix.choice.none": "None",
    "scatter_matrix.error.variables_limit": (
        "Scatter matrix supports 2 to {limit} variables (currently {count}). "
        "Select at most {limit} variables or switch the Graph option to R² heat map."
    ),
    "scatter_matrix.error.graph": "Choose a valid Graph display option.",
}

IT = {
    "scatter_matrix.field.graph": "Grafico",
    "scatter_matrix.choice.heatmap": "Mappa di calore di R²",
    "scatter_matrix.choice.scatter": "Matrice di dispersione",
    "scatter_matrix.choice.none": "Nessuno",
    "scatter_matrix.error.variables_limit": (
        "La matrice di dispersione supporta da 2 a {limit} variabili (attualmente {count}). "
        "Seleziona al massimo {limit} variabili oppure imposta il grafico su Mappa di calore di R²."
    ),
    "scatter_matrix.error.graph": "Scegli un'opzione valida per il grafico.",
}
