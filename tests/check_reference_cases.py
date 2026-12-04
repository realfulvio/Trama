"""Check committed numeric references without external tools or paths."""
import json
from math import isclose


def check_reference_cases(test, directory, actual, *, absolute, relative):
    expected = json.loads((directory / "expected.json").read_text(encoding="utf-8"))

    def compare(observed, target):
        if isinstance(target, (dict, list)):
            test.assertIs(type(observed), type(target))
            if isinstance(target, dict):
                test.assertEqual(observed.keys(), target.keys())
                items = target.items()
            else:
                test.assertEqual(len(observed), len(target))
                items = enumerate(target)
            for key, value in items:
                with test.subTest(field=key):
                    compare(observed[key], value)
        elif type(target) is float:
            test.assertIn(type(observed), (int, float))
            test.assertTrue(isclose(observed, target, abs_tol=absolute, rel_tol=relative),
                            f"got {observed!r}, expected {target!r}")
        else:
            test.assertIs(type(observed), type(target))
            test.assertEqual(observed, target)

    compare(actual, expected)
