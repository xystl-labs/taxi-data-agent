"""Validated, portable pipeline configuration."""

import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Config:
    root: Path
    raw_dir: Path
    processed_dir: Path
    reports_dir: Path
    start_date: date
    end_date: date
    train_end: date
    validation_start: date
    timezone: str = "America/New_York"
    spark_master: str = "local[2]"
    driver_memory: str = "2g"
    high_amount_threshold: float = 1000.0

    @property
    def database(self) -> Path:
        return self.processed_dir / "warehouse" / "taxi.duckdb"


def load_config(path: str | Path = "configs/local.toml", root: Path | None = None) -> Config:
    root = (root or Path.cwd()).resolve()
    config_path = Path(path)
    with (config_path if config_path.is_absolute() else root / config_path).open("rb") as f:
        values = tomllib.load(f)["pipeline"]
    for key in ("raw_dir", "processed_dir", "reports_dir"):
        values[key] = (root / values[key]).resolve()
    for key in ("start_date", "end_date", "train_end", "validation_start"):
        values[key] = date.fromisoformat(str(values[key]))
    cfg = Config(root=root, **values)
    if not cfg.start_date < cfg.validation_start <= cfg.train_end < cfg.end_date:
        raise ValueError("Expected start < validation_start <= train_end < end")
    ZoneInfo(cfg.timezone)
    if cfg.high_amount_threshold <= 0:
        raise ValueError("high_amount_threshold must be positive")
    for target in (cfg.processed_dir, cfg.reports_dir):
        if (
            target == cfg.raw_dir
            or target.is_relative_to(cfg.raw_dir)
            or cfg.raw_dir.is_relative_to(target)
        ):
            raise ValueError("Output directories must be separate from raw data")
    if cfg.processed_dir == cfg.reports_dir:
        raise ValueError("Processed and reports directories must differ")
    return cfg
