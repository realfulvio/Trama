"""Summary choices for individual series drawn from raw grouped replicates."""

from functools import lru_cache

from scipy.stats import binom


SERIES_SUMMARY = "Series summary"
GEOMETRIC_SD = "Geometric SD"
MEDIAN_CI = "Median confidence interval"
WEIBULL_IQR = "Interquartile range (n + 1)"

# The confidence intervals selected here have a nominal level of 95%.
GROUPED_SUMMARIES = {
    "Mean": ("Mean", "None"),
    "Mean and SD": ("Mean", "SD"),
    "Mean and SEM": ("Mean", "SEM"),
    "Mean and 95% CI": ("Mean", "Confidence interval"),
    "Mean and range": ("Mean", "Range"),
    "Median": ("Median", "None"),
    "Median and range": ("Median", "Range"),
    "Median and interquartile range": ("Median", "Interquartile range"),
    "Median and interquartile range (n + 1)": ("Median", WEIBULL_IQR),
    "Median and 95% CI": ("Median", MEDIAN_CI),
    "Geometric mean": ("Geometric mean", "None"),
    "Geometric mean and geometric SD": ("Geometric mean", GEOMETRIC_SD),
    "Geometric mean and 95% CI": ("Geometric mean", "Confidence interval"),
}


@lru_cache(maxsize=256)
def median_interval_rank(size):
    """Zero-based symmetric rank and attained coverage for a nominal 95% interval."""
    # Use the narrowest interval reaching 95%, or the extremes if the sample is too small.
    rank = max(0, int(binom.ppf(.025, size, .5)) - 1)
    return rank, 100 * (1 - 2 * binom.cdf(rank, size, .5))
