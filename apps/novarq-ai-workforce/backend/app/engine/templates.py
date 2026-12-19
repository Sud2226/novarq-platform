"""Industry automation templates, including the three end-to-end demonstration workflows."""
from copy import deepcopy


def N(id, type, label, x, y, **config):
    return {"id": id, "type": type, "position": {"x": x, "y": y}, "data": {"label": label, "config": config}}


def E(src, tgt, handle=None, label=None):
    e = {"id": f"e_{src}_{tgt}_{handle or 'd'}", "source": src, "target": tgt}
    if handle:
        e["sourceHandle"] = handle
    if label:
        e["label"] = label
    return e


INVOICE = {
    "nodes": [
        N("start", "trigger.start", "Email received", 0, 0),
        N("read_email", "email.read", "Read email", 0, 110, source="trigger"),
        N("attachments", "email.download_attachment", "Download attachment", 0, 220,
          email_id="{{nodes.read_email.email.id}}", extensions=".pdf,.png,.jpg,.jpeg,.tif,.tiff"),
        N("ocr", "document.ocr", "OCR invoice", 0, 330, document_ids="{{nodes.attachments.document_id}}",
          force_type="invoice"),
        N("extract", "document.extract_data", "Extract invoice details", 0, 440, schema="invoice",
          document_id="{{nodes.ocr.document_id}}"),
        N("dup", "document.duplicate_check", "Duplicate check", 0, 550, document_id="{{nodes.ocr.document_id}}"),
        N("validate", "data.validate", "Validate GSTIN & amounts", -200, 670, preset="invoice",
          data="{{nodes.extract.fields}}"),
        N("dup_task", "task.create", "Flag duplicate", 260, 670, title="Duplicate invoice received: {{nodes.extract.fields.invoice_number}}",
          description="Email from {{nodes.read_email.email.from}} contains an invoice that was already received. Matches: {{nodes.dup.duplicates}}",
          priority="high", related_type="document", related_id="{{nodes.ocr.document_id}}"),
        N("approval", "approval.request", "Accounts approval", -200, 790,
          title="Approve invoice {{nodes.extract.fields.invoice_number}} from {{nodes.extract.fields.vendor_name}}",
          description="Total {{nodes.extract.fields.total_amount}} | Vendor GSTIN {{nodes.extract.fields.vendor_gstin}} | Validation: {{nodes.validate.summary}}",
          payload="{{nodes.extract.fields}}", approver_role="approver"),
        N("post", "db.update", "Update accounts ledger", -320, 910, action="post_vendor_invoice",
          params={"fields": "{{nodes.extract.fields}}", "document_id": "{{nodes.ocr.document_id}}"}),
        N("mark", "db.update", "Mark email processed", -320, 1020, action="mark_email_processed",
          params={"email_id": "{{nodes.read_email.email.id}}"}),
        N("confirm", "end.complete", "Confirmation generated", -320, 1130,
          outputs={"invoice_number": "{{nodes.extract.fields.invoice_number}}",
                   "ledger_ref": "{{nodes.post.confirmation_ref}}", "total": "{{nodes.post.total_amount}}"},
          status_message="Invoice posted to accounts"),
        N("rejected", "end.complete", "Rejected", -60, 910, outputs={"rejected_by": "{{nodes.approval.decided_by}}",
                                                                     "comment": "{{nodes.approval.comment}}"},
          status_message="Invoice rejected by approver"),
        N("dup_end", "end.complete", "Stopped: duplicate", 260, 790, outputs={"duplicates": "{{nodes.dup.duplicates}}"},
          status_message="Duplicate invoice, not posted"),
    ],
    "edges": [E("start", "read_email"), E("read_email", "attachments"), E("attachments", "ocr"), E("ocr", "extract"),
              E("extract", "dup"), E("dup", "validate", "unique"), E("dup", "dup_task", "duplicate"),
              E("dup_task", "dup_end"), E("validate", "approval", "valid"), E("validate", "approval", "invalid"),
              E("approval", "post", "approved"), E("approval", "rejected", "rejected"), E("post", "mark"),
              E("mark", "confirm")],
}

LEAD = {
    "nodes": [
        N("start", "trigger.start", "Email received", 0, 0),
        N("read_email", "email.read", "Read email", 0, 110, source="trigger"),
        N("extract", "document.extract_data", "Extract customer info", 0, 220, schema="lead"),
        N("validate", "data.validate", "Validate lead", 0, 330, preset="lead", data="{{nodes.extract.fields}}"),
        N("create_lead", "crm.create_lead", "Create CRM record", -150, 450, data="{{nodes.extract.fields}}",
          email_id="{{nodes.read_email.email.id}}"),
        N("assign", "crm.assign", "Assign sales executive", -150, 560, lead_id="{{nodes.create_lead.lead_id}}",
          department="Sales"),
        N("task", "task.create", "Follow-up task", -150, 670,
          title="Follow up with {{nodes.create_lead.name}} ({{nodes.extract.fields.company}})",
          description="Requirement: {{nodes.extract.fields.requirement}}\nEmail: {{nodes.extract.fields.email}}  Phone: {{nodes.extract.fields.phone}}",
          assignee_id="{{nodes.assign.assignee_id}}", due_in_hours=24, priority="high",
          related_type="lead", related_id="{{nodes.create_lead.lead_id}}"),
        N("draft", "email.draft_reply", "Draft acknowledgement", -150, 780, email_id="{{nodes.read_email.email.id}}"),
        N("mark", "db.update", "Mark email processed", -150, 890, action="mark_email_processed",
          params={"email_id": "{{nodes.read_email.email.id}}"}),
        N("done", "end.complete", "Lead captured", -150, 1000,
          outputs={"lead_id": "{{nodes.create_lead.lead_id}}", "assigned_to": "{{nodes.assign.assignee_name}}",
                   "task_id": "{{nodes.task.task_id}}", "draft_id": "{{nodes.draft.outbound_id}}"},
          status_message="Lead created and assigned"),
        N("invalid", "task.create", "Manual review", 200, 450, title="Review enquiry: {{nodes.read_email.email.subject}}",
          description="Lead validation failed: {{nodes.validate.summary}}", priority="medium"),
        N("invalid_end", "end.complete", "Needs review", 200, 560, status_message="Lead validation failed"),
    ],
    "edges": [E("start", "read_email"), E("read_email", "extract"), E("extract", "validate"),
              E("validate", "create_lead", "valid"), E("validate", "invalid", "invalid"),
              E("create_lead", "assign"), E("assign", "task"), E("task", "draft"), E("draft", "mark"),
              E("mark", "done"), E("invalid", "invalid_end")],
}

MIS = {
    "nodes": [
        N("start", "trigger.start", "Daily 9:00 schedule", 0, 0),
        N("split", "logic.parallel", "Retrieve data in parallel", 0, 110),
        N("q_inv", "db.query", "Invoices (last 1 day)", -300, 220, dataset="vendor_invoices", since_days=1),
        N("q_leads", "db.query", "Leads (last 1 day)", 0, 220, dataset="leads", since_days=1),
        N("q_exec", "db.query", "Bot executions (last 1 day)", 300, 220, dataset="executions", since_days=1),
        N("agg_inv", "data.aggregate", "Summarise invoices", -300, 330, rows="{{nodes.q_inv.rows}}",
          group_by="vendor_name", sum_fields="total_amount,tax_amount"),
        N("agg_leads", "data.aggregate", "Summarise leads", 0, 330, rows="{{nodes.q_leads.rows}}", group_by="status"),
        N("agg_exec", "data.aggregate", "Summarise executions", 300, 330, rows="{{nodes.q_exec.rows}}",
          group_by="status"),
        N("join", "logic.join", "Join", 0, 440),
        N("summary", "logic.set", "Build MIS summary", 0, 550, values={
            "Invoices posted": "{{nodes.agg_inv.totals.count}}",
            "Invoice value (INR)": "{{nodes.agg_inv.totals.sum_total_amount}}",
            "GST input (INR)": "{{nodes.agg_inv.totals.sum_tax_amount}}",
            "New leads": "{{nodes.agg_leads.totals.count}}",
            "Bot executions": "{{nodes.agg_exec.totals.count}}",
            "Invoices by vendor": "{{nodes.agg_inv.groups}}",
            "Leads by status": "{{nodes.agg_leads.groups}}",
            "Executions by status": "{{nodes.agg_exec.groups}}"}),
        N("excel", "excel.write", "Generate Excel report", 0, 660, name="Daily MIS Report",
          rows="{{nodes.q_inv.rows}}", summary="{{nodes.summary}}"),
        N("draft", "email.draft_reply", "Prepare email draft", 0, 770, to="{{inputs.recipients}}",
          subject="Daily MIS report",
          body="Hello,\n\nPlease find attached today's MIS report.\n\nInvoices posted: {{nodes.agg_inv.totals.count}} (INR {{nodes.agg_inv.totals.sum_total_amount}})\nNew leads: {{nodes.agg_leads.totals.count}}\nBot executions: {{nodes.agg_exec.totals.count}}\n\nRegards,\nNOVARQ MIS Reporting Assistant",
          attach_report_id="{{nodes.excel.report_id}}"),
        N("approval", "approval.request", "Approve distribution", 0, 880, title="Approve distribution of Daily MIS report",
          description="Report {{nodes.excel.filename}} to {{nodes.draft.to}}", payload="{{nodes.summary}}",
          approver_role="department_manager"),
        N("send", "email.send", "Distribute report", -150, 990, outbound_id="{{nodes.draft.outbound_id}}"),
        N("done", "end.complete", "Complete", -150, 1100,
          outputs={"report_id": "{{nodes.excel.report_id}}", "sent": "{{nodes.send.sent}}",
                   "send_note": "{{nodes.send.reason}}"}, status_message="MIS report generated"),
        N("held", "end.complete", "Distribution rejected", 150, 990, outputs={"report_id": "{{nodes.excel.report_id}}"},
          status_message="Report generated, distribution rejected"),
    ],
    "edges": [E("start", "split"), E("split", "q_inv"), E("split", "q_leads"), E("split", "q_exec"),
              E("q_inv", "agg_inv"), E("q_leads", "agg_leads"), E("q_exec", "agg_exec"), E("agg_inv", "join"),
              E("agg_leads", "join"), E("agg_exec", "join"), E("join", "summary"), E("summary", "excel"),
              E("excel", "draft"), E("draft", "approval"), E("approval", "send", "approved"),
              E("approval", "held", "rejected"), E("send", "done")],
}


def linear(steps: list[tuple]) -> dict:
    nodes, edges = [], []
    for i, (nid, typ, label, cfg) in enumerate(steps):
        nodes.append(N(nid, typ, label, 0, i * 110, **cfg))
        if i:
            edges.append(E(steps[i - 1][0], nid))
    return {"nodes": nodes, "edges": edges}


BANK = linear([("start", "trigger.start", "Statement uploaded", {}),
               ("ocr", "document.ocr", "Read bank statement", {"document_ids": "{{trigger.document_id}}", "force_type": "bank_statement"}),
               ("text", "document.extract_text", "Extract tables", {"document_id": "{{trigger.document_id}}"}),
               ("task", "task.create", "Reconcile", {"title": "Reconcile statement {{nodes.ocr.documents.0.filename}}"}),
               ("done", "end.complete", "Done", {})])
CSV_IMPORT = linear([("start", "trigger.start", "File uploaded", {}),
                     ("read", "csv.read", "Read CSV", {"document_id": "{{trigger.document_id}}"}),
                     ("loop", "logic.set", "Rows", {"values": {"count": "{{nodes.read.count}}"}}),
                     ("excel", "excel.write", "Write Excel", {"name": "Imported data", "rows": "{{nodes.read.rows}}"}),
                     ("done", "end.complete", "Done", {"outputs": {"rows": "{{nodes.read.count}}"}})])
RESUME = linear([("start", "trigger.start", "Resume email", {}),
                 ("read_email", "email.read", "Read email", {"source": "trigger"}),
                 ("attachments", "email.download_attachment", "Get resume", {"email_id": "{{nodes.read_email.email.id}}", "extensions": ".pdf,.docx"}),
                 ("ocr", "document.ocr", "Parse resume", {"document_ids": "{{nodes.attachments.document_ids}}"}),
                 ("task", "task.create", "Screen candidate", {"title": "Screen candidate: {{nodes.read_email.email.from_name}}", "description": "{{nodes.read_email.email.subject}}"}),
                 ("done", "end.complete", "Done", {})])
API_SYNC = linear([("start", "trigger.start", "Scheduled", {}),
                   ("api", "http.request", "Fetch orders from API", {"method": "GET", "url": "https://api.example.com/orders"}),
                   ("excel", "excel.write", "Save orders", {"name": "Orders", "rows": "{{nodes.api.data}}"}),
                   ("done", "end.complete", "Done", {})])
WEB_REPORT = linear([("start", "trigger.start", "Every morning", {}),
                     ("open", "browser.open", "Open browser", {}),
                     ("nav", "browser.navigate", "Open portal", {"url": "https://portal.example.com/login"}),
                     ("login", "browser.login", "Login", {"credential_id": ""}),
                     ("dl", "browser.download", "Download report", {"selector": "text=Download"}),
                     ("close", "browser.close", "Close", {}),
                     ("done", "end.complete", "Done", {"outputs": {"document_id": "{{nodes.dl.document_id}}"}})])

TEMPLATES = [
    {"key": "invoice_automation", "name": "Invoice Automation", "industry": "Accounting", "category": "accounting",
     "description": "Email → attachment → OCR → extract → duplicate check → GSTIN/amount validation → approval → "
                    "post to accounts ledger → confirmation.", "trigger_type": "email",
     "trigger_config": {"intent": "invoice", "has_attachments": True}, "graph": INVOICE, "demo": True,
     "employee": "Invoice Processing Bot", "requires_approval": True},
    {"key": "lead_automation", "name": "Customer Lead Automation", "industry": "Sales", "category": "sales",
     "description": "Email → extract customer info → validate → CRM record → assign sales executive → follow-up "
                    "task → draft acknowledgement.", "trigger_type": "email",
     "trigger_config": {"intent": "sales_enquiry"}, "graph": LEAD, "demo": True, "employee": "Sales Lead Processing Bot"},
    {"key": "daily_mis", "name": "Daily MIS Automation", "industry": "Accounting", "category": "accounting",
     "description": "Schedule → retrieve invoices, leads and bot runs → summarise → Excel report → email draft → "
                    "approval → distribute.", "trigger_type": "schedule",
     "trigger_config": {"cron": "0 9 * * *"}, "graph": MIS, "demo": True, "employee": "MIS Reporting Assistant",
     "input_params": [{"name": "recipients", "type": "string", "default": ""}], "requires_approval": True},
    {"key": "bank_statement", "name": "Bank Statement Processing", "industry": "Accounting", "category": "accounting",
     "description": "Read an uploaded bank statement and create a reconciliation task.", "trigger_type": "file",
     "trigger_config": {"extensions": ".pdf"}, "graph": BANK, "employee": "Accounts Reconciliation Bot"},
    {"key": "resume_processing", "name": "Resume Processing", "industry": "HR", "category": "hr",
     "description": "Parse resumes received by email and create screening tasks.", "trigger_type": "email",
     "trigger_config": {"intent": "hr"}, "graph": RESUME, "employee": "HR Recruitment Assistant"},
    {"key": "csv_import", "name": "Data Entry from CSV", "industry": "Operations", "category": "operations",
     "description": "Read an uploaded CSV and produce a clean Excel file.", "trigger_type": "file",
     "trigger_config": {"extensions": ".csv"}, "graph": CSV_IMPORT, "employee": "Data Entry Automation Bot"},
    {"key": "api_order_sync", "name": "Order Sync via REST API", "industry": "Operations", "category": "operations",
     "description": "Fetch orders from an allow-listed REST API and save them to Excel (configure URL first).",
     "trigger_type": "schedule", "trigger_config": {"cron": "0 * * * *"}, "graph": API_SYNC},
    {"key": "portal_report_download", "name": "Portal Report Download", "industry": "Purchase", "category": "purchase",
     "description": "Log into an authorised web portal with Playwright and download the daily report (configure "
                    "URL, credential and selectors first).", "trigger_type": "schedule",
     "trigger_config": {"cron": "30 8 * * *"}, "graph": WEB_REPORT},
]

TEMPLATES_BY_KEY = {t["key"]: t for t in TEMPLATES}


def template_graph(key: str) -> dict:
    return deepcopy(TEMPLATES_BY_KEY[key]["graph"])
