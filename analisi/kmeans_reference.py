"""Reproducible reference samples for K-means along uncentered component axes."""
from math import hypot, sqrt
from numbers import Integral

import numpy as np

from .field_error import FieldError


_MASK = (1 << 64) - 1


def _linear_step(word):
    return (2862933555777941757 * word + 7046029254386353087) & _MASK


def _mixed_step(word):
    word ^= word >> 17
    word ^= (word << 31) & _MASK
    return word ^ (word >> 8)


def _carry_step(word):
    return 4294957665 * (word & 0xFFFFFFFF) + (word >> 32)


def uniform_draws(seed):
    """Draw uniform doubles from the combined 64-bit generator Ran."""
    if isinstance(seed, (bool, np.bool_)) or not isinstance(seed, Integral) or not 0 <= seed <= _MASK:
        raise FieldError("Seed", "Enter a whole number between 0 and 2^64 − 1.")
    linear = _linear_step(int(seed) ^ 4101842887655102017)
    mixed = _mixed_step(linear)
    carry = _carry_step(mixed)
    mixed = _mixed_step(mixed)
    linear = _linear_step(_linear_step(linear))
    while True:
        linear = _linear_step(linear)
        mixed = _mixed_step(mixed)
        carry = _carry_step(carry)
        scrambled = linear ^ ((linear << 21) & _MASK)
        scrambled ^= scrambled >> 35
        scrambled ^= (scrambled << 4) & _MASK
        yield (((scrambled + mixed) & _MASK) ^ carry) * 2.0**-64


def _sum_in_order(values, axis=0):
    """Use the original order of a Householder dot product."""
    return np.add.accumulate(values, axis=axis).take(-1, axis=axis)


def _reflector(vector):
    scale = _sum_in_order(np.abs(vector))
    if scale == 0:
        return 0., 0., 0.
    vector /= scale
    squared_norm = _sum_in_order(vector * vector)
    first = vector[0]
    diagonal = sqrt(squared_norm) if first < 0 else -sqrt(squared_norm)
    vector[0] -= diagonal
    return scale, diagonal, first * diagonal - squared_norm


def _bidiagonal(values):
    """Reduce a rectangular matrix and keep the right Householder vectors in its rows."""
    matrix = values.copy()
    rows, columns = matrix.shape
    diagonal, off_diagonal = np.zeros((2, columns))
    for index in range(min(rows, columns)):
        column = matrix[index:, index]
        scale, pivot, denominator = _reflector(column)
        if scale:
            right = matrix[index:, index + 1:]
            if right.shape[1]:
                products = _sum_in_order(column[:, None] * right)
                right += column[:, None] * (products / denominator)
            column *= scale
        diagonal[index] = scale * pivot

        if index + 1 == columns:
            break
        row = matrix[index, index + 1:]
        scale, pivot, denominator = _reflector(row)
        if scale:
            below = matrix[index + 1:, index + 1:]
            if below.shape[0]:
                products = _sum_in_order(below * row, axis=1)
                below += products[:, None] * (row / denominator)
            row *= scale
        off_diagonal[index + 1] = scale * pivot
    return matrix, diagonal, off_diagonal


def _right_reflections(matrix, off_diagonal):
    columns = matrix.shape[1]
    vectors = np.eye(columns)
    for index in range(columns - 2, -1, -1):
        if off_diagonal[index + 1] != 0:
            row = matrix[index, index + 1:]
            right = vectors[index + 1:, index + 1:]
            products = _sum_in_order(right * row, axis=1)
            right += products[:, None] * ((row / row[0]) / off_diagonal[index + 1])
    return vectors


def _block_start(diagonal, off_diagonal, end, precision):
    for start in range(end, -1, -1):
        if abs(off_diagonal[start]) <= precision:
            return start
        if abs(diagonal[start - 1]) <= precision:
            # Cancel the connector next to a negligible diagonal entry with left rotations.
            cosine, sine = 0., 1.
            for index in range(start, end + 1):
                term = sine * off_diagonal[index]
                off_diagonal[index] *= cosine
                if abs(term) <= precision:
                    break
                length = hypot(term, diagonal[index])
                cosine, sine = diagonal[index] / length, -term / length
                diagonal[index] = length
            return start
    raise ArithmeticError("Bidiagonal block has no starting index.")


def _qr_sweep(diagonal, off_diagonal, vectors, start, end):
    """Apply the shifted Golub–Reinsch QR step to one unreduced block."""
    x, y, z = diagonal[start], diagonal[end - 1], diagonal[end]
    g, h = off_diagonal[end - 1], off_diagonal[end]
    shift = ((y - z) * (y + z) + (g - h) * (g + h)) / (2 * h * y)
    root = hypot(shift, 1.)
    stable = shift + root if shift >= 0 else shift - root
    f = ((x - z) * (x + z) + h * (y / stable - h)) / x
    cosine = sine = 1.
    for index in range(start, end):
        g, y = off_diagonal[index + 1], diagonal[index + 1]
        length = hypot(f, sine * g)
        off_diagonal[index] = length
        g, cosine, sine = cosine * g, f / length, sine * g / length
        f, g = x * cosine + g * sine, g * cosine - x * sine
        h, y = y * sine, y * cosine
        old = vectors[index].copy()
        vectors[index] = old * cosine + vectors[index + 1] * sine
        vectors[index + 1] = vectors[index + 1] * cosine - old * sine
        length = hypot(f, h)
        diagonal[index] = length
        if length:
            inverse = 1 / length
            cosine, sine = f * inverse, h * inverse
        f, x = cosine * g + sine * y, cosine * y - sine * g
    off_diagonal[start] = 0.
    off_diagonal[end] = f
    diagonal[end] = x


def component_reference_sample(low, high, shape, seed):
    """Fill the component ranges column by column, then draw the first center."""
    draws = uniform_draws(seed)
    values = np.fromiter(draws, float, count=shape[0] * shape[1]).reshape(shape, order="F")
    first = min(shape[0] - 1, int(shape[0] * next(draws)))
    return low + values * (high - low), first


def component_axes(values):
    """Return right singular axes in QR convergence order, without centering or sorting.

    Householder reduction and implicit QR follow Golub and Reinsch (1970),
    with the absolute deflation threshold scaled by binary64 epsilon.
    """
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            return _component_axes(values)
    except ArithmeticError as error:
        raise FieldError("Gap reference geometry", "Uncentered component ranges did not converge.") from error


def _component_axes(values):
    matrix, diagonal, off_diagonal = _bidiagonal(values)
    vectors = _right_reflections(matrix, off_diagonal)
    precision = np.finfo(float).eps * np.max(np.abs(diagonal) + np.abs(off_diagonal))
    for end in range(len(diagonal) - 1, -1, -1):
        for _ in range(48):
            start = _block_start(diagonal, off_diagonal, end, precision)
            if start == end:
                if diagonal[end] < 0:
                    vectors[end] *= -1
                break
            _qr_sweep(diagonal, off_diagonal, vectors, start, end)
        else:
            raise FieldError("Gap reference geometry", "Uncentered component ranges did not converge.")
    return vectors.T
