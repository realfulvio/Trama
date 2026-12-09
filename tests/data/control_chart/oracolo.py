"""Riferimento indipendente per i due CSV sintetici, con aritmetica razionale."""
import csv
from fractions import Fraction as Q
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def read(name):
    with (ROOT / 'dati' / name).open(newline='', encoding='utf-8') as stream:
        return list(csv.DictReader(stream))


def limits(center, low, high):
    return {'centro': float(center), 'lic': float(low), 'lsc': float(high)}


def individuali():
    rows = read('individuali.csv')
    base = [Q(row['Valore']) for row in rows if row['Fase'] == 'base']
    mean = sum(base) / len(base)
    mr = sum(abs(b-a) for a,b in zip(base,base[1:])) / (len(base)-1)
    width = 3 * mr / Q('1.128')
    upper_mr = Q('3.267') * mr
    return {'individuali': limits(mean, mean-width, mean+width),
            'range-mobile': limits(mr, 0, upper_mr),
            'monitoraggio': {'I09': {'mr': None}, 'I10': {'mr': 3.5, 'fuori-individuale': True},
                             'I11': {'mr': None}, 'I12': {'mr': None},
                             'I19': {'otto-stesso-lato': True}},
            'omesse': ['I11']}


def sottogruppi():
    rows = read('sottogruppi.csv')
    lots = {}
    for row in rows:
        lots.setdefault(row['Lotto'], []).append(row['Valore'])
    base = [[Q(value) for value in lots[lot]] for lot in 'ABCD']
    center = sum(sum(values)/3 for values in base)/len(base)
    rbar = sum(max(values)-min(values) for values in base)/len(base)
    return {'medie': limits(center, center-Q('1.023')*rbar, center+Q('1.023')*rbar),
            'range': limits(rbar, 0, Q('2.574')*rbar),
            'monitoraggio': {'E': {'media': 15.0, 'range': 2.0, 'fuori-media': True},
                             'F': {'media': None, 'range': None},
                             'G': {'media': 29/3, 'range': 15.0, 'fuori-range': True}},
            'omessi': ['F']}


if __name__ == '__main__':
    print(json.dumps({'I-MR': individuali(), 'Xbar-R': sottogruppi()}, indent=2))
