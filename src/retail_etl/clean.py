"""Cleaning and validation applied identically to Excel and PDF rows.

Principle: a value that cannot be interpreted stops the run. Nothing is
silently replaced with zero or blank.
"""

import re

import pandas as pd

from .schema import DECIMAL_COLUMNS, INTEGER_COLUMNS, KEY_COLUMNS, OUTPUT_COLUMNS, TEXT_COLUMNS


class DataError(ValueError):
    """The input cannot be converted without guessing."""


def _text(series: pd.Series) -> pd.Series:
    # Excel stores names such as "1792" as numbers and "True" as a boolean. The .str
    # accessor turns those into nulls, so convert each value to text first.
    text = series.map(lambda v: None if pd.isna(v) else re.sub(r"\s+", " ", str(v)).strip())
    return text.astype(object).where(text != "", None)


def _fail_if(bad: pd.Series, original: pd.Series, problem: str) -> None:
    if bad.any():
        examples = original[bad].head(3).tolist()
        raise DataError(f"{original.name}: {int(bad.sum())} {problem}, e.g. {examples}")


def _number(series: pd.Series) -> pd.Series:
    if not pd.api.types.is_numeric_dtype(series):
        text = series.astype("string").str.replace(r"[\s,]|^R(?=[\s\d-])", "", regex=True)
        text = text.str.replace(r"^\((.+)\)$", r"-\1", regex=True)
        numbers = pd.to_numeric(text, errors="coerce").astype("float64")
    else:
        numbers = series.astype("float64")
    _fail_if(numbers.isna(), series, "missing or non-numeric values")
    return numbers


def _period(series: pd.Series) -> pd.Series:
    text = series.astype("string").str.strip()
    dates = pd.to_datetime(text.where(text.str.fullmatch(r"\d{6}")), format="%Y%m", errors="coerce")
    _fail_if(dates.isna(), series, "values that are not a YYYYMM period")
    return dates.dt.strftime("%Y-%m-%d")


def _spelling_variants(series: pd.Series) -> int:
    """Count names that differ from another only in case, spaces or punctuation."""
    names = pd.Series(series.dropna().unique(), dtype=object)
    keys = names.map(lambda name: re.sub(r"[\W_]", "", name).lower() or name)
    return int(keys.duplicated(keep=False).sum())


def clean(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Return rows matching the output schema, plus counts of what was changed or flagged."""
    missing = [c for c in OUTPUT_COLUMNS if c not in raw.columns]
    if missing:
        raise DataError(f"missing expected columns: {missing}")

    df = pd.DataFrame(index=raw.index)
    report = {"rows read": len(raw)}
    df["Sale YYYYMM"] = _period(raw["Sale YYYYMM"])

    recovered = spaces = 0
    for col in TEXT_COLUMNS:
        df[col] = _text(raw[col])
        recovered += int(raw[col].map(lambda v: isinstance(v, bool | int | float) and v == v).sum())
        as_text = raw[col].map(lambda v: v if isinstance(v, str) else None)
        spaces += int((as_text.notna() & (as_text != df[col])).sum())
    report["non-text names kept as text"] = recovered
    report["text values with whitespace fixed"] = spaces

    # A fixed rule, not "most common spelling wins": Excel and PDF rows are cleaned
    # separately and must reach the same answer whatever else is in the file.
    segment = df["Brand Segment"].str.replace("-", " ", regex=False)
    report["segment spellings standardised"] = int((segment != df["Brand Segment"]).sum())
    df["Brand Segment"] = segment
    report["brand groups with a similar spelling"] = _spelling_variants(df["Brand Group"])

    for col in INTEGER_COLUMNS:
        numbers = _number(raw[col])
        _fail_if(numbers % 1 != 0, raw[col], "non-integer values")
        df[col] = numbers.astype("int64")
    for col in DECIMAL_COLUMNS:
        df[col] = _number(raw[col])

    df = df[OUTPUT_COLUMNS]
    _fail_if(df[KEY_COLUMNS].isna().any(axis=1), df["Customer"], "rows with a missing key")

    repeated = df.duplicated()
    report["exact duplicate rows removed"] = int(repeated.sum())
    df = df[~repeated].reset_index(drop=True)

    qty, value = df["Qty"], df["Total Value Excl"]
    report["rows with a repeated key"] = int(df.duplicated(KEY_COLUMNS, keep=False).sum())
    report["blank text values"] = int(df[TEXT_COLUMNS].isna().sum().sum())
    report["rows with zero quantity and value"] = int(((qty == 0) & (value == 0)).sum())
    report["rows with negative value"] = int((value < 0).sum())
    report["rows with negative quantity"] = int((qty < 0).sum())
    # Opposite signs, or a quantity without a value and vice versa.
    disagree = (qty > 0).ne(value > 0) | (qty < 0).ne(value < 0)
    report["rows where quantity and value disagree"] = int(disagree.sum())
    report["rows with supplier TBC"] = int((df["Brand Supplier/Manufacturer"] == "TBC").sum())
    report["rows with province Unknown"] = int((df["Province"] == "Unknown").sum())
    report["rows written"] = len(df)
    return df, report
