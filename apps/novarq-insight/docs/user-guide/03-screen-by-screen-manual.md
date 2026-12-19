# 3. Screen-by-Screen User Manual

[← Guide index](README.md)

This manual documents every screen of NOVARQ INSIGHT, in the order of the sidebar menu. Each screen follows the same template:

> **A** Overview · **B** Layout · **C** Fields · **D** Buttons and actions · **E** Step-by-step · **F** Expected output · **G** Business scenario · **H** Errors · **I** Tips

Role names refer to the four built-in roles: **Owner**, **Admin**, **Editor** and **Viewer**. [Document 4](04-role-based-manuals.md) maps business job titles onto these roles.

## Contents

* [3.0 Common layout: sidebar, user menu, messages, mobile](#30-common-layout)
* [3.1 Sign in](#31-sign-in)
* [3.2 Create your organisation](#32-create-your-organisation)
* [3.3 Overview (home)](#33-overview)
* [3.4 Dashboards list](#34-dashboards-list)
* [3.5 Create dashboard dialog](#35-create-dashboard-dialog)
* [3.6 Dashboard viewer](#36-dashboard-viewer)
* [3.7 Dashboard builder (Edit mode)](#37-dashboard-builder-edit-mode)
* [3.8 Reports](#38-reports)
* [3.9 Data Sources](#39-data-sources)
* [3.10 Data Workspace](#310-data-workspace)
* [3.11 Upload wizard](#311-upload-wizard)
* [3.12 Dataset detail](#312-dataset-detail)
* [3.13 Data Modelling](#313-data-modelling)
* [3.14 AI Insights](#314-ai-insights)
* [3.15 Automation](#315-automation)
* [3.16 Integration Marketplace](#316-integration-marketplace)
* [3.17 Administration](#317-administration)
* [3.18 Settings](#318-settings)

---

## 3.0 Common layout

**Applies to:** every screen after sign-in · **Roles:** all

![Overview screen with sidebar and user menu](images/03-overview.png)

| # | Component | Description |
|---|---|---|
| 1 | **Sidebar navigation** | Eleven menu items: Overview, Dashboards, Reports, Data Sources, Data Workspace, Data Modelling, AI Insights, Automation, Integration Marketplace, Administration and Settings. The current page is highlighted in blue. Every role sees every menu item. What you can *do* on each page depends on your role. |
| 7 | **User panel** (bottom of sidebar) | Shows your initial, name, organisation and role. Click it to open the user menu. |

**User menu.** Click your name to see your email address and the **Sign out** button.

![User menu open](images/03c-user-menu.png)

**On-screen messages (toasts).** After most actions a short message appears at the bottom right for about 4.5 seconds, for example "Dashboard saved", "Data imported" or "User updated". Errors appear in the same place in red, or inside the dialog you are using.

**Confirmation pop-ups.** Deleting a dashboard, deleting a dataset, deleting a dashboard page and restoring a version ask you to confirm in a browser pop-up first.

**Mobile and tablet.** On screens narrower than a laptop, the sidebar is replaced by a top bar with a **menu** button (☰) and the logo. Tap the menu button to slide the sidebar in. Dashboards in view mode stack their widgets in a single column on narrow screens.

![Mobile layout](images/30-mobile-overview.png)

**Session length.** A sign-in lasts 12 hours by default (set by your administrator). After that, or after your password is changed, you are returned to the Sign in screen.

---

## 3.1 Sign in

| | |
|---|---|
| **Screen name** | Sign in |
| **Module** | Authentication |
| **Navigation path** | Open the application URL (for example `http://localhost:8080/login`). You are sent here automatically when you are not signed in. |
| **Purpose** | Identify the user and open their organisation's workspace. |
| **Roles** | Everyone with an account |

### A. Screen overview

The Sign in screen is the front door. Each user belongs to exactly one organisation, so signing in also chooses the organisation. Use it at the start of each working day, or whenever your session expires.

### B. Screen layout

![Sign in](images/01-login.png)

| Area | Description |
|---|---|
| Left panel (desktop only) | Brand panel: logo, tagline "Connect Data. Discover Intelligence. Drive Decisions." and three highlights (Versioned datasets, Drag & drop dashboards, Financial-year analytics). It is informational only. |
| Right panel | The **Sign in** form. |
| Footer link | "New to NOVARQ? **Create an organisation**". |

### C. Fields

| Field | Description | Data type | Mandatory | Example | Validation |
|---|---|---|---|---|---|
| Work email | The email address the account was created with | Email | Yes | `priya.finance@example.com` | Must be a valid email address. Not case-sensitive. |
| Password | The account password | Password (hidden) | Yes | `••••••••` | Must match the stored password. |

### D. Buttons and actions

| Button / action | Purpose | User action | Expected result |
|---|---|---|---|
| **Sign in** | Start a session | Click, or press Enter | The Overview page opens. While it works the button shows a spinner. |
| **Create an organisation** | Register a new organisation | Click the link | The [Create your organisation](#32-create-your-organisation) screen opens. |

### E. Step-by-step

1. Open the application address in a modern browser (Chrome, Edge, Firefox or Safari).
2. Type your **Work email**.
3. Type your **Password**.
4. Click **Sign in**.

### F. Expected output

The **Overview** page opens with a greeting ("Good morning/afternoon/evening, *first name*"). Your last sign-in time is recorded, and a `user.login` entry is added to the audit log.

### G. Business scenario

*Retail and distribution.* Priya, the finance controller of a 40-store retail chain, signs in on Monday morning to check last week's sales dashboard before the management review.

### H. Error handling

![Sign in error](images/01b-login-error.png)

| Message | Cause | Corrective action |
|---|---|---|
| **Incorrect email or password** | The email is not registered, or the password is wrong. | Check spelling and Caps Lock. If you have forgotten your password, ask an Owner or Admin. There is no self-service password reset today (🔵 planned). |
| **This account is deactivated** | An Owner or Admin deactivated your account. | Ask an Owner or Admin to reactivate you in **Administration → Users**. |
| **Too many requests, slow down** | More than the allowed number of requests per minute came from your network address. | Wait 30 seconds and try again. |
| Browser shows "This field is required" or an email-format warning | A field was empty or the email was malformed. | Fill in both fields correctly. |

### I. Tips and best practices

* Bookmark the application address.
* Never share accounts. The audit log records actions against the signed-in user.
* Use **Sign out** on shared computers (user panel → **Sign out**).

---

## 3.2 Create your organisation

| | |
|---|---|
| **Screen name** | Create your organisation |
| **Module** | Authentication / Organisation setup |
| **Navigation path** | Sign in → **Create an organisation** (or `/register`) |
| **Purpose** | Register a new organisation and its first user, who becomes the **Owner**. |
| **Roles** | Anyone without an account (once per organisation) |

### A. Screen overview

This screen creates a new, fully separate organisation workspace. The person who registers becomes its **Owner**, with full control. Use it once, when your company first adopts NOVARQ INSIGHT. **Do not** use it to add colleagues; Owners and Admins add colleagues in **Administration → Users** so they join *your* organisation.

### B. Screen layout

![Create your organisation](images/02-register.png)

The layout matches the Sign in screen. The form has four fields, a **Create organisation** button and a "Sign in" link.

### C. Fields

| # | Field | Description | Data type | Mandatory | Example | Validation |
|---|---|---|---|---|---|---|
| 1 | Organisation name | Your legal or trading name | Text | Yes | `Acme Industries Pvt Ltd` | 2 to 200 characters |
| 2 | Your name | Full name of the first Owner | Text | Yes | `Ramesh Iyer` | 1 to 200 characters |
| 3 | Work email | Becomes the Owner's sign-in | Email | Yes | `ramesh@acme.in` | Valid email, not already used by any account |
| 4 | Password | Owner's password | Password | Yes | (hidden) | 8 to 128 characters |

### D. Buttons and actions

| Button | Purpose | User action | Expected result |
|---|---|---|---|
| 5 **Create organisation** | Register | Click | The organisation, its four roles, a default workspace and your Owner account are created. You are signed in and taken to Overview. |
| **Sign in** link | Return to sign in | Click | The Sign in screen opens. |

### E. Step-by-step

1. On the Sign in screen, click **Create an organisation**.
2. Type the **Organisation name**.
3. Type **Your name** and **Work email**.
4. Choose a **Password** of at least 8 characters.
5. Click **Create organisation**.
6. Go to **Settings** and confirm the financial-year start month and currency (see [3.18](#318-settings)).

### F. Expected output

A new, empty organisation. The Overview page shows zero datasets and a **Start by uploading your first spreadsheet** prompt. The defaults are: financial year starting in **April**, currency **INR**, time zone **Asia/Kolkata**.

### G. Business scenario

*NBFC and lending.* The COO of a regional NBFC registers "Western Finserv Ltd" to give branch managers a collections dashboard. They then add their credit and collections staff in Administration.

### H. Error handling

| Message | Cause | Corrective action |
|---|---|---|
| **An account with this email already exists** | The email already belongs to a user (in any organisation). | Sign in instead, or use a different email address. One email belongs to one organisation. |
| Browser validation ("Please lengthen this text…") | Name shorter than 2 characters, or password shorter than 8. | Correct the value. |

### I. Tips

* Register with a role mailbox you will keep (for example `bi-owner@company.com`), or add a second Owner straight away so the organisation never depends on one person.
* Decide your financial-year start month before building dashboards, because date presets and financial-year grouping depend on it.

---

## 3.3 Overview

| | |
|---|---|
| **Screen name** | Overview |
| **Module** | Home |
| **Navigation path** | Sidebar → **Overview** (the page shown after sign-in) |
| **Purpose** | One-glance status of your organisation's data and analytics. |
| **Roles** | All roles. **Upload data** needs `datasets.upload` (Owner, Admin, Editor). **Create Dashboard** needs `dashboards.edit` (Owner, Admin, Editor). |

### A. Screen overview

The Overview answers three questions every morning: *Is my data fresh? Is it clean? What do the headline numbers say?* Open it first each day, and after every upload to confirm that the update landed.

### B. Screen layout

![Overview with callouts](images/03-overview.png)

| # | Component | Description |
|---|---|---|
| 1 | Sidebar | See [3.0](#30-common-layout). |
| 2 | **Upload data** | Opens the [Upload wizard](#311-upload-wizard). |
| 3 | **Create Dashboard** | Opens the [Create dashboard dialog](#35-create-dashboard-dialog). |
| 4 | **Stat tiles** (six) | **Connected data sources**: the number of uploaded files. **Datasets**: the number of datasets and their total rows. **Dashboards**: the number of dashboards. **Data quality score**: the average quality score across datasets. **Latest synchronisation**: when any dataset last changed. **Data processing**: running jobs, or "Idle", with succeeded and failed counts. |
| 5 | **Important business KPIs** | Taken from the most recently updated dataset ("from *dataset*"). Shows the total of up to three currency columns, the record count, and an area chart of the first currency column by month (when the dataset has a date column). |
| 6 | **Recent data updates** | The last eight dataset versions. Each shows the dataset, the version and mode (for example `v2 · merge`), when, by whom, and counts: **+added**, **~updated**, **−removed** and **dup** (duplicates). Click an item to open the dataset. **All logs** opens [Automation](#315-automation). |
| 7 | User panel | See [3.0](#30-common-layout). |
| – | **Datasets** card (scroll down) | The first six datasets with rows, current version and a quality badge. **Data workspace →** opens the full list. |

![Full overview page](images/03b-overview-full.png)

### C. Fields

This screen is read-only. It has no input fields.

### D. Buttons and actions

| Button / action | Purpose | User action | Expected result |
|---|---|---|---|
| **Upload data** | Add or update data | Click | The Upload wizard opens. |
| **Create Dashboard** | Start a dashboard | Click | The Create dashboard dialog opens. |
| Recent update item | Inspect the change | Click | The dataset detail opens. |
| **All logs** | See all sync logs | Click | The Automation page opens. |
| Dataset row | Open the dataset | Click | The dataset detail opens. |
| **Data workspace →** | See all datasets | Click | The Data Workspace opens. |

### E. Step-by-step: daily check

1. Sign in. The Overview opens.
2. Read **Latest synchronisation**. If it is older than your reporting cycle (for example more than one day for daily sales), chase the data owner.
3. Read **Data quality score**. Investigate anything below 90% (amber or red badges in the Datasets card).
4. Read **Data processing**. Any **failed** count needs action; see [Troubleshooting](10-troubleshooting-and-faq.md).
5. Scan **Recent data updates** for unexpected removals (red **−** counts) or large duplicate counts.
6. Open the relevant dashboard from **Dashboards**.

### F. Expected output

You know whether today's data is complete, current and trustworthy before you look at any dashboard.

### G. Business scenario

*Manufacturing.* The plant head of an auto-components maker sees "Latest synchronisation: 3 days ago" on Monday. The weekend production file was not uploaded, so they ask the shift supervisor to upload it before the 10 a.m. review.

### H. Error handling

| Symptom | Cause | Action |
|---|---|---|
| **Start by uploading your first spreadsheet** | The organisation has no datasets yet. | Upload a file (Owner, Admin or Editor). Viewers should ask a colleague. |
| KPI tiles show an error or a dash | The most recent dataset has no currency or date columns. | This is expected. Build a dashboard for the measures you need. |
| Data processing shows failures | An earlier job failed. | Open **Automation** to read the error. |

### I. Tips

* The KPI card uses the **most recently updated** dataset and sums its currency columns. A column such as *Unit Price* is a currency column, so its sum appears even though it is not a meaningful total. For curated headline numbers, build a dashboard and use that instead.
* The Overview page does not refresh by itself. Reload the page (F5) to see the latest state.

---

## 3.4 Dashboards list

| | |
|---|---|
| **Screen name** | Dashboards |
| **Module** | Dashboards |
| **Navigation path** | Sidebar → **Dashboards** |
| **Purpose** | Find, create, duplicate and delete dashboards. |
| **Roles** | View: all roles. **Create Dashboard** and **Duplicate**: `dashboards.edit` (Owner, Admin, Editor). **Delete**: `dashboards.delete` (Owner, Admin). |

### A. Screen overview

Lists every dashboard in your organisation as a card, with the most recently updated first. Each card shows its department label, widget and page counts, and when it was last updated.

### B. Screen layout

![Dashboards list](images/04-dashboards-list.png)

| # | Component | Description |
|---|---|---|
| 1 | Dashboard card | Thumbnail, name, **department badge**, description (or "*n* widgets · *n* page(s)"). Click the card to open the dashboard. |
| 2 | **Duplicate** icon | Appears on hover. Creates "*name* (copy)". |
| 3 | **Delete** icon | Appears on hover. Deletes the dashboard after you confirm. |
| 4 | **Create Dashboard** | Opens the Create dashboard dialog. |
| – | **All departments** filter | Appears when dashboards have more than one department. Filters the cards by department. |

### C. Fields

| Field | Description | Data type | Mandatory | Example | Validation |
|---|---|---|---|---|---|
| Department filter | Shows only one department's dashboards | Dropdown | No | `Finance` | Lists only departments in use |

### D. Buttons and actions

| Button | Purpose | User action | Expected result |
|---|---|---|---|
| Card | Open the dashboard | Click | The [Dashboard viewer](#36-dashboard-viewer) opens. |
| **Duplicate** (copy icon) | Copy a dashboard as a template | Hover the card, click the icon | Toast "Dashboard duplicated". A new card "*name* (copy)" appears. |
| **Delete** (bin icon) | Remove a dashboard | Hover, click, confirm "Delete '*name*'?" | Toast "Dashboard deleted". The card disappears. **This cannot be undone.** Datasets are not affected. |
| **Create Dashboard** | New dashboard | Click | The dialog opens. |

### E. Step-by-step: copy a dashboard for another region

1. Open **Dashboards**.
2. Hover over the source dashboard and click **Duplicate**.
3. Open the new "(copy)" dashboard, click **Edit**, rename it, change filters as needed, and click **Save**.

### F. Expected output

A separate dashboard that you can change without affecting the original.

### G. Business scenario

*Logistics.* A 3PL operator builds "On-time delivery – North" and duplicates it for South, East and West, changing each copy's widget filter on the *Region* column.

### H. Error handling

| Symptom | Cause | Action |
|---|---|---|
| No **Create Dashboard**, **Duplicate** or **Delete** buttons | Your role lacks the permission. | Ask an Owner or Admin. Viewers can only view and export. |
| **No dashboards yet** | None have been created. | Click **Create Dashboard** (Owner, Admin, Editor). |

### I. Tips

* Duplicate before making large changes to a dashboard that others rely on.
* Use the department label consistently. It is the only grouping on this page.

---

## 3.5 Create dashboard dialog

| | |
|---|---|
| **Screen name** | Create dashboard |
| **Module** | Dashboards |
| **Navigation path** | Overview or Dashboards → **Create Dashboard** |
| **Purpose** | Start a new dashboard, either blank or auto-built from a dataset. |
| **Roles** | Owner, Admin, Editor (`dashboards.edit`) |

### B. Screen layout

![Create dashboard](images/05-create-dashboard.png)

### C. Fields

| # | Field | Description | Data type | Mandatory | Example | Validation |
|---|---|---|---|---|---|---|
| 1 | Name | Dashboard title | Text | No | `Collections – Western region` | If you leave it blank: "Untitled dashboard" for a blank dashboard, or "*dataset* overview" for an auto-built one |
| 2 | Department | Label for grouping and filtering | Dropdown | Yes (defaults to General) | `Finance` | One of: General, CEO, Finance, Sales, Operations, HR, Marketing, Procurement, Inventory |
| 3 | Start from | **Blank canvas**, or **Auto-build from *dataset*** | Dropdown | Yes (defaults to Blank canvas) | `Auto-build from Sales` | Lists your datasets |

### D. Buttons

| Button | Purpose | Expected result |
|---|---|---|
| **Cancel** | Close without creating | The dialog closes. |
| 4 **Start from blank** (when Blank canvas is chosen) | Create an empty dashboard | The builder opens in **Edit** mode with one empty page, "Page 1". |
| **Generate dashboard** (when a dataset is chosen) | Auto-build | The dashboard opens with up to 10 widgets: KPI cards for the top three money or number columns plus a record count, a monthly trend, a donut, a top-categories bar chart, a stacked column by quarter, a heatmap and a records table. Which widgets appear depends on the columns. |

### E. Step-by-step

1. Click **Create Dashboard**.
2. Type a **Name** and choose a **Department**.
3. In **Start from**, choose **Auto-build from *dataset*** (recommended for first-time users) or leave **Blank canvas**.
4. Click **Generate dashboard** or **Start from blank**.

### F. Expected output

The new dashboard opens. An auto-built dashboard is saved immediately. A blank one is created empty, ready for you to add widgets.

### G. Business scenario

*Healthcare administration.* A hospital's revenue-cycle manager uploads the monthly claims register and chooses **Auto-build from Claims**. In seconds they have totals, a monthly trend and a payer-wise breakdown to refine.

### H. Errors

| Message | Cause | Action |
|---|---|---|
| **Dataset not found** | The dataset was deleted while the dialog was open. | Reload and choose another dataset. |

### I. Tips

* Auto-build is the fastest way to learn the builder: generate one, then switch to **Edit** and study each widget's settings.
* The auto-builder skips price-like and rate-like columns (price, rate, discount, %, margin) when it chooses KPI totals, because summing them is not meaningful.

---

## 3.6 Dashboard viewer

| | |
|---|---|
| **Screen name** | Dashboard (view and Preview mode) |
| **Module** | Dashboards |
| **Navigation path** | Dashboards → click a dashboard card |
| **Purpose** | Read, filter, drill into and export a dashboard. |
| **Roles** | All roles can view. **Export** needs `exports.run` (all four roles). **Edit** and **Save** need `dashboards.edit`. |

### A. Screen overview

This is where business users spend most of their time. Dashboards are interactive. You can change the date range, click a chart to filter everything, drill into a month, and open the records behind any chart.

### B. Screen layout

![Dashboard viewer](images/06-dashboard-view.png)

| # | Component | Description |
|---|---|---|
| 1 | **Back** arrow | Returns to the Dashboards list. If you have unsaved edits you are asked first. |
| – | Title and department badge | The dashboard name and its department. An amber **Unsaved changes** badge appears after edits. |
| 2 | **Date range** dropdown | Dashboard-wide date filter. Presets: All time, Last 7 days, Last 30 days, Last 90 days, This month, Last month, This quarter, This financial year, Last financial year, FY to date, This calendar year, Custom range. The resolved dates are shown next to it (for example "01 Apr 2025 – 31 Mar 2026"). |
| 3 | **relative to latest data** | When ticked (the default), relative presets count back from the **latest date in your data** instead of today. This keeps "Last 30 days" meaningful when data lags behind. |
| 4 | **Edit / Preview** switch | Edit opens the [builder](#37-dashboard-builder-edit-mode). Preview shows the dashboard as viewers see it. Visible only to roles that can edit. |
| 5 | **Export** | Menu with three export formats (below). |
| 6 | **Save** | Saves changes. Greyed out when there is nothing to save. |
| 7 | **Refresh** (circular arrows) | Re-runs every widget's query. "Data updated *time ago*" shows when the underlying datasets last changed. |
| 8 | **Page tabs** | Each dashboard can have several pages. Click a tab to switch. |
| – | Widgets | KPI cards show the value and, where configured, the change versus the previous period. Charts, tables and text follow. Hover a chart for exact values. |

Using **Last financial year** shows a full-year comparison:

![Dashboard with Last financial year](images/06b-dashboard-last-fy.png)

#### Export menu

![Export menu](images/08-export-menu.png)

| # | Option | What you get |
|---|---|---|
| 1 | **PDF (visual snapshot)** | A landscape A4 PDF of exactly what is on screen for the **current page**, with the date range and filters printed at the top. It is generated in your browser. |
| 2 | **PDF report** | A server-generated, formatted report covering **all pages**: KPI tiles with change percentages, charts and data tables. |
| 3 | **Excel workbook** | A Summary sheet (dashboard, department, generation time, filters, and each widget's value or row count) plus **one sheet per widget** with its data. |

All exports use the **current date range and filters**, and each export is recorded in the audit log.

#### Cross-filtering (click a chart)

Click a category in any chart (a donut slice, a bar or a heatmap cell). The **whole dashboard** filters to that value, and a blue chip appears in the filter bar.

![Cross-filter applied](images/09-cross-filter.png)

| # | Component | Description |
|---|---|---|
| 1 | Filter chip | For example **Category: Software ×**. Click **×** to remove that filter. Click another category in the same column to replace it. |
| 2 | **Reset filters** | Clears every chip and sets the date range back to **All time**. |

#### Drill-down (click a time bucket)

Click a point or bar on a time axis (for example **2024-08** on a monthly trend). The date range switches to **Custom range** for that period, and a toast confirms "Drilled into 2024-08". Drill-down works for day, week, month, quarter, year, financial quarter and financial year.

#### Custom range

![Custom range](images/09b-custom-range.png)

Choose **Custom range**, then pick a start date (1) and an end date (2).

#### View underlying data (drill-through)

Hover over any data widget and click the **table** icon (View underlying data). A window lists up to 500 matching records, with the dashboard and widget filters applied, and states the dataset name and version.

![Underlying records](images/10-underlying-data.png)

### C. Fields

| Field | Description | Data type | Mandatory | Example | Validation |
|---|---|---|---|---|---|
| Date range | Dashboard-wide period | Dropdown | No | `Last financial year` | One of 12 presets |
| Custom start / end | Period bounds for Custom range | Date | No | `2024-04-01` | Either may be left empty for an open-ended range |
| relative to latest data | Anchor relative presets to the data | Checkbox | No | Ticked | Shown only for relative presets |

### D. Buttons and actions

| Button / action | Purpose | User action | Expected result |
|---|---|---|---|
| Date range | Change the period | Choose a preset | All widgets that have a date field re-query. |
| Chart category | Cross-filter | Click | A chip appears and every widget filters. Toast "Filtered dashboard to *column* = *value*". |
| Chart time bucket | Drill down | Click | The date range becomes that period. |
| Filter chip **×** | Remove a filter | Click | That filter is removed. |
| **Reset filters** | Clear all | Click | No chips; date range All time. |
| **View underlying data** | See records | Hover a widget, click the table icon | The records window opens. |
| **Refresh** | Re-run queries | Click | Widgets reload. |
| **Export → …** | Download | Choose an option | A file downloads. Toast "Export ready". |
| Page tab | Switch page | Click | That page's widgets show. |
| **Edit / Preview** | Switch mode | Click | See [3.7](#37-dashboard-builder-edit-mode). |

### E. Step-by-step: prepare a monthly review

1. Open the dashboard.
2. Set **Date range** to **Last month** (or **FY to date** for a cumulative view).
3. Click a region in the regional chart if you want to focus on one region.
4. Hover the KPI or chart you want to verify and click **View underlying data**. Check a few records against the source.
5. Click **Export → PDF report** and circulate the PDF.

### F. Expected output

A filtered, verified view of the period, and a PDF or Excel file whose header lists the filters used.

### G. Business scenario

*Retail and distribution.* The sales head opens "Sales performance", chooses **Last financial year**, clicks the **Online** channel bar to cross-filter, and sees that Online revenue grew 22.5% versus the previous period. They export the PDF report for the board pack.

### H. Error handling

| Symptom | Cause | Action |
|---|---|---|
| KPI shows **Pick a date range to compare** | The KPI is set to compare with the previous period, but the date range is **All time**. | Choose a closed range such as **This financial year**. |
| Large negative change (for example **−93%**) on a KPI | The current period is incomplete. "This financial year" when the data only has April is compared with the whole previous year span. | Use **FY to date**, **Last month** or **Last financial year**, or compare like-for-like periods. |
| A widget shows an error such as **Choose a dataset for this widget** or **Dataset not found** | The widget's dataset was deleted, or the widget was never configured. | An Editor must open **Edit** and fix or delete the widget. |
| A widget is empty after a cross-filter | That widget's dataset has no column with the filtered name. | Remove the chip, or keep related widgets on the same dataset. |
| Export failed (red toast) | A server error, or a widget error. | Check the widgets for errors, then retry. See [Troubleshooting](10-troubleshooting-and-faq.md). |

### I. Tips

* Keep **relative to latest data** ticked when files arrive with a lag; untick it for "as of today" views.
* Cross-filters and drill-downs are **not saved** with the dashboard. They are a working view. Only the date range preset is saved, and only when an editor clicks **Save**.
* For like-for-like growth, give KPI cards **Compare with: Same period last year**.

---

## 3.7 Dashboard builder (Edit mode)

| | |
|---|---|
| **Screen name** | Dashboard builder |
| **Module** | Dashboards |
| **Navigation path** | Open a dashboard → **Edit** (blank dashboards open in Edit mode automatically) |
| **Purpose** | Design dashboards with drag and drop: add, arrange, configure and save widgets and pages. |
| **Roles** | Owner, Admin, Editor (`dashboards.edit`) |

### A. Screen overview

The builder is a 12-column grid canvas with a **component library** on the left and a **configuration panel** on the right. You can design a department dashboard in minutes without any formulas or code.

### B. Screen layout

![Builder in Edit mode](images/07-builder-edit.png)

| # | Component | Description |
|---|---|---|
| 1 | **Components** library | 19 components in four groups. **Metrics**: KPI card, Gauge, Progress. **Charts**: Column chart, Bar chart, Stacked column, Line chart, Area chart, Stacked area, Pie chart, Donut chart, Waterfall, Funnel, Scatter plot, Heatmap. **Tables**: Data grid, Pivot table. **Content**: Text block, Image. Drag one onto the canvas, or click it to add it in the first free space. The library is hidden on small screens. |
| 2 | Selected widget | Highlighted with a blue ring. Its toolbar (top right) has **View underlying data**, **Configure**, **Duplicate** and **Delete**. Drag the title bar to move it. Drag the bottom-right corner to resize it. |
| 3 | **Configuration panel** | Settings for the selected widget (below). |
| 4 | **Undo / Redo** | Up to 50 steps. Keyboard: Ctrl+Z, and Ctrl+Y or Ctrl+Shift+Z. |
| 5 | **+ Page** | Adds a page. Double-click a page tab to rename it. The **×** on the active tab deletes the page and its widgets, after you confirm. |
| 6 | **Department** dropdown | Changes the dashboard's department label. |
| – | Title box | In Edit mode the dashboard name is editable at the top left. |

#### Configuration panel: General, Data, Dimensions, Measures

| Section | Field | Description |
|---|---|---|
| General | **Title** | The widget heading. |
| | **Description** | An optional subtitle. |
| | **Visual type** | Switch between data components (for example Column → Line) without losing settings. Text and Image switch only between themselves. |
| Data | **Dataset** | Which dataset the widget reads. Choosing a dataset auto-fills sensible dimensions and measures. |
| | **Date field for dashboard date filter** | Which date column the dashboard date range applies to. |
| Dimensions | Column + time grain | What to group by. Date columns offer a grain: Exact value, Hour, Day, Week, Month, Quarter, Year, Financial quarter, Financial year. Click **+ Add** for a second dimension where the visual allows it. For a Data grid this section is **Group by (optional)**; leave it empty to show raw records. |
| Measures | Aggregation + column | Sum, Average, Count, Distinct count, Minimum, Maximum, Median, or **Calculated** (when the dataset has calculated fields). Count can use **All records**. Sum, Average and Median need a numeric column. |
| | **New calculated field** | Define a formula once per dataset; see below. |

#### Configuration panel: filters, sorting, display and appearance

![Lower part of the configuration panel](images/07b-config-panel-lower.png)

| Section | Field | Description |
|---|---|---|
| Widget filters | Column, operator, value | Only rows that match are used. Operators: is, is not, is any of, contains, >, ≥, <, ≤, is not empty, is empty. Text columns offer a list of values with counts. |
| Columns (Data grid without grouping) | Column chips | Click to show or hide columns. |
| Sort & limit | Sort field, Desc/Asc, **Max rows / categories** | Default limit is 500 (1 for metric widgets); maximum 50,000. |
| Number display (KPI, Gauge, Progress) | **Format** | Automatic, Number, Currency or Percent. |
| | **Compare with** (KPI only) | No comparison, Previous period, or Same period last year. Needs a closed dashboard date range. |
| | **Target** | Target value for Gauge and Progress. |
| Appearance (charts) | **Colour palette** | Corporate, Ocean, Navy or Warm. |
| | **Primary colour** | A custom colour picker. **Reset** returns to the palette. |
| | Toggles | **Data labels**, **Legend**, and **Smooth lines** (line and area charts). |
| Content (Text block) | Text area | Headings, commentary and notes. |
| Image | **Image URL**, **Fit** | The image address (https) and Contain or Cover. |

#### Adding a widget

Click or drag a component. It is placed, selected and filled automatically from the dataset you used most recently. The amber **Unsaved changes** badge appears.

![Widget added](images/07c-widget-added.png)

#### Calculated fields

In **Measures**, click **New calculated field**, give it a name and type a formula. Click a column chip to insert `[Column]`.

![New calculated field](images/07d-calculated-field.png)

* Allowed functions: `SUM`, `AVG`, `MIN`, `MAX`, `COUNT`, `COUNTD`, `ROUND`, `ABS`, `NULLIF`, `COALESCE`, plus arithmetic (`+ - * /`) and brackets.
* Example gross margin: `(SUM([Revenue]) - SUM([Cost])) / NULLIF(SUM([Revenue]), 0)`.
* After you save, choose **Calculated** as the aggregation and pick the field.
* Calculated fields belong to the **dataset**, so every dashboard that uses that dataset can reuse them.

#### Leaving with unsaved changes

![Unsaved changes warning](images/07e-unsaved-warning.png)

If you navigate away with unsaved edits, the dialog **Leave without saving?** asks you to **Stay** (1) or **Discard changes** (2). Closing or reloading the browser tab also triggers the browser's own warning.

### C. Field-level summary

| Field | Data type | Mandatory | Example | Validation |
|---|---|---|---|---|
| Dashboard name | Text | Yes | `Branch collections` | Must not be empty when saving |
| Department | Dropdown | Yes | `Finance` | One of the nine departments |
| Widget title | Text | No | `Collection efficiency` | None |
| Dataset | Dropdown | Yes for data widgets | `Loan Collections FY2024 25` | Must exist in your organisation |
| Dimension | Column | Depends on the visual | `Branch` | The number allowed depends on the visual (for example Pie 1, Stacked column 2, Pivot 2) |
| Measure | Aggregation + column | Yes for charts and KPIs | `Sum of Collected` | Sum, Average and Median need numeric columns |
| Calculated field name | Text | Yes | `Gross Margin %` | Unique per dataset |
| Calculated field formula | Text | Yes | see above | Only allowed functions; column names must exist; brackets must balance |
| Max rows / categories | Number | No | `10` | 1 to 50,000 |
| Target | Number | No | `9500000` | Numeric |

### D. Buttons and actions

| Button / action | Purpose | User action | Expected result |
|---|---|---|---|
| Library component | Add a widget | Click, or drag to the canvas | The widget is added and selected. |
| Drag title bar | Move | Drag | The widget moves; others reflow. |
| Resize corner | Resize | Drag the bottom-right corner | Minimum 2 × 2 grid cells. |
| **Configure** (gear) | Open settings | Click | The panel shows that widget. |
| **Duplicate** | Copy a widget | Click | "*title* (copy)" is placed below. |
| **Delete** (bin), or the Delete/Backspace key | Remove a widget | Click, or press the key with the widget selected | The widget is removed (Undo can bring it back). |
| **+ Page** | Add a page | Click | "Page *n*" is added and opened. |
| Double-click page tab | Rename a page | Double-click, type, press Enter | The tab is renamed. |
| Page **×** | Delete a page | Click, confirm | The page and its widgets are removed. |
| **Undo / Redo** | Reverse or replay | Click or use the keyboard | The previous or next state. |
| **Preview** | Check the viewer experience | Click | The panels hide and charts become interactive. |
| **Save** | Persist | Click | Toast "Dashboard saved"; the badge clears. |
| **Save field** | Create a calculated field | Click | Toast "Calculated field '*name*' created…". |

### E. Step-by-step: build a branch collections dashboard

1. **Dashboards → Create Dashboard**, Name `Branch collections`, Department `Finance`, **Blank canvas**, **Start from blank**.
2. Click **KPI card**. In the panel choose Dataset `Loan Collections…`, Measure **Sum** of `Collected`, Format **Currency**, Compare with **Previous period**.
3. Click **KPI card** again: **Sum** of `EMI Amount`, title `Demand`.
4. In any measure, click **New calculated field**. Name `Collection efficiency`, formula `SUM([Collected]) / NULLIF(SUM([EMI Amount]), 0)`, then **Save field**.
5. Add a **KPI card**, aggregation **Calculated**, field `Collection efficiency`, Format **Percent**.
6. Add a **Column chart**: dimension `Branch`, measure **Sum** of `Collected`, **Sort** by the measure **Desc**.
7. Add a **Line chart**: dimension `Disbursal Date` with grain **Month**, measure **Count** of **All records**.
8. Add a **Data grid** with a widget filter `Status` **is** `NPA`, and title it `NPA accounts`.
9. Arrange the widgets by dragging, then click **Preview** to check.
10. Choose the default **Date range** (for example **FY to date**) and click **Save**.

### F. Expected output

A saved dashboard that every user with access sees immediately, and that updates automatically whenever the dataset gets a new version.

### G. Business scenario

*NBFC and lending.* The collections head builds a dashboard showing demand, collections and efficiency by branch, with an NPA list. Branch managers (Viewers) check it every morning instead of receiving emailed Excel files.

### H. Error handling

| Message (on a widget or in a toast) | Cause | Action |
|---|---|---|
| **Choose a dataset for this widget** | No dataset selected. | Choose a dataset. |
| **Choose a dimension (what to group by)** / **Choose a measure (what to calculate)** | A required part is missing for this visual. | Click **+ Add** in that section. |
| **'sum' needs a numeric column; '*X*' is string** | Sum, Average or Median was applied to a text column. | Choose a numeric column, or use Count or Distinct count. |
| **Time grain needs a date column** | A grain was set on a non-date column. | Choose a date column, or set Exact value. |
| **Invalid formula: Unknown column in expression: *X*** | A typo in `[Column]`. | Use the column chips to insert names. |
| **Invalid formula: Function not allowed: *X*** | The function is not on the allowed list. | Use only the listed functions. |
| **Invalid formula: Unbalanced parentheses** | Brackets do not match. | Count the opening and closing brackets. |
| **A calculated field with this name already exists** | The name is already used on this dataset. | Choose another name. |
| **Widget refers to an unknown dataset** (on Save) | The dataset was deleted. | Change or delete the widget. |
| **Comparison needs a closed date range** | A KPI comparison was used with All time. | Choose a closed date range. |

### I. Tips

* Plan a page per audience (for example "Summary" for management and "Detail" for analysts).
* Put KPI cards in the top row, trends in the middle and detail tables at the bottom.
* Use **Duplicate** on a well-configured widget, then change only the measure. It is faster than starting from scratch.
* Save often. Undo history is lost when you leave the page.
* There is no way to delete a calculated field from the screen today. Name fields carefully.

---

## 3.8 Reports

| | |
|---|---|
| **Screen name** | Reports |
| **Module** | Reporting |
| **Navigation path** | Sidebar → **Reports** |
| **Purpose** | Generate a PDF or Excel report from any dashboard in one click. |
| **Roles** | All roles can open it. Downloading needs `exports.run` (all four roles). |

### A. Screen overview

A list of every dashboard with **PDF** and **Excel** buttons. Use it to produce period-end packs without opening each dashboard. Scheduled email delivery is 🔵 planned (Phase 3).

### B. Screen layout

![Reports](images/11-reports.png)

| Column | Description |
|---|---|
| Report source | The dashboard name (click it to open the dashboard). |
| Department | The department badge. |
| Widgets | The number of widgets. |
| Generate | 1 **PDF** and 2 **Excel** buttons. |

### D. Buttons

| Button | Expected result |
|---|---|
| **PDF** | Downloads the server-rendered PDF report (all pages) as `Dashboard_Name.pdf`. |
| **Excel** | Downloads the Excel workbook (Summary plus one sheet per widget) as `Dashboard_Name.xlsx`. |

### E. Step-by-step

1. Open **Reports**.
2. Click **PDF** or **Excel** next to the dashboard. The button shows a spinner until the file downloads.

### F. Expected output

A downloaded file named after the dashboard, with a header that states the filters ("All dates" when none apply).

### G. Scenario

*Professional services.* A CA firm's partner downloads "Client billing" as Excel at month-end and attaches it to the partners' meeting agenda.

### H. Errors

| Symptom | Cause | Action |
|---|---|---|
| Red toast with an error message | A widget failed (for example its dataset was deleted). | Open the dashboard and fix the widget. |
| **No reports yet** | There are no dashboards. | Create a dashboard first. |

### I. Tips

> **Important:** Reports generated from **this page** use **all dates**. They only use a date range when the dashboard was saved with a **Custom range**. A dashboard saved with a preset such as "This financial year" is exported for all time from here. For a period-specific report, open the dashboard, set the date range, and use **Export** there, or save the dashboard with a custom range.

---

## 3.9 Data Sources

| | |
|---|---|
| **Screen name** | Data Sources |
| **Module** | Data |
| **Navigation path** | Sidebar → **Data Sources** |
| **Purpose** | See every file feeding your analytics and how fresh it is. |
| **Roles** | All roles can view. **Upload files** needs `datasets.upload`. |

### B. Screen layout

![Data Sources](images/12-data-sources.png)

| # | Component | Description |
|---|---|---|
| 1 | **Browse connectors** | Opens the [Integration Marketplace](#316-integration-marketplace). |
| 2 | **Upload files** | Opens the [Upload wizard](#311-upload-wizard). |
| 3 | Table | **Source** (file name), **Connector** (Excel / CSV upload), **Datasets** (how many datasets came from it), **Last sync** (hover for the exact time), **Status** (green `active`). |

### A / E / F. Overview, steps and output

Every upload creates a data-source record named after the file. Check this page when you need to know *which file* a dataset came from and when it last arrived. To add a source, click **Upload files** and follow [3.11](#311-upload-wizard).

### G. Scenario

*IT services.* The delivery-excellence team checks that each of 12 project timesheet files arrived this week before running the utilisation dashboard.

### H / I. Errors and tips

* **No data sources yet**: upload a file. Database, API and ERP connectors are 🔵 planned for Phases 2 to 4.
* Name files consistently (for example `Sales_2025-04.xlsx`). The file name is how sources are identified here.

---

## 3.10 Data Workspace

| | |
|---|---|
| **Screen name** | Data Workspace |
| **Module** | Data |
| **Navigation path** | Sidebar → **Data Workspace** |
| **Purpose** | Find and open datasets; see their size, version, key and quality. |
| **Roles** | All roles can view. **Upload** needs `datasets.upload`. |

### B. Screen layout

![Data Workspace](images/13-data-workspace.png)

| # | Component | Description |
|---|---|---|
| 1 | **Search datasets** | Filters cards by name as you type. |
| 2 | **Upload** | Opens the Upload wizard. |
| 3 | Dataset card | Name, quality badge (green 90% or more, amber 75–89%, red below 75%), rows, columns, current version, primary key, the first six column names, and "Synced *time ago*". Click to open the [Dataset detail](#312-dataset-detail). |

### E. Steps

1. Type part of a name in **Search datasets**.
2. Click the card to open the dataset.

### G. Scenario

*Real estate.* A developer's CRM team keeps *Bookings*, *Collections* and *Inventory* datasets. Sales managers search for "Bookings" to check the current version before the weekly review.

### H / I. Errors and tips

* **No datasets**: upload a file. Viewers cannot upload.
* Give datasets business names (for example "Loan Collections") rather than file names. The name is set when the dataset is first created and cannot be changed from the screen today.

---

## 3.11 Upload wizard

| | |
|---|---|
| **Screen name** | Upload data / Import *file name* |
| **Module** | Data ingestion |
| **Navigation path** | Overview → **Upload data**; Data Sources → **Upload files**; Data Workspace → **Upload**; Dataset detail → **Upload new version** |
| **Purpose** | Bring a spreadsheet in, check it, and create a new dataset or a new version of an existing one. |
| **Roles** | Owner, Admin, Editor (`datasets.upload`) |

### A. Screen overview

The wizard has three steps: **Drop file → Configure → Summary**. It analyses the file (sheets, header row, column types and quality), suggests whether the file updates an existing dataset, and reports exactly what changed. **Nothing is ever overwritten.** Every import creates a new version.

### Step 1: Drop files

![Drop zone](images/14-upload-dropzone.png)

Drop one or more files on the dashed area, or click it to browse. Accepted: `.xlsx`, `.xls`, `.xlsm`, `.csv`, `.tsv` and `.txt`, up to 50 MB each (configurable). When you choose several files, they are processed one after another, and the wizard shows "File 1 of *n* in this batch · next: …".

A progress bar shows "Uploading *file*… *n*%", then "Analysing file: detecting sheets, headers, types and data quality…".

### Step 2a: Configure a **New dataset**

![Analysis of a new file](images/15-upload-analysis-new.png)

| # | Component | Description |
|---|---|---|
| – | Sheet selector | For workbooks with several sheets ("This workbook has 2 sheets with data…"). Click a sheet name (with its row count) to import it. Import the other sheets afterwards by uploading the same file again. |
| 1 | File summary | Rows × columns, format, size, **header on row *n*** (title rows above the header are skipped automatically in Excel files), and the quality badge. |
| 2 | Quality badges and issues | Missing values, invalid values, duplicate rows, duplicate keys, and up to six issue lines (amber warnings, red errors). |
| 3 | **New dataset** / **Update a dataset** | Choose whether this file creates version 1 of a new dataset, or adds a version to an existing one. |
| 4 | **Dataset name** | Pre-filled from the file name (underscores and hyphens become spaces). |
| 5 | **Primary key** chips | The column (or columns) that uniquely identify a record. Pre-selected when the system finds a unique ID-like column. Click chips to add or remove columns. |
| 6 | **Preview** | The first 50 rows, with each column's detected type badge and counts of empty and invalid cells. |
| 7 | **Create dataset** | Commits the import. |

Choosing a primary key also checks for duplicate keys:

![Primary key selected](images/15b-upload-primary-key.png)

**Detected types.** `date` (purple), `currency` (green), `numeric` (blue), `categorical` (amber), `identifier`, `text` and `boolean` (grey). The engine understands ₹, $ and € amounts, Indian `1,23,456.00` grouping, `(negative)` values, percentages and `dd/mm/yyyy` dates. You can correct a type later in **Columns & types**.

### Step 2b: Configure an **Update a dataset**

When the file's columns match an existing dataset (50% or more of column names), the wizard pre-selects **Update a dataset** and shows the match percentage.

![Update with column mapping](images/17-upload-update-mapping.png)

| # | Component | Description |
|---|---|---|
| 1 | **Update a dataset** | Selected. |
| 2 | **Dataset to update** | Lists datasets as "*name* · v*n* · *nn*% match". |
| 3 | **Merge (upsert)** | Matches records by primary key: adds new ones, updates changed ones, and keeps everything else. **Requires a primary key.** Suggested when the dataset has a key. |
| 4 | **Append** | Adds the file's rows to the end. Rows that already exist (same key, or an identical row when there is no key) are skipped as duplicates. |
| 5 | **Replace** | The file becomes the full dataset. Removed records are reported, and old versions stay in history. |
| 6 | **Column mapping** | For each file column, choose the dataset column it feeds, **+ New column "*name*"**, or **Ignore this column**. Names are matched automatically, ignoring case and punctuation. Dataset columns that are not in the file are listed in amber: "Not in this file (left empty for new rows)". |
| 7 | **Merge into / Append into / Replace into *dataset*** | Commits. |

If you choose **New dataset** for a file that looks like an update, the wizard warns you:

![Possible duplicate dataset warning](images/17b-duplicate-warning.png)

### Step 3: Summary

![Summary after merge](images/18-upload-summary-merge.png)

| Tile | Meaning |
|---|---|
| **New records** | Records added. |
| **Updated records** | Existing records (same key) whose values changed. |
| **Unchanged** | Existing records that were identical. For Append, this is all existing rows. |
| **Duplicates detected** | Duplicate rows inside the file, plus (for Append) rows skipped because they already existed. |
| **Not in this file (kept)** (Merge) or **Records removed** (Replace) | Existing records absent from the file. Merge keeps them; Replace removes them. |
| **Validation failures** | Cells in the file that could not be read as their column type. They are stored as empty. |

Below the tiles: "Rows: *before* → *after* · version *n* → *n+1*", new columns, and a **Sample of updated records** with old values crossed out in red and new values in green.

| Button | Result |
|---|---|
| 1 **Open dataset** | Opens the dataset detail. |
| 2 **Auto-build a dashboard** | Generates a starter dashboard from this dataset and opens it. |
| 3 **Done** / **Next file** | Closes the wizard, or moves to the next file in the batch. |

![Summary after create](images/16-upload-summary-create.png)

### C. Fields

| Field | Description | Data type | Mandatory | Example | Validation |
|---|---|---|---|---|---|
| File | Spreadsheet to import | File | Yes | `Sales_2025-04.xlsx` | Supported extension; at most 50 MB; not empty; must contain a table |
| Sheet | Worksheet to import | Choice | Yes (first sheet by default) | `Collections` | Must contain data |
| Destination | New dataset or Update a dataset | Choice | Yes | Update | Update needs at least one dataset |
| Dataset name | Name of a new dataset | Text | Yes for New | `Loan Collections` | Must not be blank; must be unique in the organisation |
| Dataset to update | Target dataset | Dropdown | Yes for Update | `Sales · v2 · 100% match` | Must be chosen |
| Mode | Merge, Append or Replace | Radio | Yes for Update | Merge | Merge needs a primary key |
| Primary key | Unique record identifier | Multi-select chips | Required for Merge; recommended otherwise | `Loan ID` | Key columns must exist in the dataset |
| Column mapping | File → dataset columns | Dropdown per column | No (auto-mapped) | `Txn Amt → Amount` | Choose a column, a new column, or Ignore |

### E. Step-by-step: monthly update by merge

1. Open the dataset and click **Upload new version** (or use any **Upload** button).
2. Drop the new month's file.
3. Confirm **Update a dataset** and the right **Dataset to update**.
4. Choose **Merge (upsert)**. Make sure the **Primary key** chip (for example `Order ID`) is selected.
5. Check the **Column mapping**. Map renamed columns, and set unwanted columns to **Ignore this column**.
6. Click **Merge into *dataset***.
7. Read the **Summary**. Check that New and Updated are what you expected, and that **Validation failures** is 0.
8. Click **Done**.

### F. Expected output

A new dataset version. Dashboards that use the dataset show the new data immediately. A sync-log entry appears in **Automation**, and audit entries are written.

### G. Business scenario

*Retail and distribution.* At month-end the distributor uploads `Sales_update_Apr2025.xlsx`. The merge reports **131 new**, **25 updated** (price corrections), **60 unchanged** and **5 duplicates** in the file, so the controller knows exactly what changed before the dashboard is shared.

### H. Error handling

![Unsupported file](images/14b-upload-error.png)

| Message | Cause | Corrective action |
|---|---|---|
| **Unsupported file type. Upload .xlsx, .xls, .csv or .tsv files.** | For example a PDF or Word file. | Save the data as Excel or CSV. |
| **File has .xlsx extension but is not a valid Excel workbook** | The file is corrupt or renamed. | Re-save it from Excel. |
| **The file is empty** | 0 bytes or blank. | Check the export. |
| **File exceeds the 50 MB limit** | The file is too large. | Split it by period, or ask IT to raise `NOVARQ_MAX_UPLOAD_MB`. |
| **No tabular data found in the file** | No header or data rows were detected. | Make sure the sheet has a header row and data. |
| **Could not decode text file** | Unusual text encoding. | Save the CSV as UTF-8. |
| **A dataset named '*X*' already exists…** | The name is already in use. | Choose another name, or use **Update a dataset**. |
| **Merge needs a primary key to match records…** | No key selected. | Select a key, or use Append or Replace. |
| **Primary key column(s) not in dataset: *X*** | The key column is not in the target dataset. | Map the column, or choose another key. |
| **Something went wrong on our side. The error was logged.** (when uploading a CSV) | ⚠️ Known issue: a **CSV** with a title line above the header. | Delete the title lines in the CSV, or save the file as `.xlsx`. See [Known issues](10-troubleshooting-and-faq.md#known-issues-in-the-current-build). |
| **Something went wrong on our side…** (when committing a Merge or Replace) | ⚠️ Known issue: a matched record has an empty cell. | Fill blanks (for example with "Unknown"), or use **Append**. See [Known issues](10-troubleshooting-and-faq.md#known-issues-in-the-current-build). |

![CSV with a title row](images/14c-upload-csv-title-row-error.png)

### I. Tips

* Always set a **primary key** on transactional data (Order ID, Invoice No, Loan ID, Employee ID). It enables Merge, duplicate-key checks and record-level change tracking.
* Use **Merge** for monthly files that contain corrections, **Append** for new-only transaction logs, and **Replace** for full snapshots such as stock-on-hand or an employee master.
* Keep column names stable from month to month. Renamed columns must be mapped by hand.
* Rows with an empty primary key are dropped during a keyed import, and duplicate keys within one file keep the **last** occurrence.

---

## 3.12 Dataset detail

| | |
|---|---|
| **Screen name** | *Dataset name* (Dataset detail) |
| **Module** | Data Workspace |
| **Navigation path** | Data Workspace → click a dataset (also from Overview, Data Modelling and Automation links) |
| **Purpose** | Inspect, correct, version, compare, restore and export one dataset. |
| **Roles** | View: all. Upload new version, change types and keys, restore: `datasets.upload` (Owner, Admin, Editor). Build dashboard: `dashboards.edit`. Excel and CSV export, version download: `exports.run`. Delete: `datasets.delete` (Owner, Admin). |

### B. Header and the Data tab

![Dataset detail, Data tab](images/19-dataset-data.png)

| # | Component | Description |
|---|---|---|
| – | **← Data workspace** | Back link. |
| – | Header line | Rows, columns, **version *n*** badge, quality badge, "Updated *time ago*", and the key icon with the primary-key columns. |
| 1 | **Upload new version** | Opens the Upload wizard with this dataset pre-selected. |
| 2 | **Build dashboard** | Auto-generates a dashboard from this dataset and opens it. |
| 3 | **Excel** | Downloads the current version as `.xlsx`. |
| 4 | **CSV** | Downloads the current version as `.csv`. |
| 5 | **Delete** (red bin) | Deletes the dataset and **all** its versions after you confirm. Dashboards that use it will show errors. **This cannot be undone.** |
| 6 | **Version** selector | View rows of any version ("v2 (current)", "v1"). |
| 7 | **Previous / Next** | Pages through rows 100 at a time. "Rows 1–100 of *n*" is shown. |
| – | Tabs | **Data**, **Columns & types**, **Data quality**, **Version history (*n*)**. |

### Columns & types tab

![Columns & types](images/19b-dataset-columns.png)

| Column | Description |
|---|---|
| Column | Column name. |
| Storage type | How it is stored: string, integer, number, date or boolean. |
| 1 **Business type** | Dropdown (editable for Owner, Admin, Editor): date, currency, numeric, categorical, text, boolean, identifier. It drives formatting and auto-build choices. A change is saved immediately (toast "Saved"). |
| Profile | Distinct values, filled count, min → max, and the top three values. |
| 2 **Key** | Checkbox. Tick it to make the column part of the primary key. Saved immediately. |

### Data quality tab

![Data quality](images/19c-dataset-quality.png)

* **Overall quality score** = 45% completeness + 35% validity + 20% uniqueness.
* **Completeness**: share of non-empty cells. **Validity**: share of cells that parsed as their type. **Uniqueness**: share of rows that are not exact duplicates. Bars are green at 95% or more, amber at 80–94% and red below 80%.
* **Issues** list: severity (`warning` or `error`), message and type, for example "2 missing value(s) in 'Branch'" or "1 value(s) in 'Disbursal Date' could not be parsed as the column type". Missing values are a warning when under 20% of rows and an error at 20% or more. Invalid values, duplicate keys and empty keys are always errors.

### Version history tab

![Version history and comparison](images/20-version-history.png)

| # | Component | Description |
|---|---|---|
| – | Data-change timeline | One entry per version, newest first: action (Created, Merged, Appended, Replaced, Restored v*n*), source file, date and time, user, rows, and badges (+new, updated, removed, duplicates, validation failures, quality). |
| 1 | **Details** | Opens the full change summary for that version. |
| 2 | **Download** | Downloads that version as Excel (`exports.run`). |
| 3 | **Restore** | (Not on the current version.) Confirm "Restore version *n*? This creates version *m*; nothing is deleted." The old snapshot becomes a new current version. |
| 4 | **Compare snapshots** | Choose two versions and click **Compare**. Shows Rows before → after, Added, Changed and Removed, and any new columns. Records are matched by primary key (or by whole row when there is no key). |

![Version details](images/20b-version-details.png)

### C. Fields

| Field | Data type | Mandatory | Example | Validation |
|---|---|---|---|---|
| Version (Data tab) | Dropdown | No | `v1` | Existing versions |
| Business type | Dropdown | No | `currency` | One of the seven business types. It changes how the column is treated and formatted, not how it is stored |
| Key | Checkbox | No | ticked on `Loan ID` | Must be an existing column |
| Compare base / target | Dropdowns | Yes, to compare | `v1 → v2` | Needs at least two versions |

### D. Buttons and actions

See the tables above. In addition: **Previous / Next** page through rows, and **Compare** is disabled when there is only one version.

### E. Step-by-step: investigate a number that changed

1. Open the dataset and the **Version history** tab.
2. In **Compare snapshots**, choose the previous version → the current version, and click **Compare**.
3. Click **Details** on the latest version to see sample updated records with their old and new values.
4. If the update was wrong, click **Restore** on the previous version and confirm. Dashboards immediately show the restored data.

### F. Expected output

An auditable explanation of the change, and if needed a restored version, with nothing deleted.

### G. Business scenario

*Banking and financial services.* An internal auditor (Viewer) asks why the March loan book total moved after the April upload. The MIS executive compares v3 → v4 and shows that 25 accounts were restructured, with old and new outstanding amounts listed.

### H. Error handling

| Message | Cause | Action |
|---|---|---|
| **That version is already current** | You tried to restore the current version. | Choose an older version. |
| **Invalid column type change: *col* -> *type*** | The column no longer exists, or the type is not one of the seven. | Reload the page and try again. To change how values are *stored* (for example text into dates), fix the source file and upload a new version. |
| **Unknown column(s): …** | The column was removed in a newer version. | Reload the page. |
| **Dataset not found** | The dataset was deleted, or it belongs to another organisation. | Go back to Data Workspace. |

### I. Tips

* Restore is safe. It never deletes history, so use it freely to recover from a bad upload.
* Download a historical version (**Download** in the timeline) to answer "what did we report last quarter?".
* Delete is permanent. Prefer leaving old datasets in place unless they contain data that must be removed.

---

## 3.13 Data Modelling

| | |
|---|---|
| **Screen name** | Data Modelling |
| **Module** | Data modelling |
| **Navigation path** | Sidebar → **Data Modelling** |
| **Status** | 🟡 Partial |
| **Roles** | All |

![Data Modelling](images/21-data-modelling.png)

### What works today

* A card for each dataset with its primary key ("Key: …" or "No primary key set") and its identifier and key columns as badges. Click a card to open the dataset.
* **Calculated measures** are available in the dashboard builder ([3.7](#37-dashboard-builder-edit-mode)).

### What is planned (Phase 2)

A visual join builder (inner, left, right, full outer and union), relationships such as Sales.Customer ID → Customers.Customer ID, group-by, pivot and unpivot, and type conversions. Until then, a widget reads **one** dataset. To combine data, prepare a combined sheet in Excel before uploading.

### Tip

Use this page to check that every dataset you plan to relate later has a primary key set.

---

## 3.14 AI Insights

| | |
|---|---|
| **Screen name** | AI Insights |
| **Status** | 🔵 Planned (Phase 3) |
| **Navigation path** | Sidebar → **AI Insights** |

![AI Insights](images/22-ai-insights.png)

This page only describes the planned copilot. **No AI functionality is available today.** No questions can be asked, and no AI-generated numbers are produced. See [Automation and AI User Guide](07-automation-and-ai.md).

---

## 3.15 Automation

| | |
|---|---|
| **Screen name** | Automation |
| **Module** | Synchronisation logs |
| **Navigation path** | Sidebar → **Automation**, or Overview → **All logs** |
| **Status** | 🟡 Partial: logs only |
| **Roles** | All |

![Automation](images/23-automation.png)

### What it shows

The last 100 synchronisation runs. Each upload commit creates one entry with:

* a status icon: green tick for succeeded, red cross for failed, amber clock for running or queued;
* the dataset name (link), the **trigger** badge (`upload`) and the **status** badge;
* the first log message, for example "merge from Loan_Collections_update_Apr2025.csv: +15 new, 3 updated, 0 duplicates", or the error;
* the finish time.

The page refreshes itself every 15 seconds.

### What is planned

Scheduled refresh, retries and failure notifications for connectors (Phase 2). There is no way to create a workflow, trigger, schedule or rule today. See [Automation and AI User Guide](07-automation-and-ai.md).

---

## 3.16 Integration Marketplace

| | |
|---|---|
| **Screen name** | Integration Marketplace |
| **Navigation path** | Sidebar → **Integration Marketplace**, or Data Sources → **Browse connectors** |
| **Status** | 🟡 Partial: catalogue only |
| **Roles** | All |

![Integration Marketplace](images/24-marketplace.png)

| # | Component | Description |
|---|---|---|
| 1 | **Search connectors** | Filters by name or category. |
| 2 | **Available** badge | Shown only on **Excel / CSV upload**. Every other card shows **Phase 2**, **Phase 3** or **Phase 4**. |
| – | Card | Short code, name, description, **Auth** type (none, credentials, OAuth2, API key) and "*n* configured" when in use. |

Categories and connectors: **Files** (Excel / CSV upload ✅; JSON / XML, Google Sheets and SFTP: Phase 2; PDF tables: Phase 3), **Databases** (PostgreSQL, MySQL and SQLite: Phase 2; SQL Server, Oracle and MongoDB: Phase 3), **Warehouses** (Redshift, Snowflake and BigQuery: Phase 3), **APIs** (REST: Phase 2; GraphQL and Webhooks: Phase 3), **ERP** (SAP, Oracle ERP, Dynamics 365, Tally and Odoo: Phase 4), **Accounting** (QuickBooks: Phase 4), **CRM** (Salesforce, HubSpot and Zoho CRM: Phase 4).

Cards cannot be clicked or configured today.

![Full catalogue](images/24b-marketplace-full.png)

---

## 3.17 Administration

| | |
|---|---|
| **Screen name** | Administration |
| **Module** | User and access management |
| **Navigation path** | Sidebar → **Administration** |
| **Purpose** | Manage members and roles, and review the audit trail. |
| **Roles** | **Users** tab: view needs `users.view` (Owner, Admin, Editor); changes need `org.manage` (Owner, Admin). **Roles & permissions**: all. **Audit log** tab: `audit.view` (Owner, Admin). |

### Users tab

![Users](images/25-admin-users.png)

| # | Component | Description |
|---|---|---|
| 1 | **Add user** | Opens the Add user dialog (Owner, Admin). |
| 2 | **Role** dropdown | Change a member's role. The change is saved immediately (toast "User updated"). You cannot change your own role. |
| 3 | **Status** badge | Click **Active** or **Deactivated** to toggle. Deactivating signs the user out everywhere and blocks sign-in. You cannot deactivate yourself. |
| 4 | **Roles & permissions** tab | Permission matrix. |
| 5 | **Audit log** tab | Activity history (Owner and Admin only). |
| – | Columns | Name and email, Role, **Last sign-in** ("never" until their first sign-in), Status. |

Users without `users.view` (Viewers) see "You don't have permission to view members.":

![Viewer view of Administration](images/33-viewer-admin.png)

### Add user dialog

![Add user](images/26-add-user.png)

| # | Field | Description | Data type | Mandatory | Example | Validation |
|---|---|---|---|---|---|---|
| 1 | Full name | Member's name | Text | Yes | `Priya Sharma` | At least 1 character |
| 2 | Email | Sign-in email | Email | Yes | `priya.finance@example.com` | Valid; not already used by any account |
| 3 | Role | Owner, Admin, Editor or Viewer, with descriptions | Dropdown | Yes (defaults to Viewer) | `Admin · Manage users, data and dashboards` | Only an Owner can add an Owner |
| 4 | Temporary password | First password | Text (visible) | Yes | `Welcome@123` | 8 to 128 characters |

Click **Add user**. The toast says "*email* added. Share the temporary password with them securely." The user can change it in **Settings**.

### Roles & permissions tab

![Roles and permissions](images/27-roles.png)

A read-only matrix of the 10 permissions against the 4 roles. See [Role-Based Manuals](04-role-based-manuals.md#42-permission-matrix). Custom roles are 🔵 planned (Phase 3).

### Audit log tab

![Audit log](images/28-audit-log.png)

The latest 200 events, newest first: an action badge (`user.login`, `upload.staged`, `dataset.create`, `dataset.merge`, `dataset.append`, `dataset.replace`, `dataset.updated`, `dataset.restored`, `dataset.exported`, `dataset.deleted`, `calculated_field.created`, `dashboard.created`, `dashboard.generated`, `dashboard.saved`, `dashboard.duplicated`, `dashboard.deleted`, `dashboard.exported`, `user.created`, `user.updated`, `user.password_changed`, `org.created` and `org.updated`), the user's email (or "system"), details, and the date and time.

### E. Step-by-step: onboard a new team member

1. **Administration → Users → Add user**.
2. Enter their name and work email, and choose the least powerful **Role** that lets them do their job.
3. Type a temporary password and click **Add user**.
4. Send the password through a separate channel (for example a phone call). Ask them to change it in **Settings** after their first sign-in.

### H. Error handling

| Message | Cause | Action |
|---|---|---|
| **A user with this email already exists** | The email is already registered (in any organisation). | Use a different email address. |
| **Only an owner can add another owner** / **Only an owner can change owner roles** | An Admin tried to create or change an Owner. | Ask an Owner. |
| **The organisation needs at least one owner** | Demoting the last active Owner. | Promote someone else to Owner first. |
| **You cannot deactivate yourself** | Self-deactivation. | Ask another Owner or Admin. |

### I. Tips

* Review **Last sign-in** monthly and deactivate leavers the same day they leave. Users cannot be deleted, only deactivated, which preserves the audit trail.
* Keep at least two Owners.

---

## 3.18 Settings

| | |
|---|---|
| **Screen name** | Settings |
| **Navigation path** | Sidebar → **Settings** |
| **Purpose** | Organisation preferences and your own password. |
| **Roles** | Organisation fields are editable with `org.manage` (Owner, Admin) and read-only for others. **Change password**: everyone. |

![Settings](images/29-settings.png)

### C. Fields

| # | Field | Description | Data type | Mandatory | Example | Validation / status |
|---|---|---|---|---|---|---|
| 1 | Name | Organisation name | Text | Yes | `NOVARQ Demo Industries` | 2 to 200 characters |
| 2 | Financial year starts in | First month of the financial year | Dropdown (January to December) | Yes | `April` | ✅ Drives financial-year grouping, FY presets and labels (for example FY2024-25; January gives FY2024) |
| 3 | Currency | Display currency | Dropdown | Yes | `INR` | INR, USD, EUR, GBP, AED or SGD. ✅ Drives currency formatting (INR uses lakh and crore). It does not convert values. |
| 4 | Time zone | Organisation time zone | Text | No | `Asia/Kolkata` | 🟡 Saved, but not used by any calculation or display yet |
| 5 | Data retention (days) | How long to keep versions | Number | No | empty | 🟡 Saved, but **not enforced**. All versions are kept regardless. |
| – | Current password | Your password | Password | Yes, to change | | Must be correct |
| – | New password | New password | Password | Yes, to change | | At least 8 characters (the button stays disabled until then) |

### D. Buttons

| Button | Result |
|---|---|
| 6 **Save organisation settings** | Toast "Organisation settings saved". Formatting refreshes across the app. |
| 7 **Update password** | Toast "Password changed. Other sessions were signed out." You stay signed in on this device. |

### H. Errors

| Message | Cause | Action |
|---|---|---|
| **Current password is incorrect** | A typo. | Retype it. |
| Fields greyed out | Your role lacks `org.manage`. | Ask an Owner or Admin. |

### I. Tips

* Set the financial-year month **before** building dashboards, and avoid changing it mid-year, because FY labels and presets shift for everyone.
* Changing the currency changes only the symbol and formatting, not the stored numbers.
