"""Check the package's neutral JSON contract against data read from a candidate."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path


def compare(expected, received, path, *, relative, absolute):
    if isinstance(expected, dict):
        if not isinstance(received, dict):
            raise ValueError(f"{path}: expected an object")
        for key, value in expected.items():
            if key not in received:
                raise ValueError(f"{path}.{key}: missing")
            compare(value, received[key], f"{path}.{key}", relative=relative, absolute=absolute)
    elif isinstance(expected, list):
        if not isinstance(received, list) or len(received) != len(expected):
            raise ValueError(f"{path}: unexpected list shape")
        for index, (want, got) in enumerate(zip(expected, received, strict=True)):
            compare(want, got, f"{path}[{index}]", relative=relative, absolute=absolute)
    elif isinstance(expected, float):
        if type(received) not in (int, float) or not math.isfinite(received) or not math.isclose(
            expected, received, rel_tol=relative, abs_tol=absolute
        ):
            raise ValueError(f"{path}: expected {expected!r}, got {received!r}")
    elif type(expected) is not type(received) or expected != received:
        raise ValueError(f"{path}: expected {expected!r}, got {received!r}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result", type=Path, help="JSON derived from the candidate's results")
    args = parser.parse_args()
    base = Path(__file__).parent
    limits = json.loads((base / "tolleranze.json").read_text(encoding="utf-8"))
    try:
        compare(json.loads((base / "atteso.json").read_text(encoding="utf-8")),
                json.loads(args.result.read_text(encoding="utf-8-sig")), "$", **limits)
    except (OSError, ValueError) as error:
        parser.exit(1, f"FAIL {error}\n")
    print("PASS")


if __name__ == "__main__":
    main()
