import pandas as pd
import pytest

from app.services import query as qe

SCHEMA = [{"name": "d", "data_type": "date", "semantic_type": "date"},
          {"name": "region", "data_type": "string", "semantic_type": "categorical"},
          {"name": "rev", "data_type": "number", "semantic_type": "currency"},
          {"name": "cost", "data_type": "number", "semantic_type": "currency"}]


@pytest.fixture
def path(tmp_path):
    p = tmp_path / "x.parquet"
    pd.DataFrame({"d": pd.to_datetime(["2024-03-15", "2024-04-10", "2024-05-01", "2025-04-02"]),
                  "region": ["N", "S", "N", "S"], "rev": [10.0, 20.0, 30.0, 40.0], "cost": [5.0, 5.0, 5.0, 5.0]}).to_parquet(p)
    return str(p)


def test_group_by_fiscal_year_april(path):
    r = qe.execute(qe.QuerySpec(dimensions=[qe.Dimension(column="d", grain="fiscal_year")], measures=[qe.Measure(column="rev")]), path, SCHEMA, 4)
    assert [(x["d (fiscal year)"], x["Sum of rev"]) for x in r["rows"]] == [("FY2023-24", 10), ("FY2024-25", 50), ("FY2025-26", 40)]


def test_filters_date_range_and_compare(path):
    spec = qe.QuerySpec(measures=[qe.Measure(column="rev")], filters=[qe.Filter(column="region", op="in", value=["N", "S"])],
                        date_range=qe.DateRange(column="d", start="2025-04-01", end="2025-04-30"), compare="previous_year")
    r = qe.execute(spec, path, SCHEMA)
    assert r["rows"][0]["Sum of rev"] == 40 and r["previous"][0]["Sum of rev"] == 20


def test_calculated_expression(path):
    r = qe.execute(qe.QuerySpec(dimensions=[qe.Dimension(column="region")], measures=[qe.Measure(agg="expr", expression="SUM([rev]) - SUM([cost])", alias="Profit")],
                                sort=[qe.Sort(field="region", dir="asc")]), path, SCHEMA)
    assert r["rows"] == [{"region": "N", "Profit": 30}, {"region": "S", "Profit": 50}]


@pytest.mark.parametrize("expr", ["SUM([rev]); DROP TABLE x", "read_csv('x')", "[nope] + 1", "SUM(([rev])"])
def test_expression_injection_blocked(path, expr):
    with pytest.raises(qe.QueryError):
        qe.execute(qe.QuerySpec(measures=[qe.Measure(agg="expr", expression=expr)]), path, SCHEMA)


def test_unknown_column_and_injection_in_values(path):
    with pytest.raises(qe.QueryError):
        qe.execute(qe.QuerySpec(dimensions=[qe.Dimension(column='region" ; --')], measures=[qe.Measure(column="rev")]), path, SCHEMA)
    r = qe.execute(qe.QuerySpec(measures=[qe.Measure(column="rev")], filters=[qe.Filter(column="region", value="N' OR '1'='1")]), path, SCHEMA)
    assert r["rows"][0]["Sum of rev"] is None
