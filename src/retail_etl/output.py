"""Save cleaned rows together with a report of where they came from."""

import hashlib
import json
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

import pandas as pd

from .clean import DataError


def _fingerprint(path: Path) -> dict[str, str]:
    with path.open("rb") as file:
        return {"file": path.name, "sha256": hashlib.file_digest(file, "sha256").hexdigest()}


def write_run(df: pd.DataFrame, checks: dict[str, int], source: Path, target: Path) -> None:
    """Write CSV or Parquet, chosen by extension, plus <target>.report.json."""
    if target.suffix not in (".csv", ".parquet"):
        raise DataError(f"output must end in .csv or .parquet, not {target.name}")
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.suffix == ".parquet":
        dates = pd.to_datetime(df["Sale YYYYMM"]).dt.date
        df.assign(**{"Sale YYYYMM": dates}).to_parquet(target, index=False)
    else:
        df.to_csv(target, sep="|", index=False, encoding="utf-8", lineterminator="\n")

    report = {
        "pipeline_version": version("retail-sales-etl"),
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "source": _fingerprint(source),
        "output": _fingerprint(target),
        "checks": checks,
    }
    Path(f"{target}.report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
