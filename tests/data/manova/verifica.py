"""Confronta il CSV prodotto da Trama con il riferimento R, in formato atteso.csv."""
import argparse
import csv
import math
from pathlib import Path


COLUMNS = ('Df', 'Value', 'F', 'NumDf', 'DenDf', 'P')
KEY = ('Case', 'Term', 'Statistic')


def load(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        records = {}
        for row in csv.DictReader(stream):
            key = tuple(row[name] for name in KEY)
            if key in records:
                raise ValueError(f'Chiave duplicata {key}')
            records[key] = tuple(float(row[name]) for name in COLUMNS)
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', type=Path)
    candidate = load(parser.parse_args().csv)
    reference = load(Path(__file__).with_name('atteso.csv'))
    if candidate.keys() != reference.keys():
        raise SystemExit(f'Chiavi differenti: {candidate.keys() ^ reference.keys()}')
    for key, expected in reference.items():
        for name, actual, value in zip(COLUMNS, candidate[key], expected, strict=True):
            absolute = 1e-14 if name == 'P' else 1e-10
            if not math.isclose(actual, value, rel_tol=1e-7, abs_tol=absolute):
                raise SystemExit(f'{key} {name}: ottenuto {actual}, atteso {value}')
    print(f'PASS: {len(reference)} righe MANOVA conformi a R')


if __name__ == '__main__':
    main()
