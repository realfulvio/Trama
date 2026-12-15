# Verifica · quattro casi

In dati/stima.csv usa Y risposta, nell’ordine X1, X2, X3 e la colonna Fold soltanto per CV. Usa intercept e tutti i 12 record. In dati/nuove.csv mappa X1→x, X2→y2, X3→z, mantenendo id separato. Non fidarti della posizione delle colonne.

| Chiave | α | λ | Standardizza |
|---|---:|---|---|
| fisso | 0.6 | 0.4 | sì |
| lasso | 1 | 0.4 | no |
| solo_intercetta | 0.6 | 100 | sì |
| cv | 0.6 | 4, 1, 0.4, 0.15, 0.05, 0.01 | sì |

- cv usa Fold = 1, 2, 3 come nella tabella. Minimo seleziona 0.01 e un SE seleziona 0.05. Il MSE al minimo è 0.4065673479869745. Ottieni i due set di previsioni esterne cambiando criterio. E03 è incompleta, E04 non valida. Sono due stati diversi. Nel modello a sola intercetta tutte le pendenze sono zero.
- Scrivi motore.json e finestra.json secondo atteso.json. Per i primi tre casi scrivi [intercetta, b1, b2, b3]. In cv.curva usa i sei λ decrescenti e i 12 valori oof per ogni λ in ordine sorgente. In minimo e un_se riporta coefficienti originali e le cinque previsioni con stato canonico. Tolleranza assoluta 1e-8 per i numeri, ID e stati esatti. Il secondo adattatore deve leggere le tabelle della finestra o i loro export con precisione piena. Verifica anche le coordinate dei grafici.
- `python oracolo.py` richiede NumPy. Risolve i 27 supporti con segno e verifica le condizioni KKT sulle tre variabili. È un riferimento per casi piccoli. `python confronto.py` usa scikit-learn solo nel collaudo, confrontando 26 soluzioni e 72 previsioni fuori campione. Nella convenzione sklearn alpha corrisponde a λ e l1_ratio ad α.
- Controlli ulteriori. Predittore costante solo in un fold, fold irregolari, duplicato in Lasso, λ estremi, seme ripetuto, cella esclusa, riordino, progetto incompleto, modifica del solo secondo foglio, Annulla/Ripeti e salva/riapri. Alterando solo una risposta nel fold k le previsioni fuori campione su k allo stesso λ non devono cambiare. Mostra contatori di stima prima e dopo ciascuna azione.
- Banco su 50.000 righe, 8 predittori, 20 λ e 5 fold. Misura tempo iniziale, cambio criterio, nuova previsione, memoria di picco e latenza di Annulla. Non costruire matrici N×N. Fai il confronto di regressione con ridge lineare e logistica binaria.
