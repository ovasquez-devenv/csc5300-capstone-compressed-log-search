"""Load the Week 15 experiment config.

The YAML file names the datasets, the parameter values, the trial count,
and the hardware the full run is aimed at. ``load_config`` returns one
scale (``full`` or ``smoke``) flattened with the shared fields.
"""

from __future__ import annotations

from pathlib import Path

import yaml


def load_config(path: str | Path, scale: str | None = None) -> dict:
    """Read ``path`` and return the selected scale plus the shared fields.

    Args:
        path: YAML config. Relative paths inside it are not resolved here.
        scale: ``full`` or ``smoke``. The file's ``default_scale`` is used
            when this is omitted.

    Returns:
        A dict with ``seed``, ``hardware``, ``dataset``, ``scale``, and
        ``run``. ``run`` is the scale block (targets, repeats, and so on).

    Raises:
        FileNotFoundError: If ``path`` does not exist.
        ValueError: If the scale or a required field is missing.
    """

    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError("config not found: %s" % path)
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("config %s must be a mapping" % path)
    for key in ("seed", "dataset", "hardware", "full", "smoke"):
        if key not in raw:
            raise ValueError("config %s is missing %s" % (path, key))
    chosen = scale or raw.get("default_scale") or "full"
    if chosen not in ("full", "smoke"):
        raise ValueError("scale must be full or smoke, got %r" % (chosen,))
    run = raw[chosen]
    if not isinstance(run, dict):
        raise ValueError("config scale %s must be a mapping" % chosen)
    if "targets" not in run or "repeats" not in run:
        raise ValueError("config scale %s needs targets and repeats" % chosen)
    return {
        "path": str(path),
        "seed": int(raw["seed"]),
        "warmup": int(raw.get("warmup", 1)),
        "scale": chosen,
        "hardware": raw["hardware"],
        "dataset": raw["dataset"],
        "run": run,
    }
