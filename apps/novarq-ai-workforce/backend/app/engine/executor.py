"""Durable graph execution engine.

The workflow graph (nodes + edges, React Flow shape) is executed as a DAG:
- a node runs when all incoming edges are resolved and at least one fired; ready nodes run concurrently (parallel);
- branching nodes return `_branch` and only edges with that source handle fire (if/else, approvals, validation);
- failures retry with backoff (node `retries` or workflow retry_config); per-node timeouts; an `error` handle edge
  catches failures, otherwise `continue_on_error` or the execution fails;
- `logic.loop` runs its `body` sub-graph once per item;
- `approval.request` persists state and pauses; the execution resumes when the approval is decided.
State is stored in workflow_executions.state after every step, so executions survive worker restarts.
"""
import json
import re
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutTimeout
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.models import WorkflowExecution, WorkflowVersion, Workflow, ExecutionLog, DigitalEmployee
from app.services.audit import audit, notify

TEMPLATE_RE = re.compile(r"\{\{\s*([^}]+?)\s*\}\}")


class WaitForApproval(Exception):
    def __init__(self, approval_id: str):
        self.approval_id = approval_id


class PolicyViolation(Exception):
    pass


def _lookup(path: str, scope: dict) -> Any:
    cur: Any = scope
    for part in path.split("."):
        if part == "":
            continue
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, list) and part.lstrip("-").isdigit():
            idx = int(part)
            cur = cur[idx] if -len(cur) <= idx < len(cur) else None
        elif part == "length" and isinstance(cur, list):
            cur = len(cur)
        else:
            return None
        if cur is None:
            return None
    return cur


def render(value: Any, scope: dict) -> Any:
    """Resolve {{path}} templates. Pure lookup, no code evaluation (safe against injected expressions)."""
    if isinstance(value, str):
        m = TEMPLATE_RE.fullmatch(value.strip())
        if m:
            return _lookup(m.group(1), scope)
        return TEMPLATE_RE.sub(lambda mm: "" if (v := _lookup(mm.group(1), scope)) is None else
                               (json.dumps(v, default=str) if isinstance(v, (dict, list)) else str(v)), value)
    if isinstance(value, dict):
        return {k: render(v, scope) for k, v in value.items()}
    if isinstance(value, list):
        return [render(v, scope) for v in value]
    return value


def _trim(obj: Any, limit: int = 4000) -> Any:
    s = json.dumps(obj, default=str)
    if len(s) <= limit:
        return json.loads(s)
    return {"_truncated": True, "preview": s[:limit]}


class NodeContext:
    def __init__(self, db: Session, execution: WorkflowExecution, workflow: Workflow, node: dict, scope: dict,
                 engine: "Engine"):
        self.db = db
        self.execution = execution
        self.workflow = workflow
        self.org_id = execution.org_id
        self.node = node
        self.scope = scope
        self.engine = engine

    @property
    def node_key(self) -> str:
        return self.node["id"]

    def log(self, message: str, level: str = "info", data: Optional[dict] = None):
        self.engine.log(self.node, message, level=level, data=data or {})

    def approved_upstream(self) -> bool:
        return any(o.get("approved") is True for o in self.scope["nodes"].values() if isinstance(o, dict))

    def check_policy(self, action: str, amount: Optional[float] = None):
        """Enforce configurable approval policies for consequential actions."""
        from app.models import ApprovalPolicy
        from sqlalchemy import select
        pol = self.db.scalar(select(ApprovalPolicy).where(ApprovalPolicy.org_id == self.org_id,
                                                          ApprovalPolicy.action == action))
        if pol is None or not pol.requires_approval:
            return
        if pol.amount_threshold is not None and amount is not None and amount <= pol.amount_threshold:
            return
        if not self.approved_upstream():
            raise PolicyViolation(f"Approval policy '{action}' requires a human approval step before this action")

    def employee_allows(self, action: str):
        emp_id = self.execution.digital_employee_id
        if not emp_id:
            return
        emp = self.db.get(DigitalEmployee, emp_id)
        allowed = (emp.permissions or {}).get("allowed_actions") if emp else None
        if allowed and not any(action == a or (a.endswith("*") and action.startswith(a[:-1])) for a in allowed):
            raise PolicyViolation(f"Digital employee '{emp.name}' is not permitted to perform '{action}'")


class Engine:
    def __init__(self, db: Session, execution: WorkflowExecution):
        self.db = db
        self.ex = execution
        self.wf = db.get(Workflow, execution.workflow_id)
        version = db.get(WorkflowVersion, execution.version_id)
        self.graph = version.graph
        self.nodes = {n["id"]: n for n in self.graph.get("nodes", [])}
        self.edges = self.graph.get("edges", [])
        st = execution.state or {}
        self.node_status: dict = st.get("node_status") or {k: "pending" for k in self.nodes}
        self.edge_status: dict = st.get("edge_status") or {e["id"]: "pending" for e in self.edges}
        self.outputs: dict = st.get("outputs") or {}
        self.attempts: dict = st.get("attempts") or {}
        self.loop_owned: set = set(st.get("loop_owned") or [])
        if not st:
            self._mark_loop_bodies()
        retry = self.wf.retry_config or {}
        self.default_retries = int(retry.get("max_retries", 0))
        self.default_delay = float(retry.get("delay_seconds", 1))

    # ---------------------------------------------------------------- helpers
    def _out_edges(self, key, handle=None):
        return [e for e in self.edges if e["source"] == key and (handle is None or (e.get("sourceHandle") or "default") == handle)]

    def _in_edges(self, key):
        return [e for e in self.edges if e["target"] == key]

    def _reachable(self, starts: list[str], stop: set) -> set:
        seen, stack = set(), list(starts)
        while stack:
            k = stack.pop()
            if k in seen or k in stop:
                continue
            seen.add(k)
            stack += [e["target"] for e in self._out_edges(k)]
        return seen

    def _mark_loop_bodies(self):
        for k, n in self.nodes.items():
            if n.get("type") == "logic.loop":
                body = self._reachable([e["target"] for e in self._out_edges(k, "body")], {k})
                self.loop_owned |= body

    def scope(self, extra: Optional[dict] = None) -> dict:
        s = {"trigger": self.ex.trigger_payload or {}, "nodes": self.outputs, "inputs": (self.ex.trigger_payload or {}).get("inputs", {}),
             "execution": {"id": self.ex.id, "workflow_id": self.ex.workflow_id}, "org_id": self.ex.org_id}
        if extra:
            s.update(extra)
        return s

    def persist(self):
        # deep copy: the JSON column must receive a new object or SQLAlchemy won't detect in-place changes
        self.ex.state = json.loads(json.dumps({
            "node_status": self.node_status, "edge_status": self.edge_status,
            "outputs": _trim(self.outputs, 200000), "attempts": self.attempts,
            "loop_owned": sorted(self.loop_owned)}, default=str))
        self.db.commit()

    def log(self, node: Optional[dict], message: str, level="info", status=None, data=None, attempt=1, duration_ms=None):
        # separate short-lived session: logs are written from parallel branch threads too
        s = SessionLocal()
        try:
            s.add(ExecutionLog(org_id=self.ex.org_id, execution_id=self.ex.id,
                               node_key=node["id"] if node else None, node_type=node.get("type") if node else None,
                               level=level, status=status, message=message, attempt=attempt,
                               data=_trim(data or {}), duration_ms=duration_ms))
            s.commit()
        finally:
            s.close()

    # ---------------------------------------------------------------- node execution
    def run_node(self, node: dict, scope: dict) -> dict:
        from app.engine.handlers import HANDLERS
        handler = HANDLERS.get(node.get("type"))
        if handler is None:
            raise ValueError(f"Unknown node type {node.get('type')}")
        cfg = (node.get("data") or {}).get("config") or {}
        retries = int(cfg.get("retries", self.default_retries if node["type"].split(".")[0] in
                                                               ("http", "browser", "email", "document") else 0))
        timeout = float(cfg.get("timeout_seconds", 300))
        delay = float(cfg.get("retry_delay_seconds", self.default_delay))
        attempt = 0
        while True:
            attempt += 1
            self.attempts[node["id"]] = attempt
            resolved = render({k: v for k, v in cfg.items() if k not in ("retries", "timeout_seconds",
                                                                            "retry_delay_seconds",
                                                                            "continue_on_error")}, scope)
            t0 = time.time()
            self.log(node, f"Started {node.get('data', {}).get('label') or node['type']}", status="running",
                     data={"config": resolved}, attempt=attempt)
            db = SessionLocal()
            try:
                ex = db.get(WorkflowExecution, self.ex.id)
                ctx = NodeContext(db, ex, db.get(Workflow, self.wf.id), node, scope, self)
                with ThreadPoolExecutor(max_workers=1) as pool:
                    fut = pool.submit(handler, ctx, resolved)
                    try:
                        out = fut.result(timeout=timeout) or {}
                    except FutTimeout:
                        raise TimeoutError(f"Node timed out after {timeout:.0f}s")
                db.commit()
                ms = int((time.time() - t0) * 1000)
                self.log(node, "Completed", status="succeeded", data={"output": out}, attempt=attempt, duration_ms=ms)
                return out
            except WaitForApproval:
                db.commit()
                raise
            except PolicyViolation as e:
                db.rollback()
                self.log(node, str(e), level="error", status="failed", attempt=attempt)
                raise
            except Exception as e:  # noqa
                db.rollback()
                ms = int((time.time() - t0) * 1000)
                self.log(node, f"{type(e).__name__}: {e}", level="error", status="failed",
                         data={"trace": traceback.format_exc()[-1500:]}, attempt=attempt, duration_ms=ms)
                if attempt <= retries:
                    self.log(node, f"Retrying in {delay * attempt:.0f}s (attempt {attempt + 1} of {retries + 1})",
                             level="warn", status="retrying", attempt=attempt)
                    time.sleep(min(delay * attempt, 30))
                    continue
                raise
            finally:
                db.close()

    def _fire(self, key: str, out: dict):
        branch = out.get("_branch") if isinstance(out, dict) else None
        for e in self._out_edges(key):
            h = e.get("sourceHandle") or "default"
            if self.nodes[key]["type"] == "logic.loop":
                fire = h == "done"
            elif branch is None:
                fire = h in ("default", "success")
            else:
                fire = h == branch or (h == "default" and branch in ("true", "approved", "valid", "unique", "equal"))
            if h == "error":
                fire = False
            self.edge_status[e["id"]] = "fired" if fire else "skipped"

    def _fail_edges(self, key: str) -> bool:
        handled = False
        for e in self._out_edges(key):
            if (e.get("sourceHandle") or "default") == "error":
                self.edge_status[e["id"]] = "fired"
                handled = True
            else:
                self.edge_status[e["id"]] = "skipped"
        return handled

    def _ready(self, statuses: dict, owned: set, member: set | None = None) -> tuple[list, list]:
        ready, skip = [], []
        for k, s in statuses.items():
            if s != "pending" or (member is None and k in owned) or (member is not None and k not in member):
                continue
            ins = [e for e in self._in_edges(k) if member is None or e["source"] in member]
            if not ins:
                if self.nodes[k]["type"] == "trigger.start" or member is not None:
                    ready.append(k)
                continue
            st = [self.edge_status.get(e["id"], "pending") for e in ins]
            if all(x != "pending" for x in st):
                (ready if "fired" in st else skip).append(k)
        return ready, skip

    def _execute_one(self, key: str, scope: dict, statuses: dict) -> bool:
        """Runs a node and updates statuses/edges. Returns False when the execution must stop (fail/wait)."""
        node = self.nodes[key]
        statuses[key] = "running"
        try:
            if node["type"] == "logic.loop":
                out = self.run_loop(node, scope)
            else:
                out = self.run_node(node, scope)
            self.outputs[key] = out
            statuses[key] = "succeeded"
            self._fire(key, out)
            return True
        except WaitForApproval as w:
            statuses[key] = "waiting"
            self.outputs[key] = {"approval_id": w.approval_id}
            return False
        except Exception as e:  # noqa
            cfg = (node.get("data") or {}).get("config") or {}
            self.outputs[key] = {"error": str(e)}
            statuses[key] = "failed"
            if self._fail_edges(key):
                return True
            if cfg.get("continue_on_error"):
                for edge in self._out_edges(key):
                    self.edge_status[edge["id"]] = "fired" if (edge.get("sourceHandle") or "default") == "default" else "skipped"
                return True
            self.ex.error = f"{node.get('data', {}).get('label') or key}: {e}"
            return False

    def run_loop(self, node: dict, scope: dict) -> dict:
        cfg = (node.get("data") or {}).get("config") or {}
        items = render(cfg.get("items"), scope) or []
        if isinstance(items, dict):
            items = list(items.values())
        if not isinstance(items, list):
            raise ValueError("Loop items must resolve to a list")
        items = items[: int(cfg.get("max_items", 100))]
        body = self._reachable([e["target"] for e in self._out_edges(node["id"], "body")], {node["id"]})
        self.log(node, f"Loop over {len(items)} item(s)", status="running", data={"count": len(items)})
        results = []
        for i, item in enumerate(items):
            statuses = {k: "pending" for k in body}
            for e in self.edges:
                if e["source"] in body or e["target"] in body:
                    self.edge_status[e["id"]] = "pending"
            iter_scope = dict(scope, item=item, index=i)
            iter_scope["nodes"] = self.outputs
            while True:
                ready, skip = self._ready(statuses, set(), member=body)
                for k in skip:
                    statuses[k] = "skipped"
                    for e in self._out_edges(k):
                        self.edge_status[e["id"]] = "skipped"
                if not ready:
                    break
                for k in ready:
                    if not self._execute_one(k, iter_scope, statuses):
                        raise RuntimeError(self.ex.error or f"Loop body failed at item {i}")
            last = [k for k in body if not [e for e in self._out_edges(k) if e["target"] in body]]
            results.append({k: self.outputs.get(k) for k in last})
        for k in body:
            self.node_status[k] = "succeeded"
        return {"iterations": len(items), "results": results, "_branch": "done"}

    # ---------------------------------------------------------------- main loop
    def run(self):
        ex = self.ex
        if ex.status in ("succeeded", "failed", "cancelled"):
            return
        if ex.status == "queued":
            ex.started_at = datetime.now(timezone.utc)
            self.log(None, f"Execution started ({ex.trigger_type} trigger)", status="running")
        ex.status = "running"
        self.persist()
        deadline = (ex.started_at or datetime.now(timezone.utc)).timestamp() + (self.wf.timeout_seconds or 600)
        while True:
            self.db.refresh(ex)
            if ex.status == "cancelled":
                self.log(None, "Execution cancelled", level="warn", status="cancelled")
                return
            if time.time() > deadline:
                return self.finish("failed", f"Workflow timed out after {self.wf.timeout_seconds}s")
            ready, skip = self._ready(self.node_status, self.loop_owned)
            for k in skip:
                self.node_status[k] = "skipped"
                for e in self._out_edges(k):
                    self.edge_status[e["id"]] = "skipped"
            if skip and not ready:
                self.persist()
                continue
            if not ready:
                break
            scope = self.scope()
            if len(ready) == 1:
                results = {ready[0]: self._execute_one(ready[0], scope, self.node_status)}
            else:
                self.log(None, f"Running {len(ready)} branches in parallel: {', '.join(ready)}")
                with ThreadPoolExecutor(max_workers=min(4, len(ready))) as pool:
                    futs = {k: pool.submit(self._execute_one, k, scope, self.node_status) for k in ready}
                    results = {k: f.result() for k, f in futs.items()}
            self.persist()
            if any(s == "waiting" for s in self.node_status.values()):
                ex.status = "waiting_approval"
                self.log(None, "Waiting for human approval", status="waiting_approval")
                self.persist()
                return
            if not all(results.values()):
                return self.finish("failed", ex.error)
        failed = [k for k, s in self.node_status.items() if s == "failed"]
        return self.finish("succeeded" if not failed or ex.error is None else "failed", ex.error)

    def finish(self, status: str, error: Optional[str] = None):
        ex = self.ex
        ex.status = status
        ex.error = error
        ex.finished_at = datetime.now(timezone.utc)
        if ex.started_at:
            ex.duration_ms = int((ex.finished_at - ex.started_at).total_seconds() * 1000)
        try:
            from app.services.browser import close_for_execution
            close_for_execution(ex.id)
        except Exception:
            pass
        for k, s in self.node_status.items():
            if s == "pending":
                self.node_status[k] = "skipped"
        self.log(None, f"Execution {status}" + (f": {error}" if error else ""),
                 level="error" if status == "failed" else "info", status=status)
        audit(self.db, ex.org_id, f"workflow.execution_{status}", actor_type="bot", actor_name=self.wf.name,
              entity_type="workflow_execution", entity_id=ex.id, details={"error": error} if error else {})
        if status == "failed":
            notify(self.db, ex.org_id, f"Workflow failed: {self.wf.name}", error or "", f"/executions/{ex.id}",
                   level="error")
        self.persist()


def execute(execution_id: str):
    db = SessionLocal()
    try:
        ex = db.get(WorkflowExecution, execution_id)
        if ex is None:
            return
        try:
            Engine(db, ex).run()
        except Exception as e:  # engine-level crash
            db.rollback()
            ex = db.get(WorkflowExecution, execution_id)
            ex.status = "failed"
            ex.error = f"Engine error: {e}"
            ex.finished_at = datetime.now(timezone.utc)
            db.add(ExecutionLog(org_id=ex.org_id, execution_id=ex.id, level="error", status="failed",
                                message=f"Engine error: {e}", data={"trace": traceback.format_exc()[-2000:]}))
            db.commit()
    finally:
        db.close()


def resume_after_approval(execution_id: str, node_key: str, approved: bool, comment: Optional[str], decided_by: str):
    db = SessionLocal()
    try:
        ex = db.get(WorkflowExecution, execution_id)
        if ex is None or ex.status != "waiting_approval":
            return
        eng = Engine(db, ex)
        out = {"approved": approved, "comment": comment, "decided_by": decided_by,
               "approval_id": (eng.outputs.get(node_key) or {}).get("approval_id"),
               "_branch": "approved" if approved else "rejected"}
        eng.outputs[node_key] = out
        eng.node_status[node_key] = "succeeded"
        eng._fire(node_key, out)
        eng.log(eng.nodes.get(node_key), f"Approval {'granted' if approved else 'rejected'}"
                + (f": {comment}" if comment else ""), status="succeeded", data={"output": out})
        ex.status = "running"
        eng.persist()
        eng.run()
    finally:
        db.close()
