"""Reusable fitting settings for a new clustering dialog."""
from analisi import kmeans_options as km
from analisi.cluster_consensus import KL_SCALING
from analisi.field_error import FieldError
from .strings import qt


FIT_FIELDS = (km.SCALE, km.DISTANCE, km.ALGORITHM, km.INITIALIZATION, *km.ITERATION_FIELDS.values(),
              "Clusters", "Minimum k", "Maximum k", "Criterion", "Gap simulations", km.GAP_REFERENCE,
              KL_SCALING)


def check_counts(settings):
    if "Minimum k" in settings or "Maximum k" in settings:
        low, high = settings.get("Minimum k", 1), settings.get("Maximum k", 8)
        if not 1 <= low <= high <= 30:
            field = "Minimum k" if low < 1 or low > high else "Maximum k"
            raise FieldError(field, qt("qt.kmeans_count_range"))
    if "Clusters" in settings and settings["Clusters"] < 1:
        raise FieldError("Clusters", qt("qt.kmeans_min_count"))
    if "Gap simulations" in settings and not 5 <= settings["Gap simulations"] <= 100:
        raise FieldError("Gap simulations", qt("qt.kmeans_gap_limits"))


def reusable(values, schema):
    """Keep fitting choices independent of worksheet columns, row numbers and archived results."""
    if not isinstance(values, dict):
        return {}
    settings = {}
    for key in FIT_FIELDS:
        if key not in values or key not in schema:
            continue
        value, spec = values[key], schema[key]
        if isinstance(spec, tuple) and value in spec:
            settings[key] = value
        elif type(spec) is int and type(value) is int and value > 0:
            if key not in km.ITERATION_FIELDS.values() or value <= 1000:
                settings[key] = value

    try:
        check_counts(settings)
    except FieldError:
        return {}
    if values.get(km.SEED_MODE) == km.FIXED_SEED:
        seed = values.get("Seed")
        if type(seed) is int and seed >= 0:
            settings.update({km.SEED_MODE: km.FIXED_SEED, "Seed": seed})
    elif values.get(km.SEED_MODE) == km.AUTO_SEED:
        settings[km.SEED_MODE] = km.AUTO_SEED
    return settings
