# Proporzioni appaiate (McNemar)

[Indice delle guide](indice.md) · [English](paired-proportions.md)

Usa **Confronto tra gruppi → Proporzioni appaiate** quando gli stessi soggetti, o coppie abbinate, sono classificati due volte su un esito sì/no: prima e dopo un trattamento, con due test diagnostici, da due valutatori. Confronta le due proporzioni di positivi con il test di McNemar. La **Tabella di contingenza** non la sostituisce: tratta le due classificazioni come gruppi indipendenti.

## Le quattro celle

Ogni coppia cade in una di quattro celle, lette sempre **Prima → Dopo**:

| | Dopo negativo | Dopo positivo |
|---|---|---|
| **Prima negativo** | a: resta negativo | b: **guadagno** |
| **Prima positivo** | c: **perdita** | d: resta positivo |

Solo le coppie discordanti, b e c, dicono qualcosa su un cambiamento. Quelle che non cambiano (a e d) contano nelle proporzioni ma non nel test.

## Dati

**Formato dei dati** offre due modi.

* **Osservazioni** (predefinito): una riga per coppia, con le due classificazioni in **Prima** e **Dopo**. **Valore negativo** e **Valore positivo** indicano i codici, 0 e 1 di base. I codici di testo distinguono maiuscole e minuscole (`sì` e `Sì` sono diversi); i numeri valgono per valore (`1` e `1,0` sono lo stesso codice). Una coppia con una cella vuota o esclusa si scarta per intero e viene contata. Un valore che non corrisponde a nessun codice è un errore che indica colonna, valore e riga.
* **Matrice dei conteggi**: la tabella 2 × 2 già contata, in due colonne numeriche, **Conteggi dopo negativi** e **Conteggi dopo positivi**. La riga 1 è Prima negativo, la riga 2 è Prima positivo. I conteggi devono essere interi ≥ 0.

## Opzioni

| Campo | A cosa serve |
|---|---|
| Test | **Esatto** (predefinito), **Mid-p** o **Chi-quadro con correzione di continuità**. |
| Livello di confidenza (%) | Per l'intervallo dell'odds ratio. Predefinito 95. |
| Grafico | Spento di base. Acceso, disegna quattro barre con i conteggi di ogni cella. |

**Quale test?** Tutti e tre sono bilaterali e usano solo b e c. **Esatto** è il test binomiale di b su b + c; è sicuro ma conservativo (sbaglia meno spesso di quanto dichiara, e quindi trova meno). **Mid-p** corregge questo difetto ed è spesso consigliato. Il chi-quadro è la versione classica per campioni grandi.

## Esempio

Sessanta pazienti esaminati prima e dopo un trattamento (Matrice dei conteggi):

| | Dopo negativo | Dopo positivo |
|---|---:|---:|
| Prima negativo | 30 | 12 |
| Prima positivo | 3 | 15 |

I positivi passano dal 30% prima al 45% dopo, una differenza di 0,15. Le coppie discordanti sono 15: 12 guadagni e 3 perdite.

| Test | Statistica | p |
|---|---:|---:|
| Esatto | | 0,0352 |
| Mid-p | | 0,0213 |
| Chi-quadro con correzione di continuità | 4,267 | 0,0389 |

L'odds ratio appaiato è 12 / 3 = 4,0, IC 95% da 1,08 a 22,09: una coppia discordante ha quattro volte più probabilità di essere un guadagno che una perdita. L'intervallo è largo perché poggia su sole 15 coppie.

## Come si calcola

Con D = b + c coppie discordanti e m = min(b, c):

* **Esatto**: p = min(1, 2 · P(B ≤ m)) con B ~ Binomiale(D, ½).
* **Mid-p**: p = min(1, 2 · P(B ≤ m) − P(B = m)).
* **Chi-quadro**: χ² = max(|b − c| − 1, 0)² / D, un grado di libertà.
* **Odds ratio appaiato** b / c, con l'intervallo esatto di Clopper–Pearson di b su D riportato come odds. L'intervallo è lo stesso con qualunque test.

La differenza (b − c) / N fra le due proporzioni è riportata senza intervallo. L'intervallo nei risultati è quello dell'odds ratio, non di quella differenza.

Senza perdite (c = 0) l'odds ratio e il suo limite superiore sono infiniti; senza guadagni (b = 0) valgono 0. Senza nessuna coppia discordante p = 1 e l'odds ratio non si può stimare; la riga **Note** lo dice.

## Risultati

I nomi dei fogli restano in inglese anche con l'interfaccia in italiano.

* **Paired counts**: la tabella 2 × 2.
* **Paired proportions**: N coppie, le due proporzioni di positivi, la loro differenza, le coppie discordanti, il chi-quadro (solo con quel test), p, l'odds ratio appaiato con il suo intervallo, il test usato, le coppie scartate e una nota.
* **Pairs** (solo con Osservazioni): ogni coppia usata con la riga d'origine e il passaggio (*Unchanged negative*, *Gain*, *Loss*, *Unchanged positive*).

## Limiti

L'esito deve essere binario: ricodifica prima le altre risposte. Per tre o più occasioni usa la [Q di Cochran](cochran-q.it.md). Per decidere il numero di coppie prima dello studio vedi [Potenza per proporzioni appaiate](mcnemar-power.md). Tabelle più grandi di 2 × 2 (Stuart–Maxwell, Bowker) e intervalli per la differenza di proporzioni non sono disponibili.

## Bibliografia

McNemar Q. Note on the sampling error of the difference between correlated proportions or percentages. *Psychometrika* 1947;12:153–157. [doi:10.1007/BF02295996](https://doi.org/10.1007/BF02295996)

Clopper CJ, Pearson ES. The use of confidence or fiducial limits illustrated in the case of the binomial. *Biometrika* 1934;26:404–413. [doi:10.1093/biomet/26.4.404](https://doi.org/10.1093/biomet/26.4.404)

Fagerland MW, Lydersen S, Laake P. The McNemar test for binary matched-pairs data: mid-p and asymptotic are better than exact conditional. *BMC Med Res Methodol* 2013;13:91. [doi:10.1186/1471-2288-13-91](https://doi.org/10.1186/1471-2288-13-91)
