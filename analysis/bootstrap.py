"""Bootstrap confidence intervals."""

import random
from typing import Callable, List, Tuple


def bootstrap_ci(
    values: List[float],
    n_bootstrap: int = 10000,
    confidence: float = 0.95,
    random_seed: int = 42,
) -> Tuple[float, float]:
    """Compute bootstrap confidence interval for the mean."""
    random.seed(random_seed)
    n = len(values)
    if n == 0:
        return (0.0, 0.0)
    
    estimates = []
    for _ in range(n_bootstrap):
        sample = [random.choice(values) for _ in range(n)]
        estimates.append(sum(sample) / len(sample))
    
    estimates.sort()
    alpha = 1 - confidence
    lo_idx = int(alpha / 2 * n_bootstrap)
    hi_idx = int((1 - alpha / 2) * n_bootstrap)
    
    lo = estimates[max(0, lo_idx)]
    hi = estimates[min(len(estimates) - 1, hi_idx)]
    
    return (lo, hi)


def bootstrap_median_ci(
    values: List[float],
    n_bootstrap: int = 10000,
    confidence: float = 0.95,
) -> Tuple[float, float]:
    """Bootstrap CI for median."""
    random.seed(42)
    n = len(values)
    if n == 0:
        return (0.0, 0.0)
    
    estimates = []
    for _ in range(n_bootstrap):
        sample = [random.choice(values) for _ in range(n)]
        estimates.append(sorted(sample)[len(sample) // 2])
    
    estimates.sort()
    alpha = 1 - confidence
    lo_idx = int(alpha / 2 * n_bootstrap)
    hi_idx = int((1 - alpha / 2) * n_bootstrap)
    
    return (estimates[max(0, lo_idx)], estimates[min(len(estimates) - 1, hi_idx)])


def format_ci(value: float, ci: Tuple[float, float], percent: bool = True) -> str:
    """Format value with confidence interval."""
    if percent:
        return f"{value*100:.1f} [{ci[0]*100:.1f}, {ci[1]*100:.1f}]"
    return f"{value:.3f} [{ci[0]:.3f}, {ci[1]:.3f}]"
