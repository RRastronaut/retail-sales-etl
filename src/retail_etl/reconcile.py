"""Check PDF rows against the Excel rows they were printed from."""

import pandas as pd

from .schema import KEY_COLUMNS, OUTPUT_COLUMNS


def reconcile(pdf: pd.DataFrame, excel: pd.DataFrame) -> dict[str, int]:
    """Count PDF rows that match Excel in every column, differ, or have no counterpart."""
    joined = pdf.merge(
        excel, on=KEY_COLUMNS, how="left", suffixes=("", "_excel"), indicator=True, validate="1:1"
    )
    found = joined["_merge"] == "both"
    differs = pd.Series(False, index=joined.index)
    result = {"PDF rows": len(pdf)}
    for col in [c for c in OUTPUT_COLUMNS if c not in KEY_COLUMNS]:
        left, right = joined[col], joined[f"{col}_excel"]
        if pd.api.types.is_numeric_dtype(left):
            mismatch = found & ((left - right).abs() > 0.005)
        else:
            mismatch = found & (left.fillna("") != right.fillna(""))
        if mismatch.any():
            result[f"differences in {col}"] = int(mismatch.sum())
        differs |= mismatch
    result["matching in all columns"] = int((found & ~differs).sum())
    result["with differences"] = int(differs.sum())
    result["not in Excel"] = int((~found).sum())
    return result
