# 2. Business Use Case Catalogue

[← Guide index](README.md)

Each use case below can be carried out **with features available today** unless it is marked otherwise. Every use case uses the same 13-point structure. The screens referred to are documented in the [Screen-by-Screen Manual](03-screen-by-screen-manual.md).

## Use cases by module

| ID | Use case | Module(s) | Industry example | Status |
|---|---|---|---|---|
| UC-01 | Set up the organisation and invite the team | Auth, Administration, Settings | General MSME | ✅ |
| UC-02 | Turn a monthly sales register into a live dashboard | Upload, Dashboards | Retail and distribution | ✅ |
| UC-03 | Merge monthly corrections without losing history | Upload, Data Workspace | Retail and distribution | ✅ |
| UC-04 | Branch collections and NPA monitoring | Upload, Builder, Reports | NBFC and lending | ✅ |
| UC-05 | Loan-book audit trail: what changed between two month-ends | Data Workspace (versions) | Banking and financial services | ✅ |
| UC-06 | Recover from a wrong upload | Data Workspace (restore) | Manufacturing | ✅ |
| UC-07 | Data-quality gate for a supplier or partner file | Upload, Data quality | Logistics and supply chain | ✅ |
| UC-08 | Department dashboards for management review | Dashboards, Reports | Mid-size enterprise (all departments) | ✅ |
| UC-09 | Financial-year comparison for the board pack | Dashboards (FY analytics), Export | Professional services | ✅ |
| UC-10 | Claims and revenue-cycle tracking | Upload, Dashboards | Healthcare administration | ✅ |
| UC-11 | Bookings and collections pipeline | Upload (Replace), Dashboards | Real estate | ✅ |
| UC-12 | Utilisation and billing by project | Upload (Append), Calculated fields | IT and software services | ✅ |
| UC-13 | Controlled read-only access for auditors | Administration | Banking / any regulated entity | ✅ |
| UC-14 | Automated daily refresh from a core system | Connectors, scheduling | Banking / NBFC | 🔵 Phase 2 |
| UC-15 | Ask questions in plain language | AI Insights | Any | 🔵 Phase 3 |
| UC-16 | Email-to-data extraction, OCR, RPA | – | Any | 🔵 Not on the roadmap |

---

### UC-01 Set up the organisation and invite the team

| # | Item | Detail |
|---|---|---|
| 1 | Business scenario | A 25-person trading company starts using NOVARQ INSIGHT. |
| 2 | Business problem | Reports live in personal Excel files; there is no shared view and no access control. |
| 3 | Business objective | A shared, access-controlled analytics workspace within one day. |
| 4 | Stakeholders | Proprietor, accounts head, sales coordinator, IT vendor |
| 5 | Roles responsible | Owner (setup), Admin (users) |
| 6 | Prerequisites | Application deployed (see [Administration](09-administration-and-configuration.md)); list of staff with work emails |
| 7 | Input data | Organisation name; financial-year start; currency; staff names, emails and roles |
| 8 | Steps | 1. **Create an organisation** ([3.2](03-screen-by-screen-manual.md#32-create-your-organisation)). 2. **Settings**: confirm the financial year starts in April and the currency is INR; **Save organisation settings**. 3. **Administration → Add user** for each person with the least-privilege role. 4. Share temporary passwords securely. 5. Each user signs in and changes their password in **Settings**. |
| 9 | System behaviour | Creates the organisation with four roles and a default workspace. Each user is linked to a role. Audit entries are written (`org.created`, `org.updated`, `user.created`). |
| 10 | Output | Users listed in **Administration → Users** as Active, with Last sign-in populated after they sign in. |
| 11 | Benefits | Controlled access from day one; an audit trail of every action. |
| 12 | Exceptions | Email already used → a different email is needed. An Admin cannot create an Owner → the Owner does it. |
| 13 | Success criteria / KPIs | 100% of intended users active within 2 days; at least 2 Owners; no shared accounts. |

### UC-02 Turn a monthly sales register into a live dashboard

| # | Item | Detail |
|---|---|---|
| 1 | Scenario | A consumer-electronics distributor exports its sales register (`Sales.xlsx`, 3,556 orders over FY2023-24 and FY2024-25) from its billing software. |
| 2 | Problem | The MIS executive spends two days a month building pivot charts by hand. |
| 3 | Objective | A self-updating sales dashboard by region, channel and category. |
| 4 | Stakeholders | Sales Head, regional managers, CFO |
| 5 | Roles | Editor (MIS executive) builds; Viewers (managers) consume |
| 6 | Prerequisites | An Editor account; the file has a header row and an order ID column |
| 7 | Input | `Sales.xlsx`: Order ID, Order Date, Customer ID, Branch, Region, Product ID, Product, Category, Channel, Quantity, Unit Price, Discount, Revenue, Cost, Status |
| 8 | Steps | 1. **Upload data** → drop the file. 2. Check the detected types and quality (100%). 3. **New dataset**, name `Sales`, key `Order ID` → **Create dataset**. 4. In the summary, **Auto-build a dashboard**. 5. **Edit** → rename it "Sales performance", Department **Sales** → **Save**. |
| 9 | System behaviour | Detects the header and types (Order Date as date; Revenue and Cost as currency), creates v1, and generates 10 widgets. |
| 10 | Output | A dashboard with KPIs, a monthly trend, category share, channel ranking, a quarter-by-category chart, a heatmap and a records table. |
| 11 | Benefits | Reporting time goes from days to minutes; one version of the truth. |
| 12 | Exceptions | Dates in text with mixed formats → check the invalid count. A CSV with a title line → use Excel or remove the line. |
| 13 | KPIs | Dashboard published by day 1; monthly report preparation under 30 minutes. |

### UC-03 Merge monthly corrections without losing history

| # | Item | Detail |
|---|---|---|
| 1 | Scenario | The April file (`Sales_update_Apr2025.xlsx`) contains new April orders, 25 corrected orders, 60 repeated orders and 5 duplicate lines. |
| 2 | Problem | Copy-pasting into the master file causes double counting and loses the old values. |
| 3 | Objective | Apply new and corrected orders exactly once, and keep the history. |
| 4 | Stakeholders | MIS, Finance controller |
| 5 | Roles | Editor uploads; Admin or Finance controller reviews |
| 6 | Prerequisites | The *Sales* dataset has primary key `Order ID` |
| 7 | Input | The monthly update file with the same columns |
| 8 | Steps | 1. Data Workspace → *Sales* → **Upload new version**. 2. Drop the file. **Update a dataset** and **Merge (upsert)** are pre-selected. 3. Check the column mapping. 4. **Merge into Sales**. 5. Review the summary. |
| 9 | System behaviour | Matches on Order ID; removes duplicates inside the file; adds new orders; updates changed orders; keeps orders that are not in the file; writes v2. |
| 10 | Output | Summary: **131 new · 25 updated · 60 unchanged · 5 duplicates · 3,471 not in this file (kept)**; rows 3,556 → 3,687. |
| 11 | Benefits | No double counting; every correction is visible with its old → new values. |
| 12 | Exceptions | No key → Merge is disabled (set the key in Columns & types). A matched record with an empty cell → known issue; fill the blanks. |
| 13 | KPIs | 0 duplicate orders after the merge; the reviewer signs off on the change summary within 1 day. |

### UC-04 Branch collections and NPA monitoring

| # | Item | Detail |
|---|---|---|
| 1 | Scenario | A western-India NBFC with branches in Pune, Nashik, Nagpur, Aurangabad and Kolhapur. Two-wheeler, gold, personal and MSME loans. |
| 2 | Problem | Branch collection reports arrive late and inconsistently; NPAs are discovered at month-end. |
| 3 | Objective | Daily visibility of demand, collection, efficiency and overdue or NPA accounts by branch. |
| 4 | Stakeholders | Collections Head, Branch Managers, Credit Risk, CEO |
| 5 | Roles | Editor (collections MIS); Viewers (branch managers, CEO) |
| 6 | Prerequisites | A collections extract with Loan ID, Branch, EMI, Collected, DPD and Status |
| 7 | Input | `samples/Loan_Collections_FY2024-25.xlsx`, then daily or monthly updates such as `Loan_Collections_update_Apr2025.csv` |
| 8 | Steps | 1. Upload and create the dataset with key `Loan ID` ([3.11](03-screen-by-screen-manual.md#311-upload-wizard)). 2. Build the dashboard described in [3.7 step-by-step](03-screen-by-screen-manual.md#37-dashboard-builder-edit-mode). 3. Upload each new extract with **Merge**. 4. Branch managers open the dashboard daily and cross-filter their branch. |
| 9 | System behaviour | Flags 2 missing branches, 1 invalid date and 1 duplicate row on the first upload. On merge it reports, for example, *15 new, 3 updated* with the DPD and Status changes. |
| 10 | Output | Collection efficiency KPI, branch ranking, NPA account list, PDF for the weekly review. |
| 11 | Benefits | Earlier intervention on slipping accounts; one consistent definition of efficiency. |
| 12 | Exceptions | Blank branch values appear as an empty category → fix them in the source. Branch managers see every branch (no row-level security until Phase 3). |
| 13 | KPIs | Collection efficiency ≥ 95%; NPA count trend; dashboard viewed daily by every branch manager. |

### UC-05 Loan-book audit trail

| # | Item | Detail |
|---|---|---|
| 1 | Scenario | Internal audit at a cooperative bank asks what changed in the loan book between February and March. |
| 2 | Problem | Month-end files overwrite each other, so differences cannot be explained. |
| 3 | Objective | A record-level explanation of the differences between two month-ends. |
| 4 | Stakeholders | Internal auditor, MIS, CFO |
| 5 | Roles | Viewer (auditor); Editor (MIS) |
| 6 | Prerequisites | Each month-end was imported as a version with key `Account No` |
| 7 | Input | Existing versions |
| 8 | Steps | 1. Dataset → **Version history**. 2. **Compare snapshots** Feb version → Mar version → **Compare**. 3. **Details** on the March version for sample old → new values. 4. **Download** both versions as Excel for working papers. |
| 9 | System behaviour | Matches by key; counts added, changed and removed records and new columns. |
| 10 | Output | Comparison numbers and two Excel extracts. |
| 11 | Benefits | Audit evidence without asking IT for back-ups. |
| 12 | Exceptions | Versions created without a key are matched by whole row, so changed records appear as one removed plus one added. Set a key first. |
| 13 | KPIs | Audit queries answered within 1 day. |

### UC-06 Recover from a wrong upload

| # | Item | Detail |
|---|---|---|
| 1 | Scenario | A production planner at an auto-components plant uploads last week's file with **Replace** by mistake. |
| 2 | Problem | Dashboards now show the wrong week. |
| 3 | Objective | Return to the correct data in minutes. |
| 4 | Stakeholders | Plant head, planner |
| 5 | Roles | Editor |
| 6 | Prerequisites | None. Every import creates a version. |
| 7 | Input | – |
| 8 | Steps | 1. Dataset → **Version history**. 2. Find the last good version. 3. **Restore** → confirm. |
| 9 | System behaviour | Copies that snapshot into a new version (for example v8 restored from v6). Nothing is deleted. |
| 10 | Output | Dashboards show the correct data at once. The timeline shows "Restored v6". |
| 11 | Benefits | No IT ticket and no data loss. |
| 12 | Exceptions | "That version is already current" → choose an older version. |
| 13 | KPIs | Recovery time under 5 minutes. |

### UC-07 Data-quality gate for a partner file

| # | Item | Detail |
|---|---|---|
| 1 | Scenario | A 3PL receives weekly delivery files from 6 transport vendors. |
| 2 | Problem | Missing PODs, bad dates and duplicate dockets distort on-time-delivery KPIs. |
| 3 | Objective | Measure each vendor file's quality before it is used. |
| 4 | Stakeholders | Logistics manager, vendor managers |
| 5 | Roles | Editor |
| 6 | Prerequisites | Docket No as the key |
| 7 | Input | Vendor CSV or Excel |
| 8 | Steps | 1. **Upload data**. 2. Read the quality badge and issue lines **before** committing. 3. If the score is below 90% or there are duplicate keys, close the wizard and send the issues to the vendor. 4. Otherwise **Merge**. |
| 9 | System behaviour | Quality is calculated at analysis time. Nothing is stored until you commit. |
| 10 | Output | A clean dataset; a vendor feedback list. |
| 11 | Benefits | KPIs you can trust; objective vendor scoring. |
| 12 | Exceptions | Invalid values are stored as empty if you commit anyway. |
| 13 | KPIs | Vendor file quality ≥ 95%; on-time-delivery KPI disputes reduced. |

### UC-08 Department dashboards for management review

| # | Item | Detail |
|---|---|---|
| 1 | Scenario | A mid-size manufacturer holds a monthly MIS review with Sales, Finance, Operations, HR and Procurement. |
| 2 | Problem | Each department brings slides in a different format. |
| 3 | Objective | One dashboard per department, in one tool, in one standard format. |
| 4 | Stakeholders | MD, department heads |
| 5 | Roles | Editors per department; MD as Owner or Viewer |
| 6 | Prerequisites | Each department's data file uploaded |
| 7 | Input | Sales register, AP/AR ageing, production log, headcount summary, PO register |
| 8 | Steps | 1. Each Editor creates a dashboard with **Department** set. 2. Pages: Summary and Detail. 3. On review day, open **Dashboards** and filter **All departments → *Dept***. 4. **Reports → PDF** for the pack (use a custom date range or export from the dashboard). |
| 9 | System behaviour | Department label filters the list; exports include the department in the header. |
| 10 | Output | A consistent monthly pack. |
| 11 | Benefits | Shorter meetings; comparable KPIs. |
| 12 | Exceptions | Departments are labels only, so anyone with access can open any department's dashboard. |
| 13 | KPIs | Pack ready by working day 3; 100% of departments on NOVARQ. |

### UC-09 Financial-year comparison for the board pack

| # | Item | Detail |
|---|---|---|
| 1 | Scenario | A chartered-accountancy and consulting firm prepares its annual board pack (FY April–March). |
| 2 | Problem | Calendar-year tools split the financial year awkwardly. |
| 3 | Objective | FY2024-25 versus FY2023-24 by service line and quarter. |
| 4 | Stakeholders | Managing partner, partners |
| 5 | Roles | Editor builds; Owner reviews |
| 6 | Prerequisites | Financial year starts in **April** (Settings) |
| 7 | Input | Billing register with Invoice Date, Service Line, Fee |
| 8 | Steps | 1. Column chart: dimension Invoice Date, grain **Financial year**; measure Sum of Fee. 2. Stacked column: Invoice Date (**Financial quarter**) × Service Line. 3. KPI: Sum of Fee, **Compare with: Same period last year**. 4. Date range **Last financial year** → **Export → PDF report**. |
| 9 | System behaviour | Groups into `FY2023-24` and `FY2024-25`, and `FY2024-25 Q1`–`Q4`. |
| 10 | Output | A board-ready PDF with year-on-year change. |
| 11 | Benefits | Correct FY boundaries without helper columns. |
| 12 | Exceptions | A KPI shows "Pick a date range to compare" on All time → choose a closed range. |
| 13 | KPIs | Board pack preparation time halved. |

### UC-10 Claims and revenue-cycle tracking

| # | Item | Detail |
|---|---|---|
| 1 | Scenario | A 200-bed hospital tracks insurance (TPA) claims. |
| 2 | Problem | Unclear pending-claim value by payer and age. |
| 3 | Objective | A view of claims submitted, settled, pending and rejected by payer. |
| 4 | Stakeholders | Revenue-cycle manager, CFO |
| 5 | Roles | Editor (billing executive); Viewer (CFO) |
| 6 | Prerequisites | A claims register with Claim No as the key |
| 7 | Input | Claim No, Patient ID, Payer, Submitted On, Claim Amount, Settled Amount, Status |
| 8 | Steps | Upload with key Claim No → auto-build → add a Pivot (Payer × Status, Sum of Claim Amount) → weekly **Merge** of the updated register. |
| 9 | System behaviour | Merge updates status changes (Submitted → Settled) and shows them in the change summary. |
| 10 | Output | Pending-by-payer pivot; settlement trend. |
| 11 | Benefits | Faster follow-up; lower working capital. |
| 12 | Exceptions | Patient names are personal data. Upload only the columns you need, because there is no column-level security yet. |
| 13 | KPIs | Days-to-settle; rejection rate. |

### UC-11 Bookings and collections pipeline

| # | Item | Detail |
|---|---|---|
| 1 | Scenario | A residential developer tracks unit bookings across three projects. |
| 2 | Problem | The CRM export is a full snapshot every week; old statuses are lost. |
| 3 | Objective | The current pipeline, plus history of how it changed. |
| 4 | Stakeholders | Sales Head, CFO |
| 5 | Roles | Editor |
| 6 | Prerequisites | Unit No as the key |
| 7 | Input | Weekly snapshot: Unit No, Project, Status, Agreement Value, Received |
| 8 | Steps | Upload weekly with **Replace**; Funnel by Status; KPI Sum of Agreement Value minus Received (calculated field); Compare snapshots week on week. |
| 9 | System behaviour | Replace reports removed units (cancellations) and updated ones. |
| 10 | Output | Pipeline funnel; outstanding receivable KPI. |
| 11 | Benefits | Cancellations are visible every week. |
| 12 | Exceptions | Units with blank fields and a status change → known merge/replace issue. Fill the blanks. |
| 13 | KPIs | Booking-to-agreement conversion; outstanding receivable trend. |

### UC-12 Utilisation and billing by project

| # | Item | Detail |
|---|---|---|
| 1 | Scenario | A 300-engineer IT services firm tracks timesheets. |
| 2 | Problem | Utilisation is calculated differently by each delivery manager. |
| 3 | Objective | Standard utilisation and billable-hours views. |
| 4 | Stakeholders | Delivery heads, Finance |
| 5 | Roles | Editor |
| 6 | Prerequisites | A timesheet export with Entry ID |
| 7 | Input | Entry ID, Employee ID, Project, Date, Hours, Billable (Yes/No) |
| 8 | Steps | **Append** weekly; calculated field `Utilisation = SUM([Billable Hours]) / NULLIF(SUM([Hours]), 0)` (prepare a Billable Hours column in the file); heatmap Project × Week. |
| 9 | System behaviour | Append skips entries already loaded. |
| 10 | Output | Utilisation KPI; project heatmap. |
| 11 | Benefits | One definition across delivery units. |
| 12 | Exceptions | Conditional sums (IF) are not supported in formulas, so prepare helper columns in the file. |
| 13 | KPIs | Utilisation ≥ 80%. |

### UC-13 Controlled read-only access for auditors

| # | Item | Detail |
|---|---|---|
| 1 | Scenario | Statutory auditors need access for two weeks. |
| 2 | Problem | Sharing files by email loses control and version clarity. |
| 3 | Objective | Time-bound, read-only, logged access. |
| 4 | Stakeholders | CFO, auditors |
| 5 | Roles | Admin creates; the auditor is a Viewer |
| 6 | Prerequisites | Auditor's email |
| 7 | Input | – |
| 8 | Steps | 1. **Add user** with role Viewer. 2. The auditor views and exports any version. 3. At the end, click **Active** to deactivate. 4. Review the Audit log for `dataset.exported` events. |
| 9 | System behaviour | The Viewer cannot upload, edit or delete. Deactivation ends their sessions immediately. |
| 10 | Output | An audit evidence trail of what was exported. |
| 11 | Benefits | No email attachments; controlled access. |
| 12 | Exceptions | Viewers cannot see the Audit log itself. |
| 13 | KPIs | Access revoked the same day the audit closes. |

### UC-14 to UC-16 (not available yet)

| Use case | Status | What to do today |
|---|---|---|
| UC-14 Automated daily refresh from a core banking or ERP system | 🔵 Phase 2 (databases, REST, scheduled sync) and Phase 4 (ERP) | Schedule an export from the source system and have an Editor upload it daily. |
| UC-15 Ask "Compare sales FY2023-24 vs FY2024-25" in plain language | 🔵 Phase 3 | Use the FY grain and the Same-period-last-year KPI comparison (UC-09). |
| UC-16 Email receipt → OCR extraction → processing; RPA | 🔵 Not on the roadmap | Use dedicated tools upstream, and upload their Excel output to NOVARQ. |
