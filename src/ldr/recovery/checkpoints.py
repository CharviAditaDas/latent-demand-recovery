"""Reload frozen recovery methods from committed checkpoints (no refitting)."""

from __future__ import annotations

import json

import numpy as np

from ldr.recovery.methods import GBMRecovery, SeasonalProfile, TobitRecovery
from ldr.utils.paths import ARTIFACTS_DIR

CKPT = ARTIFACTS_DIR / "model_checkpoints" / "recovery"


def load_method(name: str):
    if name == "seasonal_profile":
        return SeasonalProfile()
    if name == "tobit":
        d = json.loads((CKPT / "tobit_recovery.json").read_text(encoding="utf-8"))
        t = TobitRecovery()
        t.beta_, t.sigma_ = np.array(d["beta"]), float(d["sigma"])
        t.mu_, t.sd_ = np.array(d["cont_mean"]), np.array(d["cont_sd"])
        t.fit_info_ = d["fit_info"]
        return t
    if name == "gbm":
        import lightgbm as lgb

        g = GBMRecovery()
        g.model_ = lgb.Booster(model_file=str(CKPT / "gbm_recovery.txt"))
        return g
    raise ValueError(name)
