# Provenienza del riferimento

`atteso.json`, `oracolo.py`, `oracolo.R`, `verifica.py` e i tre CSV in `dati/` vengono dal pacchetto di consegna del Gage R&R annidato e non sono stati modificati. `oracolo.py` calcola ANOVA e componenti con frazioni esatte e usa SciPy solo per la coda F; `oracolo.R` confronta somme dei quadrati e gradi di libertà con `anova(lm(Misura ~ Operatore/Pezzo))` di R base. I due oracoli coincidono sui due disegni bilanciati. Nel primo caso le SS di operatore, pezzo(operatore) ed errore sono 1200, 128 e 12; le due F sono 37,5 e 16. Il caso sbilanciato perde una replica di Hugo / P-03 e deve essere rifiutato.

`tests/gage_rr_nested_adapter.py` scrive dai fogli di Trama il JSON che `verifica.py` legge (`python tests/data/gage_rr_nested/verifica.py risultato.json`). I file sono sintetici.
