# 1. Executive Overview and Product Introduction

[← Guide index](README.md)

## 1.1 What NOVARQ INSIGHT is

NOVARQ INSIGHT is a web-based business intelligence (BI) platform. It turns the spreadsheets an organisation already produces into **versioned datasets** and **interactive dashboards**, with no coding needed.

Its tagline describes the three steps: **Connect Data. Discover Intelligence. Drive Decisions.**

![Overview screen](images/03-overview.png)

In plain business terms, NOVARQ INSIGHT lets you:

1. **Upload** Excel or CSV files: sales registers, loan books, stock reports, payroll summaries and so on.
2. **Check** the data automatically. It detects the header row and the column types, and flags missing values, invalid values and duplicates.
3. **Update** the data every week or month without losing history. Each upload becomes a new **version**, and the system tells you exactly which records were added, changed or removed.
4. **Build dashboards** with drag and drop, or generate a starter dashboard in one click.
5. **Analyse** by financial year (April–March by default), drill into a period, filter the whole dashboard with one click, and see the records behind any number.
6. **Share** results as PDF reports or Excel workbooks.
7. **Control access** with four roles (Owner, Admin, Editor, Viewer) and a full audit trail.

## 1.2 Who it is for

| Audience | What they get |
|---|---|
| **MSMEs and startups** | A low-cost way to replace manual Excel reporting with live dashboards. It runs as one container plus a database. |
| **Mid-sized and large enterprises** | Department dashboards (Sales, Finance, Operations, HR and others), version history for every dataset, role-based access and an audit log. |
| **Business owners and management** | One screen with headline KPIs, trends and data freshness, plus month-on-month and year-on-year comparison. |
| **Operations, sales, finance and HR teams** | Self-service: upload your own files, build your own views, export for meetings. |
| **IT administrators** | One Docker image, PostgreSQL, environment-variable configuration, JWT sign-in, encrypted connector secrets and rate limiting. |
| **First-time users** | A guided upload wizard that explains every choice in plain language, and an auto-generated dashboard to start from. |

## 1.3 What is available today, partial, and planned

### Modules at a glance

| Sidebar menu | Status | What it does today |
|---|---|---|
| **Overview** | ✅ Available | Home page: data-source, dataset and dashboard counts, average data quality, last sync, processing status, headline KPIs, revenue trend, recent data updates. |
| **Dashboards** | ✅ Available | List, create, auto-generate, duplicate and delete dashboards. A full drag-and-drop builder with 19 component types. |
| **Reports** | ✅ Available | One-click PDF report or Excel workbook for any dashboard. 🔵 Scheduled email delivery is planned (Phase 3). |
| **Data Sources** | ✅ Available (files only) | Lists every uploaded file and its freshness. Database, API and ERP sources are 🔵 planned. |
| **Data Workspace** | ✅ Available | Browse datasets, view rows of any version, change column types, set primary keys, check data quality, compare and restore versions, export. |
| **Data Modelling** | 🟡 Partial | Calculated fields work (inside the dashboard builder). This page lists datasets and their keys. The visual join and relationship builder is 🔵 planned (Phase 2). |
| **AI Insights** | 🔵 Planned | Information page only. The natural-language copilot is planned for Phase 3. |
| **Automation** | 🟡 Partial | Shows a synchronisation log entry for every upload. Scheduled refresh, retries and failure alerts are 🔵 planned (Phase 2). |
| **Integration Marketplace** | 🟡 Partial | A catalogue of 26 connectors. Only **Excel / CSV upload** is available. The other 25 show the phase they are planned for. |
| **Administration** | ✅ Available | Add users, change roles, activate or deactivate users, view the permission matrix and the audit log. |
| **Settings** | ✅ Available | Organisation name, financial-year start month, currency, and password change. 🟡 The time zone and data-retention fields are saved but not yet used by the application. |

### Capabilities requested in common BI and automation RFPs

Many organisations will evaluate NOVARQ INSIGHT against a wider wish list. This table answers those questions honestly.

| Capability | Status | Notes |
|---|---|---|
| Excel / CSV upload, several files at once | ✅ | `.xlsx`, `.xls`, `.xlsm`, `.csv`, `.tsv`; up to 50 MB per file by default. |
| Data validation and quality score | ✅ | Completeness, validity, uniqueness, duplicate keys and empty keys. |
| Duplicate detection | ✅ | Duplicate rows inside a file and duplicate primary keys. On append, rows that already exist are skipped. |
| Column mapping on update | ✅ | Map file columns to dataset columns, add new columns, or ignore columns. |
| Append / Merge (upsert) / Replace | ✅ | Every import writes a new immutable version. |
| Version comparison and restore | ✅ | Compare any two versions; restoring an old version creates a new version. |
| Drag-and-drop dashboards | ✅ | 19 components, multiple pages, undo and redo, preview, responsive layout. |
| Financial-year analytics | ✅ | Financial quarter and financial year grouping; date presets such as "This financial year" and "FY to date". |
| Drill-down, cross-filter, drill-through | ✅ | Click a time bucket to drill down, click a category to filter the dashboard, and use "View underlying data" to see records. |
| PDF and Excel export | ✅ | Visual PDF snapshot, server-rendered PDF report, Excel workbook; datasets as CSV or Excel. |
| Role-based access control | ✅ | Four fixed roles. 🔵 Custom roles, and dataset-, row- and column-level security, are planned (Phase 3). |
| Audit log | ✅ | Sign-ins, uploads, dataset changes, dashboard saves, exports and user changes. |
| Multi-tenant data isolation | ✅ | Each organisation sees only its own data. |
| Database / Google Sheets / REST connectors | 🔵 Phase 2 | |
| Scheduled refresh, retries, failure notifications | 🔵 Phase 2 | |
| Joins and relationships between datasets | 🔵 Phase 2 | |
| AI copilot (questions in plain language) | 🔵 Phase 3 | |
| Forecasting and anomaly detection | 🔵 Phase 3 | |
| Scheduled email reports, PowerPoint export | 🔵 Phase 3 | |
| ERP / CRM connectors (SAP, Tally, Dynamics, Salesforce, Zoho…) | 🔵 Phase 4 | |
| Embedded analytics, white-label | 🔵 Phase 4 | |
| Departments and branches as organisation records | 🔵 Not on the roadmap yet | Today "department" is a label on a dashboard. Branch, region and similar are simply columns in your data. |
| Approval workflows (maker-checker) | 🔵 Not on the roadmap yet | No approval stage exists. Segregation of duties is achieved through roles; see [Role-Based Manuals](04-role-based-manuals.md#46-segregation-of-duties). |
| Email ingestion, OCR, document extraction | 🔵 Not on the roadmap yet | "PDF tables" extraction is listed in the marketplace for Phase 3. |
| RPA (robotic process automation) | 🔵 Not on the roadmap yet | |
| Payroll processing, invoicing, payments | ⛔ Out of scope | NOVARQ INSIGHT analyses data from those systems. It does not run those transactions. |
| Notifications and alerts | 🔵 Planned | There are no email or in-app alerts today. On-screen messages ("toasts") confirm actions. |

## 1.4 How the product works (a non-technical view)

```mermaid
flowchart LR
    A[Excel / CSV files] -->|Upload wizard| B[Analysis<br/>headers, types, quality]
    B -->|Create / Append / Merge / Replace| C[(Versioned dataset<br/>v1, v2, v3 …)]
    C --> D[Dashboards<br/>KPIs, charts, tables]
    D --> E[Filters, drill-down,<br/>underlying data]
    D --> F[PDF / Excel exports]
    C --> G[Dataset exports<br/>CSV / Excel, any version]
    H[Administration<br/>users, roles, audit] -.controls.-> C
    H -.controls.-> D
```

* Each upload is stored as a **snapshot** that is never overwritten. That is why you can always go back to last month's numbers.
* Dashboards always read the **current version** of each dataset. When you upload new data, every dashboard that uses it shows the new numbers immediately.
* The query engine accepts only structured, validated requests (never free-form database queries), so dashboards cannot change or damage data.

## 1.5 Technology summary (for IT)

| Layer | Technology |
|---|---|
| Web application | React, TypeScript, Tailwind CSS (single-page app) |
| API | FastAPI (Python), OpenAPI documentation at `/docs` |
| Metadata database | PostgreSQL in production, SQLite for local development |
| Analytical storage | One immutable Parquet file per dataset version |
| Query engine | DuckDB over Parquet, with parameterised, validated queries |
| Deployment | One Docker container (API and web app) plus PostgreSQL |
| Security | Bcrypt password hashing, signed JWT sessions, per-organisation data isolation, encrypted connector secrets, per-IP rate limiting, audit trail |

See [Administration and Configuration](09-administration-and-configuration.md) for deployment settings.

## 1.6 Business value

| Before NOVARQ INSIGHT | With NOVARQ INSIGHT |
|---|---|
| Analysts spend days each month consolidating spreadsheets. | Upload the month's file. The merge engine reports new, updated and unchanged records in seconds. |
| Nobody can say what changed between last month's file and this month's. | Version history and **Compare snapshots** show it record by record. |
| Different teams quote different numbers. | One dataset and one dashboard, with drill-through to the source records behind each figure. |
| A wrong upload overwrites good data. | Nothing is overwritten. **Restore** brings back any earlier version as a new version. |
| Board packs are assembled by hand. | **Reports → PDF** produces a formatted report from a dashboard in one click. |
| Access to sensitive files is uncontrolled. | Roles limit who can upload, edit, delete and export, and every action is logged. |

## 1.7 Where to go next

* New organisation: follow [Training and Onboarding → Day one](11-training-and-onboarding.md#111-first-day-onboarding).
* Want to see it in action: [Screen-by-Screen Manual](03-screen-by-screen-manual.md).
* Evaluating for your industry: [Business Use Case Catalogue](02-business-use-case-catalogue.md).
