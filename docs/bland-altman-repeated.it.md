# Bland–Altman con misure ripetute

[Indice delle guide](indice.md) · [English](bland-altman-repeated.md)

Usa **Confronto tra gruppi → Bland–Altman per coppie ripetute** quando due metodi misurano **lo stesso soggetto più volte**, per esempio due glucometri usati su ogni paziente a più visite. Il **Bland–Altman** normale tratta ogni riga come un soggetto diverso; con misure ripetute i limiti di concordanza vengono troppo stretti, perché si ignora che le coppie dello stesso soggetto si somigliano.

## Dati

Una riga per coppia: il soggetto, se vuoi l'occasione (visita, giorno) e le due misure prese insieme. L'appaiamento lo fai tu; Trama non accoppia mai valori di righe diverse.

| Campo | A cosa serve |
|---|---|
| Soggetto | Obbligatorio. Le etichette si prendono alla lettera: `P1` e `P1 ` (con uno spazio) sono soggetti diversi. |
| Occasione | Facoltativa. Due coppie con lo stesso soggetto e la stessa occasione vengono rifiutate, con i numeri di entrambe le righe. |
| Prima variabile, Seconda variabile | I due metodi, in due colonne numeriche diverse. |
| Modalità | **Differenza** (Prima − Seconda, predefinita) o **Logaritmo del rapporto** (log Prima − log Seconda, riportato come rapporto). |
| Copertura (%) | La quota di nuove differenze che i limiti devono contenere, predefinita 95%. |
| Intervalli di confidenza | **Nessuno** (predefinito) o **Bootstrap per soggetti**. |
| Livello di confidenza (%), Repliche bootstrap, Seme casuale | Compaiono con il bootstrap. Repliche da 199 a 20.000. Lo stesso seme dà gli stessi intervalli. |
| Grafico | **Coppie** (predefinito) o **Diagnostica per soggetto**. |

Servono almeno tre soggetti e almeno un soggetto con due coppie. I soggetti con una sola coppia sono ammessi.

Una riga con Soggetto, Prima o Seconda vuota o esclusa non viene usata ed è elencata in **Excluded rows** con il motivo.

## Esempio

`docs/examples/Bland-Altman-ripetute.alab`: glicemia in mg/dl misurata con i metodi A e B su 6 pazienti a più visite, 14 coppie complete (una riga incompleta resta fuori).

| | Valore |
|---|---:|
| Bias (A − B) | 4,57 mg/dl |
| Varianza entro i soggetti | 3,41 |
| Varianza fra i soggetti | 5,24 |
| DS totale | 2,94 |
| Limiti di concordanza al 95% | da −1,19 a 10,33 mg/dl |
| IC bootstrap al 95% del bias | da 2,75 a 6,07 |

Il metodo A legge in media 4,6 mg/dl più di B, e per un nuovo paziente misurato una volta con entrambi i metodi la differenza dovrebbe stare fra −1,2 e 10,3 mg/dl. Se sia accettabile dipende dall'uso clinico, non dalla statistica.

## Come si calcola

Il modello è quello di Bland e Altman (2007) per una grandezza che può cambiare fra un'occasione e l'altra: ogni differenza è bias + effetto del soggetto + errore entro il soggetto. Il soggetto s ha mₛ coppie con differenza media d̄ₛ; le coppie sono N e i soggetti g.

| Grandezza | Formula |
|---|---|
| Bias | media delle N differenze |
| MS entro | somma degli scarti al quadrato da ogni d̄ₛ / (N − g) |
| MS fra | Σ mₛ (d̄ₛ − bias)² / (g − 1) |
| m₀ | (N² − Σ mₛ²) / ((g − 1) N) |
| Varianza entro i soggetti | MS entro |
| Varianza fra i soggetti | (MS fra − MS entro) / m₀, posta a 0 se negativa |
| Limiti di concordanza | bias ± z · √(entro + fra), con z = 1,96 per il 95% |

Quando la stima fra i soggetti viene negativa si pone a 0; il foglio conserva il valore grezzo e scrive **At boundary (set to 0)**.

I limiti dicono dove dovrebbe cadere la differenza di **una nuova coppia su un nuovo soggetto**. Non sono intervalli di confidenza.

Con **Logaritmo del rapporto** bias e limiti sono dati come rapporti Prima / Seconda (e anche in scala logaritmica); le varianze restano in scala logaritmica. In questa modalità zero e valori negativi vengono rifiutati.

**Bootstrap per soggetti.** I soggetti vengono ricampionati con reinserimento, ognuno con tutte le sue coppie, e il calcolo si ripete. Gli intervalli percentili mostrano quanto sono incerti bias e limiti con questo numero di soggetti; non allargano i limiti. Una replica in cui tutti i soggetti estratti hanno una sola coppia non può stimare la varianza entro i soggetti e viene saltata. Se meno del 90% delle repliche è utilizzabile, gli intervalli restano vuoti con una nota.

## Risultati

* **Agreement**: bias, le due varianze, i limiti, tutti i valori intermedi (MS, gradi di libertà, m₀, z), gli intervalli bootstrap e una nota.
* **Subjects**: per ogni soggetto il numero di coppie, la differenza media e la DS entro il soggetto.
* **Pairs**: ogni coppia usata, con riga d'origine, media dei due metodi e differenza.
* **Excluded rows**: solo se qualcosa è stato escluso.

I nomi dei fogli dei risultati restano in inglese anche con l'interfaccia in italiano.

## Grafici

* **Coppie**: ogni coppia alla media dei due metodi (media geometrica con il logaritmo del rapporto) contro la differenza, con bias, limiti, linea dello zero e, con il bootstrap, le fasce degli intervalli.
* **Diagnostica per soggetto**: la DS entro il soggetto di ognuno contro il suo valore medio, con la DS complessiva. Serve a vedere se la dispersione cresce con la grandezza della misura.

## Come leggere il risultato

* Il modello presuppone un bias uguale su tutto l'intervallo di misura, effetti dei soggetti ed errori circa normali e la stessa varianza entro i soggetti per tutti.
* Se il grafico delle coppie si apre a ventaglio, o la DS entro i soggetti cresce con il valore, l'errore è proporzionale: prova **Logaritmo del rapporto**.
* Se le differenze hanno un andamento con la grandezza della misura, il bias non è costante e i limiti mescolano bias diversi.
* Limiti stretti da soli non dimostrano che due metodi siano intercambiabili. Decidi prima quale differenza è accettabile e confronta i limiti con quella.

## Bibliografia

Bland JM, Altman DG. Agreement between methods of measurement with multiple observations per individual. *J Biopharm Stat* 2007;17:571–582. [doi:10.1080/10543400701329422](https://doi.org/10.1080/10543400701329422)
