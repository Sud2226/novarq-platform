# 10. Troubleshooting and FAQ

[← Guide index](README.md)

## 10.1 Escalation teams

| Team | Who it usually is | Handles |
|---|---|---|
| **L1: Business admin** | The organisation's Owner or Admin | Access, roles, deactivation, settings, which dataset or dashboard to use |
| **L2: Data owner / MIS** | The Editor responsible for the dataset | File content, quality, mapping, wrong numbers, restores |
| **L3: IT / platform** | The team that runs the server | Server down, slowness, storage, backups, environment settings, password resets by IT, defects |
| **Vendor / product team** | The maintainers of NOVARQ INSIGHT | Product defects (see the known issues below) and feature requests |

## 10.2 Troubleshooting table

### Sign-in and access

| Issue | Possible cause | Resolution | Escalation |
|---|---|---|---|
| "Incorrect email or password" | A typo, Caps Lock, or the wrong email | Retype carefully. Make sure you are using the email your Admin registered. | L1 |
| Forgot password | There is no self-service reset today | Ask L1. L1 escalates to L3 for a reset, or creates a temporary replacement account. | L1 → L3 |
| "This account is deactivated" | An Admin deactivated the account | Ask L1 to reactivate it in Administration → Users. | L1 |
| Suddenly returned to the Sign in page | The session expired (12 hours by default), the password was changed elsewhere, or the account was deactivated | Sign in again. If that fails, contact L1. | L1 |
| "Too many requests, slow down" | Too many requests from your network address within a minute (for example many users behind one office IP) | Wait 30 seconds. If it is frequent, L3 raises `NOVARQ_RATE_LIMIT_PER_MINUTE`. | L3 |
| Can't see **Upload data** / **Create Dashboard** / **Edit** | The role is Viewer | Ask L1 for the Editor role if your job requires it. | L1 |
| Can't delete a dashboard or dataset | Only Owner and Admin can delete | Ask L1. | L1 |
| Users tab says "You don't have permission to view members" | Viewer role | Expected behaviour. | – |
| No **Audit log** tab | Only Owner and Admin have `audit.view` | Ask L1 for an extract. | L1 |
| Settings fields are greyed out | No `org.manage` permission | Ask an Owner or Admin. | L1 |
| "Only an owner can add another owner" / "…change owner roles" | An Admin tried an Owner change | An Owner must do it. | L1 |
| "The organisation needs at least one owner" | Demoting the last Owner | Promote another user to Owner first. | L1 |

### Upload failures

| Issue | Possible cause | Resolution | Escalation |
|---|---|---|---|
| "Unsupported file type…" | PDF, Word, image or ZIP | Save as `.xlsx` or `.csv`. | L2 |
| "File has .xlsx extension but is not a valid Excel workbook" | Corrupt or renamed file | Open it in Excel and **Save As** `.xlsx`. | L2 |
| "File exceeds the 50 MB limit" | Large extract | Split it by month or region, or ask L3 to raise `NOVARQ_MAX_UPLOAD_MB`. | L2 / L3 |
| "The file is empty" / "No tabular data found in the file" | Blank sheet, or data in images or merged cells | Make sure there is one header row and data rows below it. | L2 |
| "Could not decode text file" | Unusual encoding | Save the CSV as UTF-8. | L2 |
| ⚠️ "Something went wrong on our side…" when uploading a **CSV** | Known issue 1: title lines above the header in a CSV | Delete the title lines, or save as `.xlsx`. | L2; report to the vendor |
| ⚠️ "Something went wrong on our side…" when clicking **Merge into…** / **Replace into…** | Known issue 2: a record present in both the file and the dataset has an empty cell | Fill the blanks (for example "Unknown" or 0) in the file and in the dataset (via export → fix → Replace), or use **Append**. | L2; report to the vendor |
| "A dataset named 'X' already exists…" | The name is taken | Choose another name, or use **Update a dataset**. | L2 |
| "Merge needs a primary key…" | No key selected | Select a key chip, or set the key in **Columns & types**. | L2 |
| "Primary key column(s) not in dataset" | The key column was renamed or not mapped | Map the file column to the dataset key column. | L2 |
| Upload stuck at "Analysing file…" | A very large or complex workbook, or the server is busy | Wait 1 to 2 minutes. Try a smaller file. If it persists, L3 checks the server logs. | L3 |

### Incorrect data

| Issue | Possible cause | Resolution | Escalation |
|---|---|---|---|
| Totals doubled after an update | **Append** was used for a file that repeats existing rows, without a key | **Restore** the previous version. Set a primary key, then re-upload with **Merge**. | L2 |
| Records disappeared | **Replace** was used with a partial file | **Restore** the previous version, then use **Merge**. | L2 |
| Dates are blank or wrong | Unrecognised or invalid date text (for example 31/02/2024), or mixed day-first and month-first | Check the **invalid** counts in the preview. Fix the source. Use one date format per column. | L2 |
| Amounts are treated as text | Mixed text in the column (for example "NA", "-") | Replace text placeholders with blanks. Check **Columns & types**. | L2 |
| A column has the wrong business type (for example a PIN code as numeric) | Automatic inference | Change **Business type** in Columns & types. | L2 |
| Overview KPI "Total Unit Price" looks meaningless | The Overview sums every currency column of the latest dataset | Use a curated dashboard for headline KPIs. | – |
| Quality badge shows 100% but there are issues listed | The badge rounds to whole numbers (for example 99.8% shows as 100%) | Read the issue list, not only the badge. | – |

### Dashboards and reports

| Issue | Possible cause | Resolution | Escalation |
|---|---|---|---|
| KPI says "Pick a date range to compare" | The comparison needs a closed date range | Choose a preset other than **All time**. | – |
| KPI shows a large negative % change | The current period is partial | Use **FY to date**, **Last month** or a like-for-like period. | – |
| A widget shows "Choose a dataset…" / "Dataset not found" | Not configured, or the dataset was deleted | An Editor fixes or removes the widget and saves. | L2 |
| "'sum' needs a numeric column" | The measure is on a text column | Use Count or Distinct count, or choose a numeric column. | L2 |
| "Invalid formula: …" | Calculated-field syntax | Use `[Column]` chips and the allowed functions; balance the brackets. | L2 |
| A widget is empty after clicking a chart | The cross-filter column does not exist in that widget's dataset | Remove the chip, or use **Reset filters**. | – |
| "Last 30 days" shows nothing | The data is older than 30 days and **relative to latest data** is unticked | Tick **relative to latest data**. | – |
| The Reports page PDF covers all dates, not this FY | Reports-page exports ignore preset ranges | Export from the dashboard's **Export** menu, or save the dashboard with a **Custom range**. | – |
| "Leave without saving?" keeps appearing | There are unsaved edits | **Save**, or **Discard changes**. | – |
| Changes made by a colleague are not visible | The page was loaded before their save | Reload the page. | – |
| The visual PDF is cut across pages | Tall pages are split into A4 slices | Use the **PDF report**, or arrange the widgets to be wider and less tall. | – |

### Integrations, automation and performance

| Issue | Possible cause | Resolution | Escalation |
|---|---|---|---|
| Can't configure Google Sheets, a database or an ERP | Not available yet (Phase 2 to 4) | Use scheduled exports and upload them. | – |
| No scheduled refresh or alerts | Not available yet | Use the manual routine in [7.5](07-automation-and-ai.md#75-working-without-automation-recommended-manual-equivalents). | – |
| A failed job on the Automation page | The import failed | Read the message, fix the file, upload again. | L2 |
| Slow dashboards | Very large datasets, many widgets, or a small server | Limit rows or categories; split pages; L3 sizes the server (CPU and RAM) and checks the database. | L3 |
| The application is unreachable | Server, container or proxy down | L3 checks `docker compose ps`, the logs, and `/api/health`. | L3 |

## Known issues in the current build

These were reproduced while writing this guide (Phase 1 build, commit `674952f`).

| # | Issue | Reproduce | Workaround | Status |
|---|---|---|---|---|
| 1 | Uploading a **CSV** whose first lines are a title (for example "Monthly collections extract…") before the header row fails with **"Something went wrong on our side. The error was logged."** | Upload a CSV with a title line above the header ([screenshot](images/14c-upload-csv-title-row-error.png)). | Remove the title lines, or save the file as `.xlsx`. Excel files with title rows are handled correctly. | Report to the product team |
| 2 | **Merge** or **Replace** fails with **"Something went wrong on our side…"** when a record that exists both in the dataset and in the file has an empty cell in any column. | Re-upload the bundled `sample_data/Customers.csv` as a **Merge** into *Customers*. Four customers have a blank Segment. | Fill the blanks before uploading, or use **Append** (Append is not affected). | Report to the product team |

## 10.3 Frequently asked questions

**General**

1. **Do I need to know SQL or formulas?** No. Dashboards are built by choosing columns from dropdowns. Calculated fields use simple spreadsheet-like formulas, and they are optional.
2. **Is my data shared with other companies on the same server?** No. Each organisation is fully isolated.
3. **Can I use it on my phone?** Yes. The layout adapts to mobile, and dashboards stack vertically. Building dashboards is easier on a laptop.
4. **Which browsers are supported?** Current Chrome, Edge, Firefox and Safari.

**Data**

5. **Does uploading a new file overwrite my old data?** Never. Every import is a new version, and you can restore any old version.
6. **What is a primary key, and do I need one?** It is a column that identifies each record uniquely (for example Invoice No). You need one for Merge, and it is strongly recommended for everything.
7. **Which mode should I use?** Merge for files with new and corrected records; Append for new-only logs; Replace for full snapshots. See the [decision guide](06-data-import-and-management.md#65-import-modes-and-how-records-are-matched).
8. **Can I edit a value directly in NOVARQ?** No. Correct the file and upload it with Merge ([6.9](06-data-import-and-management.md#69-bulk-updates)).
9. **Can I combine two files, like a VLOOKUP?** Not yet (joins are Phase 2). Combine them in Excel before uploading.
10. **Why are some of my values blank after the upload?** They could not be read as the column's type (counted as validation failures), or they were blank in the file.
11. **Can I rename a dataset?** Not from the screen today. Choose the name carefully when you create it.
12. **How long are old versions kept?** Indefinitely, until the dataset is deleted. The retention setting is not enforced yet.

**Dashboards and reports**

13. **Why does my colleague see different numbers?** Check the date range and any filter chips. Cross-filters are personal and not saved.
14. **Can I schedule a report to be emailed?** Not yet (Phase 3). Download from **Reports** and send it.
15. **What is the difference between the two PDFs?** The visual snapshot is a picture of the current page. The PDF report is a formatted document covering all pages, with tables.
16. **Why does "This financial year" start in April?** That is your organisation's setting (**Settings → Financial year starts in**).
17. **Can I restrict a branch manager to their branch's data?** Not technically yet (Phase 3). See [9.5](09-administration-and-configuration.md#95-departments-branches-and-locations).

**AI and automation**

18. **Does NOVARQ use AI on my data?** Not in the current build. Type detection and auto-dashboards are rule-based.
19. **Can NOVARQ read invoices from email or scanned PDFs?** No. This is not on the current roadmap.
20. **Will uploads run automatically every night?** Not yet. Scheduled sync from connectors is planned for Phase 2.
