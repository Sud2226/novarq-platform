import io
import json
import zipfile
from pathlib import Path

import polars as pl

from app.engine.ingest import clean_column_names, ingest_file


def test_csv_keeps_leading_zeros_and_types(tmp_path: Path):
    p = tmp_path / "a.csv"
    p.write_text("Account_No,Amount,Mobile,Date,Flag,Code\n000123,10.5,9876543210,15-01-2024,Yes,7\n000456,20,9123456780,16-01-2024,no,8\n")
    [s] = ingest_file(p, "csv", tmp_path / "out")
    df = pl.read_parquet(s.parquet_path)
    assert df["Account_No"].to_list() == ["000123", "000456"]
    assert df["Amount"].dtype == pl.Float64
    assert df["Mobile"].dtype == pl.String  # 10-digit identifiers stay text
    assert df["Date"].dtype == pl.Date
    assert df["Flag"].dtype == pl.Boolean
    assert df["Code"].dtype == pl.Int64
    assert df["__source_row"].to_list() == [2, 3]
    assert {c["name"]: c["semantic_type"] for c in s.columns}["Mobile"] == "mobile"


def test_semicolon_and_cp1252(tmp_path: Path):
    p = tmp_path / "b.txt"
    p.write_bytes("Name;City\nJos\xe9;Pune\n".encode("latin-1"))
    [s] = ingest_file(p, "txt", tmp_path / "out")
    assert pl.read_parquet(s.parquet_path)["Name"][0] == "José"


def test_excel_header_detection_and_multisheet(samples: Path, tmp_path: Path):
    res = ingest_file(samples / "Customer_Master.xlsx", "xlsx", tmp_path / "c")
    assert res[0].header_row == 2 and res[0].columns[0]["name"] == "Customer_ID"
    sem = {c["name"]: c["semantic_type"] for c in res[0].columns}
    assert sem["PAN"] == "pan" and sem["Email"] == "email" and sem["Mobile_No"] == "mobile"
    loans = ingest_file(samples / "Loan_Details.xlsx", "xlsx", tmp_path / "l")
    assert [s.name for s in loans] == ["Loans", "Product_Codes"]


def test_json_xml(tmp_path: Path):
    j = tmp_path / "x.json"
    j.write_text(json.dumps({"data": [{"id": "01", "amt": 5, "meta": {"b": "IFSC"}}, {"id": "02", "amt": 7, "meta": {"b": "X"}}]}))
    [s] = ingest_file(j, "json", tmp_path / "j")
    df = pl.read_parquet(s.parquet_path)
    assert df["id"].to_list() == ["01", "02"] and "meta.b" in df.columns
    x = tmp_path / "x.xml"
    x.write_text("<root><loan id='1'><amt>100</amt><cust>A</cust></loan><loan id='2'><amt>200</amt><cust>B</cust></loan></root>")
    [s] = ingest_file(x, "xml", tmp_path / "x")
    df = pl.read_parquet(s.parquet_path)
    assert df["amt"].to_list() == [100, 200] and df["@id"].to_list() == [1, 2]


def test_clean_names():
    names, _ = clean_column_names([" A ", "A", None, "", "B"])
    assert names == ["A", "A_2", "Column_3", "Column_4", "B"]
