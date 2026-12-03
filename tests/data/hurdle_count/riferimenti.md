# Verifica degli attesi

I dati sono sintetici e ricostruibili con `python genera.py`. Gli attesi congelati provengono da R 4.6.2. Lo script usa `glm` per l'evento positivo e ottimizza la densità troncata con le funzioni di probabilità di R. Con `pscl` 1.5.9 ha verificato entrambi i modelli, Poisson e NB2, su coefficienti e log-verosimiglianza. La parte NB2 verifica anche `α = 1/θ`.

`python verifica.py risultato.json` confronta dati estratti da Trama con gli attesi allegati. Per rigenerarli esegui `Rscript oracolo.R` e `python prepara-attesi.py`.
