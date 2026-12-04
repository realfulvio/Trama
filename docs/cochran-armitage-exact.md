# Exact conditional Cochran–Armitage trend

**Analyze → Group comparison → Contingency table**, with Test set to Cochran–Armitage trend. The historical normal two-sided result is unchanged when Trend method, Trend alternative, Event and Level order are absent. A new trend recipe asks for the method, the alternative and a confirmed level order, and saves the event.

Scores are 0, 1, … in the confirmed order. The statistic T increases when events move toward later levels. Exact conditions on both margins and never expands the counts into rows. The two-sided comparison is the integer |N·T − K·Σ s·n|. Increasing and decreasing are the inclusive one-sided tails. If the estimated updates exceed 1,000,000 the permutation p-values stay empty and T and E(T) are still reported. Only an explicit choice of Normal leaves that limit. A saved order that no longer matches the rows is not reordered silently.

The example project is [examples/Cochran-Armitage.alab](examples/Cochran-Armitage.alab). Offscreen screenshots are in [examples/cochran-armitage](examples/cochran-armitage).
