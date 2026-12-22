"""Command line: retail-etl {excel,pdf,analyse,reconcile,schema,demo}."""

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from .analysis import write_workbook
from .clean import DataError, clean
from .excel import read_excel
from .output import write_run
from .pdf import read_pdf
from .reconcile import reconcile
from .schema import TEXT_COLUMNS, json_schema


def _show(title: str, report: dict[str, int]) -> None:
    print(f"\n{title}")
    for name, count in report.items():
        print(f"  {name:<42}{count:>12,}")


def _convert(reader, source: Path, target: Path) -> tuple[pd.DataFrame, dict[str, int]]:
    df, report = clean(reader(source))
    write_run(df, report, source, target)
    _show(f"{source.name} -> {target}", report)
    return df, report


def _read_output(path: Path) -> pd.DataFrame:
    if path.suffix == ".parquet":
        df = pd.read_parquet(path)
        return df.assign(**{"Sale YYYYMM": df["Sale YYYYMM"].astype(str)})
    return pd.read_csv(
        path, sep="|", dtype=dict.fromkeys(TEXT_COLUMNS, str), keep_default_na=False, na_values=[""]
    )


def _reconcile(pdf: pd.DataFrame, excel: pd.DataFrame) -> int:
    result = reconcile(pdf, excel)
    _show("PDF against Excel", result)
    return 0 if result["matching in all columns"] == result["PDF rows"] else 1


def _demo(folder: Path, rows: int) -> int:
    from .synthetic import write_sources  # needs the dev dependency group

    workbook, pdf = write_sources(folder, rows)
    excel_df, report = _convert(read_excel, workbook, folder / "excel_clean.csv")
    pdf_df, _ = _convert(read_pdf, pdf, folder / "pdf_clean.csv")
    write_workbook(excel_df, report, folder / "analysis.xlsx")
    print(f"\nAnalysis workbook: {folder / 'analysis.xlsx'}")
    return _reconcile(pdf_df, excel_df)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="retail-etl", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in [
        ("excel", "clean the source workbook into a .csv (pipe-delimited) or .parquet file"),
        ("pdf", "extract and clean the PDF into a .csv (pipe-delimited) or .parquet file"),
        ("analyse", "write a workbook with an analysis sheet and the cleaned data"),
    ]:
        command = commands.add_parser(name, help=text)
        command.add_argument("source", type=Path)
        command.add_argument("target", type=Path)
    command = commands.add_parser("reconcile", help="compare the two outputs")
    command.add_argument("pdf_output", type=Path)
    command.add_argument("excel_output", type=Path)
    commands.add_parser("schema", help="print the output contract as JSON Schema")
    command = commands.add_parser("demo", help="run everything on generated data")
    command.add_argument("--folder", type=Path, default=Path("demo"))
    command.add_argument("--rows", type=int, default=20_000)
    args = parser.parse_args(argv)

    try:
        if args.command == "excel":
            _convert(read_excel, args.source, args.target)
        elif args.command == "pdf":
            _convert(read_pdf, args.source, args.target)
        elif args.command == "analyse":
            df, report = clean(read_excel(args.source))
            args.target.parent.mkdir(parents=True, exist_ok=True)
            write_workbook(df, report, args.target)
            print(f"Analysis workbook: {args.target}")
        elif args.command == "reconcile":
            return _reconcile(_read_output(args.pdf_output), _read_output(args.excel_output))
        elif args.command == "schema":
            print(json.dumps(json_schema(), indent=2))
        else:
            return _demo(args.folder, args.rows)
    except (DataError, FileNotFoundError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
