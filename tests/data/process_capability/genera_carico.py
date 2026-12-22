"""Campione riproducibile, non sovrascrive i file."""
import csv
import random
import sys


def generate(path):
    rnd = random.Random(161)
    with open(path, 'x', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(['ID', 'Lotto', 'Misura'])
        for i in range(1, 50001):
            writer.writerow([i, (i * 17) % 7001, 10 + rnd.gauss(0, 1)])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit('Uso: python genera_carico.py carico.csv')
    generate(sys.argv[1])
