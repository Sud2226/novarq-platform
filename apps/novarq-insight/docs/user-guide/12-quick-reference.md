# 12. Quick Reference Guide

[← Guide index](README.md)

## Where is it?

| I want to… | Go to |
|---|---|
| See if today's data is fresh and clean | **Overview** |
| Open a dashboard | **Dashboards** → click a card |
| Get a PDF or Excel of a dashboard | Dashboard → **Export**, or **Reports** → **PDF / Excel** |
| Upload a file | **Upload data** (Overview), **Upload files** (Data Sources), **Upload** (Data Workspace) |
| Update an existing dataset | Data Workspace → dataset → **Upload new version** |
| See what changed in an upload | Dataset → **Version history** → **Details** |
| Compare two versions | Dataset → Version history → **Compare snapshots** |
| Undo a bad upload | Dataset → Version history → **Restore** |
| Fix a column's type or set a key | Dataset → **Columns & types** |
| Check data quality | Dataset → **Data quality** |
| Check whether imports succeeded | **Automation** |
| Add or deactivate a user, or change a role | **Administration → Users** (Owner, Admin) |
| See who did what | **Administration → Audit log** (Owner, Admin) |
| Change the FY start month or currency | **Settings** (Owner, Admin) |
| Change my password | **Settings → Change password** |
| Sign out | Click your name (bottom left) → **Sign out** |

## Who can do what

| | Owner | Admin | Editor | Viewer |
|---|:-:|:-:|:-:|:-:|
| View dashboards and data | ✅ | ✅ | ✅ | ✅ |
| Export | ✅ | ✅ | ✅ | ✅ |
| Upload, update and restore data | ✅ | ✅ | ✅ | – |
| Build and edit dashboards | ✅ | ✅ | ✅ | – |
| Delete dashboards and datasets | ✅ | ✅ | – | – |
| Manage users and settings | ✅ | ✅ (not Owners) | – | – |
| Audit log | ✅ | ✅ | – | – |

## Upload modes

| Mode | Use for | Key | Old records not in the file |
|---|---|---|---|
| **Create** | First upload | Recommended | – |
| **Merge** | New + corrected records | **Required** | Kept |
| **Append** | New-only logs | Optional | Kept (existing rows skipped as duplicates) |
| **Replace** | Full snapshots | Optional | Removed (still in history) |
| **Restore** | Undo | – | Earlier snapshot becomes current |

## Dashboard controls

| Action | How |
|---|---|
| Change period | Date range dropdown (12 presets plus Custom) |
| Filter everything by a category | Click it in a chart → a chip appears |
| Drill into a month or quarter | Click the time point or bar |
| Clear filters | **Reset filters**, or **×** on a chip |
| See the records behind a chart | Hover → table icon (**View underlying data**) |
| Reload the data | Circular arrows (Refresh) |

## Builder shortcuts

| Key | Action |
|---|---|
| Ctrl+Z | Undo |
| Ctrl+Y or Ctrl+Shift+Z | Redo |
| Delete / Backspace | Delete the selected widget |
| Double-click a page tab | Rename the page |

## Components (19)

**Metrics:** KPI card · Gauge · Progress
**Charts:** Column · Bar · Stacked column · Line · Area · Stacked area · Pie · Donut · Waterfall · Funnel · Scatter · Heatmap
**Tables:** Data grid · Pivot table
**Content:** Text block · Image

## Measures and time grains

**Aggregations:** Sum · Average · Count · Distinct count · Minimum · Maximum · Median · Calculated
**Grains:** Hour · Day · Week · Month · Quarter · Year · Financial quarter · Financial year
**Formula functions:** SUM · AVG · MIN · MAX · COUNT · COUNTD · ROUND · ABS · NULLIF · COALESCE
**Example:** `(SUM([Revenue]) - SUM([Cost])) / NULLIF(SUM([Revenue]), 0)`

## Quality score

`Score = 45% completeness + 35% validity + 20% uniqueness` · Badge: green ≥ 90 · amber 75–89 · red < 75

## Top 5 fixes

| Problem | Fix |
|---|---|
| CSV upload says "Something went wrong" | Remove the title lines above the header, or save as `.xlsx` |
| Merge says "Something went wrong" | Fill blank cells in matched records, or use Append |
| KPI "Pick a date range to compare" | Choose a date range other than All time |
| Numbers doubled | Restore the previous version; re-upload with Merge and a key |
| Can't see Upload or Edit | You are a Viewer. Ask your Admin |

## Status of the menu items

✅ Overview · Dashboards · Reports · Data Sources (files) · Data Workspace · Administration · Settings
🟡 Data Modelling (calculated fields only) · Automation (logs only) · Integration Marketplace (catalogue only)
🔵 AI Insights (Phase 3)

**Demo login:** `demo@example.com` / `Demo@12345` (when the demo seed is enabled)
