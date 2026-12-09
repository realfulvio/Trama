"""Genera un CSV sintetico di otto variabili e cinque gruppi."""
import argparse
import csv
from pathlib import Path
from random import Random


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--righe", type=int, default=50_000)
    parser.add_argument("--seme", type=int, default=147)
    args = parser.parse_args()
    if args.righe < 10:
        parser.error("Servono almeno 10 righe")
    rng = Random(args.seme)
    with args.output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["ID", "Gruppo", *(f"X{i}" for i in range(1, 9))])
        for i in range(args.righe):
            gruppo = i % 5
            values = [abs(rng.gauss(3 + 0.1 * gruppo * j, 1 + 0.1 * gruppo)) for j in range(8)]
            writer.writerow([f"r{i + 1}", f"G{gruppo + 1}", *values])


if __name__ == "__main__":
    main()
