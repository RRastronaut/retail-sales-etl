"""Read the source workbook."""

from pathlib import Path

import pandas as pd


def read_excel(path: Path) -> pd.DataFrame:
    # keep_default_na=False: "N/A" and "None" are legitimate text here, not nulls.
    return pd.read_excel(path, engine="calamine", keep_default_na=False, na_values=[""])
