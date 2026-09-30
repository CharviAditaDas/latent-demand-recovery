"""The three recovery methods (methodology v2 §7). Exactly these three; no others.

Common interface:
- ``fit(cube, prof, y, so)`` fits on TRAIN days using the observed (unmasked) data;
- ``predict(cube, prof, y, so, select)`` returns the demand estimate for the selected cells,
  given that the cell is out of stock with observed sales ``y[select]``;
- ``recover(...)`` = max(predict, observed sales), because demand ≥ sales.
"""

from __future__ import annotations

import numpy as np
from scipy import optimize, special

from ldr.data.splits import TRAIN_DAYS
from ldr.recovery import features as F

SEEDS = {"tobit_subsample": 4001, "gbm": 4002, "gbm_subsample": 4003}
N_THREADS = 3


def _train_select(so: np.ndarray, instock_only: bool, days: int = TRAIN_DAYS) -> np.ndarray:
    sel = np.zeros(so.shape, bool)
    sel[:, :days] = ~so[:, :days] if instock_only else True
    return sel


def _subsample(select: np.ndarray, n: int, seed: int) -> np.ndarray:
    idx = np.flatnonzero(select.ravel())
    if len(idx) > n:
        idx = np.sort(np.random.default_rng(seed).choice(idx, n, replace=False))
    out = np.zeros(select.size, bool)
    out[idx] = True
    return out.reshape(select.shape)


class SeasonalProfile:
    """M1: ŷ = P_i(h)·F_i(dow). Uses historical TRAIN in-stock demand only."""

    name = "seasonal_profile"

    def fit(self, cube, prof, y, so):
        return self

    def predict(self, cube, prof, y, so, select):
        return prof.expected(cube.dow[: y.shape[1]])[select].astype(np.float64)

    def recover(self, cube, prof, y, so, select):
        return np.maximum(self.predict(cube, prof, y, so, select), y[select])


class TobitRecovery:
    """M2: latent z = log1p(D) ~ N(xβ, σ²).

    In-stock hours are exact observations (left-censored at 0 when sales are 0). Stockout hours
    are right-censored at log1p(observed sales).
    """

    name = "tobit"
    max_rows = 1_000_000
    CONT = ("discount", "precpt", "temperature", "humidity", "wind")

    def _design(self, X: np.ndarray, fit: bool) -> np.ndarray:
        col = {n: X[:, i].astype(np.float64) for i, n in enumerate(F.FEATURES)}
        ratio = col["loo_level_ratio"]
        miss = np.isnan(ratio)
        lr = np.log(np.clip(np.where(miss, 1.0, ratio), 0.05, 20.0))
        parts = [np.ones(len(ratio)), np.log1p(col["profile"]), lr, miss.astype(float)]
        parts += [(col["hour"] == h).astype(float) for h in range(F.WINDOW_START + 1, F.WINDOW_END + 1)]
        parts += [(col["dow"] == d).astype(float) for d in range(1, 7)]
        parts += [col["holiday"], col["discount_zero"], col["activity"]]
        cont = np.column_stack([col[c] for c in self.CONT])
        if fit:
            self.mu_, self.sd_ = cont.mean(0), cont.std(0) + 1e-9
        parts += list(((cont - self.mu_) / self.sd_).T)
        return np.column_stack(parts)

    @staticmethod
    def _nll(theta, X, z, kind):
        beta, s = theta[:-1], np.exp(theta[-1])
        mu = X @ beta
        r = (z - mu) / s
        ll = np.empty_like(mu)
        dmu = np.empty_like(mu)
        dls = np.empty_like(mu)
        e = kind == 0
        ll[e] = -0.5 * r[e] ** 2 - np.log(s) - 0.5 * np.log(2 * np.pi)
        dmu[e] = r[e] / s
        dls[e] = r[e] ** 2 - 1
        lc = kind == 1  # z <= 0
        a = -mu[lc] / s
        lam = np.exp(np.minimum(-0.5 * a**2 - 0.5 * np.log(2 * np.pi) - special.log_ndtr(a), 700.0))  # Mills ratio
        ll[lc] = special.log_ndtr(a)
        dmu[lc] = -lam / s
        dls[lc] = -lam * a
        rc = kind == 2  # z >= c
        a = (mu[rc] - z[rc]) / s
        lam = np.exp(np.minimum(-0.5 * a**2 - 0.5 * np.log(2 * np.pi) - special.log_ndtr(a), 700.0))  # Mills ratio
        ll[rc] = special.log_ndtr(a)
        dmu[rc] = lam / s
        dls[rc] = -lam * a
        n = len(mu)
        grad = np.concatenate([-(X.T @ dmu) / n, [-dls.sum() / n]])
        return -ll.sum() / n, grad

    def fit(self, cube, prof, y, so):
        # A stockout hour with zero sales says only "demand >= 0", which is always true: it carries
        # no likelihood information and is excluded. Stockout hours with positive (partial-hour) sales
        # are right-censored at log1p(sales). (Bug fix 2026-10-01: v1 treated them as z >= 0.)
        informative = _train_select(so, instock_only=False) & ~(so & (y <= 0))
        sel = _subsample(informative, self.max_rows, SEEDS["tobit_subsample"])
        X = self._design(F.matrix(cube, prof, y, so, sel), fit=True)
        yy = y[sel].astype(np.float64)
        s = so[sel]
        kind = np.where(s, 2, np.where(yy > 0, 0, 1))
        z = np.log1p(yy)
        theta0 = np.zeros(X.shape[1] + 1)
        theta0[1] = 1.0
        res = optimize.minimize(self._nll, theta0, args=(X, z, kind), jac=True, method="L-BFGS-B",
                                options={"maxiter": 500})
        self.beta_, self.sigma_ = res.x[:-1], float(np.exp(res.x[-1]))
        self.fit_info_ = {"converged": bool(res.success), "iterations": int(res.nit), "nll": float(res.fun),
                          "n_rows": int(len(z)), "share_exact": float((kind == 0).mean()),
                          "share_left_censored": float((kind == 1).mean()), "share_right_censored": float((kind == 2).mean()),
                          "sigma": self.sigma_}
        return self

    def _expect(self, X, y_obs):
        mu = self._design(X, fit=False) @ self.beta_
        s = self.sigma_
        pos = y_obs > 0
        out = np.empty_like(mu)
        # demand known >= 0 only: E[max(0, e^z - 1)]
        m0 = ~pos
        out[m0] = np.exp(mu[m0] + s * s / 2 + special.log_ndtr((mu[m0] + s * s) / s)) - np.exp(special.log_ndtr(mu[m0] / s))
        # demand known >= y_obs > 0: E[e^z - 1 | z >= c]
        c = np.log1p(y_obs[pos])
        out[pos] = np.exp(mu[pos] + s * s / 2 + special.log_ndtr((mu[pos] + s * s - c) / s) - special.log_ndtr((mu[pos] - c) / s)) - 1
        return np.maximum(out, 0)

    def predict(self, cube, prof, y, so, select):
        return self._expect(F.matrix(cube, prof, y, so, select), y[select].astype(np.float64))

    def recover(self, cube, prof, y, so, select):
        return np.maximum(self.predict(cube, prof, y, so, select), y[select])


class GBMRecovery:
    """M3: LightGBM regression trained only on in-stock TRAIN hours."""

    name = "gbm"
    max_rows = 1_500_000
    params = {
        "objective": "regression", "learning_rate": 0.05, "num_leaves": 63, "min_data_in_leaf": 100,
        "feature_fraction": 0.9, "bagging_fraction": 0.8, "bagging_freq": 1, "lambda_l2": 1.0,
        "num_threads": N_THREADS, "seed": SEEDS["gbm"], "deterministic": True, "force_row_wise": True, "verbose": -1,
    }
    rounds = 400

    def fit(self, cube, prof, y, so):
        import lightgbm as lgb

        sel = _subsample(_train_select(so, instock_only=True), self.max_rows, SEEDS["gbm_subsample"])
        X = F.matrix(cube, prof, y, so, sel)
        cats = [F.FEATURES.index(c) for c in F.CATEGORICAL]
        ds = lgb.Dataset(X, y[sel].astype(np.float64), feature_name=list(F.FEATURES), categorical_feature=cats, free_raw_data=True)
        self.model_ = lgb.train(self.params, ds, self.rounds)
        imp = self.model_.feature_importance("gain")
        self.fit_info_ = {"n_rows": int(sel.sum()), "rounds": self.rounds,
                          "gain_importance": {n: float(v) for n, v in zip(F.FEATURES, imp / imp.sum())}}
        return self

    def predict(self, cube, prof, y, so, select):
        return np.maximum(self.model_.predict(F.matrix(cube, prof, y, so, select), num_threads=N_THREADS), 0)

    def recover(self, cube, prof, y, so, select):
        return np.maximum(self.predict(cube, prof, y, so, select), y[select])


METHODS = (SeasonalProfile, TobitRecovery, GBMRecovery)
