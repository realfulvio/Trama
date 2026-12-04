# Test di van Elteren

**Analizza → Confronti fra gruppi → Test di van Elteren**, subito dopo Mann–Whitney. Una risposta numerica, un gruppo a due livelli e uno strato. Il primo gruppo e l’alternativa sono salvati. Non c’è un grafico.

Ogni strato è ordinato per conto proprio. Il peso è 1/(N+1). Uno strato con un solo gruppo, o senza variazione, è elencato e resta fuori dalla somma. Se non ne resta nessuno, z e p restano vuoti. La coda normale non ha la correzione di continuità. Un solo strato informativo usa gli stessi midrank di Mann–Whitney; il valore p non è quello di Mann–Whitney con la correzione di continuità. L’esatto conserva i margini di ogni strato e si ferma prima di enumerare se il prodotto delle assegnazioni supera 200.000. Automatico usa allora la coda normale e lo dice. Una richiesta esatta oltre quel limite lascia p vuoto.

Il progetto di esempio è [examples/Van-Elteren.alab](examples/Van-Elteren.alab). Le schermate fuori schermo sono in [examples/van-elteren](examples/van-elteren).
