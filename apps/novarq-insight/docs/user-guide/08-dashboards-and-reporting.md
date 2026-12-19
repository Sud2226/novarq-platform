# 8. Dashboard and Reporting Guide

[← Guide index](README.md)

This guide explains how to read, build and distribute dashboards and reports. The screen mechanics are in [3.6 Dashboard viewer](03-screen-by-screen-manual.md#36-dashboard-viewer), [3.7 Dashboard builder](03-screen-by-screen-manual.md#37-dashboard-builder-edit-mode) and [3.8 Reports](03-screen-by-screen-manual.md#38-reports).

## 8.1 What exists today

| Item | Status | Notes |
|---|---|---|
| **Overview** home page | ✅ | Fixed layout. Data health tiles and headline KPIs from the most recently updated dataset. |
| **User-built dashboards** | ✅ | Any number. Each has a department label, pages and widgets. |
| **Auto-generated dashboards** | ✅ | One click from any dataset. |
| **Reports page** | ✅ | PDF or Excel for any dashboard. |
| Dashboard exports | ✅ | Visual PDF, PDF report, Excel workbook. |
| Scheduled or emailed reports | 🔵 Phase 3 | |
| PowerPoint export | 🔵 Phase 3 | |
| Live push refresh | 🔵 Phase 2 | Today, dashboards read the latest data whenever they load or you click **Refresh**. |

There are no fixed, pre-built "system reports". **Every report is a dashboard you design** (or auto-generate), and the Reports page renders it as PDF or Excel. The examples below are dashboards you can build in minutes from the bundled sample data.

## 8.2 The Overview page

| Element | Purpose | Source | Calculation | Refresh |
|---|---|---|---|---|
| Connected data sources | How many feeds exist | Uploaded files | Count of data sources | On page load |
| Datasets / rows | Size of the analytical estate | All datasets | Count, and sum of current row counts | On page load |
| Dashboards | Adoption | All dashboards | Count | On page load |
| Data quality score | Trust in the data | All datasets | Average of each dataset's current quality score | On page load |
| Latest synchronisation | Freshness | All datasets | Most recent dataset change | On page load |
| Data processing | Pipeline health | Sync jobs | Running (and queued) jobs; succeeded and failed totals | On page load |
| Important business KPIs | Headline totals | Most recently updated dataset | Sum of up to three currency columns; row count; monthly area chart of the first currency column | On page load |
| Recent data updates | Change feed | Last 8 dataset versions | Added, updated, removed and duplicates per version | On page load |

**Decisions supported:** Is the data fresh enough to present? Is any feed failing? Did yesterday's upload change more records than expected?

## 8.3 Dashboard anatomy

| Building block | Options |
|---|---|
| **Pages** | Any number; rename by double-clicking the tab. |
| **Metrics** | KPI card (value, change vs previous period or same period last year, format), Gauge (value against a target), Progress (bar towards a target). |
| **Charts** | Column, Bar (horizontal), Stacked column, Line, Area, Stacked area, Pie, Donut (shows the total), Waterfall, Funnel, Scatter (two measures), Heatmap (two dimensions). |
| **Tables** | Data grid (raw records, or grouped with up to 4 dimensions and 4 measures), Pivot table (rows × columns). |
| **Content** | Text block (headings and commentary), Image (logo from an https URL). |
| **Dimensions** | Any column. Dates can be grouped by hour, day, week, month, quarter, year, **financial quarter** or **financial year**. |
| **Measures** | Sum, Average, Count, Distinct count, Minimum, Maximum, Median, Calculated. |
| **Filters** | Dashboard date range (12 presets plus custom), widget filters (10 operators), click-to-cross-filter, drill-down on time. |
| **Appearance** | 4 palettes, custom primary colour, data labels, legend, smooth lines. |

### Calculation logic

* **Sum / Average / Median** need numeric columns. **Count** with "All records" counts rows. **Distinct count** counts unique values.
* **Financial year** labels follow the organisation's start month: April gives `FY2024-25`; January gives `FY2024`. **Financial quarter** labels look like `FY2024-25 Q1` (April–June when the year starts in April).
* **KPI comparison:**
  * *Previous period* = the same number of days immediately before the selected range. For example, 1–31 Mar is compared with the 31 days before it.
  * *Same period last year* = the same dates one year earlier.
  * The change percentage = current ÷ previous − 1.
* **Date presets** with **relative to latest data** ticked count back from the newest date in the dashboard's datasets rather than from today.
* **Calculated fields** are evaluated at the aggregated level. For example, `SUM([Revenue]) - SUM([Cost])` is computed per bar, per KPI or per table row.
* Currency amounts are formatted in the organisation currency. INR uses Indian grouping with **L** (lakh = 1,00,000) and **Cr** (crore = 1,00,00,000).

## 8.4 Filters available to report readers

| Filter | Where | Saved with the dashboard? |
|---|---|---|
| Date range preset | Filter bar | ✅ Yes, when an editor clicks Save |
| Custom range | Filter bar | ✅ Yes, when an editor clicks Save |
| Cross-filter chips | Created by clicking charts | ❌ No, they apply to the current session only |
| Drill-down | Created by clicking time buckets | ❌ No (it sets a custom range until you change it) |
| Widget filters | Builder configuration panel | ✅ Yes, they are part of the widget |

## 8.5 Export options

| Export | Scope | Filters applied | Best for |
|---|---|---|---|
| **PDF (visual snapshot)** | Current page, exactly as shown | Current range and chips (printed in the header) | Sharing "what I'm looking at" |
| **PDF report** (from the dashboard) | All pages: KPI tiles with change %, charts, tables | Current range and chips | Board packs, management review |
| **Excel workbook** (from the dashboard) | Summary sheet plus one sheet per widget | Current range and chips | Analysts, further calculation |
| **Reports → PDF / Excel** | As above | ⚠️ **All dates** unless the dashboard was saved with a *Custom* range | Quick period-agnostic packs |
| Dataset **Excel / CSV** | Whole dataset (any version) | None | Reconciliation, archiving |

## 8.6 Report catalogue: recommended dashboards

Each entry describes a dashboard you can build today with the listed configuration.

### R1. Sales performance (auto-generated) ✅

| Item | Detail |
|---|---|
| **Purpose** | Track revenue, cost, volume and order count with trends and mix. |
| **Audience** | CEO, Sales Head, Finance |
| **Data source** | *Sales* dataset (from `Sales.xlsx`, merged monthly) |
| **Filters** | Date range (default This financial year); cross-filter on Category, Channel, Region |
| **Metrics / KPIs** | Total Revenue, Total Cost, Total Quantity, Order ID count (each vs previous period); Revenue by month; Share by Category; Top Channel; Category by quarter; Category × Channel heatmap; Sales records |
| **Calculation logic** | Sums of currency columns; distinct count of Order ID; monthly and quarterly time grains |
| **Refresh** | Whenever a new version of *Sales* is imported; on page load or Refresh |
| **Export** | PDF report, Excel workbook, visual PDF |
| **Interpretation** | Rising revenue with flat order count means a rising average order value. Category share changes show mix shift. |
| **Decisions supported** | Channel investment, category focus, pricing reviews |

![Sales performance](images/06b-dashboard-last-fy.png)

### R2. Gross margin by category

| Item | Detail |
|---|---|
| **Purpose** | Profitability by category and channel |
| **Audience** | CFO, Category Managers |
| **Data** | *Sales* |
| **KPIs** | Calculated field `Gross Margin % = (SUM([Revenue]) - SUM([Cost])) / NULLIF(SUM([Revenue]), 0)`; Pivot: Category × Channel with the calculated margin |
| **Filters** | Last financial year / FY to date |
| **Decisions** | Discount policy, channel pricing |

### R3. Branch collections and NPA (lending)

| Item | Detail |
|---|---|
| **Purpose** | Monitor demand versus collections and delinquency by branch |
| **Audience** | Collections Head, Branch Managers, Risk |
| **Data** | *Loan Collections* (training sample) |
| **KPIs** | Sum of EMI Amount (demand); Sum of Collected; `Collection efficiency = SUM([Collected]) / NULLIF(SUM([EMI Amount]), 0)`; Count of loans where Status is NPA (KPI with a widget filter); Column chart of Collected by Branch; Heatmap of Branch × Status (count); Data grid of NPA accounts |
| **Interpretation** | Efficiency below about 95% or a growing NPA count in a branch triggers a field visit. |
| **Decisions** | Collection-agent allocation, branch reviews |

### R4. Customer base (from `Customers.csv`)

| Item | Detail |
|---|---|
| **Purpose** | Understand customer segments and credit exposure |
| **Audience** | Sales Head, Credit |
| **KPIs** | Distinct count of Customer ID; Sum of Credit Limit; Donut by Segment; Bar by City; Line of Onboarded On by month (count) |
| **Decisions** | Segment targeting, credit-limit policy |

### R5. Data health report (for Admins)

Use the **Overview** page together with each dataset's **Data quality** tab. Track the quality score, the last sync and failed jobs. There is no dashboard widget for system metadata today.

## 8.7 Daily, weekly and monthly management reporting

| Cadence | Who | What to do in NOVARQ | Output |
|---|---|---|---|
| **Daily** (09:30) | Operations / Sales managers | Overview → check freshness. Open the department dashboard → **Last 7 days** or **This month** → cross-filter own region. | On-screen review; visual PDF snapshot if needed |
| **Weekly** (Monday) | Department heads | Dashboard → **Last 30 days** with **relative to latest data** ticked → compare KPI change → **View underlying data** on outliers | PDF report to the team |
| **Month-end** (day 3 to 5) | Finance / MIS Editors, then CFO | Upload month files (Merge) → review change summaries → dashboards with **Last month** and **FY to date** → **Export → PDF report** and **Excel workbook** | Management pack (PDF) plus working file (Excel) |
| **Quarter / Year-end** | CFO, CEO, Board | **This quarter** / **Last financial year**; KPI **Compare with: Same period last year** | Board pack PDF |

## 8.8 Best practices for report designers

1. Put one audience on one page. Use pages for Summary, Detail and Exceptions.
2. Give every widget a clear title, and a **Description** when the logic is not obvious ("Excludes cancelled orders").
3. Use widget filters to exclude statuses such as *Cancelled* or *Returned* consistently.
4. Use **Same period last year** for seasonal businesses (retail, agri-inputs, tourism).
5. Keep pie and donut charts to 8 slices or fewer (set **Max rows / categories**).
6. Save the dashboard with the date preset most readers need.
7. Before sharing, open **Preview** and test a cross-filter and a drill-down.
