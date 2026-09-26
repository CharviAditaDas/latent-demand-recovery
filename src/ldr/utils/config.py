"""Configuration loading with enforcement of unresolved (OPEN) decisions.

Unapproved methodological values are stored as ``null`` in ``configs/*.yaml``.
``require`` refuses to return them, so a stage cannot silently run on an invented value.
"""

from __future__ import annotations

from typing import Any

import yaml

from ldr.utils.paths import CONFIG_DIR


class UnresolvedDecisionError(RuntimeError):
    """Raised when a stage needs a config value that is still an OPEN decision."""


def load_config(name: str) -> dict:
    path = CONFIG_DIR / f"{name}.yaml"
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def require(config: dict, dotted_key: str, decision_id: str | None = None) -> Any:
    """Return ``config[a][b]...`` or raise if the value is missing/null (unapproved)."""
    node: Any = config
    for part in dotted_key.split("."):
        if not isinstance(node, dict) or part not in node:
            raise KeyError(f"Config key not found: {dotted_key}")
        node = node[part]
    if node is None:
        ref = f" (see docs/decision_log.md {decision_id})" if decision_id else ""
        raise UnresolvedDecisionError(
            f"'{dotted_key}' is an unresolved methodological decision{ref}. "
            "It must be approved and set in configs/ before this stage can run."
        )
    return node
