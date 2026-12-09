"""Genera 50.000 misure incrociate bilanciate con seme configurabile."""
import argparse
import csv
from pathlib import Path
from random import Random


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seme", type=int, default=147)
    args = parser.parse_args(argv)
    rng = Random(args.seme)
    shift_operator = [rng.gauss(0, 0.8) for _ in range(10)]
    with args.output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["ID", "Pezzo", "Operatore", "Replica", "Valore"])
        for piece in range(1, 501):
            shift_piece = rng.gauss(0, 4)
            for operator, shift in enumerate(shift_operator, start=1):
                center = 100 + shift_piece + shift + rng.gauss(0, 0.4)
                for replica in range(1, 11):
                    writer.writerow([f"{piece}-{operator}-{replica}", f"P{piece}",
                                     f"O{operator}", replica, rng.gauss(center, 0.5)])


if __name__ == "__main__":
    main()
