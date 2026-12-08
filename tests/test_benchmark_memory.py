"""Exercise the memory counters used by the benchmarks on Linux and Windows."""

import mmap
import sys
import unittest


@unittest.skipUnless(sys.platform in {"linux", "win32"}, "requires current process RSS")
class BenchmarkMemoryTests(unittest.TestCase):
    def test_current_rss_drops_when_mapping_closes_but_peak_does_not(self):
        from tests._benchmark_memory import current_rss_mib, peak_rss_mib

        before = current_rss_mib()
        self.assertGreater(before, 0)
        with mmap.mmap(-1, 16 * 1024**2) as mapping:
            for offset in range(0, len(mapping), mmap.PAGESIZE):
                mapping[offset] = 1
            allocated = current_rss_mib()
            self.assertGreater(allocated - before, 8)

        self.assertGreater(allocated - current_rss_mib(), 8)
        self.assertGreaterEqual(peak_rss_mib(), allocated - 1)
