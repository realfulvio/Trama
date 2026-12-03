# Correlazione intraclasse (ICC)

[Indice delle guide](indice.md) · [English](icc.md)

Usa **Confronto tra gruppi → Correlazione intraclasse** quando più valutatori o strumenti misurano gli **stessi soggetti** su una scala continua e vuoi un numero che dica quanto concordano. Ogni riga del foglio è un soggetto; ogni colonna che spunti in **Valutatori** è un valutatore, uno strumento o un'occasione di misura.

## Quale strumento

| Hai | Usa |
|---|---|
| Misure continue, due o più valutatori, un coefficiente di affidabilità | **Correlazione intraclasse** (questa pagina) |
| Due metodi, e vuoi l'ampiezza delle differenze nelle unità di misura | **Bland–Altman**, oppure [Bland–Altman con misure ripetute](bland-altman-repeated.it.md) |
| Categorie (sì/no, gradi) | [Kappa di Cohen](cohen-kappa.it.md) con due valutatori, [kappa di Fleiss](fleiss-kappa.it.md) con più |

Un ICC alto non vuol dire che i metodi siano intercambiabili: le differenze possono essere comunque troppo grandi per lo scopo. Confrontale con una differenza accettabile decisa prima.

## Due scelte

**Definizione**

* **Accordo assoluto** (predefinita): i valutatori danno *gli stessi valori*? Un valutatore che legge 5 unità più degli altri abbassa l'ICC.
* **Coerenza**: i valutatori *ordinano e distanziano i soggetti allo stesso modo*? Una differenza costante fra valutatori non conta.

**Unità**

* **Misura singola** (predefinita): l'affidabilità della lettura di un solo valutatore. Usala se nella pratica misurerà una persona sola.
* **Media dei valutatori**: l'affidabilità della media di tutti i valutatori spuntati. Usala se il valore che riporterai sarà la media.

## Esempio

`docs/examples/ICC-valutatori.alab`: 12 soggetti misurati da tre valutatori, in mg/dl. Il soggetto P-05 non ha il valore del valutatore C e resta fuori, quindi N = 11.

| Definizione | Unità | ICC | IC bootstrap 95% |
|---|---|---:|---|
| Accordo assoluto | Misura singola | 0,932 | 0,858 – 0,962 |
| Accordo assoluto | Media dei valutatori | 0,976 | 0,948 – 0,987 |
| Coerenza | Misura singola | 0,950 | 0,897 – 0,978 |
| Coerenza | Media dei valutatori | 0,983 | 0,963 – 0,993 |

(999 repliche bootstrap, seme 2026.) La coerenza è un po' più alta dell'accordo assoluto perché i valutatori differiscono leggermente in media: il valutatore B legge circa 4 mg/dl in più. Il grafico dei profili lo mostra.

## Opzioni

| Campo | A cosa serve |
|---|---|
| Valutatori | Due o più colonne numeriche, fino a 64. L'ordine in cui le spunti è quello del grafico; non cambia la stima. |
| Soggetto | Colonna di etichette facoltativa, serve solo a nominare le righe nei risultati. |
| Definizione | **Accordo assoluto** o **Coerenza**. |
| Unità | **Misura singola** o **Media dei valutatori**. |
| IC bootstrap | Aggiunge un intervallo di confidenza percentile. Spento di base. |
| Livello di confidenza (%), Repliche bootstrap, Seme casuale | Compaiono con il bootstrap. Predefiniti 95%, 2.000 repliche (da 199 a 5.000). Lo stesso seme dà lo stesso intervallo. |
| Grafico dei profili | Una linea per soggetto attraverso i valutatori (attivo di base). |

Il dialogo mostra un riepilogo con i soggetti completi, le righe escluse e la definizione e l'unità scelte.

## Valori mancanti e non validi

Servono almeno tre soggetti completi. Una riga con una cella vuota o esclusa in una qualsiasi colonna dei valutatori resta fuori per intero ed è elencata in **Excluded rows** con i valutatori senza valore. Testo che non è un numero e valori infiniti vengono rifiutati, con il numero di riga. I valori negativi vanno bene.

## Come si calcola

Il modello è lo schema a due vie con una misura per soggetto e valutatore (McGraw e Wong, 1996). Con n soggetti e k valutatori, un'ANOVA a due vie dà i quadrati medi dei soggetti (MSo), dei valutatori (MSr) e residuo (MSe). Con D = MSo − MSe:

| Definizione | Unità | Formula | Forma |
|---|---|---|---|
| Accordo assoluto | Misura singola | D / [MSo + (k−1) MSe + k (MSr − MSe) / n] | ICC(A,1) |
| Accordo assoluto | Media dei valutatori | D / [MSo + (MSr − MSe) / n] | ICC(A,k) |
| Coerenza | Misura singola | D / [MSo + (k−1) MSe] | ICC(C,1) |
| Coerenza | Media dei valutatori | D / MSo | ICC(C,k) |

L'ICC non cambia se tutti i valori vengono spostati o moltiplicati per la stessa costante.

L'ICC può essere negativo: i valutatori allora discordano più di quanto differiscano i soggetti, e Trama riporta il valore così com'è. Quando la formula ha denominatore zero (per esempio con dati costanti) la stima resta vuota e **Status** dice perché.

**Bootstrap.** I soggetti vengono ricampionati con reinserimento, ognuno con tutte le sue valutazioni; i valutatori restano gli stessi. L'intervallo descrive quindi l'incertezza dovuta al campione di soggetti, per questi valutatori. Se meno dell'80% delle repliche dà un ICC definito, l'intervallo resta vuoto con una nota. Un bootstrap lungo si può annullare; il risultato precedente resta.

## Risultati

* **ICC**: definizione, unità, stima, N, numero di valutatori, stato e, con il bootstrap, l'intervallo.
* **ANOVA components**: SS, gdl e MS di soggetti, valutatori e residuo.
* **Subjects**: per ogni soggetto completo media, DS, minimo, massimo e intervallo fra i valutatori.
* **Settings**: modello, forma di McGraw–Wong, conteggi, ordine dei valutatori e impostazioni del bootstrap.
* **Excluded rows**: solo se qualcosa è stato escluso.

I nomi dei fogli dei risultati restano in inglese anche con l'interfaccia in italiano. Il **grafico dei profili** disegna una linea per soggetto e una linea spessa con la media di ogni valutatore. Oltre 60 soggetti ne disegna 60 a intervalli regolari e lo dice nella legenda; i fogli contengono sempre tutti.

## Come leggere il risultato

* Le soglie citate spesso (sotto 0,5 scarsa, 0,5–0,75 moderata, 0,75–0,9 buona, sopra 0,9 eccellente) cambiano da un campo all'altro. Riporta sempre definizione e unità, perché ICC(A,1) e ICC(C,k) degli stessi dati possono essere molto diversi.
* Coerenza vicina a 1 con un accordo assoluto chiaramente più basso vuol dire che un valutatore legge sistematicamente più alto o più basso: guarda le medie dei valutatori nel grafico.
* L'ICC dipende da quanto sono diversi i soggetti: gli stessi valutatori danno un ICC più basso in un campione più omogeneo.
* Il modello presuppone una misura per soggetto e valutatore, varianze simili e soggetti che siano un campione casuale.

## Bibliografia

McGraw KO, Wong SP. Forming inferences about some intraclass correlation coefficients. *Psychological Methods* 1996;1:30–46. [doi:10.1037/1082-989X.1.1.30](https://doi.org/10.1037/1082-989X.1.1.30)
