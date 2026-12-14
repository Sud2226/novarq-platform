# 4. Role-Based User Manuals

[← Guide index](README.md)

## 4.1 How access works in NOVARQ INSIGHT

NOVARQ INSIGHT has **four built-in roles**: **Owner**, **Admin**, **Editor** and **Viewer**. Each role is a fixed bundle of **permissions**. A user has exactly one role within one organisation.

* Roles are assigned in **Administration → Users** ([screen 3.17](03-screen-by-screen-manual.md#317-administration)).
* Every user sees every sidebar menu item. Buttons a role cannot use are **hidden** (for example **Upload data**) or fields are **read-only** (for example Settings). The server also enforces every permission, so hiding a button is not the only protection.
* 🔵 **Planned (Phase 3):** custom roles, and dataset-level, row-level and column-level security. Today a user who can view data can view **all** datasets and dashboards in the organisation. Branch-wise or department-wise data restriction is **not** available.
* There is **no approval workflow** (maker-checker) in the current build. See [4.6 Segregation of duties](#46-segregation-of-duties) for how to work within this.

## 4.2 Permission matrix

![Roles and permissions matrix](images/27-roles.png)

| Permission | What it allows | Owner | Admin | Editor | Viewer |
|---|---|:-:|:-:|:-:|:-:|
| `org.manage` | Change organisation settings; add users; change roles; activate or deactivate users | ✅ | ✅ | – | – |
| `users.view` | See the member list | ✅ | ✅ | ✅ | – |
| `datasets.view` | See datasets, rows, quality, versions; run dashboard queries; see Overview, Data Sources, Automation | ✅ | ✅ | ✅ | ✅ |
| `datasets.upload` | Upload files; create datasets and versions; change column types and keys; restore versions | ✅ | ✅ | ✅ | – |
| `datasets.delete` | Delete datasets (all versions) | ✅ | ✅ | – | – |
| `dashboards.view` | Open dashboards and Reports | ✅ | ✅ | ✅ | ✅ |
| `dashboards.edit` | Create, auto-generate, edit, save and duplicate dashboards; create calculated fields | ✅ | ✅ | ✅ | – |
| `dashboards.delete` | Delete dashboards | ✅ | ✅ | – | – |
| `exports.run` | Export dashboards (PDF, Excel) and datasets (CSV, Excel, any version) | ✅ | ✅ | ✅ | ✅ |
| `audit.view` | See the Audit log tab | ✅ | ✅ | – | – |

**Owner versus Admin.** They have the same permissions, with three Owner-only safeguards:

1. Only an Owner can add a user with the Owner role.
2. Only an Owner can change someone's role **to or from** Owner.
3. The last active Owner cannot be demoted.

Nobody can change their own role or deactivate themselves from the screen.

## 4.3 Mapping your job titles to roles

Organisations usually think in job titles, not in four roles. This table is the recommended mapping. A role marked "or" depends on whether that person needs to *build*.

| # | Business role | Recommended NOVARQ role | Why | Gaps today |
|---|---|---|---|---|
| 1 | **Super Administrator** | **Owner** within the organisation, plus IT access to the server | The application has no cross-organisation super-admin screen. Platform administration (deployment, backups, environment settings) is done by IT on the server; see [Administration Manual](09-administration-and-configuration.md). | No in-app platform console (🔵). |
| 2 | **Organisation Administrator** | **Admin** | Manages users, settings, data and dashboards. Cannot create or demote Owners. | – |
| 3 | **Business Owner** (proprietor, MD, CEO) | **Owner** | Ultimate control, and the guarantee that the organisation always has an accountable Owner. | – |
| 4 | **Department Head** | **Editor** (builds department dashboards) or **Viewer** (consumes only) | Editors can upload and build. Department heads usually want to shape their own dashboards. | Cannot restrict them to their department's data (🔵 Phase 3). |
| 5 | **Manager** | **Viewer** (or **Editor** if they build their own views) | Managers mostly read, filter and export. | – |
| 6 | **Operations Executive** | **Editor** | Uploads operational files (production, dispatch, stock) and maintains operational dashboards. | – |
| 7 | **Data Entry Operator** | **Editor** | Upload needs `datasets.upload`, which only Editors and above have. | No "upload-only" role: Editors can also edit dashboards (🔵 custom roles, Phase 3). Data entry happens in source spreadsheets, not in NOVARQ. |
| 8 | **Finance Executive** | **Editor** | Uploads ledgers, collections and receivables; builds finance dashboards and calculated fields (margin, efficiency). | – |
| 9 | **Sales Executive** | **Viewer** | Views sales dashboards and exports for customer meetings. | Sees all regions' data (🔵 row-level security, Phase 3). |
| 10 | **Auditor / Read-Only User** | **Viewer** | Read-only access to all datasets, every version and every dashboard, with export for evidence. | Viewers cannot open the **Audit log**. If an auditor needs the audit trail, an Owner or Admin exports or screenshots it for them, or the auditor is given Admin for the review window and the change is recorded in the audit log. |

## 4.4 What each role can do

The tables use eight action verbs. "–" means not available to that role. "n/a" means the feature does not exist yet.

### Owner (Super Administrator, Business Owner)

| Action | What the Owner can do |
|---|---|
| **View** | Everything: Overview, every dashboard, dataset, version, member, permission and audit event. |
| **Create** | Organisation (at registration), users including other Owners, datasets, dataset versions, dashboards, calculated fields. |
| **Edit** | Organisation settings, any user's role and status (including Owners), column types and keys, any dashboard. |
| **Approve** | n/a. There are no approval stages. The Owner is accountable for reviewing change summaries and the audit log. |
| **Delete** | Datasets and dashboards. Users can only be deactivated, not deleted. |
| **Export** | All dashboard and dataset exports. |
| **Configure** | Financial-year start, currency, (time zone and retention: saved only), roles of all users. |
| **Monitor** | Overview health tiles, Automation logs, Audit log, Last sign-in per user. |

**Typical Owner routine**

1. **Weekly:** Overview → check data freshness and quality. Administration → Users → review Last sign-in and deactivate leavers.
2. **Monthly:** Audit log → look for unexpected `dataset.deleted`, `dashboard.deleted` or `user.updated` events.
3. **Quarterly:** confirm there are at least two active Owners, and review who holds Admin.

### Admin (Organisation Administrator)

| Action | What the Admin can do |
|---|---|
| **View** | Everything the Owner can. |
| **Create** | Users (Admin, Editor or Viewer), datasets, versions, dashboards, calculated fields. |
| **Edit** | Settings; roles and status of non-Owner users; datasets; dashboards. |
| **Approve** | n/a. |
| **Delete** | Datasets and dashboards. |
| **Export** | All. |
| **Configure** | Organisation settings. |
| **Monitor** | Overview, Automation, Audit log. |
| **Cannot** | Create, promote to, or demote from Owner. |

**Typical Admin tasks:** onboard and offboard users ([3.17](03-screen-by-screen-manual.md#317-administration)), keep the financial year and currency correct ([3.18](03-screen-by-screen-manual.md#318-settings)), clean up obsolete dashboards and datasets, and answer "who changed this?" from the Audit log.

### Editor (Department Head, Operations Executive, Data Entry Operator, Finance Executive)

| Action | What the Editor can do |
|---|---|
| **View** | All datasets, versions and dashboards; the member list (read-only). |
| **Create** | Datasets and new versions (upload), dashboards (blank or auto-built), calculated fields. |
| **Edit** | Dashboards; column business types and primary keys; restore an older dataset version. |
| **Approve** | n/a. |
| **Delete** | Widgets and pages inside dashboards. **Cannot** delete whole dashboards or datasets. |
| **Export** | All dashboard and dataset exports. |
| **Configure** | – (Settings fields are read-only). |
| **Monitor** | Overview, Automation logs, the change summary after each upload. |

**Typical Editor routine (for example, Finance Executive at month-end)**

1. Data Workspace → *Receivables* → **Upload new version** → choose **Merge** with key `Invoice No` ([3.11](03-screen-by-screen-manual.md#311-upload-wizard)).
2. Read the change summary. If the numbers are unexpected, open **Version history → Details**.
3. Open the *Receivables ageing* dashboard and check the KPIs.
4. Reports → **PDF** for the CFO.

### Viewer (Manager, Sales Executive, Auditor)

| Action | What the Viewer can do |
|---|---|
| **View** | Overview, all dashboards, all datasets (rows, columns, quality, version history), Data Sources, Automation, the Roles matrix. |
| **Create** | – |
| **Edit** | – (no Edit switch; Settings is read-only except their own password). |
| **Approve** | n/a. |
| **Delete** | – |
| **Export** | Dashboard PDF and Excel, Reports, dataset CSV and Excel including any historical version. |
| **Configure** | Only their own password. |
| **Monitor** | Overview tiles and dashboard freshness. |

What a Viewer sees: no **Upload data** or **Create Dashboard** buttons on the Overview.

![Viewer overview](images/31-viewer-overview.png)

A dashboard has only **Export**, with no Edit, Preview or Save:

![Viewer dashboard](images/32-viewer-dashboard.png)

**Typical Viewer routine (for example, Sales Executive)**

1. Dashboards → *Sales performance*.
2. Date range **Last month**; click their region in the regional chart to cross-filter.
3. Hover a chart → **View underlying data** to find specific orders.
4. **Export → PDF (visual snapshot)** for a customer or team meeting.

## 4.5 Role-based access control in practice

| Scenario | Recommended setup |
|---|---|
| A 10-person MSME | 1 Owner (proprietor), 1 Admin (accounts head), 2 Editors (accounts and sales coordinators), the rest Viewers. |
| A 200-person mid-size company | 2 Owners (MD and CFO), 1 to 2 Admins (IT or MIS head), 1 Editor per department (MIS champion), managers as Viewers. |
| An NBFC with 30 branches | 2 Owners, 1 Admin (MIS), Editors at head office (credit MIS and collections MIS), branch managers as Viewers. All branches see all-branch dashboards until row-level security arrives in Phase 3. If branch confidentiality matters today, publish separate datasets per branch and agree that branches use only their own dashboards. This is policy, not technical control. |
| External statutory auditor | Viewer account, active only during the audit window. Deactivate it afterwards. |

## 4.6 Segregation of duties

There are no approval stages today, so segregation of duties relies on **role separation plus after-the-fact review**.

| Control objective | How to achieve it today |
|---|---|
| The person who uploads data should not be the only one who checks it | Editors upload. A second Editor or the Admin reviews **Version history → Details** and **Compare snapshots** before the dashboard is circulated. |
| Destructive actions need a senior person | Only Owner and Admin can delete datasets and dashboards. Keep Admin to a small group. |
| Bad uploads can be reversed | Every import creates a version. **Restore** returns to any earlier version without deleting anything. |
| Every change is traceable | The Audit log records the user, time, IP address and details of uploads, deletions, exports, role changes, settings changes and sign-ins. |
| Users cannot raise their own access | Users cannot change their own role. Only Owners can create or alter Owners. |
| Leavers lose access immediately | Deactivation signs the user out of every session and blocks sign-in. |

🔵 Planned: maker-checker approval before a new version goes live is **not** on the current roadmap. Raise it with the product team if your regulator requires it.
