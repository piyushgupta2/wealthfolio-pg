"""Certify uniqueness before reporting a money-weighted return."""

from math import gcd


# Bound exact isolation work after reducing equally spaced cash-flow dates.
MAX_ISOLATION_DEGREE = 256


def has_unique_positive_root(terms):
    """Accept nonzero coefficients ordered by day offset."""
    if len(terms) < 2:
        return False
    changes = sum((a > 0) != (b > 0) for (_, a), (_, b) in zip(terms, terms[1:]))
    if changes <= 1:
        return changes == 1

    # Factoring out the lowest power removes only zero roots. Dividing the
    # remaining powers by their GCD preserves the positive roots' uniqueness.
    first_day = terms[0][0]
    stride = gcd(*(day - first_day for day, _ in terms))
    if (terms[-1][0] - first_day) // stride > MAX_ISOLATION_DEGREE:
        return False

    from sympy import Poly, Rational, Symbol

    coefficients = {((day - first_day) // stride,): Rational(str(value)) for day, value in terms}
    polynomial = Poly.from_dict(coefficients, Symbol("growth"), domain="QQ")
    return len(polynomial.intervals(inf=0, fast=True)) == 1
