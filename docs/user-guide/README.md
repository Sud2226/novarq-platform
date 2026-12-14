# NOVARQ INSIGHT: Product User Manual and Business Operations Handbook

This folder is the official user guide for **NOVARQ INSIGHT**, the business intelligence platform in this repository. It tells a new organisation how to set up, run, monitor and troubleshoot the application without outside help.

> **What this guide covers.** It documents the application exactly as it is built on `main` today (the **Phase 1 MVP**, commit `674952f`). Every screenshot was taken from the running application with the seeded demo organisation. Features from later phases are listed as planned. They are never described as working.

## The 12 documents

| # | Document | Read it if you are… |
|---|---|---|
| 1 | [Executive Overview and Product Introduction](01-executive-overview.md) | An owner, sponsor or decision maker who wants to know what the product does today |
| 2 | [Business Use Case Catalogue](02-business-use-case-catalogue.md) | Looking for proven ways to use the product in your industry |
| 3 | [Screen-by-Screen User Manual](03-screen-by-screen-manual.md) | Any user. This is the core reference: every screen, field and button |
| 4 | [Role-Based User Manuals](04-role-based-manuals.md) | Working out what your role can do, or assigning roles to staff |
| 5 | [End-to-End Business Process Manual](05-end-to-end-business-processes.md) | Running a complete business journey across several screens |
| 6 | [Data Import and Management Guide](06-data-import-and-management.md) | Responsible for uploading, updating and checking data |
| 7 | [Automation and AI User Guide](07-automation-and-ai.md) | Asking what is automated today and what is coming |
| 8 | [Dashboard and Reporting Guide](08-dashboards-and-reporting.md) | Building, reading or distributing dashboards and reports |
| 9 | [Administration and Configuration Manual](09-administration-and-configuration.md) | An Owner, Admin or IT administrator |
| 10 | [Troubleshooting and FAQ](10-troubleshooting-and-faq.md) | Something is not working, or you have a quick question |
| 11 | [Training and Onboarding Manual](11-training-and-onboarding.md) | Planning the rollout, training sessions, UAT and go-live |
| 12 | [Quick Reference Guide](12-quick-reference.md) | Wanting a one-page cheat sheet |

## Feature status labels

Every feature in this guide carries one of three labels.

| Label | Meaning |
|---|---|
| ✅ **Available** | Built, working end to end, and verified in the running application while this guide was written. |
| 🟡 **Partial** | Some of it works. The guide states exactly which part works and which part does not. |
| 🔵 **Planned** | Not built yet. The guide names the roadmap phase that is expected to deliver it. Do not plan operations around a planned feature. |

## Conventions

* **Bold text** is a label you see on screen, such as **Upload data** or **Create Dashboard**.
* `Monospace` is a permission name, file name or value you type.
* Navigation paths use arrows, such as **Data Workspace → Sales → Version history**.
* Red numbered circles in screenshots are callouts. The table under each screenshot explains them in the same order.
* Amounts are shown in Indian Rupees with lakh (L) and crore (Cr) formatting, because the demo organisation uses INR. Your organisation's currency is set in **Settings**.

## Screenshots and sample data

* All images are in [`images/`](images/). They were captured from the application running locally with the demo login (`demo@example.com` / `Demo@12345`). Three extra demo users (Admin, Editor and Viewer) were added through **Administration → Add user** to show role-based views.
* The training files used in the guide are in [`samples/`](samples/), next to the sample files in the repository's [`sample_data/`](../../sample_data/) folder.
  * `Loan_Collections_FY2024-25.xlsx` is an NBFC collections extract. It has a title row, two sheets and some deliberate data-quality problems (blanks, an invalid date and a duplicate row).
  * `Loan_Collections_update_Apr2025.csv` is the next month's file. It has 15 new loans and corrections to existing loans, for practising **Merge**.

## How to run the application to follow along

```bash
cp .env.example .env            # set NOVARQ_SECRET_KEY to a long random string
docker compose up --build       # then open http://localhost:8080
```

Sign in as **demo@example.com / Demo@12345**. The README in the repository root also describes a non-Docker setup.

## Known issues found while writing this guide

Two defects in the current build affect day-to-day use. The [Troubleshooting guide](10-troubleshooting-and-faq.md#known-issues-in-the-current-build) describes their symptoms and workarounds.

1. **A CSV file with a title line above the header cannot be uploaded.** The upload fails with "Something went wrong on our side." The same layout works in an Excel file.
2. **Merge or Replace fails when a matched record has an empty cell.** It fails with "Something went wrong on our side." For example, re-uploading the bundled `Customers.csv` as a merge fails, because four customers have a blank Segment. Append still works.
