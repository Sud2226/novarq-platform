# NOVARQ DataForge user guide for business teams

_As of 14 Dec 2026 · Phase 1 build (v0.1)_

## What DataForge does for you

DataForge turns several messy Excel, CSV, JSON or XML files into one clean master workbook, and tells you exactly which records did not match or were duplicated. It replaces the manual VLOOKUP-and-copy-paste work that finance, operations and lending teams do every month.

A typical run takes your customer, loan, payment and branch files, links them on keys such as Customer ID and Loan Account No, and produces one Excel file with:

- a **Summary** sheet with row counts, match statistics and warnings
- a **Master** sheet with the columns you chose, in the order you chose, with your own column names
- **exception sheets** listing unmatched records and duplicates, so nothing disappears silently

You can save the whole setup as a **template** and run it again with one click. Every upload, run, download and deletion is written to an **audit log**.

**What is live today.** This guide describes the Phase 1 build (version 0.1). Screens marked **P2** to **P7** in the left menu are placeholders for later phases. They open a "Not built yet" page. The section *Planned features* at the end lists what is coming.

## Getting started

Open DataForge in your browser at the address your IT team gives you (on a local install this is http://localhost:8000). There is no login yet: everyone using an install works as "local admin". Sign-in and roles arrive in Phase 7.

The left menu lists every screen. You only need six of them for day-to-day work:

| Menu item | Use it to | Status |
| --- | --- | --- |
| Dashboard | See totals, match rate, unmatched and duplicate counts | Live |
| Data Sources | Check which file types and systems DataForge can read | Live (list only) |
| File Upload | Bring files in and check they were read correctly | Live |
| Data Explorer | Look inside any sheet, search it, check column quality | Live |
| Data Mapping | Link sheets together and design the master | Live |
| Master Templates | Re-run, edit, copy, export or import saved setups | Live |
| Processing Jobs | Watch a run, read its statistics, download results | Live |
| Output Management | Find and download every file DataForge produced | Live |
| Audit Logs | See who did what and when | Live |
| Formula Builder (P3), Validation Rules (P4), Reconciliation (P4), Mismatch Reports (P5), Integration Settings (P6), User Management (P7) | Placeholders | Planned |

**Words used in this guide**

- **Source sheet**: one worksheet from an uploaded file. A workbook with three tabs gives you three source sheets.
- **Base**: the source sheet that drives the master. One row in the base becomes one row in the master. For a loan portfolio, the base is usually the loan file.
- **Join**: linking another sheet to the master by a shared key, like a VLOOKUP that brings across many columns at once.
- **Key**: the column used to match rows, for example Customer ID or Loan Account No.
- **Alias**: a short nickname for each source (such as `loan`, `cust`, `pay`) used in the relationship view.
- **Exception sheet**: an extra tab in the output that lists records which did not match or were duplicated.
- **Template**: a saved setup of sources, joins and output layout that you can run again.
- **Job**: one run in the background. You can leave the page while it works.

## Screen by screen

The screens below follow the order you use them: bring files in, check them, build the master, run it, collect the output. Screenshots were taken from the live Phase 1 build using the sample loan-book files described in Use case 1.

### Dashboard

The Dashboard is the landing page. It shows live totals from everything stored and every finished run.

- **Source files, Records received, Records processed, Consolidation runs**: volume at a glance.
- **Join match rate**: the share of rows that found a partner across all join steps. A falling rate is the first sign that a source file has changed.
- **Unmatched records** and **Duplicate records**: totals across all runs. The detail is in each job and in the exception sheets.
- **Source-wise data volume**: rows per uploaded sheet.
- **Daily processing trend**: rows written to masters per day.
- **Processing jobs by status**: how many runs succeeded, failed or are running, with a link to Processing Jobs.

![Dashboard after one loan-book run](screenshots/01-dashboard.png)

Data quality percentages arrive with the validation engine in Phase 4.

### Data Sources

A reference page showing what DataForge can read. Today every **file** type is available: Excel (.xlsx, .xlsm, .xls, .xlsb, .ods), CSV, TSV, TXT, JSON, XML and ZIP bundles. Cards for Gmail, Outlook, databases, SAP, Salesforce, LOS/LMS, SFTP and cloud storage are marked **Planned** (Phase 6). There is nothing to configure here yet.

![Data Sources: available and planned connectors](screenshots/02-data-sources.png)

### File Upload

1. Drag files onto the dashed box, or click it to browse. You can drop many files at once.
2. Each file appears in **Uploaded files** with status *pending*, then *processing*, then *ready*. The page refreshes itself.
3. When ready, the **Sheets / rows** column lists every worksheet with its row and column count. If the header was not on row 1, it says so, for example "header on row 3" for a report that has a title above the table.
4. Click a sheet name to open it in the Data Explorer.

![File Upload with five workbooks ready](screenshots/03-file-upload.png)

Useful details:

- **Versions.** Uploading a file with the same name again creates a new version (v2, v3 …). Older versions stay available.
- **ZIP files** are unpacked. Each file inside is listed under the ZIP marked "from ZIP".
- **Re-run ingestion** (circular arrow) reads the file again, for example after you correct the header row.
- **Delete** (red bin) removes the file and its processed data. This cannot be undone, and any template that uses it will stop working.
- If a file fails, the reason shows in red under its name.

### Data Explorer

Use the Explorer to check a sheet before you build anything with it.

1. Pick a sheet from the drop-down. Sheets are grouped by file and version.
2. On the **Data** tab, scroll, sort by clicking a column header, or type in **Search all columns** and press Search. The row count updates to show how many rows match. Large files stay fast because only the visible page is loaded.
3. On the **Column profile** tab, check each column's type (text, number, date, decimal), how many blanks it has, roughly how many distinct values, and a few examples. Where the header in the file was different from the cleaned name, the original header is shown underneath.
4. If the header row was detected wrongly, type the correct row number at the bottom of the profile and click **Re-process sheet**.

![Data Explorer, Data tab](screenshots/04-explorer-data.png)

![Data Explorer, Column profile tab with header-row fix](screenshots/05-explorer-profile.png)

Good checks before a monthly run: the key column (such as Loan\_Account\_No) should have zero blanks, and its distinct count should equal the row count when each row is meant to be unique.

### Data Mapping

This is where you build the master. The page has a name bar at the top, three numbered steps, and three buttons at the top right: **Preview**, **Save template** (or **Save new version** when editing) and **Run consolidation**.

**Step 1: Source sheets.** Use **+ Add a source sheet…** to add each sheet you need. The first one you add becomes the **Base** (marked in blue). You can switch the base with its radio button. Each source gets an alias you can rename, and a summary such as "3,000 rows · 7/7 columns". Click the arrow on the left of a source to open its options:

- **Columns**: tick the columns to bring in and optionally rename them.
- **Row filters**: keep only rows that meet every condition, for example Txn\_Status = Success. Conditions include =, ≠, >, <, between, in list, contains, starts with, is blank and is not blank.
- **Row range**: keep only sheet rows between two row numbers.
- **Duplicates**: remove repeats inside this source before joining (see Use case 3).
- **Aggregate (one row per key)**: roll many rows up into one, for example the sum of Amount\_Paid per Loan\_Account\_No. Functions: sum, count, min, max, mean, first, last and count of distinct values.

![Step 1: source sheets with the payments options open](screenshots/07-mapping-source-options.png)

**Step 2: Relationships.** When you add a second source, DataForge suggests a join by matching column names. The canvas shows the base on the left and each joined source on the right, with the join type and keys on each arrow. An orange arrow means a key is still missing. You can also drag from a box's right handle to another box to add a join. Below the canvas, each numbered step lets you set:

- **Join or Append.** Join adds columns from another sheet. Append stacks rows from another sheet with the same layout underneath (with an optional Source\_Name column), which suits combining monthly or branch-wise files.
- **Join type**: Left (keep all master rows, the usual choice), Inner (matched only), Full outer (keep everything), Right (keep all of the other sheet), Anti (master rows with no match) and Semi (master rows with a match).
- **Expected relationship**: many-to-one, one-to-one, one-to-many or many-to-many, and whether a breach should **warn** or **stop** the run.
- **Match keys**: master column = source column. Add more with **+ composite key** (for example Branch\_Code and Product\_Code together).
- **Matching mode**: Exact; Case-insensitive, trimmed; or Normalized (ignores case, spaces and punctuation). Tick **ignore leading zeros** when one file has 0000012345 and another has 12345.
- Arrows to change step order, and a bin to remove a step. A warning appears if any source is not connected.

![Step 2: relationship canvas and join steps](screenshots/08-mapping-relationships.png)

**Step 3: Master output structure.** The left list shows every column the master can contain. Drag rows to reorder, untick to leave a column out, and type in the box to rename it. On the right:

- **Format**: Excel workbook with exception sheets, or CSV or Parquet (no row limit) plus a separate exception workbook.
- **File name pattern**: use YYYYMMDD, HHMM, HHMMSS and {TEMPLATE} as placeholders. Times are in IST.
- **Sort by**, ascending or descending.
- **Master-level duplicates**: a final duplicate check on the finished master.
- **Include unmatched / duplicate sheets** (on by default) and **Add source row-number columns** so every master row can be traced back to its source row.

![Step 3: master output structure and settings](screenshots/09-mapping-output.png)

Excel sheets hold at most 1,048,576 rows. Bigger masters continue on Master\_2, Master\_3 and so on. Nothing is cut off.

**Step 4: Preview.** Click **Preview** to see the first 200 master rows computed against the full data, with any warnings above them. Nothing is saved or written.

![Step 4: preview of the master](screenshots/10-mapping-preview.png)

### Master Templates

Lists every saved setup with its version, sources, output format and file name pattern. The buttons on each row are **Run** (starts a job straight away), **Edit** (opens it in Data Mapping), **Duplicate**, **Export JSON** (a file you can share with another team or install) and **Delete**. Use **Import** at the top to load an exported template, and **New template** to start from a blank Data Mapping page. Every save creates a new version number.

![Master Templates list](screenshots/11-templates.png)

### Processing Jobs

Every upload and every run is a job. The list on the left shows status and progress. Click a job to see its detail on the right:

- **Outputs**: the files produced, with a download link, row count and size.
- **Master rows, Columns, Duration**.
- **Sources**: the file and sheet behind each alias and how many rows it contributed after filters, dedupe and aggregation.
- **Steps**: for each join, how many rows matched and did not match on each side, and how many duplicate keys each side had. Unmatched counts show in orange.
- **Exception sets**: the name and row count of each exception sheet in the output.
- **Processing log**: a time-stamped log, useful when asking IT for help.

![Processing Jobs with a run's statistics](screenshots/12-job-detail.png)

A running job can be cancelled. A failed or cancelled job shows **Retry from checkpoint**, which resumes from the last completed stage instead of starting again. Jobs also survive a server restart.

### Output Management

A list of every file DataForge has produced: name, type (master or exception), format, rows, size and date. Use **Download** to fetch it again, **Job** to open the run that made it, or the bin to delete it. A note appears when a master was split across several sheets. Each download is recorded in the audit log.

![Output Management](screenshots/13-outputs.png)

### Audit Logs

An append-only history of uploads, ingestions, template creation and changes, runs, downloads and deletions, with time, action, the item affected, the user and details. It cannot be edited from the app. Until sign-in arrives in Phase 7, the user column shows "local admin".

![Audit Logs](screenshots/14-audit.png)

### Screens marked P3 to P7

Formula Builder, Validation Rules, Reconciliation, Mismatch Reports, Integration Settings and User Management open a "Not built yet" page describing the planned scope. See *Planned features*.

![A planned screen](screenshots/15-planned.png)

## Use case 1: Build a loan portfolio master from five workbooks

**Goal.** One row per loan with customer, product, branch, total paid and successful transaction totals, plus a list of every record that did not tie up. The numbers below come from a real run on the sample files that ship with DataForge.

**Your inputs**

| File | Sheet | Rows | Quirks you would normally fix by hand |
| --- | --- | --- | --- |
| Loan\_Details.xlsx | Loans | 3,000 | Customer key is called "Cust ID", lower-case with stray spaces. Loan numbers have leading zeros. Some loans point to customers who do not exist. |
| Loan\_Details.xlsx | Product\_Codes | 5 | A lookup tab inside the loan file |
| Customer\_Master.xlsx | Customers | 2,000 | Report title and a blank row above the header |
| Branch\_Master.xlsx | Branches | 50 | Clean |
| Payment\_Data.xlsx | Payments | 12,049 | Many payments per loan, exact duplicate rows, payments for loans that are not in the loan file |
| Transaction\_Report.xlsx | Transactions | 12,049 | Includes failed transactions that should not count |

**Steps**

1. **Upload.** On File Upload, drop all five files together. Wait for every file to show *ready*. Customer\_Master should say "header on row 3", which confirms the title rows were skipped.
2. **Check the keys.** In Data Explorer, open Loans and Customers. On Column profile, confirm Loan\_Account\_No has no blanks and note that the customer key is named differently in each file.
3. **Start the master.** Open Data Mapping and type a template name, for example *Loan Portfolio Master*. Add **Loans** first so it becomes the base. One loan equals one master row.
4. **Add lookups.** Add Customers, Product\_Codes and Branches. For Customers, open its options and keep only the columns you need (Customer\_ID, Customer\_Name, PAN, Mobile\_No, Branch\_Code, KYC\_Status). For Branches keep Branch\_Code, Branch\_Name, IFSC and State.
5. **Prepare payments.** Add Payments, open its options, tick **Duplicates** with *Remove duplicates, keep first* and no key columns (so only fully identical rows count as duplicates). Then tick **Aggregate**, group by Loan\_Account\_No, and add a measure *sum* of Amount\_Paid named Total\_Paid. Payments now has one row per loan.
6. **Prepare transactions.** Add Transactions, add a row filter Txn\_Status = Success, then aggregate the *sum* of Txn\_Amount per Loan\_Account\_No as Txn\_Total.
7. **Set the joins** in Step 2, all as *Left: keep all master rows*:
   1. Customers: Cust ID = Customer\_ID, many-to-one, matching mode **Normalized** (this fixes the case and spacing problem).
   2. Product\_Codes: Product\_Code = Product\_Code, many-to-one.
   3. Branches: Branch\_Code = Branch\_Code, many-to-one. Branch\_Code arrives from the customer join, so this step must stay after step 1.
   4. Payments: Loan\_Account\_No = Loan\_Account\_No, one-to-one.
   5. Transactions: Loan\_Account\_No = Loan\_Account\_No, one-to-one.
8. **Design the output.** In Step 3, keep and order: Loan\_Account\_No, Customer\_ID, Customer\_Name, PAN, Product\_Name, Loan\_Amount, Disbursement\_Date, Branch\_Name, IFSC, Total\_Paid, Txn\_Total, State. Rename State to Branch\_State. Set the file name pattern to NOVARQ\_Loan\_Master\_YYYYMMDD\_HHMM.
9. **Preview**, check a few rows, then **Save template** and **Run consolidation**.

**What you get**

The job finished in under a second with 3,000 master rows and 12 columns. The workbook NOVARQ\_Loan\_Master\_20261214\_2103.xlsx contains:

| Sheet | Rows | What it tells you |
| --- | --- | --- |
| Summary | 1 page | Run name, row counts per source, match result of every join, list of exception sheets |
| Master | 3,000 | The consolidated loan book |
| Unmatched\_loan\_vs\_cust | 76 | Loans whose customer ID is not in the customer master |
| Unmatched\_cust | 464 | Customers with no loan in this file |
| Unmatched\_master\_vs\_br | 76 | Loans with no branch, the same 76 loans that had no customer |
| Unmatched\_master\_vs\_pay | 345 | Loans with no payment recorded |
| Unmatched\_pay | 40 | Payments for loan numbers that are not in the loan file |
| Unmatched\_master\_vs\_txn | 259 | Loans with no successful transaction |
| Duplicates\_pay | 118 | Payment rows that were part of a duplicate set |

A left join never drops a loan. Loans without a match keep their row in the Master with blank looked-up columns, and also appear on the matching exception sheet so you can follow them up.

## Use case 2: Reuse a template every month

A template saves everything you set up in Data Mapping: sources, filters, dedupe and aggregation rules, joins, column order, names, format and file name pattern. Every run from a template gives the same structure, which makes month-on-month comparison and audit easy.

**Re-run on the same files.** Go to Master Templates and click **Run** on the template. The job opens; download the output when it shows *succeeded*. Use this after you fix something in the template, or to regenerate a file someone lost.

**Run on next month's files.** In Phase 1 a template remembers the exact file version it was built on. Uploading a newer file with the same name creates version 2 of that file, but the template keeps using version 1 until you change it. To move a template to new files:

1. Upload the new month's files on File Upload with the same names as before. They appear as v2.
2. On Master Templates, click **Duplicate** if you want to keep last month's setup untouched, then **Edit** the copy.
3. In Step 1, add the new version of each changed sheet from **+ Add a source sheet…** (the list shows the file version), then remove the old version with its bin icon.
4. Re-apply that source's options (columns, filters, dedupe, aggregate) and its join in Step 2. Removing a source also removes its join step and options, so note them before you remove it.
5. Click **Preview**, then **Save new version**, then **Run consolidation**.

Automatic pointing of a template at the latest file version is not built yet. It is the main gap for monthly reuse today (see *Planned features*).

**Tips for a reliable monthly run**

- Keep source file names and column headers the same every month. Joins and filters refer to column names.
- Use a file name pattern with the date, for example NOVARQ\_Loan\_Master\_YYYYMMDD\_HHMM, so each month's output is unique.
- Compare the Summary sheet with last month's. A sudden jump in unmatched rows usually means a column was renamed or a file was cut short.
- Write a short description on the template saying who owns it and which files it expects.

**Share a template with another team or install.** Click **Export JSON** on the template row and send the file. The other team clicks **Import** on Master Templates. They then point the sources at their own uploaded files using the steps above, since file versions differ between installs.

**Versions.** Every save adds a version number. The template list always shows the latest. Earlier versions are kept in the background; a screen to view and compare them arrives in Phase 2.

## Use case 3: Handle unmatched and duplicate records

DataForge never hides a record that did not tie up. Every join counts matched and unmatched rows on both sides, and every removed duplicate is listed. Your job is to decide whether each exception is a data problem to fix or a genuine business exception to follow up.

### Where to look

- **Processing Jobs › job › Steps**: for each join, *Left matched / unmatched* is about your master rows, *Right matched / unmatched* is about the sheet you joined in. Unmatched counts show in orange.
- **Summary sheet** in the output workbook: the same figures, ready to file with the month's working papers.
- **Exception sheets** in the output workbook. Names follow a pattern:

| Sheet name pattern | Meaning | Typical lending example |
| --- | --- | --- |
| Unmatched\_\<master>*vs*\<source> | Master rows with no partner in that source | Loans with no customer record, loans with no payment |
| Unmatched\_\<source> | Rows in that source that matched no master row | Payments against unknown loan numbers, customers with no loan |
| Duplicates\_\<source> | Every row belonging to a duplicate set in that source | The same payment UTR entered twice |
| DupKeys\_\<source> | Rows whose join key repeats when the relationship said it should not | Two customer records with the same Customer\_ID |
| Duplicates\_master | Duplicates found by the master-level check | Same loan appearing twice after an append |

### Unmatched records: is it the data or the matching?

Check the matching settings first. Most false mismatches come from formatting, not from missing data.

| Symptom in the exception sheet | Fix in Data Mapping, Step 2 |
| --- | --- |
| Same ID, different case or extra spaces ("cust-001 " vs "CUST-001") | Matching mode **Case-insensitive, trimmed** |
| Same ID with different punctuation or spacing ("CUST 001" vs "CUST-001") | Matching mode **Normalized** |
| Leading zeros lost in one file (12345 vs 0000012345) | Tick **ignore leading zeros** |
| The match needs two columns (branch and product, or loan and instalment number) | **+ composite key** |
| Join uses a column that only exists after an earlier join | Move the step down with the arrows so it runs later |

Re-run **Preview** after each change and watch the unmatched count fall. What remains after this is usually a genuine exception, such as a loan booked before the customer was created in the master, or a payment posted to a closed or mistyped account. Send that exception sheet to the owning team.

Two join types help when you want the exceptions themselves as the main output:

- **Anti** keeps only master rows with no match, for example a list of loans with no payment this month.
- **Inner** keeps only matched rows, for example a clean file of loans that have both a customer and a branch.

### Duplicates: choose what should happen

Turn on **Duplicates** inside a source's options (before joining) or **Master-level duplicates** in Step 3 (after joining). Then choose the key columns, or leave them empty so only fully identical rows count, and an action:

| Action | Result | When to use |
| --- | --- | --- |
| Remove duplicates, keep first | One copy stays, the first in file order | Exact repeat rows from a double export |
| Remove duplicates, keep last | One copy stays, the last in file order | The later row is the corrected one |
| Drop every duplicated record | No copy stays; all go to the exception sheet | You cannot trust any copy until someone checks |
| Keep all, add Is\_Duplicate flag | Every row stays, with a flag column | You want reviewers to decide row by row |

Whatever you pick, all affected rows are listed on a Duplicates sheet.

### Duplicate keys in a lookup file

If a lookup sheet has the same key twice, for example two customer rows with one Customer\_ID, a join would copy the master row once per match and inflate totals. Protect yourself in two ways:

- Set **Expected relationship** on each join. Lookups such as customers, branches and products are *many-to-one*. If the data breaks the rule, DataForge warns you, lists the repeated keys on a DupKeys sheet and states that rows were multiplied. Choose **stop on violation** instead of **warn** when a wrong total would be worse than no file.
- For sheets with many rows per key, such as payments or transactions, use **Aggregate** to roll them up to one row per key before joining.

### Tracing a row back to its source

Tick **Add source row-number columns (lineage)** in Step 3. Each master row then carries the original row number from each source sheet, so an auditor can open the source file and find the exact row.

## Monitoring runs and keeping an audit trail

A short routine keeps monthly consolidation under control:

1. **Before the run**, check the Dashboard's job status line shows nothing stuck in *running* or *failed*.
2. **After the run**, open the job and compare matched and unmatched counts with last month. Read any warning banners; they explain relationship breaches and multiplied rows.
3. **If a run fails**, read the red error and the Processing log. Common causes are a deleted source file or a file still being processed. Fix the cause, then click **Retry from checkpoint**. Work already completed is not repeated.
4. **File the evidence.** Download the workbook from the job or from Output Management. The Summary sheet records the run name, job id, sources and join results, which is usually enough for a maker-checker review.
5. **For audit questions**, Audit Logs shows when each file was uploaded, when the template changed and to which version, when the run happened and when the output was downloaded.

## Planned features (not built yet)

Everything above works today. The items below are on the roadmap in [ARCHITECTURE.md](https://github.com/Sud2226/novarq-dataforge/blob/main/docs/ARCHITECTURE.md) and are **not available** in the current build. Phase 2 is in progress now.

| Phase | What you will be able to do | Where it shows up |
| --- | --- | --- |
| 2 (in progress) | Define each master column's type, format, mandatory flag and allowed range; design the master by drag and drop; get mapping suggestions when a new file arrives; approve changed mappings before they apply; compare a new file version with the old one | Master Templates, Data Mapping |
| 3 | Build formulas such as SUMIFS, XLOOKUP, IF/IFS, DATEDIF and TEXT to create derived columns, and save formula templates | Formula Builder |
| 4 | Validate data against business rules (for example PAN, IFSC and GSTIN formats, mandatory fields, ranges) and reconcile two sources by key with exact, case-insensitive, normalized or tolerance-based comparison; data quality % on the Dashboard | Validation Rules, Reconciliation |
| 5 | Keep exceptions in a register, assign them to people, mark them resolved, and download 11 standard mismatch report types | Mismatch Reports |
| 6 | Pull data directly from databases, Gmail and Outlook attachments, SFTP, REST APIs, SAP, Salesforce, LOS/LMS and cloud storage; schedule runs; read tables from PDFs and Google Sheets | Data Sources, Integration Settings |
| 7 | Sign in with your company account, role-based access, separation between teams, encryption, retention rules and approval workflows | User Management |

Not yet scheduled in any phase: automatically re-pointing a saved template at the newest version of each source file. Today this is a manual step (Use case 2).

## Troubleshooting

| What you see | Likely cause | What to do |
| --- | --- | --- |
| A file stays on *failed* with a red message | The file is damaged, password-protected or in an unsupported format | Open it in Excel, save a clean copy as .xlsx and upload again |
| Column names look like "Column\_1" or the first data row is missing | The header row was detected wrongly | Data Explorer › Column profile › set the header row › Re-process sheet |
| Almost every row is unmatched on one join | The keys differ in format, or the wrong columns are paired | Check both key columns in Data Explorer, then change the matching mode or tick ignore leading zeros |
| The master has more rows than the base sheet | A lookup sheet has repeated keys, or a one-to-many sheet was joined without aggregating | Read the warning on the job, check the DupKeys sheet, add dedupe or aggregation, set the relationship to many-to-one |
| "Source is not connected" warning in Data Mapping | A source was added but has no join step | Click **Add a join step** in the warning, or remove the source |
| "Sheet no longer exists" on a template | The file it used was deleted | Upload the file again and re-add the source in the template |
| The Excel output has Master and Master\_2 sheets | The master is over 1,048,576 rows, Excel's limit per sheet | Nothing was lost. Use CSV or Parquet format if you prefer one file |
| A screen says "Not built yet" | The feature belongs to a later phase | See *Planned features* |
