"""Role-based access control: system roles and their permission sets."""

PERMISSIONS = {
    "org.manage": "Manage organisation profile, departments and settings",
    "users.manage": "Invite and manage users and roles",
    "billing.manage": "Change subscription plan",
    "employees.read": "View digital employees",
    "employees.write": "Create and configure digital employees",
    "workflows.read": "View workflows",
    "workflows.write": "Create and edit workflows",
    "workflows.execute": "Run workflows",
    "executions.read": "View execution logs",
    "documents.read": "View documents and extracted data",
    "documents.write": "Upload documents and correct extracted fields",
    "emails.read": "View emails",
    "emails.write": "Import emails and manage mailboxes",
    "emails.send": "Send emails (still subject to approval policies)",
    "approvals.read": "View approvals",
    "approvals.decide": "Approve or reject requests",
    "integrations.manage": "Manage integrations, credentials and API keys",
    "tasks.read": "View tasks",
    "tasks.write": "Create and update tasks",
    "reports.read": "View reports and analytics",
    "audit.read": "View audit logs",
    "copilot.use": "Use the AI Copilot",
    "platform.admin": "Platform super administration",
}

READ = ["employees.read", "workflows.read", "executions.read", "documents.read", "emails.read",
        "approvals.read", "tasks.read", "reports.read"]

ROLES: dict[str, dict] = {
    "super_admin": {"name": "Super Admin", "permissions": list(PERMISSIONS)},
    "org_admin": {"name": "Organisation Admin", "permissions": [p for p in PERMISSIONS if p != "platform.admin"]},
    "department_manager": {"name": "Department Manager", "permissions": READ + [
        "employees.write", "workflows.write", "workflows.execute", "approvals.decide", "documents.write",
        "emails.write", "tasks.write", "copilot.use"]},
    "automation_developer": {"name": "Automation Developer", "permissions": READ + [
        "employees.write", "workflows.write", "workflows.execute", "documents.write", "emails.write",
        "integrations.manage", "tasks.write", "copilot.use"]},
    "operations_executive": {"name": "Operations Executive", "permissions": READ + [
        "workflows.execute", "documents.write", "emails.write", "tasks.write", "copilot.use"]},
    "approver": {"name": "Approver", "permissions": READ + ["approvals.decide"]},
    "auditor": {"name": "Auditor", "permissions": READ + ["audit.read"]},
    "viewer": {"name": "Viewer", "permissions": READ},
}
