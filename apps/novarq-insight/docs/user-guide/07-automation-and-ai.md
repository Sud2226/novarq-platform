# 7. Automation and AI User Guide

[← Guide index](README.md)

> **Read this first.** In the current build, **automation is limited to the synchronisation log of uploads**, and **no AI features are available**. This guide states exactly what exists, what partly exists, and what is planned, so that nobody plans operations around features that are not there.

## 7.1 Status summary

| Capability | Status | What exists today |
|---|---|---|
| Synchronisation (execution) history | ✅ Available | **Automation** page: one log entry per import, with status, trigger, message and time. Auto-refreshes every 15 seconds. |
| Automatic processing on upload | ✅ Available | Every upload is analysed automatically (header, types, quality, dataset matching, duplicate detection), and every commit produces a change summary. |
| Auto-generated dashboards | ✅ Available | Rule-based (not AI). Picks KPIs, a trend and breakdowns from column types and names. |
| Creating automation workflows | 🔵 Planned | No workflow designer exists. |
| Configuring triggers | 🔵 Phase 2 (scheduled sync) | The only trigger today is a manual upload (`upload`). |
| Conditions and business rules | 🔵 Not planned yet | Widget filters and calculated fields apply only to analysis. |
| Actions (send email, call API, update system) | 🔵 Not planned yet | |
| Scheduling | 🔵 Phase 2 (data refresh), Phase 3 (scheduled email reports) | |
| Email processing | 🔵 Not planned yet | |
| OCR / document extraction | 🔵 Partly planned | "PDF tables" connector listed for Phase 3. No scanned-document OCR is planned. |
| AI-assisted classification | 🔵 Not planned yet | Column type detection is rule-based, not AI. |
| Human approval checkpoints | 🔵 Not planned yet | See [segregation of duties](04-role-based-manuals.md#46-segregation-of-duties). |
| Failure notifications | 🔵 Phase 2 | Failures are visible on Overview (**Data processing**) and Automation only. |
| Retry mechanisms | 🔵 Phase 2 | The data model records attempts, but there is no retry today. Re-upload to retry. |
| Monitoring automation performance | 🟡 Partial | Overview shows succeeded, failed and running counts. |
| RPA (repetitive task automation) | 🔵 Not planned yet | |
| AI copilot (natural-language questions) | 🔵 Phase 3 | **AI Insights** page describes it. Nothing is executable. |
| Forecasting, anomaly detection | 🔵 Phase 3 | |

## 7.2 Using the Automation page today

![Automation page](images/23-automation.png)

**Purpose:** confirm that every data refresh happened and succeeded.

| Element | Meaning |
|---|---|
| Green tick / red cross / amber clock | Succeeded / failed / running or queued |
| Dataset name | Link to the dataset |
| `upload` badge | Trigger type. Today every run is a manual upload. |
| Status badge | `succeeded`, `failed`, `running` or `queued` |
| Message | For example `merge from Loan_Collections_update_Apr2025.csv: +15 new, 3 updated, 0 duplicates` |
| Time | When the run finished |

**Daily monitoring routine (Admin or MIS):**

1. Open **Overview** and check **Data processing**: *n* succeeded · *n* failed.
2. If any failed, open **Automation** (or **All logs**) and read the message.
3. Fix the file (see [Troubleshooting](10-troubleshooting-and-faq.md)) and upload again.
4. Confirm that a new green entry appears.

## 7.3 What is automated on every upload (no configuration needed)

```mermaid
sequenceDiagram
    actor U as Editor
    participant W as Upload wizard
    participant E as Ingest engine
    participant V as Versioning engine
    participant L as Sync log & audit
    U->>W: Drop file
    W->>E: Upload
    E-->>W: Sheets, header row, column types, quality issues, suggested key, matching datasets
    U->>W: Confirm destination, mode, key, mapping
    W->>V: Commit
    V-->>W: New version + change summary (new / updated / unchanged / duplicates / removed / failures)
    V->>L: Sync job "succeeded" + audit entry
```

These steps are deterministic rules, not AI. The same file always gives the same result.

## 7.4 AI-generated recommendations versus executed actions

NOVARQ INSIGHT does not generate any AI recommendations today. When the planned copilot arrives (Phase 3), the product design commits to the following, as stated on the **AI Insights** page:

![AI Insights](images/22-ai-insights.png)

| Principle | Meaning for users |
|---|---|
| Questions become **validated, read-only query specs** | The copilot cannot change data. It runs the same safe query engine dashboards use. |
| It shows the calculation and the source rows behind every number | You can verify any AI answer. |
| It never invents figures | Answers come only from your datasets. |
| Answers can be pinned to dashboards as widgets | A pinned answer becomes an ordinary widget you can inspect. |

Until then, treat any "insight" as something a person derived from a dashboard.

## 7.5 Working without automation: recommended manual equivalents

| Business need | Manual equivalent today |
|---|---|
| Daily data refresh | Assign an Editor to upload the daily extract before a fixed time (for example 09:00), and check Overview → Latest synchronisation. |
| Failure alerts | The Admin checks Overview → Data processing daily. |
| Scheduled report email | An Editor downloads **Reports → PDF** and emails it. |
| Approval before data goes live | The uploader shares the change summary (screenshot or Version history → Details) with a reviewer before announcing the update. Use **Restore** if the reviewer rejects it. |
| Exception rules (for example "flag loans with DPD > 90") | Build a Data grid with a widget filter `DPD > 90`, and a KPI card counting those rows. |
| Data extraction from emails or PDFs | Extract to Excel outside NOVARQ, then upload. |

## 7.6 Roadmap reference

| Phase | Automation and AI scope (from the product roadmap) |
|---|---|
| Phase 2 | PostgreSQL, MySQL, Google Sheets and REST connectors; **scheduled sync with retries and failure alerts**; join and relationship builder; WebSocket push refresh |
| Phase 3 | **AI copilot**; **forecasting**; **anomaly detection**; row-, column- and dataset-level security; **scheduled email reports**; PowerPoint export |
| Phase 4 | ERP and CRM connectors, marketplace configuration flows, embedded analytics, white-label |

Roadmap items may change. Check the repository README for the latest plan.
