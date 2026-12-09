"""Confronta l'output dell'adattatore o della finestra con il riferimento R."""
import argparse
import csv
import math
from pathlib import Path


def leggi(percorso):
    valori = {}
    with percorso.open(encoding="utf-8-sig", newline="") as stream:
        lettore = csv.DictReader(stream, delimiter="\t")
        if lettore.fieldnames != ["caso", "chiave", "valore"]:
            raise ValueError(f"{percorso}: intestazione TSV prevista: caso, chiave, valore")
        for riga in lettore:
            chiave = (riga["caso"], riga["chiave"])
            if chiave in valori:
                raise ValueError(f"{percorso}: chiave duplicata {chiave}")
            valore = riga["valore"]
            valori[chiave] = None if valore in ("", "NA") else float(valore)
    return valori


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("risultati", type=Path)
    parser.add_argument("--vista", choices=("motore", "finestra"), default="motore")
    args = parser.parse_args()
    base = Path(__file__).with_name("atteso.tsv")
    atteso = leggi(base)
    trovato = leggi(args.risultati)
    esclusi = {"permutazioni", "estreme", "p_permutato"}
    if args.vista == "finestra":
        atteso = {k: v for k, v in atteso.items() if k[1] not in esclusi and not k[1].startswith("F_perm.")}
    errori = []
    for chiave, previsto in atteso.items():
        if chiave not in trovato:
            errori.append(f"{chiave}: manca")
            continue
        valore = trovato[chiave]
        if previsto is None:
            if valore is not None:
                errori.append(f"{chiave}: atteso vuoto, trovato {valore}")
        elif valore is None or not math.isclose(valore, previsto, rel_tol=1e-8, abs_tol=1e-10):
            errori.append(f"{chiave}: atteso {previsto}, trovato {valore}")
    if errori:
        raise SystemExit("\n".join(errori[:25]) + f"\nFAIL: {len(errori)} differenze")
    print(f"PASS: {len(atteso)} valori in {len({k[0] for k in atteso})} casi ({args.vista})")


if __name__ == "__main__":
    main()
