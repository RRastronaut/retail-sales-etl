"""End-to-end checks on generated data, plus the failure modes that matter most."""

import hashlib
import json
from pathlib import Path

import openpyxl
import pandas as pd
import pyarrow.parquet as pq
import pytest

from retail_etl.analysis import build_findings
from retail_etl.clean import DataError, clean
from retail_etl.cli import main
from retail_etl.pdf import read_pdf
from retail_etl.reconcile import reconcile
from retail_etl.schema import OUTPUT_COLUMNS, SOURCE_COLUMNS, json_schema
from retail_etl.synthetic import generate, write_pdf


@pytest.fixture(scope="module")
def raw():
    return generate(rows=3000)


def edit(raw, column, value):
    changed = raw.head(5).copy().astype({column: object})
    changed.loc[0, column] = value
    return changed


def test_demo_runs_end_to_end_and_reconciles(tmp_path):
    assert main(["demo", "--folder", str(tmp_path), "--rows", "3000"]) == 0
    header = (tmp_path / "excel_clean.csv").read_text().splitlines()[0]
    assert header.split("|") == OUTPUT_COLUMNS
    # The CSVs on disk must compare equal too, not just the frames in memory.
    pdf_csv, excel_csv = str(tmp_path / "pdf_clean.csv"), str(tmp_path / "excel_clean.csv")
    assert main(["reconcile", pdf_csv, excel_csv]) == 0
    book = openpyxl.load_workbook(tmp_path / "analysis.xlsx", read_only=True)
    assert book.sheetnames == ["Analysis", "Cleaned data"]


def test_totals_survive_cleaning(raw):
    df, report = clean(raw)
    assert len(df) == len(raw)
    assert df["Total Value Excl"].sum() == pytest.approx(raw["Total Value Excl"].sum())
    assert df["Qty"].sum() == raw["Qty"].sum()
    assert report["blank text values"] == 0


def test_pdf_tables_crossing_page_breaks_are_combined(raw, tmp_path):
    source = raw.groupby("Customer").head(150)
    write_pdf(source, tmp_path / "t.pdf")
    pdf, _ = clean(read_pdf(tmp_path / "t.pdf"))
    excel, _ = clean(raw)
    assert len(pdf) == len(source) == 450
    assert reconcile(pdf, excel)["matching in all columns"] == 450


def test_reconcile_detects_a_changed_value(raw):
    excel, _ = clean(raw)
    pdf = excel.head(10).copy()
    pdf.loc[3, "Qty"] += 1
    result = reconcile(pdf, excel)
    assert result["with differences"] == 1
    assert result["differences in Qty"] == 1


@pytest.mark.parametrize(("value", "expected"), [(1792, "1792"), (True, "True"), (" A  B ", "A B")])
def test_names_are_kept_as_text(raw, value, expected):
    df, _ = clean(edit(raw, "Brand Group", value))
    assert df.loc[0, "Brand Group"] == expected


@pytest.mark.parametrize(
    ("value", "expected"), [("R 1,234.50", 1234.5), ("-12", -12), ("(99.10)", -99.1)]
)
def test_formatted_amounts_are_parsed(raw, value, expected):
    df, _ = clean(edit(raw, "Total Value Excl", value))
    assert df.loc[0, "Total Value Excl"] == expected


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("Total Value Excl", "782.56Vodka"),
        ("Total Value Excl", None),
        ("Qty", "1.5"),
        ("Sale YYYYMM", "202013"),
        ("Sale YYYYMM", "2020-10"),
        ("Customer", ""),
    ],
)
def test_uninterpretable_values_stop_the_run(raw, column, value):
    with pytest.raises(DataError):
        clean(edit(raw, column, value))


def test_missing_column_stops_the_run(raw):
    with pytest.raises(DataError, match="Qty"):
        clean(raw.drop(columns="Qty"))


def test_exact_duplicates_are_removed_and_counted(raw):
    df, report = clean(pd.concat([raw.head(3), raw.head(1)], ignore_index=True))
    assert report["exact duplicate rows removed"] == 1
    assert len(df) == 3


def test_segment_spelling_does_not_depend_on_the_other_rows(raw):
    hyphen = raw.head(4).assign(**{"Brand Segment": "Sub-Proprietary"})
    space = raw.iloc[4:5].assign(**{"Brand Segment": "Sub Proprietary"})
    together, _ = clean(pd.concat([hyphen, space]))
    alone, _ = clean(hyphen)
    assert set(together["Brand Segment"]) == set(alone["Brand Segment"]) == {"Sub Proprietary"}


def test_similar_brand_groups_are_flagged_not_changed(raw):
    rows = raw.head(3).assign(**{"Brand Group": ["KV Co", "Kv co", "Other"]})
    df, report = clean(rows)
    assert report["brand groups with a similar spelling"] == 2
    assert df["Brand Group"].tolist() == ["KV Co", "Kv co", "Other"]


def test_pdf_without_the_expected_header_is_rejected(tmp_path):
    from reportlab.pdfgen.canvas import Canvas

    canvas = Canvas(str(tmp_path / "x.pdf"))
    canvas.drawString(50, 700, "not a sales table")
    canvas.save()
    with pytest.raises(DataError, match="header"):
        read_pdf(tmp_path / "x.pdf")


def test_analysis_flags_empty_months_and_failed_load(raw):
    text = " ".join(build_findings(clean(raw)[0])["limitations"])
    assert "6 months (2019-05 to 2019-10" in text
    assert "Retailer 1 2020-08" in text


def test_generator_is_repeatable_and_uses_source_layout(raw):
    assert list(raw.columns) == SOURCE_COLUMNS
    pd.testing.assert_frame_equal(raw, generate(rows=3000))


def test_published_contract_is_current():
    path = Path(__file__).parents[1] / "docs" / "output.schema.json"
    assert json.loads(path.read_text()) == json_schema(), "regenerate with: retail-etl schema"


def test_parquet_output_is_typed_and_agrees_with_csv(raw, tmp_path):
    source = tmp_path / "source.xlsx"
    raw.to_excel(source, index=False)
    for name in ("out.csv", "out.parquet"):
        assert main(["excel", str(source), str(tmp_path / name)]) == 0
    assert main(["reconcile", str(tmp_path / "out.parquet"), str(tmp_path / "out.csv")]) == 0
    types = pq.read_schema(tmp_path / "out.parquet")
    assert str(types.field("Sale YYYYMM").type) == "date32[day]"
    assert str(types.field("Qty").type) == "int64"


def test_run_report_records_input_and_checks(raw, tmp_path):
    source, target = tmp_path / "source.xlsx", tmp_path / "out.csv"
    raw.to_excel(source, index=False)
    assert main(["excel", str(source), str(target)]) == 0
    report = json.loads((tmp_path / "out.csv.report.json").read_text())
    assert report["source"]["sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert report["output"]["sha256"] == hashlib.sha256(target.read_bytes()).hexdigest()
    assert report["checks"]["rows written"] == len(raw)


def test_unknown_output_type_is_refused(raw, tmp_path):
    raw.to_excel(tmp_path / "source.xlsx", index=False)
    assert main(["excel", str(tmp_path / "source.xlsx"), str(tmp_path / "out.txt")]) == 1
