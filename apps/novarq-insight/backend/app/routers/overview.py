from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user, require
from ..models import Connector, Dashboard, DataRefreshJob, Dataset, DatasetVersion, DataSource, User

router = APIRouter(prefix="/api", tags=["overview"])

CONNECTORS = [
    # key, name, category, auth, status, phase, description
    ("file_upload", "Excel / CSV upload", "Files", "none", "available", 1, "Upload .xlsx, .xls, .csv and .tsv files with versioning"),
    ("json_file", "JSON / XML files", "Files", "none", "planned", 2, "Semi-structured file ingestion"),
    ("google_sheets", "Google Sheets", "Files", "oauth2", "planned", 2, "Sync spreadsheets from Google Drive"),
    ("pdf_tables", "PDF tables", "Files", "none", "planned", 3, "Extract structured tables from PDFs"),
    ("sftp", "SFTP drop folder", "Files", "credentials", "planned", 2, "Pick up files arriving on SFTP"),
    ("postgresql", "PostgreSQL", "Databases", "credentials", "planned", 2, "Read-only queries and scheduled extracts"),
    ("mysql", "MySQL", "Databases", "credentials", "planned", 2, "Read-only queries and scheduled extracts"),
    ("sqlserver", "Microsoft SQL Server", "Databases", "credentials", "planned", 3, ""),
    ("oracle", "Oracle Database", "Databases", "credentials", "planned", 3, ""),
    ("mongodb", "MongoDB", "Databases", "credentials", "planned", 3, ""),
    ("sqlite", "SQLite", "Databases", "none", "planned", 2, ""),
    ("redshift", "Amazon Redshift", "Warehouses", "credentials", "planned", 3, ""),
    ("snowflake", "Snowflake", "Warehouses", "credentials", "planned", 3, ""),
    ("bigquery", "Google BigQuery", "Warehouses", "oauth2", "planned", 3, ""),
    ("rest_api", "REST API", "APIs", "api_key", "planned", 2, "Pull JSON from any REST endpoint"),
    ("graphql", "GraphQL API", "APIs", "api_key", "planned", 3, ""),
    ("webhook", "Webhooks", "APIs", "api_key", "planned", 3, "Push records into a dataset"),
    ("sap", "SAP", "ERP", "credentials", "planned", 4, ""),
    ("oracle_erp", "Oracle ERP", "ERP", "oauth2", "planned", 4, ""),
    ("dynamics365", "Microsoft Dynamics 365", "ERP", "oauth2", "planned", 4, ""),
    ("tally", "Tally", "ERP", "credentials", "planned", 4, ""),
    ("odoo", "Odoo", "ERP", "api_key", "planned", 4, ""),
    ("quickbooks", "QuickBooks", "Accounting", "oauth2", "planned", 4, ""),
    ("salesforce", "Salesforce", "CRM", "oauth2", "planned", 4, ""),
    ("hubspot", "HubSpot", "CRM", "oauth2", "planned", 4, ""),
    ("zoho_crm", "Zoho CRM", "CRM", "oauth2", "planned", 4, ""),
]


def seed_connectors(db: Session) -> None:
    existing = {c.key: c for c in db.scalars(select(Connector)).all()}
    for key, name, cat, auth, status, phase, desc in CONNECTORS:
        c = existing.get(key) or Connector(key=key)
        c.name, c.category, c.auth_type, c.status, c.phase, c.description = name, cat, auth, status, phase, desc
        db.add(c)
    db.commit()


@router.get("/connectors")
def connectors(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Connector).order_by(Connector.phase, Connector.category, Connector.name)).all()
    counts = dict(db.execute(select(DataSource.connector_key, func.count()).where(DataSource.org_id == user.org_id).group_by(DataSource.connector_key)).all())
    return [{"key": c.key, "name": c.name, "category": c.category, "auth_type": c.auth_type, "status": c.status, "phase": c.phase,
             "description": c.description, "configured": counts.get(c.key, 0)} for c in rows]


@router.get("/data-sources")
def data_sources(user: User = Depends(require("datasets.view")), db: Session = Depends(get_db)):
    rows = db.execute(
        select(DataSource, Connector.name, func.count(Dataset.id))
        .join(Connector, Connector.key == DataSource.connector_key)
        .outerjoin(Dataset, Dataset.data_source_id == DataSource.id)
        .where(DataSource.org_id == user.org_id).group_by(DataSource.id, Connector.name).order_by(DataSource.created_at.desc())
    ).all()
    return [{"id": s.id, "name": s.name, "connector_key": s.connector_key, "connector_name": cn, "status": s.status,
             "last_sync_at": s.last_sync_at, "created_at": s.created_at, "dataset_count": n} for s, cn, n in rows]


@router.get("/jobs")
def jobs(limit: int = Query(50, le=200), user: User = Depends(require("datasets.view")), db: Session = Depends(get_db)):
    rows = db.execute(
        select(DataRefreshJob, Dataset.name).outerjoin(Dataset, Dataset.id == DataRefreshJob.dataset_id)
        .where(DataRefreshJob.org_id == user.org_id).order_by(DataRefreshJob.created_at.desc()).limit(limit)
    ).all()
    return [{"id": j.id, "dataset_id": j.dataset_id, "dataset_name": n, "trigger": j.trigger, "status": j.status, "attempts": j.attempts,
             "started_at": j.started_at, "finished_at": j.finished_at, "error": j.error, "log": j.log} for j, n in rows]


@router.get("/overview")
def overview(user: User = Depends(require("datasets.view")), db: Session = Depends(get_db)):
    org = user.org_id
    n_sources = db.scalar(select(func.count(DataSource.id)).where(DataSource.org_id == org))
    n_datasets = db.scalar(select(func.count(Dataset.id)).where(Dataset.org_id == org))
    n_dash = db.scalar(select(func.count(Dashboard.id)).where(Dashboard.org_id == org))
    rows = db.scalar(select(func.coalesce(func.sum(Dataset.row_count), 0)).where(Dataset.org_id == org))
    quality = db.scalar(select(func.avg(Dataset.quality_score)).where(Dataset.org_id == org, Dataset.quality_score.is_not(None)))
    last_sync = db.scalar(select(func.max(Dataset.last_synced_at)).where(Dataset.org_id == org))
    job_stats = dict(db.execute(select(DataRefreshJob.status, func.count()).where(DataRefreshJob.org_id == org).group_by(DataRefreshJob.status)).all())
    recent = db.execute(
        select(DatasetVersion, Dataset.name, User.full_name).join(Dataset, Dataset.id == DatasetVersion.dataset_id)
        .outerjoin(User, User.id == DatasetVersion.created_by).where(DatasetVersion.org_id == org)
        .order_by(DatasetVersion.created_at.desc()).limit(8)
    ).all()
    return {
        "data_sources": n_sources, "datasets": n_datasets, "dashboards": n_dash, "total_rows": int(rows or 0),
        "data_quality_score": round(quality, 1) if quality is not None else None, "last_sync_at": last_sync,
        "processing": {"succeeded": job_stats.get("succeeded", 0), "failed": job_stats.get("failed", 0),
                       "running": job_stats.get("running", 0) + job_stats.get("queued", 0)},
        "recent_updates": [
            {"dataset_id": v.dataset_id, "dataset_name": name, "version": v.version, "mode": v.mode, "source_filename": v.source_filename,
             "created_at": v.created_at, "by": by, "added": v.change_summary.get("added", 0), "updated": v.change_summary.get("updated", 0),
             "removed": v.change_summary.get("removed", 0), "duplicates": v.change_summary.get("duplicates_in_file", 0) + v.change_summary.get("duplicates_skipped", 0)}
            for v, name, by in recent
        ],
    }
