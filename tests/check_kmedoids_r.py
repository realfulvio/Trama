"""Optional R/cluster cross-check on six independent samples: python -m tests.check_kmedoids_r."""
from pathlib import Path
import subprocess
import tempfile

import numpy as np

from analisi.kmedoids import DISTANCES, pam


def main():
    script = Path(__file__).resolve().parent / "data" / "kmedoids" / "compare_random.R"
    cases = assignments = 0
    worst_width = worst_total = 0.
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        subprocess.run(["Rscript", "--vanilla", str(script)], cwd=root, check=True)
        for i in range(1, 7):
            points = np.loadtxt(root / f"x{i}.csv", delimiter=",")
            for metric in DISTANCES:
                reference = root / f"pam-{i}-{metric.lower()}.csv"
                assigned, widths, totals = np.loadtxt(reference, delimiter=",").T
                fit = pam(points, 2 + i % 4, metric)
                np.testing.assert_array_equal(fit.medoids[fit.labels] + 1, assigned, err_msg=reference.name)
                np.testing.assert_allclose(fit.silhouette, widths, atol=1e-12, rtol=0., err_msg=reference.name)
                np.testing.assert_allclose(fit.objective, totals, atol=1e-12, rtol=0., err_msg=reference.name)
                worst_width = max(worst_width, float(np.max(np.abs(fit.silhouette - widths))))
                worst_total = max(worst_total, abs(fit.objective - float(totals[0])))
                cases += 1
                assignments += len(assigned)
    print(f"PASS {cases} cases, {assignments} assignments. Maximum absolute differences "
          f"(silhouette, objective) = ({worst_width}, {worst_total})")


if __name__ == "__main__":
    main()
