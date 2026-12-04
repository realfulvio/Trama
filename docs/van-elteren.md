# van Elteren test

**Analyze → Group comparison → van Elteren test**, immediately after Mann–Whitney. A numeric response, a two-level group and a stratum. The first group and the alternative are saved. There is no graph.

Each stratum is ranked on its own. The weight is 1/(N+1). A stratum with one group, or with no variation, is listed and left out of the sum. If none remains, z and p are empty. The normal tail has no continuity correction. One informative stratum uses the same midranks as Mann–Whitney; the p-value is not the continuity-corrected Mann–Whitney p. Exact keeps each stratum’s margins and stops before enumerating when the product of the assignment counts exceeds 200,000. Automatic then uses the normal tail and says so. An explicit exact request above that limit leaves p empty.

The example project is [examples/Van-Elteren.alab](examples/Van-Elteren.alab). Offscreen screenshots are in [examples/van-elteren](examples/van-elteren).
