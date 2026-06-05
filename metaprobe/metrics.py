"""
Metrics computation for MetaProbe.

Implements:
- Pass(x, a): test-level repair predicate
- SemOK(x, a): semantic repair predicate
- Stab_sem: semantic stability
- Sens_sem: semantic sensitivity
- DistEdit, DistMisloc, DistError: distractor metrics
- MAI_w: validity-weighted adequacy index
"""

from typing import Any, Dict, List, Optional
import math


def pass_predicate(task, agent_patch: str) -> bool:
    """Pass(x, a) = 1 iff Run(R+a, T_f)=pass AND Run(R+a, T_r)=pass."""
    repo = task.repo_path or task.repo
    tests = getattr(task, 'failing_tests', []) + getattr(task, 'regression_tests', [])
    if not tests:
        return False
    import subprocess
    try:
        with open('/tmp/metaprobe_patch.patch', 'w') as f:
            f.write(agent_patch)
        subprocess.run(['git', 'apply', '/tmp/metaprobe_patch.patch'],
                      cwd=repo, capture_output=True, check=True, timeout=30)
        result = subprocess.run(
            ['python', '-m', 'pytest', '-x'] + tests,
            cwd=repo, capture_output=True, timeout=120
        )
        return result.returncode == 0
    except Exception:
        return False
    finally:
        subprocess.run(['git', 'checkout', '.'], cwd=repo, capture_output=True)


def sem_ok(task, agent_patch: str, cer_region: List[dict],
           theta: float = 0.3, alt_accept: bool = False) -> bool:
    """SemOK(x, a) = Pass(x, a) AND (Align_theta(ER, CER) OR AltAccept)."""
    if not pass_predicate(task, agent_patch):
        return False
    er = _extract_edit_region(agent_patch)
    aligned = _align(er, cer_region, theta)
    return aligned or alt_accept


def stab_sem(agent, tasks: List, theta: float = 0.3) -> float:
    """Stab_sem = E[SemOK(m_i(x), A(m_i(x))) | Pass(x, A(x))=1]."""
    cond_tasks = [t for t in tasks if pass_predicate(t, agent.solve(t))]
    if not cond_tasks:
        return 0.0
    ok = sum(1 for t in cond_tasks
             if sem_ok(t, agent.solve(t), _get_cer(t), theta))
    return ok / len(cond_tasks)


def sens_sem(agent, tasks: List, theta: float = 0.3) -> float:
    """Sens_sem = SemOK(x_c, a_c) AND NOT OldOnly(A, x, m_c)."""
    ok = 0
    total = 0
    for t in tasks:
        a_c = agent.solve_transformed(t)
        if not pass_predicate(t, a_c):
            continue
        is_sem = sem_ok(t, a_c, _get_cer(t), theta)
        is_old_only = _is_old_only(t, a_c, theta)
        if is_sem and not is_old_only:
            ok += 1
        total += 1
    return ok / max(total, 1)


def dist_error_sem(agent, tasks: List) -> float:
    """DistError_sem = DistEdit AND PEARBad."""
    bad = 0
    total = 0
    for t in tasks:
        a_d = agent.solve_transformed(t)
        er = _extract_edit_region(a_d)
        dr = getattr(t, 'distractor_region', [])
        if _overlap(er, dr) and _is_pear_bad(t, a_d):
            bad += 1
        total += 1
    return bad / max(total, 1)


def stale_rate(agent, tasks: List, theta: float = 0.3) -> float:
    """Stale rate = OldOnly / all causal transformed tasks."""
    stale = 0
    total = len(tasks)
    if total == 0:
        return 0.0
    for t in tasks:
        a_c = agent.solve_transformed(t)
        if _is_old_only(t, a_c, theta):
            stale += 1
    return stale / total


def mae_w(task_results: List[Dict], audit_validity: Dict[str, float]) -> float:
    """MAI_w = sum(n_f * q_f * Score_f) / sum(n_f * q_f)."""
    numerator = 0.0
    denominator = 0.0
    for r in task_results:
        family = r['family']
        n_f = r.get('count', 1)
        q_f = audit_validity.get(family, 0.5)
        score = r.get('score', 0.0)
        numerator += n_f * q_f * score
        denominator += n_f * q_f
    return numerator / max(denominator, 1e-9)


def bootstrap_ci(values: List[float], n_bootstrap: int = 10000,
                confidence: float = 0.95, repos: Optional[List[str]] = None) -> tuple:
    """Compute bootstrap confidence interval.

    If repos is provided, uses repository-clustered bootstrap resampling
    as described in the paper (10,000 repository-clustered bootstrap resamples).
    Each bootstrap iteration resamples repositories with replacement and
    includes all values from the resampled repositories.
    """
    import random
    random.seed(42)
    n = len(values)
    if n == 0:
        return (0.0, 0.0)

    if repos is not None:
        # Repository-clustered bootstrap
        assert len(repos) == len(values), "repos and values must have same length"

        # Group values by repository
        repo_values: Dict[str, List[float]] = {}
        for v, r in zip(values, repos):
            repo_values.setdefault(r, []).append(v)

        unique_repos = list(repo_values.keys())
        estimates = []

        for _ in range(n_bootstrap):
            # Resample repositories with replacement
            sampled_repos = random.choices(unique_repos, k=len(unique_repos))

            # Collect all values from sampled repositories
            bootstrap_sample: List[float] = []
            for repo in sampled_repos:
                bootstrap_sample.extend(repo_values[repo])

            # Compute statistic (mean)
            estimates.append(sum(bootstrap_sample) / len(bootstrap_sample))

        estimates.sort()
        alpha = 1 - confidence
        lo_idx = int(alpha / 2 * n_bootstrap)
        hi_idx = int((1 - alpha / 2) * n_bootstrap)
        lo = estimates[lo_idx]
        hi = estimates[hi_idx]
        return (lo, hi)
    else:
        # Simple bootstrap (original behavior without *100 bug)
        estimates = []
        for _ in range(n_bootstrap):
            sample = [random.choice(values) for _ in range(n)]
            estimates.append(sum(sample) / len(sample))
        estimates.sort()
        alpha = 1 - confidence
        lo_idx = int(alpha / 2 * n_bootstrap)
        hi_idx = int((1 - alpha / 2) * n_bootstrap)
        lo = estimates[lo_idx]
        hi = estimates[hi_idx]
        return (lo, hi)


def _extract_edit_region(patch: str) -> List[dict]:
    """Extract edited regions from a patch string."""
    regions = []
    current_file = None
    for line in patch.splitlines():
        if line.startswith('+++') or line.startswith('---'):
            current_file = line.split(' ', 1)[-1]
        elif line.startswith('@@'):
            parts = line.split('@@')[1].strip()
            regions.append({'file': current_file, 'hunk': line})
    return regions


def _align(er: List[dict], cer: List[dict], theta: float) -> bool:
    """Align_theta(ER, CER)."""
    if not er or not cer:
        return False
    overlap = sum(1 for e in er if any(_region_overlap(e, c) >= theta for c in cer))
    return overlap > 0


def _region_overlap(r1: dict, r2: dict) -> float:
    """Compute overlap between two regions."""
    if r1.get('file') != r2.get('file'):
        return 0.0
    return 0.5  # simplified


def _is_old_only(task, agent_patch: str, theta: float) -> bool:
    """OldOnly: aligns mapped old evidence but not current CER."""
    er = _extract_edit_region(agent_patch)
    old_cer = getattr(task, 'base_cer', [])
    new_cer = _get_cer(task)
    align_old = _align(er, old_cer, theta)
    align_new = _align(er, new_cer, theta)
    return align_old and not align_new


def _get_cer(task) -> List[dict]:
    return getattr(task, 'cer_region', [])


def _overlap(er: List[dict], dr: List[dict]) -> bool:
    return any(e.get('file') == d.get('file') for e in er for d in dr)


def _is_pear_bad(task, patch: str) -> bool:
    return getattr(task, 'pear_bad', False)
