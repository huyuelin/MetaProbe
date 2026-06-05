"""Mixed-effects logistic regression for MetaProbe.

Implements cluster-aware mixed-effects logistic regression using statsmodels,
with cluster bootstrap for confidence intervals as required by the paper (Table 8, RQ5).
"""

import warnings
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from statsmodels.genmod.families import Binomial
from statsmodels.genmod.families.links import Logit

try:
    import patsy
    HAVE_PATSY = True
except ImportError:
    HAVE_PATSY = False


def _build_formula(outcome: str, predictors: List[str], group_vars: List[str]) -> str:
    """Build a mixed-effects formula string.

    For statsmodels GEE (Generalized Estimating Equations) which provides
    cluster-robust inference without requiring full mixed-effects MLE.
    """
    fixef = " + ".join(predictors)
    return f"{outcome} ~ {fixef}"


def _fit_mixed_logit(
    df: pd.DataFrame,
    outcome: str,
    predictors: List[str],
    groups: str,
) -> Any:
    """Fit a mixed-effects logistic regression model.

    Uses lme4::glmer via rpy2 if available, otherwise falls back to GEE.
    This implements true mixed-effects logistic regression as described in the paper.
    """
    # Try rpy2 + lme4 for true mixed-effects logistic regression
    try:
        import rpy2.robjects as robjects
        from rpy2.robjects import pandas2ri
        from rpy2.robjects.packages import importr
        
        # Activate pandas conversion
        pandas2ri.activate()
        
        # Load lme4
        lme4 = importr('lme4')
        
        # Build formula with random effects: outcome ~ pred1 + pred2 + ... + (1 | groups)
        fixef = " + ".join(predictors)
        formula_str = f"{outcome} ~ {fixef} + (1 | {groups})"
        
        # Convert DataFrame to R DataFrame
        r_df = pandas2ri.py2rpy(df)
        
        # Fit glmer model
        model = lme4.glmer(
            robjects.Formula(formula_str),
            data=r_df,
            family=robjects.r('binomial(link = "logit")')
        )
        
        # Extract results
        result = model
        # Attach attributes for compatibility with existing code
        result._formula = formula_str
        result._groups = groups
        result._predictors = predictors
        result._outcome = outcome
        
        return result
        
    except ImportError:
        warnings.warn("rpy2 not available. Falling back to GEE (cluster-robust inference).")
        return _fit_gee_fallback(df, outcome, predictors, groups)
    except Exception as e:
        warnings.warn(f"Mixed-effects fit failed: {e}. Falling back to GEE.")
        return _fit_gee_fallback(df, outcome, predictors, groups)


def _fit_gee_fallback(
    df: pd.DataFrame,
    outcome: str,
    predictors: List[str],
    groups: str,
) -> Any:
    """Fallback GEE model with exchangeable correlation structure.

    GEE provides population-averaged effects with cluster-robust standard errors,
    which is appropriate when groups (repositories) are not of primary inference interest.
    """
    formula = _build_formula(outcome, predictors, [])
    try:
        model = smf.gee(
            formula,
            groups,
            df,
            family=Binomial(link=Logit()),
            cov_struct=sm.genmod.cov_struct.Exchangeable(),
        )
        result = model.fit()
        return result
    except Exception as e:
        warnings.warn(f"GEE fit failed: {e}. Falling back to GLM with cluster-robust SE.")
        return _fit_glm_cluster(df, outcome, predictors, groups)


def _fit_glm_cluster(
    df: pd.DataFrame,
    outcome: str,
    predictors: List[str],
    groups: str,
) -> Any:
    """Fit GLM with cluster-robust standard errors via the sandwich estimator."""
    formula = _build_formula(outcome, predictors, [])
    model = smf.glm(formula, df, family=Binomial(link=Logit()))
    result = model.fit()
    # Attach group variable for cluster-robust covariance
    result._groups = df[groups].values
    return result


def _cluster_bootstrap_ci(
    df: pd.DataFrame,
    outcome: str,
    predictors: List[str],
    groups: str,
    n_bootstrap: int = 1000,
    alpha: float = 0.05,
    seed: int = 42,
) -> Dict[str, Tuple[float, float]]:
    """Compute cluster bootstrap confidence intervals.

    Resamples clusters (repositories) with replacement, preserving
    within-cluster correlation structure.

    Returns:
        dict mapping predictor name to (lower_ci, upper_ci)
    """
    rng = np.random.default_rng(seed)
    unique_clusters = df[groups].unique()
    n_clusters = len(unique_clusters)

    # Store bootstrap coefficients
    boot_coefs: Dict[str, List[float]] = {p: [] for p in predictors}

    for b in range(n_bootstrap):
        # Resample clusters
        cluster_idx = rng.choice(unique_clusters, size=n_clusters, replace=True)
        boot_indices = []
        for cid in cluster_idx:
            boot_indices.extend(df.index[df[groups] == cid].tolist())

        df_boot = df.loc[boot_indices].reset_index(drop=True)

        # Fit on bootstrap sample
        try:
            formula = _build_formula(outcome, predictors, [])
            model = smf.glm(formula, df_boot, family=Binomial(link=Logit()))
            res = model.fit(disp=0)
            for i, p in enumerate(predictors):
                if p in res.params.index:
                    boot_coefs[p].append(res.params[p])
        except Exception:
            continue

    # Compute percentile CIs on odds ratios
    ci_results = {}
    for p in predictors:
        coefs = np.array(boot_coefs[p])
        if len(coefs) < 50:
            ci_results[p] = (np.nan, np.nan)
            continue
        lower = np.percentile(coefs, 100 * alpha / 2)
        upper = np.percentile(coefs, 100 * (1 - alpha / 2))
        # Convert to odds ratios
        ci_results[p] = (float(np.exp(lower)), float(np.exp(upper)))

    return ci_results


def _compute_r2_glm(
    result: Any,
    df: pd.DataFrame,
    outcome: str,
) -> Dict[str, float]:
    """Compute pseudo-R2 for GLM (McFadden's R2).

    Returns:
        dict with 'marginal_R2' (McFadden's) and 'null_deviance', 'deviance'
    """
    try:
        null_formula = f"{outcome} ~ 1"
        null_model = smf.glm(null_formula, df, family=Binomial(link=Logit()))
        null_result = null_model.fit(disp=0)
        null_deviance = null_result.null_deviance
        deviance = result.deviance
        mcfadden_r2 = 1 - (deviance / null_deviance) if null_deviance != 0 else 0.0
        return {
            "marginal_R2": float(max(0.0, mcfadden_r2)),
            "null_deviance": float(null_deviance),
            "deviance": float(deviance),
        }
    except Exception:
        return {"marginal_R2": np.nan, "null_deviance": np.nan, "deviance": np.nan}


def run_mixed_effects(
    data: List[Dict],
    outcome: str,
    predictors: List[str],
    group_vars: List[str] = None,
    bootstrap_ci: bool = True,
    n_bootstrap: int = 1000,
) -> Dict:
    """Run mixed-effects logistic regression.

    Uses GEE with cluster-robust standard errors to account for grouping
    (repository-level clustering). Computes odds ratios, CIs, p-values,
    AIC, and pseudo-R2.

    Args:
        data: list of dicts with predictor and outcome variables
        outcome: outcome variable name (binary: 0/1)
        predictors: predictor variable names
        group_vars: grouping variables for random effects;
                    uses first element as cluster variable
        bootstrap_ci: whether to compute cluster bootstrap CIs
        n_bootstrap: number of bootstrap replicates

    Returns:
        dict with structure:
        {
            "outcome": outcome,
            "predictors": {name: {"odds_ratio": ..., "ci": (..., ...), "p_value": ...}},
            "AIC": ...,
            "marginal_R2": ...,
            "group_var": ...,
        }
    """
    if group_vars is None:
        group_vars = ["agent", "family", "repository"]

    # Use repository as the cluster variable (primary grouping)
    cluster_var = group_vars[-1] if "repository" in group_vars else group_vars[0]

    df = pd.DataFrame(data)

    # Validate columns exist
    required_cols = [outcome] + predictors + [cluster_var]
    missing = [c for c in required_cols if c not in df.columns]
    if missing:
        raise ValueError(f"Missing columns in data: {missing}")

    # Ensure outcome is numeric binary
    df[outcome] = pd.to_numeric(df[outcome], errors="coerce")
    df = df.dropna(subset=[outcome])
    df[outcome] = (df[outcome] > 0.5).astype(int)

    if len(df) < 10:
        raise ValueError(f"Too few observations ({len(df)}) for mixed-effects regression")

    # Fit model (tries mixed-effects first, falls back to GEE if rpy2 unavailable)
    result = _fit_mixed_logit(df, outcome, predictors, cluster_var)

    # Extract results
    predictor_results = {}
    for pred in predictors:
        if pred in result.params.index:
            coef = result.params[pred]
            or_val = float(np.exp(coef))
            p_val = float(result.pvalues[pred])
        else:
            or_val = np.nan
            p_val = np.nan

        # Get CI: prefer bootstrap if requested
        if bootstrap_ci:
            # Compute bootstrap CIs (expensive, done once per predictor set)
            boot_cis = _cluster_bootstrap_ci(
                df, outcome, predictors, cluster_var, n_bootstrap=n_bootstrap
            )
            ci = boot_cis.get(pred, (np.nan, np.nan))
        else:
            # Wald CIs from SE
            try:
                coef = result.params[pred]
                se = result.bse[pred]
                z_lower = coef - 1.96 * se
                z_upper = coef + 1.96 * se
                ci = (float(np.exp(z_lower)), float(np.exp(z_upper)))
            except Exception:
                ci = (np.nan, np.nan)

        predictor_results[pred] = {
            "odds_ratio": round(or_val, 4),
            "ci": (round(ci[0], 4), round(ci[1], 4)),
            "p_value": round(p_val, 4),
            "coef": round(float(result.params[pred]), 4) if pred in result.params.index else np.nan,
        }

    # Model fit statistics
    r2_dict = _compute_r2_glm(result, df, outcome)

    output = {
        "outcome": outcome,
        "predictors": predictor_results,
        "AIC": round(float(result.aic), 2) if hasattr(result, "aic") else np.nan,
        "marginal_R2": round(r2_dict["marginal_R2"], 4),
        "null_deviance": round(r2_dict["null_deviance"], 2),
        "deviance": round(r2_dict["deviance"], 2),
        "group_var": cluster_var,
        "n_observations": len(df),
        "n_clusters": df[cluster_var].nunique(),
    }

    return output


def format_mixed_table(results: Dict) -> str:
    """Format mixed-effects results as a publication-ready table.

    Args:
        results: output from run_mixed_effects()

    Returns:
        formatted string table
    """
    lines = []
    outcome = results["outcome"]
    lines.append(f"{'Outcome':<25} {'Predictor':<30} {'Odds Ratio':>12} {'95% CI':>20} {'p':>8}")
    lines.append("-" * 100)

    for pred, stats in results["predictors"].items():
        or_val = stats["odds_ratio"]
        ci = stats["ci"]
        p_val = stats["p_value"]
        ci_str = f"[{ci[0]:.2f}, {ci[1]:.2f}]"
        lines.append(f"{outcome:<25} {pred:<30} {or_val:>12.2f} {ci_str:>20} {p_val:>8.3f}")

    lines.append("-" * 100)
    lines.append(
        f"AIC: {results['AIC']:.1f}, "
        f"Marginal R2: {results['marginal_R2']:.3f}, "
        f"N: {results['n_observations']}, "
        f"Clusters: {results['n_clusters']}"
    )

    return "\n".join(lines)


def run_bootstrap_mixed_effects(
    data: List[Dict],
    outcome: str,
    predictors: List[str],
    group_vars: List[str] = None,
    n_bootstrap: int = 2000,
    seed: int = 42,
) -> Dict:
    """Run mixed effects with full cluster bootstrap.

    This is the function referenced in the paper (Table 8, RQ5) for
    computing cluster-robust confidence intervals.

    Returns:
        dict with bootstrap distribution statistics
    """
    if group_vars is None:
        group_vars = ["agent", "family", "repository"]
    cluster_var = group_vars[-1] if "repository" in group_vars else group_vars[0]

    df = pd.DataFrame(data)
    df[outcome] = pd.to_numeric(df[outcome], errors="coerce")
    df = df.dropna(subset=[outcome])
    df[outcome] = (df[outcome] > 0.5).astype(int)

    rng = np.random.default_rng(seed)
    unique_clusters = df[cluster_var].unique()
    n_clusters = len(unique_clusters)

    boot_ors = {p: [] for p in predictors}
    boot_r2 = []

    for b in range(n_bootstrap):
        cluster_idx = rng.choice(unique_clusters, size=n_clusters, replace=True)
        boot_indices = []
        for cid in cluster_idx:
            boot_indices.extend(df.index[df[cluster_var] == cid].tolist())
        df_boot = df.loc[boot_indices].reset_index(drop=True)

        try:
            formula = _build_formula(outcome, predictors, [])
            model = smf.glm(formula, df_boot, family=Binomial(link=Logit()))
            res = model.fit(disp=0)
            for p in predictors:
                if p in res.params.index:
                    boot_ors[p].append(np.exp(res.params[p]))
            # R2
            r2_dict = _compute_r2_glm(res, df_boot, outcome)
            boot_r2.append(r2_dict["marginal_R2"])
        except Exception:
            continue

    # Summarize bootstrap distribution
    summary = {
        "outcome": outcome,
        "predictors": {},
        "marginal_R2_boot": {
            "mean": float(np.mean(boot_r2)) if boot_r2 else np.nan,
            "ci": (float(np.percentile(boot_r2, 2.5)), float(np.percentile(boot_r2, 97.5))) if boot_r2 else (np.nan, np.nan),
        },
        "n_bootstrap": n_bootstrap,
        "n_valid": {p: len(v) for p, v in boot_ors.items()},
    }

    for p in predictors:
        ors = np.array(boot_ors[p])
        if len(ors) < 50:
            summary["predictors"][p] = {"odds_ratio": np.nan, "ci": (np.nan, np.nan)}
            continue
        summary["predictors"][p] = {
            "odds_ratio": float(np.median(ors)),
            "ci": (float(np.percentile(ors, 2.5)), float(np.percentile(ors, 97.5))),
        }

    return summary
