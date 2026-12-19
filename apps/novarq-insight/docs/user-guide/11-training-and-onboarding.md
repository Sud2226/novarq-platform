# 11. Training and Onboarding Manual

[← Guide index](README.md)

A practical plan for rolling NOVARQ INSIGHT out to a new organisation. It works for a 10-person MSME in a week, and it scales to a multi-department enterprise over four to six weeks.

## 11.0 Implementation plan at a glance

| Week | Phase | Main activities | Owner |
|---|---|---|---|
| 0 | Prepare | Deploy; decide the financial year and currency; list users and roles; collect 2 to 3 real source files per department | IT, Owner |
| 1 | Pilot | Administrator training; first datasets and dashboards for one department | Admin, pilot Editor |
| 2 to 3 | Expand | Department-wise training; build department dashboards; agree upload modes and calendars | Department Editors |
| 4 | UAT | Execute the UAT scripts; fix data issues; sign off | Department heads |
| 5 | Go-live | Go-live checklist; announce; switch reporting to NOVARQ | Owner |
| 6+ | Support | Hypercare (2 weeks); then business as usual | Admin, L3 |

## 11.1 First-day onboarding

**Every user (45 minutes)**

| Step | Activity | Reference |
|---|---|---|
| 1 | Sign in with the temporary password | [3.1](03-screen-by-screen-manual.md#31-sign-in) |
| 2 | Change your password: **Settings → Change password** | [3.18](03-screen-by-screen-manual.md#318-settings) |
| 3 | Tour the sidebar. Know that Data Modelling, AI Insights, Automation and the Marketplace are mostly informational today | [3.0](03-screen-by-screen-manual.md#30-common-layout) |
| 4 | Read the Overview: freshness, quality, recent updates | [3.3](03-screen-by-screen-manual.md#33-overview) |
| 5 | Open your department's dashboard; change the date range; cross-filter; reset | [3.6](03-screen-by-screen-manual.md#36-dashboard-viewer) |
| 6 | Use **View underlying data** on one chart | [3.6](03-screen-by-screen-manual.md#36-dashboard-viewer) |
| 7 | Export a PDF report | [3.6](03-screen-by-screen-manual.md#36-dashboard-viewer) |
| 8 | Keep the [Quick Reference](12-quick-reference.md) handy | |

## 11.2 Administrator training (Owner and Admin, 2 hours)

| Module | Content | Hands-on |
|---|---|---|
| A1 Setup | Settings: name, FY month, currency; what time zone and retention do (and don't do) | Set FY = April, currency = INR |
| A2 Users | Add user; roles; Owner safeguards; deactivate and reactivate | Add an Editor and a Viewer; change a role; deactivate and reactivate |
| A3 Permissions | The permission matrix; mapping job titles to roles | Fill in the role mapping for your org chart ([4.3](04-role-based-manuals.md#43-mapping-your-job-titles-to-roles)) |
| A4 Monitoring | Overview health; Automation; Audit log | Find your own `user.login` and `user.created` events |
| A5 Governance | Segregation of duties, restore, deletion policy | Write your organisation's deletion and review policy |
| A6 Platform (IT) | Deployment, environment variables, backup and restore | Run a backup and a test restore ([9.10](09-administration-and-configuration.md#910-backup-and-recovery)) |

## 11.3 Department-wise training (Editors, 3 hours; Viewers, 1 hour)

| Department | Editor focus | Sample data | Viewer focus |
|---|---|---|---|
| Sales | Sales register Merge; channel and region dashboards; FY comparison | `sample_data/Sales.xlsx`, `Sales_update_Apr2025.xlsx` | Cross-filter by region; export PDF |
| Finance | Receivables and collections; calculated margin and efficiency; month-end close | `samples/Loan_Collections_*.xlsx/.csv` | KPIs vs previous period; Excel export |
| Operations | Append for transaction logs; Replace for stock snapshots | Your production or stock files | Last 7 days view |
| HR | Replace for the employee master; headcount by department; keep personal data out | Your headcount summary | Headcount trend |
| Credit / Collections (NBFC) | Collections merge; NPA lists; branch ranking | `samples/Loan_Collections_*` | Branch cross-filter |
| Audit | – (Viewer) | Any | Version history; Compare; Download versions |

## 11.4 Hands-on exercises

Run them in a **training organisation** (register a separate organisation, for example "Acme – Training"), or in the demo organisation, so that production data stays clean.

| # | Exercise | Steps | Expected result |
|---|---|---|---|
| E1 | First upload | Upload `samples/Loan_Collections_FY2024-25.xlsx`. Choose the *Collections* sheet. Select key `Loan ID`. **Create dataset** | 240 records (one duplicate removed), version 1, quality about 99.8% with 4 missing, 1 invalid and 1 duplicate row |
| E2 | Second sheet | Upload the same file again, choose the *Branch targets* sheet, **New dataset** "Branch targets" | A 5-row dataset |
| E3 | Merge an update | Upload `samples/Loan_Collections_update_Apr2025.csv` → **Merge** into the collections dataset | 15 new, 3 updated, 17 unchanged, 220 kept; rows 240 → 255 |
| E4 | Investigate | Version history → **Details** on v2; **Compare** v1 → v2 | Old → new values for 3 loans |
| E5 | Restore | Restore v1, then restore v2 again | v3 (= v1) and v4 (= v2) created; nothing deleted |
| E6 | Auto dashboard | Dataset → **Build dashboard** | Up to 10 widgets |
| E7 | Build from scratch | Follow [3.7 step-by-step](03-screen-by-screen-manual.md#37-dashboard-builder-edit-mode) | Collections dashboard with efficiency KPI and NPA list |
| E8 | FY analysis | On the *Sales performance* demo dashboard, set **Last financial year**; add a KPI comparing with **Same period last year** | KPI shows a % change |
| E9 | Cross-filter and drill | Click a donut slice; click a month on the trend; **Reset filters** | Chip appears; range changes; all reset |
| E10 | Export | Export → PDF report and Excel workbook; Reports → PDF | Three files |
| E11 | Error handling | Upload a PDF file; upload a CSV with a title line | Clear error; the known-issue error (see [10](10-troubleshooting-and-faq.md#known-issues-in-the-current-build)) |
| E12 | Admin | Add a Viewer; sign in as them; confirm there are no upload or edit buttons; deactivate them | Viewer restrictions confirmed; sign-in blocked after deactivation |

## 11.5 Sample business datasets

| File | Location | Rows | Use |
|---|---|---|---|
| `Sales.xlsx` | `sample_data/` | 3,556 orders, FY2023-24 and FY2024-25 | Sales dashboards, FY analysis |
| `Sales_update_Apr2025.xlsx` | `sample_data/` | New April orders, 25 corrections, 60 unchanged, 5 duplicates | Merge practice |
| `Customers.csv` | `sample_data/` | 120 customers, ₹ amounts, dd/mm/yyyy dates, a few blanks | Type detection; ⚠️ merge known issue |
| `Products.xlsx` | `sample_data/` | 9 products | Small master data |
| `Loan_Collections_FY2024-25.xlsx` | `docs/user-guide/samples/` | 241 rows (with 1 duplicate), title row, 2 sheets, data-quality issues | Header detection, quality, keys |
| `Loan_Collections_update_Apr2025.csv` | `docs/user-guide/samples/` | 35 rows: 20 existing loans (3 changed), 15 new | Merge practice |

## 11.6 Practical assignments (to be completed after training)

1. **Editors:** load one real departmental file with a primary key; build a two-page dashboard (Summary and Detail) with at least one calculated field and one widget filter; present it to your head of department.
2. **Viewers:** prepare next week's review using only NOVARQ: one PDF and one "View underlying data" check.
3. **Admins:** document your role mapping, upload calendar (who uploads what, when, in which mode) and review policy.

## 11.7 User acceptance testing (UAT)

| ID | Test | Role | Steps | Expected result | Pass/Fail |
|---|---|---|---|---|---|
| UAT-01 | Sign in / sign out | All | Sign in, then use the user menu → Sign out | Overview opens; returns to Sign in | |
| UAT-02 | Wrong password | All | Wrong password | "Incorrect email or password" | |
| UAT-03 | Add user | Admin | Add an Editor | User listed as Active | |
| UAT-04 | Role restriction | Viewer | Look for upload, edit or delete | Not visible | |
| UAT-05 | Deactivate | Admin | Deactivate the test user; they try to sign in | "This account is deactivated" | |
| UAT-06 | Settings | Admin | FY month = April; save | FY presets show 01 Apr – 31 Mar | |
| UAT-07 | Upload new | Editor | Upload a real file with a key | Correct types; quality shown; v1 | |
| UAT-08 | Merge | Editor | Upload the next period's file (no blanks in matched records) | Counts match the source system's control totals | |
| UAT-09 | Append duplicates | Editor | Append the same file twice | Second run: all rows "Duplicates detected" | |
| UAT-10 | Restore | Editor | Restore the previous version | New version; dashboards revert | |
| UAT-11 | Dashboard build | Editor | Build and save a dashboard | Visible to Viewers after they reload | |
| UAT-12 | KPI vs source | Dept head | Compare KPI totals with the source report | Match within rounding | |
| UAT-13 | Filters | Viewer | Date preset, cross-filter, drill-down, reset | Behaves as documented | |
| UAT-14 | Exports | Viewer | Visual PDF, PDF report, Excel, dataset CSV | Files open; filters printed | |
| UAT-15 | Audit | Admin | Find the UAT-07 upload and the UAT-14 exports in the Audit log | Entries present | |
| UAT-16 | Mobile | Viewer | Open a dashboard on a phone | Readable, stacked layout | |
| UAT-17 | Backup / restore | IT | Back up, then restore to a test server | Data and versions intact | |

Sign-off: each department head signs their rows; the Owner signs overall.

## 11.8 Go-live checklist

* [ ] Production deployed behind HTTPS; `NOVARQ_SEED_DEMO=false`; strong secret key and database password.
* [ ] Backups scheduled (database and storage) and a test restore done.
* [ ] Organisation settings final (name, FY month, currency).
* [ ] At least 2 Owners; all users created with the correct roles; no shared accounts.
* [ ] Every production dataset has a primary key and an agreed mode and upload calendar.
* [ ] Known issues communicated to Editors (CSV title rows; blanks in merged records).
* [ ] Department dashboards reviewed and saved with sensible default date ranges.
* [ ] UAT signed off.
* [ ] Support contacts (L1, L2, L3) published to users.
* [ ] The old manual report is retired, or run in parallel for one cycle only.

## 11.9 Post-go-live support

| Period | Support model |
|---|---|
| Weeks 1 to 2 (hypercare) | A daily 15-minute stand-up with Editors; Admin checks Overview and Automation twice a day; issues logged with screenshots |
| Weeks 3 to 6 | Weekly review of the Audit log, quality scores and user adoption (Last sign-in) |
| Business as usual | The monthly administrator routine ([9.12](09-administration-and-configuration.md#912-administrator-routine)); quarterly access review; refresher training for new joiners using this manual |

## 11.10 Training completion criteria

| Role | Criteria |
|---|---|
| Viewer | Completed first-day onboarding; completed E8 to E10; can explain the difference between a cross-filter and a date range |
| Editor | All Viewer criteria, plus E1 to E7 and E11; delivered assignment 1; uploads without help for one full cycle |
| Admin | All Editor criteria, plus A1 to A5 and E12; documented the role mapping and review policy |
| IT | A6 completed; backup and restore tested; deployment runbook written |
