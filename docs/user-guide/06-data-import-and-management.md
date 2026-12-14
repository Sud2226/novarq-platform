# 6. Data Import and Management Guide

[← Guide index](README.md)

This guide is for whoever owns the data: MIS executives, finance and operations executives (Editors), and the Admins who supervise them. The screens are described in detail in [3.11 Upload wizard](03-screen-by-screen-manual.md#311-upload-wizard) and [3.12 Dataset detail](03-screen-by-screen-manual.md#312-dataset-detail). This document explains the **concepts, rules and formats**.

## 6.1 Key concepts

| Term | Meaning |
|---|---|
| **Upload** | A file you send to NOVARQ. It is analysed but changes nothing until you commit it. |
| **Dataset** | A named table of business records, for example *Sales*, *Customers* or *Loan Collections*. Dashboards read datasets. |
| **Version** | An immutable snapshot of a dataset after an import. v1 is created by the first upload; each later import or restore adds v2, v3 and so on. Versions are never overwritten. |
| **Current version** | The latest version. Dashboards always read it. |
| **Primary key** | One or more columns that uniquely identify a record, for example `Order ID` or `Loan ID`. It enables merge, duplicate-key checks and record-level change tracking. |
| **Mode** | How a file combines with the existing data: **Create**, **Append**, **Merge** or **Replace**. **Restore** also creates a version. |
| **Quality score** | 0–100%, calculated per version as 45% completeness + 35% validity + 20% uniqueness. |

## 6.2 Supported files ✅

| Item | Supported |
|---|---|
| Formats | `.xlsx`, `.xlsm`, `.xls` (Excel), `.csv`, `.tsv`, `.txt` (delimited text) |
| CSV delimiters | Detected automatically: comma, semicolon, tab or pipe |
| Text encodings | UTF-8 (with or without BOM), Windows-1252 and Latin-1 are tried in that order |
| Size | Up to 50 MB per file by default (the `NOVARQ_MAX_UPLOAD_MB` setting) |
| Multiple files | Yes. Select or drop several files; they are processed one after another |
| Multiple sheets | Yes. Every sheet with data is detected. Import one sheet per pass; to import another sheet, upload the same file again and pick it |
| Title rows above the header | ✅ Skipped automatically in **Excel** files. ⚠️ In **CSV** files they cause an error today; see [Known issues](10-troubleshooting-and-faq.md#known-issues-in-the-current-build) |

## 6.3 What the analysis does

When a file is uploaded, the engine does the following:

1. **Detects the format**, and checks that an Excel file is really an Excel file.
2. **Reads every sheet** and finds the **header row**. A row counts as the header when most of its cells are filled and most of them are text. Header names are cleaned: blank names get a placeholder and duplicate names are made unique.
3. **Infers a type for every column**:

| Business type | Detected when… | Example values |
|---|---|---|
| `date` | 90% or more of values are dates. Day-first (`dd/mm/yyyy`) or month-first is worked out from the data | `13/09/2024`, `2024-09-13`, Excel dates |
| `currency` | Numeric, and at least half the values carry a currency marker (₹ $ € £ ¥, INR, USD, EUR, GBP, Rs) **or** the column name contains amount, revenue, sales, price, cost, value, profit, salary, income, expense, payment or balance | `₹3,800.00`, `Rs. 1,250` |
| `numeric` | 80% or more of values parse as numbers | `1,23,456.00`, `(450)` (= −450), `12.5%` |
| `identifier` | The name looks like an ID (ID, code, no, number, SKU, invoice, order #) and values are more than 90% unique | `LN100001`, `INV-2025-0042` |
| `categorical` | Text with 50 or fewer distinct values, or with values repeated a lot | `Pune`, `Online`, `NPA` |
| `boolean` | 95% or more of values are yes/no style and there are only two distinct values | `Yes/No`, `TRUE/FALSE`, `Y/N` |
| `text` | Anything else | Names, remarks |

4. **Profiles quality**: missing cells, cells that could not be parsed as the column's type ("invalid"), fully duplicated rows and, when a key is chosen, duplicate keys and empty keys.
5. **Suggests a primary key**: a column with no blanks, unique values and an ID-like name or type.
6. **Matches existing datasets**: if 50% or more of the column names match an existing dataset (with a bonus when the file name resembles the dataset name), the wizard proposes **Update a dataset**. It suggests **Merge** when that dataset has a key, and **Append** when it does not.

## 6.4 Column selection, mapping and transformation

| Need | How to do it today | Status |
|---|---|---|
| **Choose which columns to import** (into an existing dataset) | In **Column mapping**, set unwanted file columns to **Ignore this column**. | ✅ |
| Choose columns for a **new** dataset | Delete unwanted columns from the file before uploading. | 🟡 Not selectable in the wizard |
| **Map renamed columns** | In Column mapping, choose the target dataset column for each file column. | ✅ |
| **Add a new column** to an existing dataset | Leave the mapping as **+ New column "*name*"**. Existing rows get empty values. | ✅ |
| Dataset columns missing from the file | They are listed in amber, and new rows get empty values for them. | ✅ |
| **Correct a detected type** | Dataset detail → **Columns & types** → **Business type**. | ✅ (changes treatment and formatting, not storage) |
| **Derived measures** (margin, efficiency, ratios) | Calculated fields in the dashboard builder. | ✅ |
| Row-level transformations (split, concatenate, replace values, change storage type, trim, unpivot) | Do them in Excel before uploading. | 🔵 Phase 2 (data-preparation features) |
| Joins and lookups across datasets | Prepare a combined sheet before uploading. | 🔵 Phase 2 |

## 6.5 Import modes and how records are matched

| Mode | When to use it | What happens | Key needed? |
|---|---|---|---|
| **Create** (New dataset) | The first time a data feed arrives | v1 is created from the file. Duplicates inside the file are removed: rows with the same key (keep the last), or identical rows when there is no key. | Optional, recommended |
| **Merge (upsert)** | Periodic files containing new **and corrected** records (sales registers, loan books, receivables) | Matches by key. New keys are added; changed records are updated; identical records are left as they are; records not in the file are **kept** and reported as "Not in this file (kept)". | **Required** |
| **Append** | Logs that only ever add rows (transactions, attendance punches, call logs) | Rows whose key (or whole row, without a key) already exists are **skipped as duplicates**. The rest are added. | Optional |
| **Replace** | Full snapshots where the latest file is the truth (stock on hand, employee master, price list) | The file becomes the dataset. Records not in the file are reported as **removed**. Old versions stay in history. | Optional (with a key, updated and removed records are identified) |
| **Restore** | Reverting a mistaken import | An earlier version's snapshot becomes a new current version. | – |

**Decision guide**

```mermaid
flowchart TD
    A[New file arrives] --> B{First time for this data?}
    B -- Yes --> C[New dataset · Create]
    B -- No --> D{Does the file contain the COMPLETE current picture?}
    D -- Yes --> E[Replace]
    D -- No --> F{Can existing records change?}
    F -- Yes --> G[Merge · needs primary key]
    F -- No, new rows only --> H[Append]
```

## 6.6 Validation, duplicates, missing data and mismatches

| Check | Where you see it | Rule |
|---|---|---|
| **Missing values** | Upload summary, Data quality tab, Preview ("*n* empty") | Counted per column. A warning when under 20% of rows; an error at 20% or more. |
| **Invalid values** | Upload summary, Preview ("*n* invalid"), **Validation failures** tile | A value that cannot be read as the column's type (for example `31/02/2024` in a date column). It is stored as empty. Always an error. |
| **Duplicate rows** | Upload summary, Data quality (Uniqueness) | Fully identical rows. Warning. |
| **Duplicate keys** | Upload summary (red badge) | Two or more rows share a primary key. Error. During import the **last** occurrence is kept. |
| **Empty keys** | Data quality | Rows with an empty key value. Error. These rows are **dropped** in keyed imports. |
| **Duplicates against existing data** | Summary → **Duplicates detected** (Append) | Rows already present are skipped. |
| **Mismatched columns** | Column mapping; amber "Not in this file" note | Shows file columns that do not match and dataset columns absent from the file. |
| **Possible duplicate dataset** | Amber warning when you choose New dataset for a file that matches an existing one | "This looks like an update to *X* (*n*% column match)". |

Quality never blocks an import. You decide whether to proceed. Validation failures become empty cells, which is why the summary reports them.

## 6.7 Reconciliation

NOVARQ gives you three reconciliation tools.

1. **Change summary per import**: new, updated, unchanged, duplicates, kept or removed, validation failures, and rows before → after, with sample records showing old → new values.
2. **Compare snapshots**: any two versions, giving rows, added, changed, removed and new columns.
3. **Version download**: export any version as Excel and reconcile it outside NOVARQ, or compare it with the source system's control totals.

**Recommended month-end reconciliation**

1. Note the source system's control totals (record count and amount total) for the extract.
2. After the import, check **Rows before → after** = previous rows + new records (for Merge and Append).
3. Build or keep a KPI card for the amount total, filtered to the month, and compare it with the control total.
4. If they differ, use **View underlying data** on the KPI and **Compare snapshots** to find the records.

## 6.8 Error reports

| Where | What you get |
|---|---|
| Upload analysis | Up to six issue lines (missing, invalid, duplicates) plus the badges |
| Data quality tab | The full issue list with severity and type |
| Change summary | Up to five validation issue lines, and samples of added, updated, removed and duplicate records |
| Automation | One log line per import, with the error if it failed |

🔵 A downloadable row-level error file ("rejected rows report") is **not** available. To list problem rows, open **Data → Version** in the dataset, export to Excel and filter for blanks.

## 6.9 Bulk updates

Bulk updates are done **by file**, not by editing cells. There is no in-app cell editing.

1. Export the current version (**Excel**).
2. Correct values in Excel, keeping the primary-key column unchanged.
3. Upload the corrected file with **Merge** into the same dataset.
4. The summary shows exactly how many records were updated, with samples.

## 6.10 Data exports

| Export | From | Permission | Format |
|---|---|---|---|
| Current version | Dataset detail → **Excel** / **CSV** | `exports.run` | `.xlsx`, `.csv` |
| Any historical version | Version history → **Download** | `exports.run` | `.xlsx` |
| Dashboard data | Dashboard → Export → **Excel workbook**; Reports → **Excel** | `exports.run` | `.xlsx` (one sheet per widget) |
| Dashboard report | Export → **PDF report** / **PDF (visual snapshot)**; Reports → **PDF** | `exports.run` | `.pdf` |
| Underlying records | Widget → **View underlying data** (on screen, up to 500 rows) | `datasets.view` | On screen only |

Every export is written to the audit log (`dataset.exported` or `dashboard.exported`).

## 6.11 Audit history

| What | Where |
|---|---|
| Which file produced each version, when, by whom, and what changed | Dataset → **Version history** |
| Every upload, import, type or key change, restore, export and deletion | Administration → **Audit log** (Owner, Admin) |
| Every import run and its status | **Automation** |

## 6.12 Sample input and output formats

### Sample input: `samples/Loan_Collections_FY2024-25.xlsx`, sheet *Collections*

```
Row 1: Monthly collections extract - Western region      ← title row (skipped)
Row 2: (blank)                                            ← skipped
Row 3: Loan ID | Branch | Product | Disbursal Date | EMI Amount | Collected | DPD | Status   ← header detected
Row 4: LN100001 | Pune | Two-wheeler loan | 13/09/2024 | ₹3,800.00 | ₹3,800.00 | 0 | Current
Row 5: LN100002 | Kolhapur | Two-wheeler loan | 31/12/2024 | ₹2,450.00 | ₹2,450.00 | 0 | Current
…
```

Detected: `Loan ID` identifier · `Branch`, `Product`, `Status` categorical · `Disbursal Date` date · `EMI Amount`, `Collected` currency · `DPD` numeric.

Quality findings: 2 missing values in Branch, 1 missing Disbursal Date, 1 missing Collected, 1 invalid date (`31/02/2024`), 1 duplicate row. Quality score 99.8%.

### Sample update: `samples/Loan_Collections_update_Apr2025.csv`

```
Loan ID,Branch,Product,Disbursal Date,EMI Amount,Collected,DPD,Status
LN100010,Kolhapur,Two-wheeler loan,08/10/2024,"₹2,450.00","₹2,450.00",0,Current
LN100241,Nagpur,Gold loan,07/04/2025,"₹5,200.00","₹5,200.00",0,Current
…
```

### Sample output: change summary after **Merge** on key `Loan ID`

| New records | Updated records | Unchanged | Duplicates detected | Not in this file (kept) | Validation failures |
|---:|---:|---:|---:|---:|---:|
| 15 | 3 | 17 | 0 | 220 | 0 |

Rows: 240 → **255** · version 1 → 2

| Key | Changes |
|---|---|
| LN100010 | Collected 1,225 → 2,450 · DPD 30 → 0 · Status Overdue → Current |
| LN100020 | Collected 0 → 18,400 · DPD 95 → 0 · Status NPA → Current |
| LN100021 | Collected 0 → 5,200 · DPD 95 → 0 · Status NPA → Current |

### Sample output: dataset export (CSV)

```
Loan ID,Branch,Product,Disbursal Date,EMI Amount,Collected,DPD,Status
LN100011,,Personal loan,2025-02-11,3800.0,2850.0,15.0,Overdue
LN100022,Nagpur,Two-wheeler loan,2024-08-24,18400.0,18400.0,0.0,Current
…
```

Exports contain clean, typed values: ISO dates (`yyyy-mm-dd`), plain numbers without currency symbols or thousands separators, and empty cells for missing values. Row order is not guaranteed to match the source file.

## 6.13 Data management checklist

* [ ] Every transactional dataset has a primary key.
* [ ] File layout (column names and order) is agreed with the source team and kept stable.
* [ ] The mode (Merge, Append or Replace) is agreed per dataset and written down in your runbook.
* [ ] Someone other than the uploader reviews the change summary for critical datasets.
* [ ] Datasets with a quality score below 90% have an owner and a fix date.
* [ ] Wrong uploads are fixed with **Restore**, never by deleting the dataset.
