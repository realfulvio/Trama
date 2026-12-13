# ANOVA multifattoriale: inferenza robusta HC3

La tabella ANOVA classica usa una sola varianza residua per tutte le celle. Se le celle hanno numerosità *e* dispersioni diverse, i suoi test F possono risultare troppo liberali o troppo conservativi. HC3 tiene lo stesso fit ai minimi quadrati e sostituisce solo la covarianza dei coefficienti con una consistente all'eteroschedasticità: ogni termine riceve così un test di Wald che non presuppone varianze uguali.

Scegli **Analisi → ANOVA multifattoriale** e, nella pagina delle opzioni, imposta **Inferenza robusta** su `HC3`. Il valore predefinito è `Nessuna`, cioè l'analisi di sempre.

L'opzione vale per le somme dei quadrati di Tipo III con fattori fissi incrociati, sia in gerarchia completa sia con i termini scelti. Con Tipo I o Tipo II, o con covariate, il campo sparisce dalla finestra; una ricetta che chiede comunque HC3 viene rifiutata con *L’inferenza robusta HC3 richiede somme dei quadrati di Tipo III e nessuna covariata.* Misure ripetute e ANCOVA delle altre finestre restano come sono.

I progetti salvati con HC3 attivo richiedono Trama 0.151 o successiva. Questo evita che le versioni precedenti mostrino solo le tabelle classiche senza avvisare. Con HC3 disattivato la compatibilità resta invariata.

## Cosa calcola

Tutto parte dal fit che la tabella classica usa già: stesse righe (stesse esclusioni e valori mancanti), stesso disegno a somma zero, coefficienti β, residui e e gradi di libertà residui. Non si rifà nessun fit.

* Covarianza: C = B diag((eᵢ / (1 − hᵢᵢ))²) Bᵀ con B = (XᵀX)⁻¹Xᵀ e hᵢᵢ la leva della riga i (MacKinnon e White, 1985). Si costruisce da una fattorizzazione QR del disegno, quindi la memoria cresce con la matrice del disegno e non con N × N.
* Test dei termini: sul blocco di coefficienti di ogni termine, F = (Lβ)ᵀ (L C Lᵀ)⁻¹ (Lβ) / q, con q il numero di colonne del termine. Il p usa F(q, N − rango). È un riferimento approssimato e il riepilogo lo dice.
* Contrasti pianificati: se la ricetta ne contiene, gli stessi vettori di pesi L danno un errore standard robusto √(L C Lᵀ), un t con N − rango gradi di libertà, un p bilaterale puntuale e un intervallo t puntuale al livello 1 − alfa dei contrasti. Holm o Bonferroni restano nel foglio classico *Contrasti pianificati*; il foglio robusto non corregge per la famiglia.

## Fogli

Con HC3 si aggiungono tre fogli. I fogli classici restano identici, cifra per cifra, a quelli senza l'opzione.

| Foglio | Contenuto |
|---|---|
| Riepilogo dell’inferenza robusta | Stimatore, fit, test, distribuzione di riferimento, N, rango, gdl residui, le due tolleranze, stato e motivo. Con i contrasti pianificati riporta anche la loro alfa. |
| Test di Wald HC3 | Termine, Gdl numeratore, Gdl residui, F, p, Stato, Motivo. Subito dopo il foglio dei termini del modello. |
| Contrasti pianificati HC3 | Contrasto, Stima, ES, gdl, t, p puntuale, IC puntuale inf. e sup., Stato. Subito dopo i contrasti pianificati classici. |

In inglese si chiamano *Robust inference summary*, *HC3 Wald tests* e *HC3 planned contrasts*. Ogni cella mostra tutte le cifre memorizzate, a schermo, nella copia e nei file esportati.

## Quando la risposta robusta non c'è

Le tolleranze sono fisse e scritte nel riepilogo. Non si sostituisce mai un numero piccolo per forzare un risultato.

* **Leva unitaria**: una riga con 1 − hᵢᵢ ≤ 10⁻¹⁰ è sola nella sua cella del modello e il suo peso HC3 non è definito. Lo stato è *Leva unitaria*, mancano i fogli di Wald e dei contrasti, e il foglio *Leva unitaria HC3* elenca riga del foglio, cella, leva e 1 − leva. L'ANOVA classica resta disponibile.
* **Pesi non finiti** o **Covarianza degenere**: tutta la parte robusta viene omessa, con il motivo.
* Termine **Non stimabile**: se il rapporto fra autovalore minimo e massimo della matrice di correlazione del blocco di covarianza è ≤ 10⁻¹², la riga del termine dice *Non stimabile* con motivo *Blocco di covarianza singolare*; gli altri termini vengono testati lo stesso.
* Contrasto **Non stimabile**: quando la sua varianza è ≤ 10⁻¹² volte il suo limite di Cauchy–Schwarz, o il contrasto è nullo per costruzione.

## Ricetta

Una chiave, in inglese canonico in entrambe le lingue:

```json
{"Response": "Y", "Factors": ["A", "B"], "Interaction order": 2, "Robust inference": "HC3"}
```

Una ricetta senza la chiave, o con `"None"`, dà esattamente i fogli e i numeri delle versioni precedenti: i progetti salvati prima di questa opzione si riaprono uguali, con l'opzione spenta. Se una ricetta salvata senza la chiave viene aperta e confermata senza toccare l'opzione, continua a non averla.

## Esempio

`docs/examples/ANOVA-HC3.alab` contiene due fogli presi da `tests/data/anova_hc3/`.

`sbilanciata` ha 26 righe, A con 2 livelli e B con 3, celle da 3 a 6 righe con dispersioni diverse. Ha la stessa ricetta due volte: prima com'era salvata prima dell'opzione (solo classica), poi con HC3 e il contrasto pianificato `A0 B0 − A1 B2`.

| Termine | F classica | p classico | F HC3 | p HC3 |
|---|---:|---:|---:|---:|
| A (1, 20 gdl) | 13,10051846270028 | 0,0017092687631364604 | 9,493932947482255 | 0,005890262433335969 |
| B (2, 20 gdl) | 11,19085484775155 | 0,0005476653103754411 | 14,594387692832958 | 0,00012349229240989141 |
| A:B (2, 20 gdl) | 0,7060118133628978 | 0,505501929202812 | 0,9192291447580861 | 0,41503067869530635 |

Per il contrasto la stima è −17,86666666666666 in entrambi i fogli; l'ES classico è 3,4900493469927394, quello HC3 3,7036018504513506, con t = −4,824132665472474, p puntuale = 0,00010309020637164432 e intervallo al 95% da −25,592244749934398 a −10,141088583398922.

`leva-unitaria` ha 22 righe e una sola nella cella A1 × B2 (riga 22 del foglio): lo stato è *Leva unitaria* e l'ANOVA classica si calcola come sempre.

## Verifica con R

`tests/data/anova_hc3/confronto_car.R` esegue `car::Anova(type = 3, white.adjust = "hc3")` (car 3.1.2, R 4.3.3) su `sbilanciata`: F e p coincidono con Trama con scarti relativi sotto 10⁻¹⁴. `oracolo.R`, nella stessa cartella, costruisce la covarianza a mano e dà anche l'ES del contrasto (3,703601850451347). I valori di accettazione sono in `atteso.json` e vengono controllati con `verifica.py` sia sui risultati del motore sia sulle tabelle esportate dalla finestra.
