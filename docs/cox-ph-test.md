# Regressione di Cox: test dei rischi proporzionali

[Diagnostica della regressione di Cox](cox-fit-diagnostics.md) · [Presentazione](../README.md)

In **Analyze → Survival Analysis → Cox regression** (in italiano **Analisi → Analisi di sopravvivenza → Regressione di Cox**) la scheda **Diagnostics** (**Diagnostica**) ha il controllo **Proportional hazards test** (**Test dei rischi proporzionali**), spento per impostazione iniziale. Quando è acceso compare **Time transform** (**Trasformazione del tempo del test**) con tre scelte e due fogli si aggiungono ai risultati. Il modello non viene adattato una seconda volta: il test usa la stima che Trama già calcola per i coefficienti.

## Opzioni

Le chiavi della ricetta sono canoniche inglesi in entrambe le lingue; la lingua cambia solo etichette e messaggi.

| Chiave canonica | Italiano | Valore iniziale |
| --- | --- | --- |
| `Proportional hazards test` | Test dei rischi proporzionali | `false` |
| `Proportional hazards time transform` | Trasformazione del tempo del test | `Kaplan–Meier` (visibile e salvata solo con il test acceso) |

Le trasformazioni sono `Kaplan–Meier` (*Kaplan–Meier*): g(t) = 1 − S(t−) della stima di Kaplan–Meier di tutte le righe del modello; `Average rank` (*Rango medio*): il rango del tempo fra tutte le righe, con il rango medio per i pari tempo; `Identity` (*Identità*): il tempo stesso. Una ricetta salvata prima di questa funzione non ha le chiavi e si riapre con il test spento.

## Calcolo

È il **test score** dell'aggiunta al modello delle interazioni dei suoi termini con il tempo trasformato g(t), con l'informazione efficiente rispetto ai coefficienti già stimati. Nell'istante d'evento *t*ₖ la verosimiglianza parziale del modello esteso usa le covariate (x, g(*t*ₖ) x). Con **Uₖ** lo score e **Iₖ** l'informazione del modello di base in *t*ₖ, calcolati a β̂:

> u = Σₖ g(*t*ₖ) Uₖ,  I_ββ = Σₖ Iₖ,  I_βγ = Σₖ g(*t*ₖ) Iₖ,  I_γγ = Σₖ g(*t*ₖ)² Iₖ
>
> χ² = uⱼ′ ( I_γγ[J,J] − I_γβ[J,:] I_ββ⁻¹ I_βγ[:,J] )⁻¹ uⱼ,  con |J| gradi di libertà

- **Un termine è un solo test.** Un fattore a tre livelli ha due colonne e quindi **un test con due gradi di libertà**; il valore di *p* è la coda superiore del χ² con quei gradi di libertà.
- **Il test globale è congiunto**: aggiunge le interazioni di tutti i termini insieme e ha per gradi di libertà il numero di colonne del disegno. **Non è la somma** dei test per termine.
- **Legami.** Efron e Breslow sono quelli dell'adattamento: Iₖ e Uₖ sono quelli del metodo scelto, con rischi, ordine, censura ed eventi a pari tempo trattati come nella stima. I residui di Schoenfeld grezzi sono la parte di Uₖ riferita a ciascun evento, ma il test non è una correlazione fra residui e tempo. I pari merito **esatti (condizionali)** non producono questo foglio: il controllo è rifiutato sul controllo stesso (come gli altri output) e il metodo non viene cambiato in automatico.
- **Invarianze.** Il valore non dipende dalla posizione e dalla scala dei predittori, dalla scala o dall'origine di g, dall'ordine delle righe, né dalla codifica dei livelli (il test del fattore è lo stesso con un altro livello di riferimento). Il tempo trasformato è centrato e scalato solo per tenere ben condizionate le matrici.
- **Stesso campione.** Il test lavora sulle righe del modello: stessi filtri (valori mancanti o esclusi), stessa codifica, gradi di libertà dei fattori calcolati sui livelli rimasti dopo il filtro.
- **Nessuna scansione quadratica.** Le somme su Iₖ sono tre passate sulle righe ordinate, con le stesse somme cumulative dell'adattamento, e non un ciclo sugli insiemi a rischio.

Riferimento numerico: `survival::cox.zph(fit, transform, terms = TRUE, singledf = FALSE, global = TRUE)`, nella versione 3.8-12 di *survival* con R 4.6.2 ([contratto](https://stat.ethz.ch/R-manual/R-devel/library/survival/help/cox.zph.html)). Le tre trasformazioni, Efron e Breslow, il fattore a tre livelli, i filtri, la ricodifica, la traslazione e il riordino sono confrontati con R a 1e-6 assoluto e relativo, con i gradi di libertà esatti.

## Fogli aggiunti

Si accodano ai fogli già presenti, in inglese come gli altri risultati Cox, dopo l'ultimo foglio attivo.

| Foglio | Contenuto |
| --- | --- |
| `Proportional hazards test` | una riga per termine, in ordine di modello, e `Global`: `Chi-square`, `df`, `p`, `Note` |
| `Proportional hazards test setup` | `Time transform`, `Ties`, `N`, `Events` |

I valori sono memorizzati a precisione piena e mostrati con il formato numerico dei risultati di Trama (nessuna riduzione aggiunta da questa funzione); Copia scrive le cifre memorizzate.

## Casi non stimabili

Quando il test non si può calcolare la riga resta con `Chi-square` e `p` vuoti e una `Note` che dice perché; **non si pubblica mai un p pari a zero di ripiego** e l'adattamento di base non cambia.

- **Tempo senza variazione informativa:** la trasformazione è costante fra gli eventi (per esempio tutti gli eventi allo stesso istante): nessun termine è stimabile.
- **Informazione singolare:** l'informazione efficiente del termine, o di tutti insieme, non ha rango pieno su questi dati; gli altri termini restano calcolati.
- **Valori non finiti:** l'estensione produce valori non finiti (predittori con scale estreme).

Se il campione ha **solo censure** o meno di due eventi l'errore è quello di sempre della regressione di Cox, perché non c'è un adattamento di base.

## Annullamento, ricette, dati

L'analisi corre nel lavoratore di sfondo come le altre regressioni di Cox con Efron o Breslow: **Annulla** scarta il risultato e il progetto resta com'era. La ricetta con le due chiavi si salva nel progetto e si riapre; **Annulla/Ripeti** dell'applicazione ripristinano i valori precedenti dei fogli; una modifica ai dati ricalcola anche il test. Le ricette precedenti, senza le chiavi, producono gli stessi fogli di prima.

## Misure

Vedi `tests/bench_cox_ph_test.py` (dati sintetici, 50.000 righe, cinque predittori continui e un fattore a tre livelli, una sola stima Newton). I valori e l'ambiente sono nel rapporto di consegna.

## Cosa non è provato

La prova di questa funzione è su Linux con piattaforma Qt `offscreen`. **NON PROVATO** su Windows: desktop nativo al 100% e al 150%, Tab nativo, F1 nel suo contesto e Invio nel dialogo, e il dialogo a 1024 × 768 su schermo reale (in offscreen il dialogo si misura 768 × 640 e sta dentro 1024 × 768).
