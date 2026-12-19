# 5. End-to-End Business Process Manual

[← Guide index](README.md)

This manual follows complete business journeys across several screens. NOVARQ INSIGHT is an **analytics** platform. It does not execute transactions such as onboarding customers, raising purchase orders, paying vendors or running payroll. For journeys like those, NOVARQ covers the **reporting and monitoring** stage, using data exported from the system that does execute them. The table below makes that boundary explicit.

| Journey | Where it runs | NOVARQ's part | Status |
|---|---|---|---|
| WF-1 Organisation onboarding to first dashboard | NOVARQ | All of it | ✅ |
| WF-2 Data import → validation → reporting | NOVARQ | All of it | ✅ |
| WF-3 Monthly close: update → review → management pack | NOVARQ | All of it | ✅ |
| WF-4 Wrong data → investigation → restore | NOVARQ | All of it | ✅ |
| WF-5 Business data integration → management dashboards | NOVARQ, fed by source systems | Analysis and monitoring | ✅ via files; 🔵 connectors in Phase 2 to 4 |
| WF-6 User joiner → mover → leaver | NOVARQ | All of it | ✅ |
| Customer onboarding → activation | CRM / core system | Monitor onboarding volumes and activation rates from an exported customer file | ✅ (monitoring only) |
| Lead generation → sales closure | CRM | Funnel and conversion dashboards from a lead export | ✅ (monitoring only) |
| Purchase requisition → vendor payment | ERP / accounting | PO, GRN and payment ageing dashboards from exports | ✅ (monitoring only) |
| Employee onboarding → payroll processing | HRMS / payroll | Headcount and payroll-cost dashboards from exports | ✅ (monitoring only); payroll processing ⛔ out of scope |
| Invoice generation → payment reconciliation | Billing / accounting | Receivables ageing; month-on-month reconciliation using versions | ✅ (monitoring only) |
| Email receipt → document extraction → processing | – | – | 🔵 Not on the roadmap |
| Repetitive task identification → RPA | – | – | 🔵 Not on the roadmap |

Approval stages: NOVARQ has **no system-enforced approvals**. Where a workflow below shows a review or approval, it is a **manual control** carried out by a person, supported by NOVARQ's change summaries, version history and audit log.

---

## WF-1 Organisation onboarding to first dashboard

```mermaid
flowchart LR
    A([Decision to adopt]) --> B[IT deploys app<br/>docker compose]
    B --> C[Owner: Create organisation]
    C --> D[Owner: Settings<br/>FY month, currency]
    D --> E[Owner/Admin: Add users<br/>assign roles]
    E --> F[Editor: Upload first file]
    F --> G{Quality ≥ 90%?}
    G -- No --> H[Fix source file] --> F
    G -- Yes --> I[Create dataset with key]
    I --> J[Auto-build dashboard]
    J --> K[Editor: refine & Save]
    K --> L([Viewers use dashboard])
```

| Item | Detail |
|---|---|
| Starting event | Management approves the adoption of NOVARQ INSIGHT. |
| Responsible users | IT (deployment), Owner, Admin, Editor |
| Activities | 1. Deploy ([9.2](09-administration-and-configuration.md#92-deployment-and-installation)). 2. Register the organisation ([3.2](03-screen-by-screen-manual.md#32-create-your-organisation)). 3. Configure Settings. 4. Add users. 5. Upload the first dataset. 6. Auto-build and refine the dashboard. |
| System actions | Creates the organisation, roles and workspace; analyses the file; creates v1; generates widgets; writes audit entries. |
| Approval stages | Manual: the Owner reviews the first dashboard before announcing it. |
| Decision points | Is quality acceptable? Which column is the primary key? |
| Exceptions | Duplicate email; file errors ([10](10-troubleshooting-and-faq.md)). |
| Completion status | The first dashboard is saved, and at least one Viewer has signed in. |

## WF-2 Data import → validation → reporting

```mermaid
flowchart TD
    A([Source file available]) --> B[Editor: Upload]
    B --> C[System: detect sheets, header,<br/>types, quality, matches]
    C --> D{Errors?<br/>invalid, duplicate keys,<br/>high missing}
    D -- Severe --> E[Reject: close wizard,<br/>send issues to data owner]
    E --> A
    D -- Acceptable --> F{Existing dataset?}
    F -- No --> G[Create dataset + key]
    F -- Yes --> H[Choose Merge / Append / Replace<br/>check mapping]
    G --> I[System: version + change summary]
    H --> I
    I --> J{Summary as expected?}
    J -- No --> K[Restore previous version] --> E
    J -- Yes --> L[Dashboards update automatically]
    L --> M[Report readers filter / export]
    M --> N([Complete])
```

| Item | Detail |
|---|---|
| Starting event | A file arrives from a source system, vendor or department. |
| Responsible user | Editor (data owner); reviewer (second Editor or Admin) |
| Sequential activities | Upload → review analysis → choose destination and mode → commit → review the summary → communicate. |
| System actions | Format check, header detection, type inference, quality scoring, dataset matching, de-duplication, versioning, sync log, audit. |
| Approval stages | Manual review of the change summary for critical datasets. |
| Decision points | Is the quality acceptable? New or existing dataset? Which mode? Is the summary as expected? |
| Exception handling | Upload errors → [10.2](10-troubleshooting-and-faq.md#102-troubleshooting-table). Wrong commit → **Restore**. |
| Completion status | A new version is current, the Automation entry is green, and dashboards show the new data. |

## WF-3 Monthly close: update → review → management pack

```mermaid
sequenceDiagram
    autonumber
    actor E as Editor (MIS)
    actor R as Reviewer (Finance controller)
    actor M as Management (Viewers)
    participant N as NOVARQ INSIGHT
    E->>N: Upload month-end files (Merge)
    N-->>E: Change summaries (new/updated/unchanged/kept)
    E->>R: Share Version history → Details
    R->>N: Compare snapshots (prev → current)
    alt Summary rejected
        R->>E: Reject with reasons
        E->>N: Restore previous version, fix, re-upload
    else Summary accepted
        R->>N: Open dashboards (Last month, FY to date)
        R->>N: Export → PDF report / Excel
        R->>M: Circulate pack
        M->>N: Drill into dashboards for questions
    end
```

| Item | Detail |
|---|---|
| Starting event | Books closed in the source system (working day 1 or 2). |
| Responsible users | Editor (uploads), Reviewer (accepts), Management (consumes) |
| Decision points | Accept or reject each dataset update. |
| Exceptions | Unexpected removals or updates → investigate with Compare and Details, then Restore if needed. |
| Completion status | The pack is circulated, and the dashboards reflect the closed month. |
| KPIs | Pack out by working day 3 to 5; 0 restatements after circulation. |

## WF-4 Wrong data → investigation → restore

```mermaid
flowchart LR
    A([User reports odd number]) --> B[Open widget →<br/>View underlying data]
    B --> C[Dataset → Version history]
    C --> D[Compare snapshots<br/>last good → current]
    D --> E{Upload error?}
    E -- Yes --> F[Restore last good version]
    F --> G[Notify users; fix file;<br/>re-upload]
    E -- No, data is right --> H[Explain change<br/>using Details samples]
    G --> I([Closed])
    H --> I
```

Responsible: Editor (investigates), Admin (checks the Audit log for who uploaded what). Completion: the number is explained or corrected, and a restore entry appears in the timeline.

## WF-5 Business data integration → management dashboards

Today integration is **file-based**. Each source system exports a file, and an Editor uploads it.

```mermaid
flowchart LR
    subgraph Sources
      S1[Billing / ERP export]
      S2[CRM export]
      S3[HRMS export]
      S4[Core banking / LMS export]
    end
    S1 & S2 & S3 & S4 -->|Excel / CSV, scheduled export<br/>in source system| U[Editor uploads<br/>Merge / Append / Replace]
    U --> D[(Versioned datasets)]
    D --> DB1[CEO dashboard]
    D --> DB2[Finance dashboard]
    D --> DB3[Sales dashboard]
    D --> DB4[HR dashboard]
    style U fill:#fff7ed
```

| Item | Detail |
|---|---|
| Starting event | A scheduled export lands in a shared folder (outside NOVARQ). |
| Responsible | An Editor per source |
| Decision points | Mode per dataset (see the [decision guide](06-data-import-and-management.md#65-import-modes-and-how-records-are-matched)). |
| Limits today | Each widget reads one dataset. Cross-source joins must be prepared before upload. Direct database, API and ERP connectors and scheduled sync are 🔵 Phase 2 to 4. |
| Completion | Every source's Latest synchronisation is within its agreed service level. |

## WF-6 User joiner → mover → leaver

```mermaid
stateDiagram-v2
    [*] --> Invited: Admin → Add user (role, temp password)
    Invited --> Active: First sign-in, change password
    Active --> Active: Mover – Admin changes role
    Active --> Deactivated: Leaver – Admin clicks Active→Deactivated
    Deactivated --> Active: Rehire – Admin reactivates
```

| Stage | Who | Action | System behaviour |
|---|---|---|---|
| Joiner | Admin | **Add user** with the least-privilege role | `user.created` audit entry; Last sign-in shows "never" |
| First sign-in | User | Sign in → **Settings → Change password** | Other sessions are signed out; `user.password_changed` |
| Mover | Admin (Owner for Owner changes) | Change the **Role** dropdown | The server applies the new role on the user's next request; their buttons and menus update the next time they reload the page; `user.updated` |
| Leaver | Admin | Click **Active** to deactivate | All sessions are revoked; sign-in is blocked; `user.updated` |

## Monitoring-only journeys (data exported from other systems)

For each journey, export the listed data from your operational system and build the suggested dashboard.

| Journey | Data to export | Key | Mode | Suggested widgets |
|---|---|---|---|---|
| Customer onboarding → activation (bank, NBFC, SaaS) | Application ID, Applied On, Channel, Stage, Activated On, Branch | Application ID | Merge | Funnel by Stage; KPI count activated (filter Activated On is not empty); Line of Applied On by week |
| Lead generation → sales closure | Lead ID, Created, Source, Owner, Stage, Value, Closed On | Lead ID | Merge | Funnel by Stage; Bar of Value by Source; KPI win value (filter Stage is Won) |
| Purchase requisition → vendor payment | PO No, Vendor, PO Date, GRN Date, Invoice Date, Paid On, Amount, Status | PO No | Merge | Waterfall or stacked column by Status; Data grid of unpaid > 30 days (filters) |
| Employee onboarding → payroll (analysis only) | Employee ID, Department, Location, Joined On, Exit On, Gross Pay | Employee ID | Replace (monthly master) | Headcount by Department; Line of Joined On by month; Sum of Gross Pay by Location |
| Invoice → payment reconciliation | Invoice No, Customer, Invoice Date, Amount, Received, Status | Invoice No | Merge | KPI outstanding (calculated `SUM([Amount]) - SUM([Received])`); Pivot Customer × Status; Compare snapshots month on month for reconciliation |
