"""Graph validation and versioned persistence of workflow definitions."""
from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.engine.catalog import CATALOG_BY_TYPE
from app.models import Workflow, WorkflowVersion, WorkflowNode, WorkflowEdge


def validate_graph(graph: dict) -> list[str]:
    errors = []
    nodes = graph.get("nodes") or []
    edges = graph.get("edges") or []
    ids = [n.get("id") for n in nodes]
    if len(ids) != len(set(ids)):
        errors.append("Duplicate node ids")
    if len(nodes) > 200:
        errors.append("Too many nodes (max 200)")
    for n in nodes:
        if n.get("type") not in CATALOG_BY_TYPE:
            errors.append(f"Unknown node type {n.get('type')!r}")
    starts = [n for n in nodes if n.get("type") == "trigger.start"]
    if len(starts) != 1:
        errors.append("Workflow needs exactly one Start trigger")
    idset = set(ids)
    for e in edges:
        if e.get("source") not in idset or e.get("target") not in idset:
            errors.append(f"Edge {e.get('id')} references a missing node")
    # cycle check (loops are modelled by logic.loop, not by back-edges)
    adj = {i: [] for i in idset}
    for e in edges:
        if e.get("source") in adj:
            adj[e["source"]].append(e.get("target"))
    state = {}

    def dfs(u):
        state[u] = 1
        for v in adj.get(u, []):
            if state.get(v) == 1:
                return True
            if state.get(v) is None and dfs(v):
                return True
        state[u] = 2
        return False
    if any(state.get(i) is None and dfs(i) for i in idset):
        errors.append("Workflow graph contains a cycle; use a Loop node for repetition")
    return errors


def clean_graph(graph: dict) -> dict:
    nodes = [{"id": n["id"], "type": n["type"], "position": {"x": float(n.get("position", {}).get("x", 0)),
                                                             "y": float(n.get("position", {}).get("y", 0))},
              "data": {"label": (n.get("data") or {}).get("label") or CATALOG_BY_TYPE[n["type"]]["label"],
                       "config": (n.get("data") or {}).get("config") or {}}} for n in graph.get("nodes", [])]
    edges = [{k: e[k] for k in ("id", "source", "target", "sourceHandle", "label") if e.get(k) is not None}
             for e in graph.get("edges", [])]
    for e in edges:
        e.setdefault("id", f"e_{e['source']}_{e['target']}_{e.get('sourceHandle') or 'd'}")
    return {"nodes": nodes, "edges": edges}


def save_version(db: Session, wf: Workflow, graph: dict, user_id=None, note=None) -> WorkflowVersion:
    errors = validate_graph(graph)
    if errors:
        raise HTTPException(422, {"message": "Invalid workflow", "errors": errors})
    graph = clean_graph(graph)
    last = db.scalar(select(func.max(WorkflowVersion.version)).where(WorkflowVersion.workflow_id == wf.id)) or 0
    v = WorkflowVersion(org_id=wf.org_id, workflow_id=wf.id, version=last + 1, graph=graph, note=note,
                        created_by=user_id)
    db.add(v)
    db.flush()
    for n in graph["nodes"]:
        db.add(WorkflowNode(org_id=wf.org_id, version_id=v.id, node_key=n["id"], type=n["type"],
                            label=n["data"]["label"], config=n["data"]["config"], position_x=n["position"]["x"],
                            position_y=n["position"]["y"]))
    for e in graph["edges"]:
        db.add(WorkflowEdge(org_id=wf.org_id, version_id=v.id, edge_key=e["id"], source_key=e["source"],
                            target_key=e["target"], source_handle=e.get("sourceHandle"), label=e.get("label")))
    wf.current_version_id = v.id
    db.flush()
    return v
