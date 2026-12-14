"""Declarative consolidation spec. Stored as JSON inside a Template, so every run is reproducible."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

FilterOp = Literal["eq", "ne", "gt", "gte", "lt", "lte", "in", "not_in", "contains", "starts_with", "ends_with", "is_null", "not_null", "between"]


class RowFilter(BaseModel):
    column: str
    op: FilterOp
    value: Any = None


class RowRange(BaseModel):
    """Inclusive range of source row numbers, as seen in the original file (Excel row numbers)."""
    start: int | None = None
    end: int | None = None


class Measure(BaseModel):
    column: str
    fn: Literal["sum", "count", "min", "max", "mean", "first", "last", "n_unique"]
    alias: str | None = None


class Aggregate(BaseModel):
    group_by: list[str]
    measures: list[Measure]


class Dedupe(BaseModel):
    keys: list[str] = Field(default_factory=list, description="Empty = compare all columns (exact duplicate rows)")
    action: Literal["flag", "keep_first", "keep_last", "drop_all"] = "keep_first"


class SourceSpec(BaseModel):
    alias: str
    sheet_id: str
    columns: list[str] | None = None  # selected columns, in order; None = all
    rename: dict[str, str] = Field(default_factory=dict)
    filters: list[RowFilter] = Field(default_factory=list)
    row_range: RowRange | None = None
    dedupe: Dedupe | None = None
    aggregate: Aggregate | None = None

    @field_validator("alias")
    @classmethod
    def _alias(cls, v: str) -> str:
        v = v.strip()
        if not v or not v.replace("_", "").isalnum():
            raise ValueError("alias must be alphanumeric/underscore")
        return v


class StepSpec(BaseModel):
    type: Literal["join", "append"]
    source: str
    # join
    left_on: list[str] = Field(default_factory=list)
    right_on: list[str] = Field(default_factory=list)
    how: Literal["inner", "left", "right", "full", "anti", "semi"] = "left"
    cardinality: Literal["1:1", "1:m", "m:1", "m:m"] = "m:m"
    on_violation: Literal["warn", "error"] = "warn"
    match_mode: Literal["exact", "case_insensitive", "normalized"] = "exact"
    ignore_leading_zeros: bool = False
    # append
    add_source_column: bool = True


class OutputColumn(BaseModel):
    source: str
    name: str | None = None


class OutputSpec(BaseModel):
    columns: list[OutputColumn] | None = None
    sort: list[str] = Field(default_factory=list)
    sort_descending: bool = False
    format: Literal["xlsx", "csv", "parquet"] = "xlsx"
    file_name_pattern: str = "NOVARQ_Master_{YYYYMMDD}_{HHMM}"
    include_exception_sheets: bool = True
    include_lineage: bool = False


class ConsolidationSpec(BaseModel):
    base: str
    sources: list[SourceSpec]
    steps: list[StepSpec] = Field(default_factory=list)
    dedupe: Dedupe | None = None
    output: OutputSpec = Field(default_factory=OutputSpec)

    def source(self, alias: str) -> SourceSpec:
        for s in self.sources:
            if s.alias == alias:
                return s
        raise ValueError(f"Unknown source alias '{alias}'")
