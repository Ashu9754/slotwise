"""Measure an AI feature before and after every change."""
import math


# region: retrieval-metrics
def recall_at(k: int, ranked: list[str], relevant: set[str]) -> float:
    """What share of the relevant passages appear in the first k?"""
    return len(set(ranked[:k]) & relevant) / len(relevant)


def reciprocal_rank(ranked: list[str], relevant: set[str]) -> float:
    """1 if the first result is relevant, 1/2 if the second is, and so on."""
    for position, item in enumerate(ranked, start=1):
        if item in relevant:
            return 1 / position
    return 0.0
# endregion


# region: wilson
def wilson(passed: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """A 95% confidence interval for a pass rate. Honest on small samples."""
    if total == 0:
        return 0.0, 1.0
    rate = passed / total
    centre = rate + z * z / (2 * total)
    margin = z * math.sqrt(rate * (1 - rate) / total + z * z / (4 * total**2))
    scale = 1 + z * z / total
    return (centre - margin) / scale, (centre + margin) / scale
# endregion


# region: compare
def sign_test(before: list[bool], after: list[bool]) -> tuple[int, int, float]:
    """Compare two versions on the same cases. Only changed cases count.

    Returns (newly fixed, newly broken, two-sided p-value).
    """
    fixed = sum(a and not b for b, a in zip(before, after, strict=True))
    broken = sum(b and not a for b, a in zip(before, after, strict=True))
    changed = fixed + broken
    if changed == 0:
        return 0, 0, 1.0
    tail = sum(math.comb(changed, i) for i in range(max(fixed, broken), changed + 1))
    return fixed, broken, min(1.0, 2 * tail / 2**changed)


def agreement(first: list[bool], second: list[bool]) -> float:
    """Cohen's kappa: agreement beyond what chance alone would give."""
    n = len(first)
    observed = sum(a == b for a, b in zip(first, second, strict=True)) / n
    p, q = sum(first) / n, sum(second) / n
    expected = p * q + (1 - p) * (1 - q)
    return 1.0 if expected == 1 else (observed - expected) / (1 - expected)
# endregion
