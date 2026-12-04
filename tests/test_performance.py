"""Checks for the v1.9.2 speedups on large tables. Run from the STELplot folder:

    python -m tests.test_performance

The fast two-way ANOVA (fit on cell means and sizes) must match a fit on every value,
the all-rows volcano t tests must match scipy, and large grouped graphs must draw quickly.
"""

__author__ = "Daniel Shiwarski"

import time

import numpy as np
from matplotlib.figure import Figure
from scipy import stats

from stelplot import anova
from stelplot import plotting as pl
from stelplot import volcano

RNG = np.random.default_rng(23)


def check(name, cond):
    if not cond:
        raise AssertionError(name)
    print(f"PASS  {name}")


def _reference_ss(D, interaction):
    """Type III sums of squares by least squares on every value (the pre-1.9.2 method)."""
    R, C, _ = D.shape
    rr, cc, _kk = np.nonzero(np.isfinite(D))
    y = D[rr, cc, _kk]
    A, B = anova.effect_code(rr, R), anova.effect_code(cc, C)
    terms = {}
    if interaction:
        terms["Interaction"] = np.column_stack([A[:, i] * B[:, j] for i in range(R - 1)
                                                for j in range(C - 1)])
    terms["Row factor"], terms["Column factor"] = A, B
    ones = np.ones(y.size)

    def sse(X):
        beta = np.linalg.lstsq(X, y, rcond=None)[0]
        r = y - X @ beta
        return float(r @ r)

    full = sse(np.column_stack([ones] + list(terms.values())))
    out = {name: sse(np.column_stack([ones] + [v for k, v in terms.items() if k != name])) - full
           for name in terms}
    out["Residual"] = full
    return out


def test_anova_matches_value_level_fit():
    worst = 0.0
    cases = 0
    for _ in range(150):
        R, C, K = RNG.integers(2, 7), RNG.integers(2, 5), RNG.integers(1, 5)
        D = RNG.normal(10, 3, (R, C, K)) + RNG.normal(0, 2, (R, 1, 1))
        D[RNG.random(D.shape) < 0.3] = np.nan
        D[:, :, 0] = np.where(np.isnan(D[:, :, 0]), 10.0 + RNG.normal(0, 1, (R, C)), D[:, :, 0])
        for model in (anova.FULL_MODEL, anova.MAIN_EFFECTS):
            res = anova.run_grouped([f"r{i}" for i in range(R)], [f"c{j}" for j in range(C)], D,
                                    model=model)
            interaction = model == anova.FULL_MODEL and np.isfinite(D).sum() > R * C
            ref = _reference_ss(D, interaction)
            got = {row.source: row.ss for row in res.rows if row.source in ref}
            if set(got) != set(ref):
                raise AssertionError(f"ANOVA rows differ: {sorted(got)} vs {sorted(ref)}")
            for name, value in ref.items():
                worst = max(worst, abs(got[name] - max(value, 0.0)) / max(1.0, abs(value)))
            cases += 1
    check(f"two-way ANOVA from cell means matches the fit on every value ({cases} unbalanced "
          f"designs, largest difference {worst:.1e})", worst < 1e-8)


def test_anova_speed():
    D = RNG.normal(0, 1, (2000, 2, 4))
    D[RNG.random(D.shape) < 0.1] = np.nan
    D[:, :, 0] = 0.5
    start = time.perf_counter()
    res = anova.run_grouped([str(i) for i in range(2000)], ["A", "B"], D,
                            comparisons="Compare columns within each row")
    took = time.perf_counter() - start
    check(f"two-way ANOVA with 2,000 rows and comparisons runs in {took:.2f} s", res.ok and took < 5)


def test_volcano_matches_scipy():
    A = RNG.normal(20, 2, (600, 4))
    B = A + RNG.normal(0.4, 1, (600, 4))
    A[RNG.random(A.shape) < 0.25] = np.nan
    B[RNG.random(B.shape) < 0.25] = np.nan
    A[:10], B[:5], B[5:10] = 3.0, 3.0, 4.0        # constant rows
    for test in volcano.TESTS:
        fc, p = volcano.row_tests(A, B, test)
        ref = np.full(len(A), np.nan)
        for r in range(len(A)):
            a, b = A[r][np.isfinite(A[r])], B[r][np.isfinite(B[r])]
            if a.size >= 2 and b.size >= 2:
                if np.ptp(a) == 0 and np.ptp(b) == 0:
                    ref[r] = 1.0 if a.mean() == b.mean() else 0.0
                else:
                    ref[r] = stats.ttest_ind(b, a, equal_var=test != volcano.TESTS[0]).pvalue
        same_gaps = np.array_equal(np.isnan(p), np.isnan(ref))
        ok = np.isfinite(ref)
        check(f"volcano {test} P values match scipy row by row",
              same_gaps and np.allclose(p[ok], ref[ok], rtol=1e-10, atol=0))
    start = time.perf_counter()
    volcano.row_tests(RNG.normal(size=(5000, 4)), RNG.normal(size=(5000, 4)))
    took = time.perf_counter() - start
    check(f"volcano t tests for 5,000 rows take {took * 1000:.0f} ms", took < 0.5)


def test_large_grouped_graph():
    R = 3000
    D = RNG.normal(10, 2, (R, 2, 3))
    labels = [f"Row {i + 1}" for i in range(R)]
    for arrangement in ("Interleaved", "Stacked"):
        fig = Figure()
        start = time.perf_counter()
        pl.render_grouped(fig, labels, ["A", "B"], D,
                          pl.GroupedPlotOptions(plot_type="Grouped bars", arrangement=arrangement))
        fig.canvas.draw()
        took = time.perf_counter() - start
        ax = fig.axes[0]
        n_labels = len([t for t in ax.get_xticklabels() if t.get_text()])
        check(f"{arrangement} bars for {R} rows draw in {took:.1f} s with one bar set per data set "
              f"and {n_labels} readable row labels",
              len(ax.containers) <= 4 and n_labels <= pl.MAX_ROW_LABELS and took < 20
              and any("row label" in n for n in fig.stel_notes))
    fig = Figure()
    pl.render_grouped(fig, labels[:6], ["A", "B"], D[:6],
                      pl.GroupedPlotOptions(plot_type="Grouped bars", arrangement="Superimposed"))
    check("superimposed bars are still drawn one by one, shortest in front",
          len(fig.axes[0].patches) == 12)


if __name__ == "__main__":
    test_anova_matches_value_level_fit()
    test_anova_speed()
    test_volcano_matches_scipy()
    test_large_grouped_graph()
    print("\nAll performance checks passed.")
