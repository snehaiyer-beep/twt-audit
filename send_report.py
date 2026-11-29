"""Email the audit summary via Resend. SAFE BY DEFAULT: nothing is sent unless you pass --send.
  python send_report.py             -> dry run (prints the email, sends nothing)
  python send_report.py --check     -> verifies RESEND_API_KEY with Resend (sends nothing)
  python send_report.py --send --to you@example.com   -> sends ONE email, once
No scheduler is set up: this only runs when you run it. Key comes from env RESEND_API_KEY (never stored)."""
import argparse, json, os, re, sys, urllib.request, urllib.error

ap = argparse.ArgumentParser()
ap.add_argument("--send", action="store_true"); ap.add_argument("--check", action="store_true")
ap.add_argument("--to"); ap.add_argument("--from", dest="sender", default="onboarding@resend.dev")
ap.add_argument("--url", default="https://twt-audit.vercel.app")
a = ap.parse_args()

here = os.path.dirname(os.path.abspath(__file__))
md = open(os.path.join(here, "out", "audit_report.md"), encoding="utf-8").read()
summary = re.search(r"\*\*Summary:\*\* (.+)", md).group(1)
backtest = re.search(r"\*\*Backtest:\*\* (.+)", md).group(1)
body = (f"<div style='font-family:system-ui;max-width:560px'><h2 style='margin:0'>The Whole Truth: Campaign Engine Audit</h2>"
        f"<p>{summary}</p><p style='color:#666;font-size:13px'>{backtest} (synthetic data)</p>"
        f"<p><a href='{a.url}' style='background:#c1ff64;color:#000;padding:10px 18px;border-radius:99px;text-decoration:none;font-weight:700'>Open full report</a></p></div>")
payload = {"from": a.sender, "to": [a.to or "you@example.com"], "subject": "TWT campaign engine audit summary", "html": body}

def call(method, path, data=None):
    req = urllib.request.Request("https://api.resend.com" + path, json.dumps(data).encode() if data else None, method=method,
        headers={"Authorization": "Bearer " + os.environ["RESEND_API_KEY"], "Content-Type": "application/json", "User-Agent": "twt-audit/1.0"})
    try: return urllib.request.urlopen(req, timeout=30).status
    except urllib.error.HTTPError as e: return f"{e.code} {e.read().decode()[:200]}"

if not (a.send or a.check):
    print("DRY RUN - nothing sent.\n", json.dumps({k: v for k, v in payload.items() if k != "html"}, indent=1)); print("HTML bytes:", len(body)); sys.exit()
if "RESEND_API_KEY" not in os.environ: sys.exit("Set RESEND_API_KEY first.")
if a.check:
    r = call("GET", "/domains")
    print("Key accepted by Resend (send-only key, so it can't list domains). No email sent." if "restricted_api_key" in str(r)
          else f"Resend key check (GET /domains, no email sent): {r}"); sys.exit()
if not a.to: sys.exit("--send needs --to")
print("Send status:", call("POST", "/emails", payload))
