# Cox regression on intervals (start, stop]

Synthetic data, all invented (`genera.py`, seed in the script).

- `intervalli.csv`, `singoli.csv`, `spezzati.csv`: one row per interval; `singoli` has one interval from 0 per subject,
  `spezzati` splits follow-up into more intervals.
- `invalidi.csv`: four structural errors (overlap, event before the last interval, stratum that changes, empty
  interval), column `Caso`.
- `atteso.json`: expected values from `oracolo.R` (`survival::coxph(Surv(start, stop, event) ~ X + Arm +
  strata(Sito))`, Breslow/Efron, robust with `cluster = ID`, `basehaz(centered = FALSE)`), checked against the
  independent `oracolo.py`. `verifica.py risultato.json` compares a candidate with it (relative 1e-7).
- `legacy-singolo.alab`: a single-time Cox project saved by the base version (e325b70), without the new recipe keys;
  `legacy-singolo-base.json` holds the sheets that version computed, at full precision, for the bit-for-bit check.
