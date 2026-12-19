# API reference

Interactive OpenAPI documentation is served at **`/docs`** (Swagger UI) and **`/redoc`**. The machine-readable schema is at `/openapi.json`. All endpoints except register, login and health need `Authorization: Bearer <token>`.

## Auth & organisation
| Method | Path | Permission | Description |
|---|---|---|---|
| POST | `/api/auth/register` | – | Create organisation + owner, returns token |
| POST | `/api/auth/login` | – | Email/password login |
| GET | `/api/auth/me` | any | Current user, role, permissions, organisation |
| POST | `/api/auth/logout-all` | any | Revoke all sessions |
| POST | `/api/auth/change-password` | any | Change password (revokes other sessions) |
| GET/PATCH | `/api/org` | `org.manage` to edit | Organisation settings (FY start, currency…) |
| GET | `/api/org/roles` | any | Roles and permissions |
| GET/POST | `/api/org/users` | `users.view` / `org.manage` | List / add members |
| PATCH | `/api/org/users/{id}` | `org.manage` | Change role, deactivate |
| GET | `/api/org/audit` | `audit.view` | Audit trail |

## Data
| Method | Path | Description |
|---|---|---|
| POST | `/api/uploads` | Multipart `file`. Returns sheets, columns, types, preview, quality, matches |
| POST | `/api/uploads/{id}/commit` | `{mode, sheet, dataset_id?, name?, primary_key?, mapping?}` → new version + change summary |
| DELETE | `/api/uploads/{id}` | Discard a staged upload |
| GET | `/api/datasets` · `/api/datasets/{id}` | List / detail (columns, stats, quality, calculated fields) |
| PATCH/DELETE | `/api/datasets/{id}` | Rename, primary key, business column types / delete |
| GET | `/api/datasets/{id}/rows?version=&offset=&limit=` | Paginated records of any version |
| GET | `/api/datasets/{id}/versions` | Version history with change summaries |
| GET | `/api/datasets/{id}/compare?base=&target=` | Snapshot comparison |
| POST | `/api/datasets/{id}/versions/{v}/restore` | Restore as a new version |
| GET | `/api/datasets/{id}/export?format=csv\|xlsx&version=` | Download |
| POST | `/api/datasets/{id}/query` | Run a `QuerySpec` |
| GET | `/api/datasets/{id}/columns/{col}/values` | Distinct values (filters) |
| POST/DELETE | `/api/datasets/{id}/calculated-fields` | Manage calculated measures |
| GET | `/api/data-sources` · `/api/connectors` · `/api/jobs` · `/api/overview` | Sources, marketplace catalog, sync logs, home stats |

### QuerySpec
```json
{
  "dimensions": [{"column": "Order Date", "grain": "fiscal_year"}, {"column": "Region"}],
  "measures": [{"column": "Revenue", "agg": "sum"}, {"agg": "expr", "expression": "SUM([Revenue]) - SUM([Cost])", "alias": "Profit"}],
  "filters": [{"column": "Status", "op": "neq", "value": "Cancelled"}],
  "date_range": {"column": "Order Date", "start": "2024-04-01", "end": "2025-03-31"},
  "compare": "previous_year",
  "sort": [{"field": "Profit", "dir": "desc"}],
  "limit": 100
}
```
Aggregations: `sum avg min max count count_distinct median expr calc`. Grains: `hour day week month quarter year fiscal_quarter fiscal_year`. Operators: `eq neq in not_in gt gte lt lte contains between is_null not_null`.

## Dashboards
| Method | Path | Description |
|---|---|---|
| GET/POST | `/api/dashboards` | List / create |
| POST | `/api/dashboards/generate` | Auto-build from a dataset |
| GET/PUT/DELETE | `/api/dashboards/{id}` | Load / save full layout (pages, widgets, settings) / delete |
| POST | `/api/dashboards/{id}/duplicate` | Copy |
| POST | `/api/widget-data` | `{widget_type, config, runtime}` → data for one widget |
| POST | `/api/dashboards/{id}/export/pdf` · `/export/xlsx` | `{runtime}` → file |
