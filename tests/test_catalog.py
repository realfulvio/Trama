"""Exercise each published analysis from the same dispatch used by the GUI."""
import unittest

import numpy as np
import pandas as pd

from analisi.analysis_chain import result_frame
from analisi.hierarchical_workbench import HIERARCHY_GRAPH
from analisi.kmeans_options import SELECTION as KMEANS_SELECTION
from analisi.kmeans_reports import METRIC as KMEANS_METRIC, MODEL_GRAPH as KMEANS_METRIC_GRAPH
from analisi.kmeans_reports import ASSIGNMENTS, ASSIGNMENTS_TABLE, PARTITION_GRAPH as KMEANS_ASSIGNMENT_PLOT
from analisi.nested import NESTED_ANOVA, NESTED_T
from analisi.reference_normalization import METHOD as REFERENCE_NORMALIZATION
from analisi.tolerance_intervals import TOLERANCE
from analisi.workbench import GRAPH_METHODS, GROUPS, METHODS, analyse


class CatalogTests(unittest.TestCase):
    def test_every_visible_method_returns_a_result(self):
        x = np.arange(1., 17.)
        data = pd.DataFrame({
            "x": x, "y": 3 * x + np.sin(x), "z": np.cos(x) + 3,
            "Group": ["A"] * 8 + ["B"] * 8,
            "Factor": ["L"] * 4 + ["H"] * 4 + ["L"] * 4 + ["H"] * 4,
            "Subject": np.tile(np.arange(8), 2),
            "Event": np.tile([0, 1, 1, 1], 4),
            "p": x / 24, "Unknown": 3 * x + .75,
        })
        curve = data.assign(fit=1 + 5 * np.exp(-.2 * x) + .02 * np.sin(x),
                            stim=5 + 25 / (1 + (6 / x) ** 1.3) + .05 * np.sin(x))
        curves = pd.DataFrame({"x": x, "a": curve["stim"],
                               "b": 5 + 25 / (1 + (9 / x)**1.3) - .05 * np.sin(x)})
        cases = {
            "One-way ANOVA from summaries": {"Mean": "y", "Dispersion": "z", "Sample size": "x"},
            "Unpaired t-test from summaries": {"Mean": "y", "Dispersion": "z", "Sample size": "x"},
            "Global nonlinear regression": {"Input format": "Wide XY", "X": "x", "Y columns": ["a", "b"],
                                            "Model": "Stimulation (variable slope)",
                                            "Shared parameters": ["Bottom", "Top", "Hill slope"],
                                            "Compare local parameters": ["EC50"]},
            "Mixed-effects model (REML)": {"Y": "y", "Subject": "Subject", "Within factors": ["Group"], "Post-hoc": "Holm"},
            "Descriptive statistics": {"Variables": ["x", "y"]},
            "Missing data patterns": {"Variables": ["x", "y"]},
            "Normality tests": {"Variables": ["x"]},
            TOLERANCE: {"Variables": ["x", "y"], "Group": "Group", "Distribution": "Normal", "Sides": "Two-sided",
                        "Population coverage (%)": 90., "Confidence level (%)": 95., "Show graph": False},
            "t-test": {"Design": "Paired", "Response": "y", "Group": "Group", "Subject": "Subject"},
            "Paired t-test (columns)": {"First": "x", "Second": "y"},
            "Permutation test for mean difference": {"First": "x", "Second": "z", "Resamples": 199},
            "Yuen's test for trimmed means": {"Sample format": "Two measurement columns",
                                              "First measurement": "x", "Second measurement": "y",
                                              "Trimming per tail (%)": 20.0, "Confidence level (%)": 95.0},
            "van Elteren test": {"Response": "y", "Group": "Group", "Stratum": "Factor",
                                 "First group": "A", "Alternative": "Two-sided",
                                 "p-value method": "Normal"},
            "Brunner–Munzel test": {"First sample": "x", "Second sample": "z",
                                    "Confidence level": 95.0, "Alternative": "Two-sided"},
            "Lepage test": {"Sample format": "Two measurement columns", "First measurement": "x",
                            "Second measurement": "y", "p-value method": "Monte Carlo",
                            "Permutations": 49, "Seed": 1},
            "Ansari–Bradley test": {"Sample format": "Two measurement columns", "First measurement": "x",
                                    "Second measurement": "y", "Alternative": "Different scales",
                                    "p-value method": "Normal"},
            "Two-sample Cramér–von Mises test": {"Sample format": "Two sample columns", "First sample": "x",
                                                 "Second sample": "y", "p-value method": "Monte Carlo",
                                                 "Replications": 99, "Seed": 1, "Show graph": True},
            "Anderson–Darling k-sample test": {"Sample format": "One measurement and a group column",
                                               "Response": "y", "Group": "Group",
                                               "p-value method": "Monte Carlo", "Permutations": 49, "Seed": 1,
                                               "Show ECDF": False, "Pairwise comparisons": False},
            "Lognormal t-test": {"First": "x", "Second": "y", "Design": "Paired", "Report ratio": "First / Second",
                                 "Null ratio": 1., "Hypothetical geometric mean": 1., "Confidence level (%)": 95.,
                                 "Alternative": "Two-sided", "Log base": "10", "Graph": "Ratio estimation",
                                 "Pairing correlation": True},
            "Compare two variances": {"First": "x", "Second": "y", "Confidence level (%)": 95.,
                                      "Distribution": "Normal", "Graph": "None"},
            "Equivalence test (TOST)": {"Design": "Paired", "First": "x", "Second": "y",
                                        "Lower margin": -5., "Upper margin": 25., "Alpha": .05},
            NESTED_T: {}, NESTED_ANOVA: {"Post-hoc": "Holm"},
            "Mann–Whitney": {"Response": "y", "Group": "Group"},
            "Wilcoxon signed-rank": {"First": "x", "Second": "y"},
            "Exact sign test": {"Data": "Paired columns (Second − First)", "First": "x", "Second": "y"},
            "Pitman–Morgan paired variances": {"X": "x", "Y": "y", "Alternative": "Two-sided", "Show graph": True},
            "Mann–Kendall trend": {"Response": "y", "Time": "x", "p-value method": "Automatic",
                                   "Alternative": "Two-sided", "Sen slope": True},
            "Shewhart control charts": {"Measurement": "y", "Phase column": "Group", "Reference phase": "A",
                                       "Monitoring phase": "B"},
            "Measurement system study (Gage R&R)": {"Measurement": "y", "Part": "Factor", "Operator": "Group"},
            "Process capability": {"Measurement": "y", "Subgroup": "Factor", "Lower specification limit": 0.,
                                   "Upper specification limit": 60.},
            "Kruskal–Wallis": {"Response": "y", "Group": "Group"},
            "Jonckheere–Terpstra test": {"Sample format": "Separate numeric columns",
                                         "Sample columns": ["x", "y", "z"],
                                         "p-value method": "Normal approximation"},
            "Mood median test": {"Variables": ["x", "y", "z"], "Ties": "Below", "Yates correction": False},
            "Correlation": {"X": "x", "Y": "y", "Method": "Pearson"},
            "Correlate against control": {"X": "x", "Variables": ["y", "z"]},
            "Compare independent correlations": {"X": "x", "Y": "y", "Group": "Group"},
            "Repeated-measures correlation": {"Subject": "Subject", "X": "x", "Y": "y", "Show graph": False},
            "Correlation matrix": {"Variables": ["x", "y", "z"]},
            "Partial correlation": {"Variables": ["x", "y"], "Covariates": ["z"]},
            "Distance correlation": {"X variables": ["x"], "Y variables": ["y"]},
            "PERMANOVA": {"Responses": ["x", "y"], "Factor": "Group", "P value": "Monte Carlo", "Permutations": 99},
            "Principal coordinates and PERMDISP": {"Variables": ["x", "y"], "Group": "Group",
                                                   "Dispersion test": True, "Permutations": 99, "Seed": 1},
            "PCoA ordination graph": {"Horizontal axis": 1, "Vertical axis": 2},
            "K-medoids (PAM)": {"Variables": ["x", "y"], "Clusters": 3, "Distance": "Manhattan"},
            "K-medoids assignment plot": {"Horizontal variable": "y", "Vertical variable": "x",
                                          "Medoid markers": True},
            "Factorial PERMANOVA": {"Responses": ["x", "y"], "Factor A": "Group", "Factor B": "Factor",
                                    "P value": "Monte Carlo", "Permutations": 99, "Seed": 1},
            "Contingency table": {"Rows": "Group", "Columns": "Factor"},
            "Stratified 2×2 tables": {"Input format": "Observations", "Stratum": "Factor", "Group": "Group",
                                      "Outcome": "Event", "Exposed level": "A", "Event level": "1",
                                      "Swap groups": False, "p-value method": "Automatic",
                                      "Alternative": "Two-sided"},
            "Paired proportions": {"Input format": "Observations", "Before": "Before", "After": "After",
                                   "Negative value": "off", "Positive value": "on", "Graph": False},
            "Paired nominal comparisons": {"Input format": "Observations", "Before": "Group", "After": "Factor"},
            "Cochran's Q for repeated measures": {"Conditions": ["T1", "T2", "T3"], "Graph": False},
            "Fleiss' kappa": {"Rater columns": ["R1", "R2", "R3"]},
            "Fine–Gray regression": {"Time": "x", "Status": "Cause", "Censor code": "0", "Event codes": ["1", "2"],
                                     "Cause of interest": "1", "Predictors": ["z"]},
            "Krippendorff's alpha": {"Rater columns": ["R1", "R2", "R3"]},
            "Lin's concordance correlation coefficient": {"Method X": "x", "Method Y": "y"},
            "Time-dependent ROC": {"Time": "x", "Status": "Event", "Event code": "1", "Censor code": "0",
                                   "Score": "z", "Horizons": [5.5, 10.5]},
            "Compare time-dependent AUCs": {"Time": "x", "Status": "Event", "Event code": "1", "Censor code": "0",
                                            "Score A": "z", "Score B": "y", "Horizons": [5.5, 10.5]},
            "Linear regression": {"X": "x", "Y": "y"},
            "Compare regression lines": {"X": "x", "Y": "y", "Group": "Group"},
            "Nonlinear regression": {"X": "x", "Y": "fit", "Model": "One-phase decay"},
            "Compare nonlinear models": {"X": "x", "Y": "stim",
                                        "Nested models": "Stimulation (standard slope) → Stimulation (variable slope)"},
            "Compare models (AICc)": {"X": "x", "Y": "stim", "Models": ["Michaelis–Menten", "Straight line"],
                                      "Show graph": False},
            "Grouped two-way ANOVA": {"Row labels": "Row", "Y columns": ["a [1]", "a [2]", "b [1]", "b [2]"]},
            "Two-way ANOVA from summaries": {"Input": "Groups in rows", "Row factor variable": "A",
                                             "Column factor variable": "B", "Mean": "Mean", "Dispersion": "SD",
                                             "Sample size": "N", "Dispersion type": "SD"},
            "Multifactor ANOVA": {"Response": "z", "Factors": ["Group", "Factor"], "Interaction order": 2,
                                 "Compare marginal means by": "Group", "Within factors (simple effects)": ["Factor"]},
            "ANCOVA": {"Response": "y", "Covariate": "x", "Group": "Group", "Slope model": "By group",
                       "Reference X": None, "Reference domain": "Allow extrapolation", "Comparisons": "All pairs",
                       "Adjustment": "Holm", "Confidence level (%)": 95., "Graph": "Fitted lines"},
            "MANOVA": {"Responses": ["y", "z"], "Factor A": "Group", "Factor B": "Factor",
                       "Interaction A × B": True, "Covariates": ["x"], "Test statistic": "All four statistics"},
            "Kaplan–Meier survival": {"Time": "x", "Event": "Event", "Group": "Factor",
                                    "Pairwise correction": "Holm", "Show risk table below graph": True},
            "K-means model selection": {"Variables": ["x", "z"], "Maximum k": 4,
                                        "Standardize": True, "Seed": 42, "Criterion": "Silhouette"},
            "K-means clustering": {"Variables": ["x", "z"], "Clusters": 2, "Standardize": True, "Seed": 42},
            "K-means stability": {"Variables": ["x", "z"], "Maximum k": 3, "Resamples": 10, "Seed": 42},
            KMEANS_ASSIGNMENT_PLOT: {"Number of clusters": 2, "X": "x", "Y": "z"},
            "Hierarchical clustering": {"Variables": ["x", "z"], "Clusters": 2, "Standardize": True,
                                        "Linkage": "average", "Distance": "euclidean"},
            HIERARCHY_GRAPH: {"Graph output": "Heat map"},
            "Scatter / confidence ellipse": {"X": "x", "Y": "z", "Group": "Group",
                                             "Ellipse": "Convex hull", "Level (%)": 95.0},
            "Scatter plot with marginal histograms": {"X": "x", "Y": "z", "X bins": 5, "Y bins": 4},
            "XY error bars": {"X": "x", "Y": "z", "Y lower error": "p", "Group": "Group"},
            "XY series": {"X": "x", "Y columns": ["y", "z"]},
            "Parts of whole graph": {"Values": "x", "Graph style": "Donut"},
            "Pareto plot": {"Category": "Group", "Weight": "x", "Threshold": 80},
            "Mosaic plot": {"X category": "Group", "Y category": "Factor"},
            "Alluvial plot": {"Stages": ["Group", "Factor"]},
            "Set intersections": {"Sets": ["S1", "S2", "S3"]},
            "Calendar heat map": {"Dates": "Day", "Values": "x"},
            "XY traces per replicate": {"X": "X", "X identity": "base:1",
                                        "Replicates": [{"id": "base:2", "name": "A [1]"},
                                                       {"id": "base:3", "name": "A [2]"}]},
            "Individual response waterfall": {"Value mode": "Percent change", "Initial": "x", "Final": "y", "ID": "Subject", "Group": "Group", "Color by group": True, "Sort order": "Descending", "Orientation": "Vertical", "Lower threshold": -30, "Upper threshold": 20},
            "Paired dot plot": {"First": "x", "Second": "y", "Label": "Subject", "Sort order": "Difference descending", "Show delta": True, "Zero guide": True},
            "Ternary plot": {"Left (A)": "x", "Right (B)": "y", "Top (C)": "z", "Group": "Group", "ID": "Subject", "Scale": "Percent (0–100%)", "Grid step (%)": 20, "Show ID labels": False},
            "Compare observed distribution with expected": {"Observed counts": "x"},
            "Column graph": {"Variables": ["x", "z"], "Graph style": "Individual points", "Interval": "SEM"},
            "Grouped graph": {"Variables": ["x", "z"], "Row titles": "Group", "Graph style": "Bars"},
            "Heat map": {"Variables": ["x", "y", "z"]},
            "Frequency distribution": {"Variables": ["x", "z"], "Distribution": "Exact cumulative"},
            "Histogram": {"Response": "x", "Bins": 4},
            "Box / violin plot": {"Response": "y", "Group": "Group", "Style": "Violin"},
            "Grouped distribution plot": {"Response": "y", "Category": "Group", "Split by": "Factor", "Style": "Violin"},
            "Empirical cumulative distribution": {"Input": "Single response", "Response": "y", "Group": "Group",
                                                  "Y axis": "Proportion"},
            "Interaction plot": {"Response": "y", "X factor": "Group", "Series factor": "Factor"},
            "Raincloud plot": {"Response": "y", "Group": "Group", "Orientation": "Vertical"},
            "Ridgeline plot": {"Input": "Long", "Response": "y", "Group": "Group", "Group order": ["A", "B"], "Bandwidth mode": "Automatic", "Height": 1.4, "Show median": True},
            "Bubble plot": {"X": "x", "Y": "y", "Size": "z", "Group": "Group", "Label": "Factor"},
            "Parallel coordinates": {"Variables": ["x", "y", "z"], "Inverted variables": ["y"], "Group": "Group"},
            "Before/after": {"Pairs": [{"Before": "x", "After": "y", "Title": ""}], "Subject": "Subject"},
            "Subject trajectories": {"Input": "Separate columns", "X": "x", "Y columns": ["y", "z"]},
            "Forest plot": {"Study": "Group", "Estimate": "x", "Lower limit": "p", "Upper limit": "y"},
            "Meta-analysis of effect estimates": {"Study": "Group", "Estimate": "z", "Standard error": "p",
                                                  "Show graph": False},
            "Meta-regression (REML)": {"Study": "Group", "Estimate": "z", "Standard error": "p",
                                       "Numeric moderators": ["x"], "Categorical moderators": ["Factor"],
                                       "Show graph": False},
            "One-way ANOVA": {"Response": "y", "Group": "Group", "Method": "Welch", "Post-hoc": "Games–Howell"},
            "Repeated measures ANOVA": {"Response": "y", "Factors": ["Group"], "Subject": "Subject",
                                        "Sphericity correction": "None"},
            "Friedman": {"Response": "y", "Group": "Group", "Subject": "Subject"},
            "Page's test for ordered repeated measures": {
                "Conditions": ["x", "y", "z"], "p-value method": "Normal approximation"},
            "Skillings–Mack test": {"Block": "Subject", "Conditions": ["x", "y", "z"],
                                    "p-value method": "Asymptotic"},
            "Quade test": {"Block": "Subject", "Conditions": ["x", "y", "z"],
                           "p-value method": "F approximation"},
            "ROC curve": {"Control": "x", "Patient": "z", "Direction": "Automatic"},
            "Compare paired ROC curves": {"Control A": "x", "Control B": "y", "Patient A": "z", "Patient B": "p",
                                          "Direction A": "Higher in patients", "Direction B": "Higher in patients"},
            "Compare independent ROC curves": {"Control A": "x", "Patient A": "z", "Control B": "y", "Patient B": "p",
                                               "Direction A": "Higher in patients", "Direction B": "Lower in patients",
                                               "Area": "Full", "Inference": "DeLong"},
            "Precision–recall curve": {"Outcome": "Event", "Positive": "1", "Negative": "0", "Score": "x",
                                       "Second score": "z", "Second direction": "Lower is positive"},
            "Bland–Altman": {"First": "x", "Second": "y", "Method": "Difference"},
            "Bland–Altman for repeated pairs": {"Subject": "Subject", "First": "x", "Second": "y"},
            "Cohen's kappa": {"First rating": "Group", "Second rating": "Factor"},
            "Intraclass correlation": {"Raters": ["x", "y", "z"], "Subject": "Subject"},
            "Deming regression": {"X": "x", "Y": "y", "Y / X error variance": 1.},
            "Passing–Bablok regression": {"X": "x", "Y": "y", "Confidence level (%)": 95.0, "Identity line": False},
            "Theil–Sen regression": {"X": "x", "Y": "y", "Intercept method": "Separate",
                                     "Confidence level (%)": 95.0, "Linked graph": True},
            "Area under curve": {"X": "x", "Y": "y", "Baseline": 10.},
            "Interpolate a standard curve": {"X": "x", "Y": "y", "Unknown responses": "Unknown"},
            "Plot a function": {"Model": "Straight line", "X source": "Worksheet", "X column": "x",
                                "Curves": [{"name": "Line", "parameters": {"Intercept": 1, "Slope": 2}}]},
            "Smooth / differentiate / integrate": {"X": "x", "Y": "y", "Method": "LOWESS", "LOWESS fraction": .5},
            "Fit spline/LOWESS": {"X": "x", "Y": "y", "Method": "Akima spline", "Direction": "X from Y",
                                  "Query": "Unknown", "Residuals": True},
            "Principal component analysis": {"Variables": ["x", "y", "z"], "Standardize": True},
            "Exploratory factor analysis": {"Variables": ["x", "y", "z", "fit", "stim"], "Factors": 1},
            "Multiple regression": {"Response": "y", "Predictors": ["x", "Factor"],
                                    "Categorical predictors": ["Factor"], "Family": "Linear"},
            "Validate binary logistic model": {"Response": "Event", "Predictors": ["z"], "Folds": 2},
            "Negative binomial regression": {"Response": "Event", "Predictors": ["x", "Factor"],
                                             "Categorical predictors": ["Factor"], "Dispersion mode": "Fixed"},
            "Ordinal logistic regression": {"Response": "Stage", "Predictors": ["z"], "Categorical predictors": [],
                                            "Category order": ["Low", "Medium", "High"],
                                            "Confidence level (%)": 95., "Profiles": [], "Show graph": False},
            "Multinomial logistic regression": {"Response": "Stage", "Predictors": ["z"], "Categorical predictors": [],
                                                "Class order": ["Low", "Medium", "High"], "Reference class": "Medium",
                                                "Confidence level (%)": 95., "Show graph": False},
            "Firth logistic regression": {"Response": "Event", "Event class": "1", "Predictors": ["z", "Factor"],
                                          "Categorical predictors": ["Factor"],
                                          "Intervals and tests": "Wald", "Show graph": False},
            "Quantile regression": {"Response": "y", "Predictors": ["x", "Factor"],
                                    "Categorical predictors": ["Factor"], "Quantiles": [0.25, 0.5, 0.75],
                                    "Show graph": False},
            "Partial least squares regression": {"Response": "y", "Predictors": ["x", "z"],
                                                 "Component choice": "Fixed number", "Components": 1},
            "Ridge regression": {"Response": "y", "Predictors": ["x", "z"], "Lambda choice": "Fixed lambda",
                                 "Lambda": 1.0},
            "Binary ridge logistic regression": {"Response": "Event", "Event class": "1", "Predictors": ["x", "z"],
                                                 "Lambda choice": "Fixed lambda", "Lambda": 1.0},
            "Elastic net regression": {"Response": "y", "Predictors": ["x", "z"], "Alpha": 0.6,
                                       "Lambda choice": "Fixed lambda", "Lambda": 0.1},
            "Binary elastic net logistic regression": {"Response": "Event", "Event class": "1",
                                                       "Predictors": ["x", "z"], "Alpha": 0.5,
                                                       "Lambda choice": "Fixed lambda", "Lambda": 1.0},
            "Huber robust regression": {"Response": "y", "Predictors": ["x", "z"]},
            "Linear discriminant analysis": {"Class column": "Event", "Predictors": ["x", "z"]},
            "Quadratic discriminant analysis": {"Class column": "Event", "Predictors": ["x", "z"]},
            "Regularized discriminant analysis": {"Class column": "Event", "Predictors": ["x", "z"]},
            "Canonical correlation": {"X variables": ["x", "z"], "Y variables": ["y", "Subject"],
                                      "Show graph": False},
            "Hurdle count regression": {"Count": "Visits", "Predictors of a positive count": [],
                                        "Intercept only (probability of a positive count)": True,
                                        "Predictors of the count if positive": ["z"],
                                        "Categorical predictors (count)": [],
                                        "Count distribution": "Zero-truncated Poisson", "Show graph": False},
            "Cox regression": {"Time": "x", "Event": "Event", "Predictors": ["z"],
                               "Categorical predictors": [], "Ties": "Efron"},
            "Competing risks": {"Time": "x", "Status": "Event", "Group": "Group", "Censor code": "0",
                                "Event codes": ["1", "2"], "Gray tests": "Omnibus and pairwise",
                                "Times": [2., 6., 40.]},
            "Weibull AFT regression": {"Time": "x", "Event": "Event", "Predictors": ["z"],
                                        "Categorical predictors": [], "Event value": "1", "Censor value": "0",
                                        "Shape mode": "Estimated ML", "Confidence level (%)": 95.,
                                        "Profiles": [{"Name": "Mid", "Values": {"z": 3.}}], "Times": [2., 6., 40.],
                                        "Show graph": True},
            "Restricted mean survival time": {"Time": "x", "Status": "Event", "Group": "Group",
                                              "Reference group": "A", "Horizon": 6.},
            "Kolmogorov–Smirnov": {"First": "x", "Second": "y"},
            "Multiple t-tests": {"Variables": ["y", "z"], "Group": "Group", "Design": "Welch", "Correction": "Holm"},
            "Multiple tests (one per row)": {"First replicates": ["x", "y"], "Second replicates": ["z", "p"]},
            "Adjust a stack of p values": {"p value": "p", "Correction": "Holm"},
            "Control false discoveries": {"p columns": ["p"], "Show diagnostic plot": False},
            "Normalize": {"Variables": ["x", "y"], "Method": "Z score"},
            REFERENCE_NORMALIZATION: {"Variables": ["y", "z"], "X": "x", "Graph results": True},
            "Transform": {"Variables": ["x", "y"], "Operation": "Log10"},
            "Transform XY values": {"X": "x", "Y columns": ["y"], "X transformation": "Natural log",
                                    "Y transformation": "Multiply by", "Y coefficient": 1.5},
            "Transform concentrations (X)": {"X": "x", "Replace zero X": False,
                                             "Zero replacement (original units)": 1e-11,
                                             "Change units": "Multiply by", "Unit factor": 1e3, "Logarithm": "Log10"},
            "Remove baseline and column math": {"Data columns": ["y"], "Baseline column": "z", "X": "x",
                                                "Row titles": "Group", "Baseline": "Linear fit of baseline column vs X",
                                                "Rows for baseline (K)": 1, "Drop baseline rows": False,
                                                "Operation": "Percent difference: 100 × (Y − baseline) / baseline"},
            "Prune rows": {"X": "x", "Method": "Average every K rows (sorted by X)",
                           "X minimum (blank = no limit)": "", "X maximum (blank = no limit)": "",
                           "Rows per group (K)": 3, "Average only rows above an X threshold": True, "X threshold": 4.},
            "Fraction of total": {"Variables": ["x", "Event"], "Row titles": "Subject", "Divide by": "Row total",
                                  "Show as": "Percentages", "Confidence interval": "Clopper–Pearson (exact)",
                                  "Confidence level (%)": 95.},
            "Extract and rearrange": {"Output table": "Grouped", "Response variable": "y",
                                      "Row factor variable": "Group", "Column factor variable": "Factor"},
            "Select and Transform": {"Variables": ["Group", "x"],
                                     "Row filters": [{"column": "x", "operator": ">", "target": "Number", "value": "8"}],
                                     "Calculated variables": [{"name": "Scaled", "expression": "x / 2"}]},
            "Row statistics": {"Variables": ["x", "y"]},
            "Reshape replicates": {"Variables": ["x", "y"], "Row label": "Factor"},
            "Outlier test (Grubbs)": {"Response": "z", "Alpha": .05},
            "Transpose X and Y": {"X": "x", "Y sets": [{"name": "Y", "mode": "Single", "columns": ["y"]}]},
            "Reshape long and wide": {"Direction": "Wide to long", "ID columns": ["x"], "Measure columns": ["y", "z"]},
            "Pivot table": {"Row keys": ["Group"], "Column key": "Factor",
                            "Measures": [{"Column": None, "Aggregation": "Row count", "Alias": "Rows"},
                                         {"Column": "y", "Aggregation": "Mean", "Alias": "Mean"}],
                            "Total row": True, "Total column": True},
            "Join worksheets by key": {"Join right sheet": "Sites", "Join left keys": ["Group"],
                                       "Join right keys": ["Group"], "Join type": "Left",
                                       "Join cardinality": "Many-to-one"},
            "Identify outliers": {"Variables": ["x", "y", "z"], "Method": "ROUT", "Q (%)": 1.},
            "Generalized ESD test (Rosner)": {"Columns": ["x", "y", "z"], "Maximum suspects": 1, "Alpha": 0.05},
            "Power and sample size": {"Goal": "Sample size", "Design": "Independent t", "Standardized effect": .5,
                                      "Alpha": .05, "Target power": .8, "ANOVA groups": 3},
            "Power for paired proportions": {"Goal": "Sample size", "Alpha (%)": 5, "Target power": .8,
                                             "Negative to positive (%)": 30, "Positive to negative (%)": 10,
                                             "Graph": False},
            "Monte Carlo study": {"Study": "Welch difference", "Replicates": 20, "N A": 5, "N B": 6},
            "Fit custom equation": {"X": "x", "Y": "y", "Group": None, "Equation": "A + B*X",
                                    "Parameters": [{"name": "A", "start": 1., "lower": None, "upper": None, "fixed": False},
                                                   {"name": "B", "start": 1., "lower": None, "upper": None, "fixed": False}],
                                    "Weighting": "Unweighted", "SD column": None, "Confidence level (%)": 95.,
                                    "Curve points": 50},
            "Global fit custom equation": {"X": "x", "Y": "y", "Group": "Group", "Equation": "A + B*X",
                                           "Parameters": [
                                               {"name": "A", "start": 1., "lower": None, "upper": None,
                                                "fixed": False, "shared": False},
                                               {"name": "B", "start": 1., "lower": None, "upper": None,
                                                "fixed": False, "shared": True}],
                                           "Series constraints": [], "Weighting": "Unweighted", "SD column": None,
                                           "Confidence level (%)": 95., "Curve points": 40},
            "Robust curve fit": {"X": "x", "Y columns": ["y"], "Model": "Straight line", "Loss": "Cauchy",
                                 "Scale method": "Pilot MAD", "Initial parameters": {}},
            "Cluster silhouette": {"Variables": ["x", "y"], "Cluster": "Group", "Graph": False},
            KMEANS_METRIC_GRAPH: {KMEANS_METRIC: "WSS"},
            "Simulate data": {"Distribution": "XY with normal noise", "N": 30, "Seed": 42,
                              "Mean": 0., "SD": 1., "X minimum": 0., "X maximum": 1.,
                              "Intercept": 0., "Slope": 1., "Success probability A": .5, "Success probability B": .5},
        }
        for name, options in cases.items():
            with self.subTest(method=name):
                selected = curve if name in {"Nonlinear regression", "Compare nonlinear models", "Compare models (AICc)",
                                                 "Exploratory factor analysis"} else data
                if name == "Global nonlinear regression":
                    selected = curves
                if name == "One-way ANOVA from summaries":
                    selected = data.iloc[1:].copy()
                if name == "Unpaired t-test from summaries":
                    selected = data.iloc[1:3].copy()
                if name == "Mixed-effects model (REML)":
                    selected = data.copy()
                    selected.loc[0, "y"] = np.nan
                if name in {NESTED_T, NESTED_ANOVA}:
                    groups = 2 if name == NESTED_T else 3
                    selected = pd.DataFrame({f"Group {group + 1} [{rep + 1}]": np.arange(4.) / 4 + 2 * group + rep
                                             for group in range(groups) for rep in range(3)})
                    selected.attrs["table_format"] = "nested"
                if name == "Two-way ANOVA from summaries":
                    selected = pd.DataFrame({"A": ["A0", "A0", "A1", "A1"], "B": ["B0", "B1", "B0", "B1"],
                                             "Mean": [2., 6., 4., 12.], "SD": [1., 1., 1., 1.], "N": [3, 3, 3, 3]})
                if name == "Grouped two-way ANOVA":
                    selected = pd.DataFrame({"Row": ["First", "Second"], "a [1]": [1., 3.],
                                             "a [2]": [2., 4.], "b [1]": [3., 9.], "b [2]": [4., 7.]})
                if name == "Paired proportions":
                    selected = pd.DataFrame({"Before": ["off", "off", "on", "on", "off"],
                                             "After": ["on", "off", "off", "on", "on"]})
                if name == "Fine–Gray regression":
                    selected = data.assign(Cause=np.tile([0, 1, 2, 1], 4))
                if name == "Krippendorff's alpha":
                    selected = pd.DataFrame({"R1": ["a", "b", "a", None], "R2": ["a", "b", "b", "c"],
                                             "R3": ["a", None, "b", "c"]})
                if name == "Fleiss' kappa":
                    selected = pd.DataFrame({"R1": ["a", "b", "a", "c"], "R2": ["a", "b", "b", "c"],
                                             "R3": ["a", "c", "b", "c"]})
                if name == "Set intersections":
                    selected = pd.DataFrame({
                        "S1": [1, 1, 0, 0, 1],
                        "S2": [1, 0, 1, 0, 1],
                        "S3": [0, 1, 1, 0, 1],
                    })
                if name == "Calendar heat map":
                    selected = data.assign(Day=[f"2024-02-{day:02d}" for day in range(1, len(data) + 1)])
                if name == "XY traces per replicate":
                    selected = pd.DataFrame({"X": [0.0, 1.0, 2.0], "A [1]": [1.0, None, 3.0],
                                             "A [2]": [2.0, 4.0, 5.0]})
                    selected.attrs["table_format"] = "XY with replicates"
                if name == "Cochran's Q for repeated measures":
                    selected = pd.DataFrame({"T1": [0, 0, 1, 0], "T2": [1, 0, 1, 1], "T3": [1, 1, 1, 0]})
                if name == "Hurdle count regression":
                    selected = data.assign(Visits=[0, 1, 3, 0, 2, 0, 5, 1, 0, 2, 4, 0, 1, 3, 0, 2])
                if name in {"Ordinal logistic regression", "Multinomial logistic regression"}:
                    selected = data.assign(Stage=np.tile(["Low", "Medium", "High", "Medium"], 4))
                if name == "Friedman":
                    selected = pd.DataFrame({"y": [1, 2, 4, 2, 1, 4, 2, 3, 5, 4, 3, 8],
                                             "Group": list("abc") * 4, "Subject": np.repeat(np.arange(4), 3)})
                if name == HIERARCHY_GRAPH:
                    tree = analyse("Hierarchical clustering", data, cases["Hierarchical clustering"])
                    selected = result_frame(tree, "Merges")
                if name == KMEANS_METRIC_GRAPH:
                    scan = analyse(KMEANS_SELECTION, data, cases[KMEANS_SELECTION])
                    selected = result_frame(scan, "Selection")
                if name == "PCoA ordination graph":
                    ordination = analyse("Principal coordinates and PERMDISP", data,
                                         cases["Principal coordinates and PERMDISP"])
                    selected = result_frame(ordination, "Coordinates")
                if name == "K-medoids assignment plot":
                    fit = analyse("K-medoids (PAM)", data, cases["K-medoids (PAM)"])
                    selected = result_frame(fit, "Assignments")
                if name == KMEANS_ASSIGNMENT_PLOT:
                    scan = analyse(KMEANS_SELECTION, data, {**cases[KMEANS_SELECTION], ASSIGNMENTS: True})
                    selected = result_frame(scan, ASSIGNMENTS_TABLE)
                # The application resolves the right worksheet of a join and passes it with the recipe.
                extra = ({"join_data": pd.DataFrame({"Group": ["A", "B"], "Site": ["North", "South"]})}
                         if name == "Join worksheets by key" else {})
                results = analyse(name, selected, options, **extra)
                self.assertTrue(results.figure if name == HIERARCHY_GRAPH else results.tables)
                self.assertTrue(all(isinstance(table, pd.DataFrame) for table in results.tables.values()))
                self.assertEqual(results.figure is not None, name in GRAPH_METHODS)
                if results.figure:
                    self.assertTrue(results.figure.axes)
        self.assertEqual(set(METHODS), set(cases))
        visible = [method for group in GROUPS.values() for method in group]
        self.assertEqual(len(visible), len(set(visible)))
        self.assertEqual(set(visible), set(METHODS))

    def test_compare_models_is_offered_under_regression_and_curves(self):
        self.assertIn("Compare models (AICc)", GROUPS["Regression and Curves"])
        self.assertEqual(METHODS["Compare models (AICc)"]["Models"], "Model list")

    def test_paired_columns_use_row_matches_and_drop_incomplete_pairs(self):
        table = pd.DataFrame({"A": [5, 8, None, 10], "B": [2, 7, 3, 6]})
        result = analyse("Paired t-test (columns)", table, {"First": "A", "Second": "B"}).tables["t-test"]["Value"]
        self.assertEqual([result["First"], result["Second / null"], result["N first"], result["df"]],
                         ["A", "B", 3, 2])
        self.assertAlmostEqual(result["Difference"], 8 / 3)
        self.assertAlmostEqual(result["t"], 8 / np.sqrt(7))
