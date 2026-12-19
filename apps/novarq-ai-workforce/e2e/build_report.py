"""Builds the NOVARQ acceptance test report (HTML -> PDF via Chromium) from results.json and screenshots."""
import base64, html, json, sys
from playwright.sync_api import sync_playwright

src, out_pdf = sys.argv[1], sys.argv[2]
PYTEST = sys.argv[3] if len(sys.argv) > 3 else "n/a"  # e.g. "34/34" from your pytest run
d = json.load(open(src))
R = d["results"]
passed = sum(r["status"] == "Pass" for r in R)
E = html.escape


def img(path):
    import io
    from PIL import Image
    im = Image.open(path).convert("RGB")
    if im.height > 2400:
        im = im.crop((0, 0, im.width, 2400))
    buf = io.BytesIO(); im.save(buf, "JPEG", quality=82)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


rows = "".join(f"<tr><td>{r['id']}</td><td>{E(r['area'])}</td><td>{E(r['title'])}</td>"
               f"<td class='{r['status'].lower()}'>{r['status']}</td></tr>" for r in R)
cases = []
for r in R:
    steps = "".join(f"<li>{E(s)}</li>" for s in r["steps"])
    shots = "".join(f"<figure><img src='{img(p)}'/><figcaption>{r['id']} · {E(p.split('/')[-1][:-4].split('_', 1)[1].replace('_', ' '))}</figcaption></figure>"
                    for p in r["shots"])
    cases.append(f"""
<section class='case'>
 <div class='head'><span class='id'>{r['id']}</span><h2>{E(r['title'])}</h2><span class='badge {r['status'].lower()}'>{r['status']}</span></div>
 <table class='kv'>
  <tr><th>Area</th><td>{E(r['area'])}</td></tr>
  <tr><th>Steps</th><td><ol>{steps}</ol></td></tr>
  <tr><th>Expected</th><td>{E(r['expected'])}</td></tr>
  <tr><th>Actual</th><td>{E(r['actual'])}</td></tr>
  <tr><th>Duration</th><td>{r['seconds']} s</td></tr>
 </table>
 {shots or "<p class='note'>API-level check, no screen involved.</p>"}
</section>""")

doc = f"""<!doctype html><html><head><meta charset='utf-8'><style>
@page {{ size: A4; margin: 14mm 12mm; }}
body {{ font-family: Inter, 'Segoe UI', Arial, sans-serif; color:#0f172a; font-size:10.5pt; }}
.cover {{ background:#0b1430; color:white; padding:28px 30px; border-radius:10px; }}
.cover h1 {{ margin:0 0 6px; font-size:22pt; }} .cover p {{ margin:3px 0; color:#c7d2fe; }}
.tag {{ color:#60a5fa; font-weight:600; }}
.stats {{ display:flex; gap:10px; margin:16px 0; }}
.stat {{ flex:1; border:1px solid #e2e8f0; border-radius:8px; padding:10px 12px; }}
.stat b {{ display:block; font-size:18pt; color:#1d4ed8; }}
table.sum {{ width:100%; border-collapse:collapse; font-size:9.5pt; }}
table.sum th, table.sum td {{ border-bottom:1px solid #e2e8f0; padding:5px 6px; text-align:left; }}
table.sum th {{ background:#f1f5f9; }} table.sum td:first-child {{ white-space:nowrap; }}
td.pass, .badge.pass {{ color:#047857; font-weight:700; }} td.fail, .badge.fail {{ color:#be123c; font-weight:700; }}
.case {{ page-break-before: always; }}
.head {{ display:flex; align-items:center; gap:10px; border-bottom:2px solid #2563eb; padding-bottom:6px; margin-bottom:8px; }}
.head h2 {{ font-size:13pt; margin:0; flex:1; }}
.id {{ background:#0b1430; color:white; border-radius:5px; padding:2px 8px; font-weight:700; font-size:9.5pt; }}
.badge {{ border:1px solid currentColor; border-radius:999px; padding:1px 10px; font-size:9pt; }}
table.kv {{ width:100%; border-collapse:collapse; margin-bottom:8px; }}
table.kv th {{ width:80px; text-align:left; vertical-align:top; color:#475569; padding:4px 6px; font-weight:600; }}
table.kv td {{ padding:4px 6px; vertical-align:top; word-break:break-word; }}
table.kv tr {{ border-bottom:1px solid #f1f5f9; }} ol {{ margin:0; padding-left:18px; }}
figure {{ margin:8px 0; page-break-inside:avoid; }}
figure img {{ width:100%; border:1px solid #cbd5e1; border-radius:6px; }}
figcaption {{ font-size:8.5pt; color:#64748b; margin-top:2px; }}
.note {{ color:#64748b; font-style:italic; }} h3 {{ margin:18px 0 6px; }}
</style></head><body>
<div class='cover'>
 <h1>NOVARQ AI Workforce: acceptance test report</h1>
 <p class='tag'>Automate Work. Empower People. Scale Businesses.</p>
 <p>Run: {E(d['ran_at'])} · Environment: Docker Compose stack (Nginx, FastAPI, Celery worker and beat, Next.js, Postgres 16, Redis 7, S3 object store), clean database seeded with the demo organisation.</p>
 <p>Method: each case was executed automatically in Chromium (Playwright) against the real UI, with API checks to confirm what the database recorded. Screenshots are taken from that run. Nothing is mocked.</p>
</div>
<div class='stats'>
 <div class='stat'><b>{len(R)}</b>test cases</div>
 <div class='stat'><b>{passed}</b>passed</div>
 <div class='stat'><b>{len(R) - passed}</b>failed</div>
 <div class='stat'><b>{len(d.get('page_errors', []))}</b>browser JS errors</div>
 <div class='stat'><b>{E(PYTEST)}</b>backend unit/integration tests (pytest)</div>
</div>
<h3>Summary</h3>
<table class='sum'><tr><th>ID</th><th>Area</th><th>Test case</th><th>Result</th></tr>{rows}</table>
<h3>Acceptance criteria coverage</h3>
<table class='sum'>
<tr><th>Criterion</th><th>Covered by</th></tr>
<tr><td>Users can register and log in</td><td>TC-02, TC-03, TC-05, TC-06</td></tr>
<tr><td>Users are isolated by organisation</td><td>TC-04, TC-22</td></tr>
<tr><td>Users can create digital employees</td><td>TC-07, TC-08</td></tr>
<tr><td>Workflows can be saved and executed</td><td>TC-09, TC-10, TC-24</td></tr>
<tr><td>OCR works on a real PDF invoice</td><td>TC-16 (text PDF), TC-17 (scanned PDF)</td></tr>
<tr><td>Extracted fields can be corrected</td><td>TC-18</td></tr>
<tr><td>Execution logs are generated</td><td>TC-10, TC-12, TC-13, TC-21</td></tr>
<tr><td>Approvals can be completed</td><td>TC-12 (approve), TC-15 (reject), TC-21</td></tr>
<tr><td>Dashboard displays real database data</td><td>TC-06, TC-27</td></tr>
<tr><td>App starts with Docker Compose</td><td>TC-01</td></tr>
<tr><td>Security: injection, uploads, secrets, RBAC, audit</td><td>TC-14, TC-19, TC-22, TC-23, TC-26</td></tr>
</table>
{''.join(cases)}
</body></html>"""
open(out_pdf.replace(".pdf", ".html"), "w").write(doc)
with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"])
    pg = b.new_page()
    pg.set_content(doc, wait_until="load")
    pg.pdf(path=out_pdf, format="A4", print_background=True,
           display_header_footer=True, header_template="<span></span>",
           footer_template="<div style='font-size:8px;width:100%;text-align:center;color:#94a3b8'>NOVARQ acceptance test report · page <span class='pageNumber'></span> of <span class='totalPages'></span></div>",
           margin={"top": "12mm", "bottom": "14mm", "left": "10mm", "right": "10mm"})
    b.close()
print("ok")
