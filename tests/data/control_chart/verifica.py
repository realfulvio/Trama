"""Verifica un JSON candidato con i campi del riferimento atteso.json."""
import argparse
import json
import math
from pathlib import Path


def compare(expected, actual, path):
    if isinstance(expected, dict):
        for name, value in expected.items():
            if not isinstance(actual, dict) or name not in actual:
                raise ValueError(f'Manca {path}.{name}')
            compare(value, actual[name], f'{path}.{name}')
    elif isinstance(expected, float):
        if type(actual) not in (int, float) or not math.isclose(expected, actual, rel_tol=1e-10, abs_tol=1e-10):
            raise ValueError(f'{path}: ottenuto {actual}, atteso {expected}')
    elif type(expected) != type(actual) or expected != actual:
        raise ValueError(f'{path}: ottenuto {actual}, atteso {expected}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('json', type=Path)
    actual = json.loads(parser.parse_args().json.read_text(encoding='utf-8-sig'))
    expected = json.loads(Path(__file__).with_name('atteso.json').read_text(encoding='utf-8'))
    compare(expected, actual, 'risultati')
    print('PASS: limiti, fasi, gruppi incompleti e segnali')


if __name__ == '__main__':
    main()
