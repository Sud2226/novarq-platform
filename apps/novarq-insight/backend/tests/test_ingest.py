import pandas as pd

from app.services import ingest


def _parse_csv(tmp_path, text, name="f.csv"):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return ingest.parse_file(p, ingest.detect_format(name, p.read_bytes()[:8]))[0]


def test_type_inference_and_quality(tmp_path):
    s = _parse_csv(tmp_path, "Invoice No,Date,Amount,Region,Paid\n"
                   "INV-1,15/04/2024,\"₹1,200.50\",North,Yes\n"
                   "INV-2,16/04/2024,₹300,South,No\n"
                   "INV-3,17/04/2024,abc,North,yes\n"
                   "INV-4,,₹50,,no\n"
                   "INV-4,,₹50,,no\n")
    types = {p.name: (p.data_type, p.semantic_type) for p in s.profiles}
    assert types["Date"] == ("date", "date")
    assert types["Amount"][0] == "number" and types["Amount"][1] == "currency"
    assert types["Region"] == ("string", "categorical")
    assert types["Paid"] == ("boolean", "boolean")
    assert s.df["Date"].iloc[0] == pd.Timestamp(2024, 4, 15)  # day-first detected
    assert s.df["Amount"].iloc[0] == 1200.5
    q = s.quality
    assert q["invalid_by_column"]["Amount"] == 1
    assert q["duplicate_rows"] == 1
    assert q["missing_by_column"]["Region"] == 2
    assert 0 < q["score"] < 100


def test_header_detection_skips_title_rows(tmp_path):
    s = _parse_csv(tmp_path, "Monthly report,,\n,,\nName,Score,When\nA,1,2024-01-01\nB,2,2024-02-01\n")
    assert [p.name for p in s.profiles] == ["Name", "Score", "When"]
    assert len(s.df) == 2


def test_tsv_and_duplicate_headers(tmp_path):
    s = _parse_csv(tmp_path, "a\ta\tb\n1\t2\tx\n", name="f.tsv")
    assert [p.name for p in s.profiles] == ["a", "a (2)", "b"]


def test_excel_multiple_sheets(tmp_path):
    p = tmp_path / "multi.xlsx"
    with pd.ExcelWriter(p) as xw:
        pd.DataFrame({"x": [1, 2], "d": pd.to_datetime(["2024-01-01", "2024-02-01"])}).to_excel(xw, sheet_name="One", index=False)
        pd.DataFrame({"y": ["a", "b"]}).to_excel(xw, sheet_name="Two", index=False)
        pd.DataFrame().to_excel(xw, sheet_name="Empty", index=False)
    sheets = ingest.parse_file(p, "xlsx")
    assert [s.name for s in sheets] == ["One", "Two"]
    assert sheets[0].profiles[1].data_type == "date"


def test_bad_file_rejected():
    import pytest
    with pytest.raises(ingest.IngestError):
        ingest.detect_format("x.xlsx", b"hello")
