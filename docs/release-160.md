# Trama 0.160.0

## Italiano

Questa versione stabile di Classica Qt consolida le correzioni della 0.159 e protegge i progetti che usano costanti dei fogli Info.

- **Salvataggio.** Se una costante numerica diventa testo e una formula non può più calcolarsi, Trama indica il foglio e i campi da controllare. Il progetto e la copia di recupero precedenti restano intatti. Correggi il valore e salva di nuovo.
- **Fogli congelati.** Le formule conservano i valori del momento in cui hai congelato il foglio, anche se elimini il foglio Info di origine. Quando sblocchi il foglio, Trama verifica le costanti attuali prima di ricalcolare.
- **Importazione.** Le nuove costanti globali sono disponibili subito anche nei fogli già aperti. Se un nome duplicato renderebbe ambigua una formula, Trama interrompe l’importazione prima di modificare il progetto. Puoi rinominare il campo o aprire il file separatamente.

## English

This stable Classic Qt release includes the fixes from 0.159 and protects projects that use constants from Info sheets.

- **Saving.** If changing a number to text breaks a formula, Trama identifies the worksheet and the Info fields to check. The previous project file and recovery copy remain intact. Correct the value and save again.
- **Frozen sheets.** Formulas keep the original values even if you delete the source Info sheet. When you unfreeze the worksheet, Trama checks the current constants before recalculating.
- **Importing.** Existing worksheets can use imported global constants immediately. If a duplicate name would make a formula ambiguous, Trama stops the import before changing the project. Rename the field or open the file separately.
