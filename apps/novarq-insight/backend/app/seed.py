"""Create a demo organisation with sample datasets and dashboards.

Usage: python -m app.seed [--email demo@example.com] [--password Demo@12345] [--samples ../sample_data]
Runs through the public API (in-process), so it exercises the same code paths as the UI.
"""
import argparse
from pathlib import Path

from fastapi.testclient import TestClient

from .main import app


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--email", default="demo@example.com")
    p.add_argument("--password", default="Demo@12345")
    p.add_argument("--org", default="NOVARQ Demo Industries")
    p.add_argument("--samples", default=str(Path(__file__).resolve().parents[2] / "sample_data"))
    a = p.parse_args()
    samples = Path(a.samples)
    with TestClient(app) as c:
        r = c.post("/api/auth/login", json={"email": a.email, "password": a.password})
        if r.status_code == 200:
            print(f"Demo user {a.email} already exists; nothing to do.")
            return
        r = c.post("/api/auth/register", json={"organization_name": a.org, "full_name": "Demo Owner", "email": a.email, "password": a.password})
        r.raise_for_status()
        h = {"Authorization": f"Bearer {r.json()['access_token']}"}

        def load(fname: str, name: str) -> str:
            up = c.post("/api/uploads", headers=h, files={"file": (fname, (samples / fname).read_bytes())})
            up.raise_for_status()
            res = c.post(f"/api/uploads/{up.json()['id']}/commit", headers=h, json={"mode": "create", "name": name})
            res.raise_for_status()
            return res.json()["dataset"]["id"]

        sales = load("Sales.xlsx", "Sales")
        load("Customers.csv", "Customers")
        load("Products.xlsx", "Products")
        up = c.post("/api/uploads", headers=h, files={"file": ("Sales_update_Apr2025.xlsx", (samples / "Sales_update_Apr2025.xlsx").read_bytes())})
        c.post(f"/api/uploads/{up.json()['id']}/commit", headers=h, json={"mode": "merge", "dataset_id": sales}).raise_for_status()
        d = c.post("/api/dashboards/generate", headers=h, json={"dataset_id": sales, "name": "Sales performance", "department": "Sales"}).json()
        body = {**d, "settings": {"date_preset": "this_fy"}}
        c.put(f"/api/dashboards/{d['id']}", headers=h, json=body).raise_for_status()
        print(f"Demo ready. Sign in as {a.email} / {a.password}")


if __name__ == "__main__":
    main()
