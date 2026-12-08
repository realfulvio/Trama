"""Field-error sentences of the ANCOVA engines, kept apart so the text catalog loads without SciPy."""

CONDITIONAL = {
    "values_type": "Enter the covariate values as numbers for each covariate.",
    "values_covariate": "{name} is not a covariate of the model, so it cannot have values.",
    "values_empty": "Enter at least one value for {name}, or leave it empty to use its reference.",
    "values_number": "The value {value} for {name} must be a finite number.",
    "values_many": "{name} has more than {limit} values.",
    "values_repeat": "The value {value} for {name} is listed more than once.",
    "grid": "The table would have {rows} rows. The limit is {limit}.",
    "enabled": "Choose whether to report this table.",
    "covariate": "Choose one of the covariates of the model.",
    "held": "Held values cannot name {name}: it is the covariate that is analysed.",
    "factors_type": "Choose the factors from the factors of the model.",
    "factors_absent": "{name} is not a factor of the model.",
    "factors_repeat": "{name} is chosen more than once.",
    "comparison": "Choose none, all pairs or a reference level for the slope comparisons.",
    "compare_factor": "Choose the factor whose levels are compared; it must be one of the slope factors.",
    "reference": "The reference level {level} is not a level of {name}.",
    "reference_missing": "Choose the reference level for the slope comparisons.",
    "reverse": "Choose whether to reverse the direction of the comparisons.",
    "confidence": "The confidence level must be a finite number greater than 0 and less than 1.",
    "interval": "Choose the mean confidence interval or the individual prediction interval.",
    "observations": "Choose whether to show the observations.",
    "points": "Choose a whole number of grid points from 2 to {limit}.",
    "range": "Enter a finite X range with the minimum below the maximum.",
    "no_covariate": "This table needs at least one covariate in the model.",
    "levels": "{name} has fewer than two levels in the rows used by the fit.",
}

COVARIATES = {
    "type": "Choose covariates as a list of column names.",
    "repeat": "Covariate {name} is listed more than once.",
    "same": "Covariate {name} is already the response or a factor.",
    "missing": "Covariate {name} is not in the table.",
    "numeric": "Covariate {name} must be a numeric column.",
    "rows": "The response, the factors and the covariates have no complete row in common.",
    "constant": "Covariate {name} is constant in the rows used by the model.",
    "redundant": "Covariate {name} repeats {other} in the rows used by the model.",
    "empty": "The design has an empty cell ({cell}).",
    "reference": "The reference for {name} must be a finite number.",
    "rank": "The model does not have full rank with these covariates.",
    "df": "The model with these covariates has no residual degrees of freedom.",
    "variance": "The fitted model has no measurable residual variance.",
    "sums": ("Type I and Type II sums of squares are not available when covariates are included. "
             "Choose Type III."),
    "terms_type": "Choose the covariate terms as a list; each term names its covariates and its factors.",
    "terms_shape": ("The covariate term {term} must combine one covariate with one or two factors, "
                    "or two covariates."),
    "terms_repeat": "The covariate term {term} is listed more than once.",
    "terms_covariate": "The covariate term {term} uses {name}, which is not one of the covariates.",
    "terms_factor": "The covariate term {term} uses {name}, which is not a factor of the model.",
    "terms_hierarchy": ("The covariate term {term} needs {needed} in the model first "
                        "(strong hierarchy)."),
    "terms_factor_term": ("The covariate term {term} needs the interaction {needed} among the model "
                          "terms of the factors."),
    "terms_count": "Covariate interactions support at most two covariates.",
}
