"""Compare two extractions with the keys of atteso.json at a declared tolerance (default 1e-7, absolute or relative).

    python confronto_glmnet.py motore.json glmnet.json [tolerance]

glmnet stops on its own convergence threshold (thresh = 1e-14 in glmnet_riferimento.R), so the comparison with Trama is
made at 1e-7 instead of the 1e-8 of verifica.py; the largest difference found is printed."""
import json
import math
import sys
from pathlib import Path


def walk(a, b, path, out):
    if isinstance(a, dict):
        if a.keys() != b.keys():
            raise ValueError(f"{path}: keys {list(a)} / {list(b)}")
        for key in a:
            walk(a[key], b[key], f"{path}/{key}", out)
    elif isinstance(a, list):
        if len(a) != len(b):
            raise ValueError(f"{path}: length {len(a)} / {len(b)}")
        for index, (u, v) in enumerate(zip(a, b)):
            walk(u, v, f"{path}/{index}", out)
    elif a is None or b is None:
        if a is not b:
            raise ValueError(f"{path}: {a} / {b}")
    else:
        out.append((abs(float(a) - float(b)), path, a, b))


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    tolerance = float(sys.argv[3]) if len(sys.argv) == 4 else 1e-7
    first, second = (json.loads(Path(name).read_text(encoding="utf-8")) for name in sys.argv[1:3])
    found = []
    walk(first, second, "", found)
    bad = [item for item in found if not math.isclose(item[2], item[3], rel_tol=tolerance, abs_tol=tolerance)]
    worst = max(found)
    print(f"largest difference {worst[0]:.3g} at {worst[1]}")
    if bad:
        sys.exit(f"FAIL {len(bad)} values beyond {tolerance:g}, first {bad[0][1]}: {bad[0][2]} / {bad[0][3]}")
    print(f"PASS {len(found)} values within {tolerance:g}")
