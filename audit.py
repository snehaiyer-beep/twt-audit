"""TWT Campaign Engine Audit Agent (mock, synthetic data). Run: python audit.py
Stdlib only. Optional: set ANTHROPIC_API_KEY to add a Claude-written executive summary."""
import sqlite3, json, os, html, urllib.request

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
os.makedirs(OUT, exist_ok=True)

# ---------- 1. SYNTHETIC DATA (28-day window, INR) ----------
# id, name, platform, objective, sku, spend, impr, clicks, sessions, atc, checkout, ga4_purch, aov,
# plat_purch, margin, new_pct, freq, days_active, stock_days, planted_flaw
C = [
 (1,"Protein Bar | Prospecting","Meta","Prospecting","Protein Bar",450000,6000000,120000,98000,8800,3000,1650,900,2900,.38,.62,2.1,40,30,"ATTRIBUTION_GAP"),
 (2,"Brand Search | TWT","Google","Brand","All",120000,2400000,40000,38000,6500,4300,3300,1100,3400,.40,.18,1.0,200,40,"BRAND_CANNIBALISATION"),
 (3,"Peanut Butter | Retargeting","Meta","Retargeting","Peanut Butter",150000,1800000,30000,26000,5200,3100,1300,650,1500,.35,.10,3.0,60,30,"CHECKOUT_LEAK"),
 (4,"Protein Powder | PMax","Google","Prospecting","Protein Powder",380000,4200000,70000,62000,5100,2800,1700,1800,2000,.12,.45,1.0,90,25,"NEGATIVE_MARGIN"),
 (5,"Dark Chocolate | Prospecting","Meta","Prospecting","Dark Chocolate",200000,3000000,50000,41000,3600,1900,1050,700,1250,.45,.70,1.9,25,4,"STOCKOUT_RISK"),
 (6,"Nut Butter Variety | Launch","Meta","Prospecting","Nut Butter",90000,900000,15000,12500,900,420,144,800,230,.36,.75,1.5,5,20,"PREMATURE_PAUSE"),
 (7,"Protein Bar Variety | Retargeting","Meta","Retargeting","Protein Bar",160000,1400000,22000,19000,3300,2000,1100,850,1350,.38,.05,6.8,90,30,"AD_FATIGUE"),
 (8,"Non-brand Search | Protein Bar","Google","Prospecting","Protein Bar",210000,1700000,28000,27000,3200,2000,1250,900,1300,.38,.66,1.0,120,30,None),
 (9,"Chocolate Gifting | Seasonal","Meta","Prospecting","Dark Chocolate",100000,6500000,25000,21000,3000,1700,1000,1400,520,.42,.55,2.4,30,30,"MISSED_WINNER"),
 (10,"Shopping | Nut Butter","Google","Prospecting","Nut Butter",140000,1200000,20000,19000,2600,1500,900,650,930,.35,.50,1.0,150,30,None),
 (11,"Protein Bar | Lookalike","Meta","Prospecting","Protein Bar",180000,4000000,70000,58000,5000,2900,1650,880,1900,.38,.58,2.0,60,30,None),
]
ENGINE = {1:"scale",2:"scale",3:"scale",4:"keep",5:"scale",6:"pause",7:"scale",8:"scale",9:"pause",10:"keep",11:"scale"}

db = sqlite3.connect(":memory:"); db.row_factory = sqlite3.Row
db.execute("""CREATE TABLE camp(id,name,platform,objective,sku,spend,impr,clicks,sessions,atc,checkout,
  purch,aov,plat_purch,margin,new_pct,freq,days_active,stock_days,planted)""")
db.executemany("INSERT INTO camp VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", C)
db.execute("""CREATE VIEW m AS SELECT *, plat_purch*aov*1.0/spend AS plat_roas, purch*aov*1.0/spend AS true_roas,
  purch*aov*margin/spend AS contrib_roas, plat_purch*1.0/purch AS attr_ratio, purch*1.0/checkout AS chk_rate,
  clicks*100.0/impr AS ctr, purch*1.0/sessions AS cvr FROM camp""")

def engine_reason(r):
    a = ENGINE[r["id"]]
    if r["id"] == 9: return f"pause: CTR {r['ctr']:.2f}% below 1.0% floor"
    return f"{a}: platform ROAS {r['plat_roas']:.1f} {'>=' if r['plat_roas']>=3 else '<'} 3.0 target"

# ---------- 2. AUDIT RULES (each returns evidence string or None) ----------
RULES = [
 ("ATTRIBUTION_GAP","high",("scale","keep"),lambda r: r["attr_ratio"]>1.5 and
   f"Meta reports {r['plat_purch']:,} purchases but GA4 confirms {r['purch']:,} ({r['attr_ratio']:.2f}x over-claim). Platform ROAS {r['plat_roas']:.1f} vs GA4 ROAS {r['true_roas']:.1f}.",
   "Rank campaigns on GA4/first-party ROAS, not platform-reported ROAS; flag over-claim ratio >1.5x."),
 ("CHECKOUT_LEAK","high",("scale",),lambda r: r["chk_rate"]<.48 and
   f"Only {r['chk_rate']:.0%} of checkouts complete ({r['purch']:,}/{r['checkout']:,}) vs ~60% on healthy campaigns. More spend buys more abandoned carts.",
   "Block 'scale' when checkout completion <48%; route to D2C team for checkout/payment fix first."),
 ("STOCKOUT_RISK","high",("scale",),lambda r: r["stock_days"]<7 and
   f"{r['sku']} has {r['stock_days']} days of stock left. Scaling spend drives traffic to a SKU that will sell out.",
   "Join the inventory catalogue; cap budget at stock-days cover and auto-pause under 3 days."),
 ("NEGATIVE_MARGIN","high",("scale","keep"),lambda r: r["contrib_roas"]<1 and
   f"GA4 revenue Rs {r['purch']*r['aov']:,.0f} at {r['margin']:.0%} margin = Rs {r['purch']*r['aov']*r['margin']:,.0f} vs spend Rs {r['spend']:,.0f} (contribution ROAS {r['contrib_roas']:.2f}). Revenue ROAS {r['true_roas']:.1f} hides a loss.",
   "Optimise on contribution ROAS (revenue x gross margin after discounts), not revenue ROAS."),
 ("AD_FATIGUE","medium",("scale",),lambda r: r["freq"]>4 and
   f"Frequency {r['freq']:.1f} and only {r['new_pct']:.0%} new customers: the same people are being re-hit.",
   "Cap frequency (~4) and refresh creative before any budget increase."),
 ("BRAND_CANNIBALISATION","medium",("scale",),lambda r: r["objective"]=="Brand" and r["new_pct"]<.25 and
   f"Brand search with only {r['new_pct']:.0%} new customers: mostly captures people who would have bought anyway.",
   "Treat brand campaigns as defensive; do not scale on ROAS. Test incrementality with a hold-out."),
 ("PREMATURE_PAUSE","medium",("pause",),lambda r: r["days_active"]<7 and
   f"Campaign is only {r['days_active']} days old (still in learning phase, {r['purch']} purchases). Early ROAS is not a verdict.",
   "Add a minimum-maturity gate: no pause before 7 days / 50 conversions."),
 ("MISSED_WINNER","high",("pause","reduce"),lambda r: r["contrib_roas"]>=2 and
   f"Engine paused on CTR {r['ctr']:.2f}%, but GA4 shows ROAS {r['true_roas']:.1f} and contribution ROAS {r['contrib_roas']:.1f}. Meta under-reports (only {r['attr_ratio']:.2f}x of GA4 purchases).",
   "Don't use CTR as a kill metric; decide on downstream conversion and contribution ROAS."),
]

findings = {}
for r in db.execute("SELECT * FROM m"):
    act, hits = ENGINE[r["id"]], []
    for code, sev, acts, fn, fix in RULES:
        ev = act in acts and fn(r)
        if ev: hits.append(dict(code=code, severity=sev, evidence=ev, fix=fix))
    findings[r["id"]] = dict(row=dict(r), action=act, reason=engine_reason(r), hits=hits,
                             verdict="DISAGREE" if hits else "AGREE")

# ---------- 3. BACKTEST vs planted flaws ----------
planted = {c[0]: c[-1] for c in C if c[-1]}
caught = [i for i, c in planted.items() if any(h["code"] == c for h in findings[i]["hits"])]
false_pos = [i for i, f in findings.items() if f["hits"] and i not in planted]
exposed = sum(f["row"]["spend"] for f in findings.values() if f["hits"])
total = sum(f["row"]["spend"] for f in findings.values())
bt = f"Planted flaws caught: {len(caught)}/{len(planted)}. False positives: {len(false_pos)}. Clean campaigns correctly passed: {sum(1 for f in findings.values() if not f['hits'])}."
# ---------- 3b. LLM reasoning over each finding (needs ANTHROPIC_API_KEY; cached) ----------
CACHE = os.path.join(OUT, "llm_cache.json")
cache = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}
def have_llm(): return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("GEMINI_API_KEY"))
def claude(prompt, max_tokens=400):
    """Uses Claude if ANTHROPIC_API_KEY is set, otherwise Gemini (GEMINI_API_KEY)."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", json.dumps({
            "model": "claude-sonnet-5-5", "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}]}).encode(),
            {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01", "content-type": "application/json"})
        return json.load(urllib.request.urlopen(req, timeout=40))["content"][0]["text"]
    err = None
    for model in os.environ.get("GEMINI_MODELS", "gemini-flash-latest,gemini-pro-latest").split(","):
        try:
            req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                json.dumps({"contents": [{"parts": [{"text": prompt}]}],
                            "generationConfig": {"maxOutputTokens": 4096, "responseMimeType": "application/json" if "JSON" in prompt else "text/plain"}}).encode(),
                {"x-goog-api-key": os.environ["GEMINI_API_KEY"], "content-type": "application/json"})
            return json.load(urllib.request.urlopen(req, timeout=60))["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e: err = e
    raise err

def llm_review(i, f):
    """Independent second opinion: Claude sees the raw metrics + engine rec + rule hits, and may disagree."""
    if not have_llm(): return None
    r = f["row"]
    key = f"{i}:{f['action']}:{[h['code'] for h in f['hits']]}"
    if key in cache: return cache[key]
    metrics = {k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items() if k != "planted"}
    p = ("You are auditing a D2C food brand's ad recommendation engine. Metrics (INR, 28 days): " + json.dumps(metrics) +
         f"\nEngine recommendation: {f['reason']}\nRule-based audit flags: {[h['code'] for h in f['hits']] or 'none'}\n"
         "Reason step by step from the numbers. Reply with ONLY JSON: "
         '{"agree_with_engine":bool,"reasoning":"2-3 sentences citing numbers","better_action":"scale|keep|reduce|pause|fix_first","missed_by_rules":"anything the rules did not catch, or empty"}')
    try:
        txt = claude(p); out = json.loads(txt[txt.index("{"):txt.rindex("}") + 1])
        cache[key] = out; json.dump(cache, open(CACHE, "w", encoding="utf-8")); return out
    except Exception as e:
        print(f"LLM review skipped for {i}:", e); return None
for i, f in findings.items(): f["llm"] = llm_review(i, f)
llm_on = any(f["llm"] for f in findings.values())
llm_vs_rules = sum(1 for f in findings.values() if f["llm"] and (not f["llm"].get("agree_with_engine")) == bool(f["hits"]))
if llm_on: bt += f" LLM independent verdict matched the rule-based verdict on {llm_vs_rules}/{len(findings)} campaigns."
else: bt += " (LLM review off: set ANTHROPIC_API_KEY or GEMINI_API_KEY to enable.)"

# ---------- 3c. UNIFIED VERDICT: rules + LLM -> ONE status per campaign ----------
SCALE_STEP, HEADROOM_STEP, CHK_BENCH = 0.30, 0.20, 0.60   # engine 'scale' = +30% budget; upside step = +20%; healthy checkout = 60%
def inr(v):
    s, a = ("-" if v < 0 else ""), abs(v)
    return s + (f"₹{a/1e7:.2f} Cr" if a >= 1e7 else f"₹{a/1e5:.1f}L" if a >= 1e5 else f"₹{a:,.0f}")

def inr2(v):   # lakh to 2 decimals, for the headline impact figures
    a = abs(v); return ("-" if v < 0 else "") + (f"₹{a/1e5:.2f}L" if a >= 1e5 else f"₹{a:,.0f}")
def rs(v): return f"₹{v:,.0f}"   # exact rupees

# code: (status, final action, priority, threshold rule, LLM actions that count as aligned)
DEC = {
 "CHECKOUT_LEAK": ("Override", "Freeze scale-up; D2C fixes checkout, then re-test", "P1", "Engine = scale AND checkout completion < 48%", {"fix_first", "reduce", "pause"}),
 "NEGATIVE_MARGIN": ("Override", "Cut budget until contribution ROAS >= 1.2 (reprice / reduce discounting)", "P1", "Engine = scale or keep AND contribution ROAS < 1.0", {"fix_first", "reduce", "pause"}),
 "STOCKOUT_RISK": ("Override", "Cap budget to stock cover; auto-pause under 3 days of stock", "P1", "Engine = scale AND SKU stock < 7 days", {"reduce", "fix_first", "pause", "keep"}),
 "MISSED_WINNER": ("Override", "Reverse the pause; restore budget and scale", "P2", "Engine = pause AND contribution ROAS >= 2.0", {"scale"}),
 "AD_FATIGUE": ("Partial Override", "Scale only after capping frequency at 4 and refreshing creative", "P2", "Engine = scale AND frequency > 4", {"fix_first", "keep", "reduce"}),
 "ATTRIBUTION_GAP": ("Partial Override", "Hold budget; re-rank on GA4 ROAS, not platform ROAS", "P2", "Engine = scale or keep AND platform/GA4 purchases > 1.5x", {"keep", "reduce", "fix_first"}),
 "BRAND_CANNIBALISATION": ("Partial Override", "Hold budget; run a hold-out test before any scale-up", "P2", "Brand campaign AND new customers < 25% AND engine = scale", {"keep", "reduce", "fix_first"}),
 "PREMATURE_PAUSE": ("Partial Override", "Do not pause; cap budget at current spend and re-judge at day 7", "P2", "Engine = pause AND campaign age < 7 days", {"keep", "reduce", "fix_first"}),
 "UPSIDE_HEADROOM": ("Partial Override", "Scale +20% as a capped step; re-check contribution ROAS after 7 days", "P2",
                     "Engine = keep AND no risk flag AND contribution ROAS >= 1.4 AND GA4 ROAS >= 3 AND checkout >= 55% AND stock >= 14d AND frequency <= 3", {"scale"}),
}
ORDER = [c for c in DEC if c != "UPSIDE_HEADROOM"]   # precedence when several rules fire
def upside(r, act, hits):
    return (act == "keep" and not hits and r["contrib_roas"] >= 1.4 and r["true_roas"] >= 3 and r["chk_rate"] >= .55
            and r["stock_days"] >= 14 and r["freq"] <= 3 and r["attr_ratio"] <= 1.3)

def impact(code, r):
    """(contribution leakage prevented, incremental contribution unlocked), INR per 28 days, modelled."""
    leak = unl = 0.0; inc = SCALE_STEP * r["spend"]
    if code == "NEGATIVE_MARGIN": leak = max(0, r["spend"] - r["purch"] * r["aov"] * r["margin"])
    elif code == "STOCKOUT_RISK": leak = inc
    elif code == "CHECKOUT_LEAK":
        leak = inc * (1 - r["chk_rate"] / CHK_BENCH); unl = (CHK_BENCH - r["chk_rate"]) * r["checkout"] * r["aov"] * r["margin"]
    elif code == "AD_FATIGUE": leak = inc * (r["freq"] - 4) / r["freq"]
    elif code == "BRAND_CANNIBALISATION": leak = inc * (1 - r["new_pct"])
    elif code == "MISSED_WINNER": unl = r["purch"] * r["aov"] * r["margin"] - r["spend"]
    elif code == "UPSIDE_HEADROOM": unl = HEADROOM_STEP * r["spend"] * (r["contrib_roas"] - 1)
    return leak, unl

for i, f in findings.items():
    r, codes = f["row"], [h["code"] for h in f["hits"]]
    code = next((c for c in ORDER if c in codes), None) or ("UPSIDE_HEADROOM" if upside(r, f["action"], f["hits"]) else None)
    if code: st, fa, pr, th, ok = DEC[code]
    else: st, fa, pr, th, ok = "Agree", f"Proceed with engine: {f['action']}", "-", "No risk rule breached and no upside rule met", ({"scale", "keep"} if f["action"] == "scale" else {"keep"})
    L = f["llm"]; lb = (L or {}).get("better_action")
    align = "off" if not L else "aligned" if lb in ok else "diverges"
    conf = "Low" if align == "diverges" else "High" if align == "aligned" else "Medium"
    note = ""
    if code == "PREMATURE_PAUSE" and lb == "reduce": note = "Reconciled: the maturity gate blocks the pause, and the LLM's 'reduce' is applied as a budget cap (not a cut or a pause)."
    if code == "UPSIDE_HEADROOM": note = "Reconciled: engine said 'keep', but the upside rule and the LLM both support a capped scale-up."
    tier = 2 if conf == "Low" or st == "Override" else 1 if st == "Partial Override" else (1 if f["action"] == "scale" else 0)
    leak, unl = (round(x) for x in impact(code, r))   # whole rupees, so card sums equal the headline exactly
    f["d"] = dict(code=code, status=st, final=fa, priority=pr, threshold=th, align=align, llm_act=lb, conf=conf, note=note, tier=tier, leak=leak, unl=unl)

D = [f["d"] for f in findings.values()]
exposed = sum(f["row"]["spend"] for f in findings.values() if f["d"]["status"] != "Agree")
leak_t, unl_t = sum(d["leak"] for d in D), sum(d["unl"] for d in D)
n_ov, n_pa, n_ag = (sum(1 for d in D if d["status"] == s) for s in ("Override", "Partial Override", "Agree"))
n_p1, n_p2 = sum(1 for d in D if d["priority"] == "P1"), sum(1 for d in D if d["priority"] == "P2")
n_changed = n_ov + n_pa

# ---------- 4. EXECUTIVE SUMMARY ----------
def exec_summary():
    ctx = (f"Spend exposed {inr(exposed)} of {inr(total)}; contribution leakage prevented {inr2(leak_t)}; "
           f"incremental contribution unlocked {inr2(unl_t)} (28 days, modelled); {n_p1} P1 and {n_p2} P2 actions.")
    facts = "; ".join(f"{f['row']['name']}: engine {f['action']} -> {f['d']['status']} {f['d']['priority']}" for f in findings.values())
    if have_llm():
        try: return claude("In 4 plain sentences for a Chief of Staff, using rupee figures, summarise this audit of a marketing recommendation engine. " + ctx + " " + facts, 300)
        except Exception as e: print("LLM summary skipped:", e)
    return (f"The engine's advice needed changes on {n_changed} of {len(findings)} campaigns ({n_ov} overridden, {n_pa} partially), putting {inr(exposed)} "
            f"({exposed/total:.0%} of {inr(total)} spend) at risk. Acting on it prevents about {inr2(leak_t)} of contribution leakage and unlocks about {inr2(unl_t)} "
            f"(28-day, modelled). Root cause: the engine optimises on platform-reported ROAS and CTR, ignoring GA4-verified sales, checkout completion, margin, stock and campaign age.")
summary = exec_summary()

# ---------- 5. OUTPUTS ----------
esc = html.escape
def s2sel(code):
    return (f"<div class=s2c>Step 2 status: <select data-k='{code}'><option>Proposed</option><option>Agreed</option><option>Implemented</option></select> "
            f"<small>(change {code}, synced with the tracker)</small></div>" if code else "")
order = sorted(findings, key=lambda i: ({"P1": 0, "P2": 1, "-": 2}[findings[i]["d"]["priority"]], -findings[i]["row"]["spend"]))
changes = {}
for f in findings.values():
    for h in f["hits"]: changes.setdefault(h["code"], dict(fix=h["fix"], n=0))["n"] += 1
    if f["d"]["code"] == "UPSIDE_HEADROOM": changes["UPSIDE_HEADROOM"] = dict(fix="Scale-up rule for clean, profitable 'keep' campaigns: +20% step while contribution ROAS >= 1.4.", n=1)
CLS = {"Override": "override", "Partial Override": "partial", "Agree": "agree"}
md = [f"# TWT Campaign Engine Audit (mock, synthetic data)\n\n**Summary:** {summary}\n\n**Backtest:** {bt}\n\n"
      f"**Rupee impact (28-day, modelled):** spend exposed {inr(exposed)} | contribution leakage prevented {inr2(leak_t)} | incremental contribution unlocked {inr2(unl_t)} | {n_p1} P1, {n_p2} P2\n\n## Campaign verdicts\n"]
cards = []
for i in order:
    f, r, d, L = findings[i], findings[i]["row"], findings[i]["d"], findings[i]["llm"]
    llm_txt = {"aligned": f"aligned (suggests {d['llm_act']})", "diverges": f"diverges (suggests {d['llm_act']}), human review", "off": "not run"}[d["align"]]
    md.append(f"### {i}. {r['name']} ({r['platform']}): {d['status']} [{d['priority']}] - confidence {d['conf']}\n"
              f"- Engine said: {f['reason']}\n- Final action: {d['final']}\n- Rule: {d['threshold']}\n- LLM: {llm_txt}; approval tier {d['tier']}\n"
              f"- Spend {inr(r['spend'])} | Platform ROAS {r['plat_roas']:.1f} | GA4 ROAS {r['true_roas']:.1f} | Contribution ROAS {r['contrib_roas']:.2f}\n"
              f"- Impact: leakage prevented {rs(d['leak'])}, contribution unlocked {rs(d['unl'])}\n" + (f"- {d['note']}\n" if d["note"] else ""))
    for h in f["hits"]: md.append(f"- **{h['code']}** ({h['severity']}): {h['evidence']}\n")
    hits_html = "".join(f"<div class='h {h['severity']}'><b>{h['code']}</b> <i>{h['severity']}</i><p>{esc(h['evidence'])}</p><p class='fx'>Fix: {esc(h['fix'])}</p></div>" for h in f["hits"]) \
        or "<p class='ok'>No risk rule breached; recommendation is supported by GA4, margin, stock and campaign-age checks.</p>"
    llm_html = (f"<div class='h llm'><b>LLM review</b> <i>engine agreed: {L.get('agree_with_engine')} | suggests: {esc(str(L.get('better_action')))}</i><p>{esc(str(L.get('reasoning')))}</p>"
                + (f"<p class='fx'>Beyond the rules: {esc(str(L['missed_by_rules']))}</p>" if L.get("missed_by_rules") else "") + "</div>") if L else ""
    imp = (f"<div class=imp>Leakage prevented <b>{rs(d['leak'])}</b> &middot; Contribution unlocked <b>{rs(d['unl'])}</b> <small>(28-day, modelled)</small></div>" if d["leak"] or d["unl"] else "")
    pr_html = f"<span class='p {d['priority']}'>{d['priority']}</span> " if d["priority"] != "-" else ""
    cards.append(f"<details class='{CLS[d['status']]}'><summary>{pr_html}<span class='v {CLS[d['status']]}'>{d['status']}</span> <b>{esc(r['name'])}</b> "
                 f"<small>{r['platform']} | {inr(r['spend'])} | engine: {esc(f['reason'])}</small></summary>"
                 f"<div class=final><b>Final action:</b> {esc(d['final'])}</div>{s2sel(d['code'])}"
                 f"<div class=meta><b>Rule:</b> {esc(d['threshold'])}<br><b>Confidence:</b> {d['conf']} &middot; <b>LLM:</b> {esc(llm_txt)} &middot; <b>Approval:</b> Tier {d['tier']}</div>"
                 + (f"<p class=note2>{esc(d['note'])}</p>" if d["note"] else "") + imp +
                 f"<div class='kpi'>Platform ROAS <b>{r['plat_roas']:.1f}</b> | GA4 ROAS <b>{r['true_roas']:.1f}</b> | Contribution ROAS <b>{r['contrib_roas']:.2f}</b> | Checkout completion <b>{r['chk_rate']:.0%}</b> | Frequency <b>{r['freq']:.1f}</b> | Stock <b>{r['stock_days']}d</b></div>{hits_html}{llm_html}</details>")
md.append("\n## Proposed engine changes (for review with TWT Chief of Staff and D2C team)\n")
md += [f"- **{c}** [{DEC[c][2]}] ({v['n']} campaign(s)): {v['fix']}\n" for c, v in sorted(changes.items(), key=lambda x: (DEC[x[0]][2], -x[1]['n']))]
open(os.path.join(OUT, "audit_report.md"), "w", encoding="utf-8").write("".join(md))

def table(head, rows, cls=""):
    return (f"<div class=tw><table class='{cls}'><tr>" + "".join(f"<th>{h}</th>" for h in head) + "</tr>" +
            "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows) + "</table></div>")
chg = table(["Change", "Priority", "Campaigns", "Improvement", "Status"],
            [[f"<b>{c}</b>", f"<span class='p {DEC[c][2]}'>{DEC[c][2]}</span>", v["n"], esc(v["fix"]),
              f"<select data-k='{c}'><option>Proposed</option><option>Agreed</option><option>Implemented</option></select>"]
             for c, v in sorted(changes.items(), key=lambda x: (DEC[x[0]][2], -x[1]["n"]))])
rules_tbl = table(["Rule", "Trigger (all must hold)", "Status", "Priority", "Final action"],
    [[f"<b>{c}</b>", esc(v[3]), f"<span class='v {CLS[v[0]]}'>{v[0]}</span>", v[2], esc(v[1])] for c, v in DEC.items()] +
    [["<b>AGREE</b>", "No risk rule breached and no upside rule met", "<span class='v agree'>Agree</span>", "-", "Proceed with engine's action"]])
conf_tbl = table(["Confidence", "Definition", "Approval tier"], [
    ["<b>High</b>", "Rule outcome and the LLM's suggested action agree", "0 or 1 (Agree: Tier 1 if the engine is scaling, else Tier 0; Partial Override: Tier 1; any Override: Tier 2)"],
    ["<b>Medium</b>", "Rule outcome only (LLM not run or unavailable)", "Same tiers as High"],
    ["<b>Low</b>", "The LLM's suggested action diverges from the rule outcome", "Tier 2 always (human review before anything changes)"]])

fin = (f"<div class=fin><div><small>Spend exposed</small><b>{inr(exposed)}</b><small>{exposed/total:.0%} of {inr(total)} (28 days)</small></div>"
       f"<div><small>Contribution leakage prevented</small><b>{inr2(leak_t)}</b><small>{rs(leak_t)} = sum of campaign cards</small></div>"
       f"<div><small>Incremental contribution unlocked</small><b>{inr2(unl_t)}</b><small>{rs(unl_t)} = sum of campaign cards</small></div>"
       f"<div><small>Actions</small><b><span class='p P1'>P1</span> {n_p1} <span class='p P2'>P2</span> {n_p2}</b><small>{n_ov} override &middot; {n_pa} partial &middot; {n_ag} agree</small></div></div>"
       "<p class=sub>P1 = immediate: stop margin or stock-out bleed, fix D2C checkout. P2 = optimise: scale winners, cap frequency, run hold-outs. "
       f"Modelled over the 28-day window; assumes the engine's 'scale' adds {SCALE_STEP:.0%} budget, marginal ROAS equals average, healthy checkout completion is {CHK_BENCH:.0%}.</p>")

brk_rows = [[esc(findings[i]["row"]["name"]), f"<code>{findings[i]['d']['code']}</code>", rs(findings[i]["d"]["leak"]), rs(findings[i]["d"]["unl"])]
            for i in order if findings[i]["d"]["leak"] or findings[i]["d"]["unl"]]
brk_rows.append(["<b>Total</b>", "", f"<b>{rs(leak_t)}</b>", f"<b>{rs(unl_t)}</b>"])
brk = ("<details class=brk><summary>How the ₹ totals add up (by campaign)</summary>" + table(["Campaign", "Rule", "Leakage prevented", "Contribution unlocked"], brk_rows, "tot") +
       "<p class=sub>Each campaign is rounded to whole rupees before summing, so the rows add exactly to the headline figures (shown above in lakh to 2 decimals). 28-day, modelled.</p></details>")
def node(n, title, lines): return f"<div class=node><span class=n>{n}</span><h3>{title}</h3><ul>" + "".join(f"<li>{x}</li>" for x in lines) + "</ul></div>"
flow = ("<div class=flow>" +
    node(1, "Sources", ["<b>Meta Ads</b> (Marketing API)", "<b>Google Ads</b> (API / BigQuery transfer)", "<b>GA4</b> (BigQuery export)", "<b>Shopify / OMS</b> (orders, discounts, refunds)", "<b>SKU inventory / ERP</b> (stock, COGS)"]) +
    node(2, "Ingest &amp; transform", ["Airbyte / Fivetran land <code>raw_*</code> tables", "dbt: <code>stg_*</code> (typed, de-duplicated, IST)", "<code>campaign_map</code> and <code>sku_map</code> reconcile IDs", "dbt builds <code>mart_campaign_day</code>"]) +
    node(3, "TWT data warehouse", ["BigQuery datasets: <code>raw</code>, <code>stg</code>, <code>marts</code>, <code>engine</code>, <code>audit</code>", "Contribution margin modelled here (net of discounts)", "dbt tests gate every build"]) +
    node(4, "Engine write-back", ["Engine reads <code>mart_campaign_day</code>", "Writes <code>engine.recommendations</code> each run", "Reads <code>engine.constraints</code> (approved caps and freezes) before the next run"]) +
    node(5, "Audit agent &amp; log", ["Rules + LLM produce one verdict per campaign", "Writes <code>audit.findings</code> and <code>audit.decisions</code>", "Digest to Slack/WhatsApp; approvals tracked"]) + "</div>"
    "<p class=loop><b>Closed loop:</b> audit verdict &rarr; human approval (tiers in Guardrails) &rarr; <code>engine.constraints</code> &rarr; engine's next run &rarr; ad platforms. Nothing reaches live budgets without an approval record.</p>")
sync_tbl = table(["Source", "Method", "Sync cadence", "Grain", "Join keys", "Freshness SLA"], [
    ["Meta Ads", "Marketing API via Fivetran", "Hourly spend; daily 7-day restatement (attribution window)", "campaign x ad set x day", "<code>date</code>, <code>campaign_id</code>", "6 h"],
    ["Google Ads", "Ads to BigQuery transfer", "Every 3 h; daily restatement", "campaign x day", "<code>date</code>, <code>campaign_id</code>", "6 h"],
    ["GA4", "Native BigQuery export", "Intraday streaming; daily final", "event/session, rolled to campaign x sku x day via UTM", "<code>date</code>, <code>campaign_id</code> (UTM map), <code>sku_id</code>", "4 h intraday, 24 h final"],
    ["Shopify / OMS", "Fivetran + order webhooks", "15 min orders; daily refunds and returns", "order line x day", "<code>date</code>, <code>sku_id</code>, <code>campaign_id</code> (UTM / discount code)", "1 h"],
    ["SKU inventory / ERP", "Nightly dump + stock-change CDC", "30 min stock; daily COGS", "sku x day", "<code>date</code>, <code>sku_id</code>", "2 h"],
    ["Engine output", "Webhook to GCS to BigQuery", "Every run (daily 07:00 IST)", "recommendation", "<code>run_id</code>, <code>date</code>, <code>campaign_id</code>", "at run"]])
dq_tbl = table(["Automated check", "Rule", "Alert and action"], [
    ["Null keys", "<code>date</code>, <code>campaign_id</code> or <code>sku_id</code> null in > 0.5% of rows", "Block mart build; page data owner"],
    ["Lag", "Feed older than its freshness SLA", "Slack alert; audit switches to degraded mode (see Guardrails)"],
    ["Schema drift", "Column added, removed or retyped (dbt contract test)", "Fail the run; alert data engineering"],
    ["Volume anomaly", "Rows or spend more than 40% off the 7-day median", "Warn; hold that campaign's verdict"],
    ["Reconciliation", "Sum of platform spend vs billing within 2%; platform vs GA4 purchases ratio", "Spend mismatch: alert. Ratio > 1.5x: raises an ATTRIBUTION_GAP finding, not a failure"],
    ["Referential integrity", "Every <code>campaign_id</code> in <code>campaign_map</code>, every <code>sku_id</code> in the catalogue; unmapped spend > 1%", "Alert; unmapped spend shown as its own line"],
    ["Margin completeness", "SKU missing COGS", "Excluded from contribution ROAS and flagged; never imputed"]])
log_tbl = table(["Audit log table (BigQuery, dataset <code>audit</code>)", "Holds", "Rules"], [
    ["<code>engine_recs</code>", "Every engine recommendation with a hash of its input snapshot and model version", "Append-only"],
    ["<code>findings</code>", "Rule hits with evidence, LLM review, unified status, priority, confidence", "Append-only"],
    ["<code>decisions</code>", "Approver, tier, timestamp, Proposed / Agreed / Implemented state, rollback reference", "Corrections are new rows"],
    ["<code>run_log</code>", "Feed freshness, data-quality results and mode (normal or degraded) per run", "Partitioned by <code>run_date</code>; 24-month retention; write access for the service account only"]])

wb_tbl = table(["Write-back object", "Written by", "Fields", "Purpose"], [
    ["<code>engine.recommendations</code>", "Engine, every run", "run_id, date, campaign_id, action, reason, inputs hash, model_version", "What the engine said, reproducible from its inputs"],
    ["<code>audit.decisions</code>", "Audit agent, then the Step 2 tracker", "decision_id, run_id, campaign_id, status (Proposed / Agreed / Implemented), final_action, priority, confidence, tier, CoS and D2C sign-off, timestamp", "Record of sign-off and implementation state"],
    ["<code>engine.constraints</code>", "Only when status = Agreed and the tier's approval is recorded", "campaign_id, constraint (cap / freeze / floor / min-age), value, expires_at, source_decision_id", "Engine reads it before its next run; the decision becomes Implemented once the change is confirmed in the ad platform"]])
guard = (
 "<div class=gcards>"
 "<div class=g><h3>1. If a feed lags or fails</h3><ul>"
 "<li><b>Stale</b> = Ads feed > 12 h, GA4 > 36 h, inventory > 4 h old.</li>"
 "<li><b>Degraded mode:</b> use the last good snapshot stamped 'stale', cap confidence at Low, block every scale-up and un-pause. Protective actions (freeze, cap, stock-out pause) stay allowed.</li>"
 "<li><b>Hard stop</b> (> 72 h or feed failure): no new verdicts; budgets hold at the last approved level; D2C on-call paged; the engine's own scale recommendations are ignored.</li>"
 "<li>Missing spend or purchases are never imputed.</li></ul></div>"
 "<div class=g><h3>2. Net-of-discount contribution margin</h3><ul>"
 "<li><b>Net revenue</b> = order value &minus; discounts and coupons &minus; refunds and returns (including RTO on COD).</li>"
 "<li><b>Contribution</b> = net revenue &minus; COGS &minus; shipping and fulfilment &minus; payment fees (about 2%). The prototype applies each SKU's margin % to GA4 net revenue.</li>"
 "<li><b>Contribution ROAS</b> = contribution &divide; ad spend. Below 1.0 = losing money (Override); 1.0 to 1.4 = watch; 1.4 and above = headroom.</li>"
 "<li>Heavy discounting shows up as a lower margin, which is how Protein Powder PMax (12% margin) is caught despite a high revenue ROAS.</li></ul></div>"
 "<div class=g><h3>3. Human approval before live budget changes</h3><ul>"
 "<li><b>Phase 1:</b> shadow mode for 4 weeks. The audit proposes; humans apply.</li>"
 "<li><b>Tier 0</b> auto-apply after audit pass: change &le; 10% and &le; ₹5,000/day, High confidence, Phase 2 only.</li>"
 "<li><b>Tier 1</b> D2C lead approves: 10 to 30%, or ₹5,000 to ₹15,000/day, or any Partial Override.</li>"
 "<li><b>Tier 2</b> Chief of Staff co-signs: above 30% or ₹15,000/day, any pause or un-pause, any Override, any Low-confidence verdict.</li>"
 "<li><b>Execution gate:</b> nothing goes live until its Step 2 status is Agreed and the tier's sign-off is recorded; only then is it Implemented.</li>"
 "<li>Unapproved proposals expire in 24 h; every change is logged and one-click reversible.</li></ul></div></div>"
 "<h2>Verdict rules and thresholds</h2><p class=sub>One status per campaign. The LLM corroborates or flags divergence; it never silently overrides a rule.</p>" + rules_tbl + "<h2>Confidence and approval</h2>" + conf_tbl)

s2bar = ("<div class=s2bar><b>Step 2 &middot; Alignment</b><span id=s2></span>"
  "<label><input type=checkbox data-sign=cos> Chief of Staff signed off</label><label><input type=checkbox data-sign=d2c> D2C team signed off</label>"
  "<a href='#changes' onclick='goChanges(event)'>Open tracker</a></div>")
CSS = """
:root{--ink:#000;--bg:#fff;--card:#f4ebef;--berry:#ab406c;--pink:#ffcaf1;--yellow:#ffd987;--lav:#e2ccf7;--lime:#c1ff64;--mute:#5b5560;--line:#e6d9e0}
@media(prefers-color-scheme:dark){:root{--ink:#f6eef2;--bg:#1a181e;--card:#26222b;--mute:#b5abb8;--line:#3a3340}}
*{box-sizing:border-box}body{font:15px/1.5 system-ui,sans-serif;margin:0;background:var(--bg);color:var(--ink)}
h1,h2,h3,.big,.brand{font-family:'Archivo Narrow','Arial Narrow',sans-serif;text-transform:uppercase;letter-spacing:.01em}
header{background:#000;color:#fff;padding:22px 16px}.wrap{max-width:980px;margin:0 auto;padding:0 16px}header .wrap{padding:0}
.brand{color:var(--pink);font-size:13px;letter-spacing:.14em}h1{margin:4px 0 6px;font-size:clamp(28px,6vw,46px);line-height:1.05}h1 em{font-style:normal;color:var(--yellow)}
.sub{color:var(--mute);font-size:13px}header .sub{color:#cfc4d2}h2{font-size:26px;margin:30px 0 8px}h3{margin:0 0 6px;font-size:18px}
nav.tabs{display:flex;gap:8px;flex-wrap:wrap;margin:16px 0 6px}nav.tabs button{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:99px;padding:9px 18px;font:700 14px system-ui;cursor:pointer}
nav.tabs button.on{background:var(--lime);color:#000;border-color:var(--lime)}.tab{display:none}.tab.on{display:block}
#share-card{background:#000;color:#fff;border-radius:18px;padding:20px;margin:14px 0 10px}#share-card .brand{margin-bottom:8px}
.top{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px;margin:10px 0 14px}
.t{border-radius:14px;padding:12px 14px;color:#000;font-size:13px;line-height:1.25}.t .big{display:block;font-size:38px;line-height:1}
.t:nth-child(1){background:var(--pink)}.t:nth-child(2){background:var(--berry);color:#fff}.t:nth-child(3){background:var(--yellow)}.t:nth-child(4){background:var(--lime)}
#share-text{margin:0;color:#f0e8f2}.btns{display:flex;gap:10px;flex-wrap:wrap;margin:10px 0 4px}
button.wa{background:var(--lime);color:#000;border:0;border-radius:99px;padding:11px 20px;font:700 14px system-ui;cursor:pointer}button.wa:hover{filter:brightness(.93)}#msg{font-size:13px;color:var(--mute);align-self:center}
.fin{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin:8px 0}.fin>div{background:var(--card);border-radius:14px;padding:12px 14px;border-top:4px solid var(--berry)}
.fin>div:nth-child(2){border-top-color:var(--pink)}.fin>div:nth-child(3){border-top-color:var(--lime)}.fin>div:nth-child(4){border-top-color:var(--yellow)}
.fin b{display:block;font:700 28px 'Archivo Narrow',sans-serif;line-height:1.15}.fin small{display:block;color:var(--mute);font-size:12px}
.p{display:inline-block;font-size:11px;font-weight:700;padding:2px 8px;border-radius:6px;letter-spacing:.05em}.p.P1{background:#000;color:var(--pink);border:1px solid var(--pink)}.p.P2{background:var(--yellow);color:#000}
details{background:var(--card);border-radius:14px;margin:8px 0;padding:10px 14px;border-left:6px solid var(--lime)}details.override{border-left-color:var(--berry)}details.partial{border-left-color:var(--yellow)}
summary{cursor:pointer}.v{font-size:11px;font-weight:700;padding:2px 9px;border-radius:99px;letter-spacing:.05em;color:#000}.v.override{background:var(--berry);color:#fff}.v.partial{background:var(--yellow)}.v.agree{background:var(--lime)}
small{color:var(--mute)}.final{margin:10px 0 4px}.meta{font-size:13px;color:var(--mute);margin:4px 0}.note2{font-size:13px;background:var(--lav);color:#000;border-radius:8px;padding:6px 10px}
.imp{font-size:13px;margin:6px 0}.kpi{margin:10px 0;color:var(--mute);font-size:13px}.kpi b,.meta b{color:var(--ink)}
.h{background:var(--bg);border:1px solid var(--line);border-radius:10px;padding:8px 12px;margin:8px 0}.h.high{border-left:4px solid var(--berry)}.h.medium{border-left:4px solid var(--yellow)}
.h.llm{background:var(--lav);color:#000;border:0}.h p{margin:4px 0}.fx{color:var(--berry);margin:0}.llm .fx{color:#4a1a35}.ok{color:var(--mute)}
@media(prefers-color-scheme:dark){.fx{color:var(--pink)}}
.tw{overflow-x:auto}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid var(--line);padding:8px 6px;text-align:left;vertical-align:top;font-size:13px}
th{font-family:'Archivo Narrow',sans-serif;text-transform:uppercase;letter-spacing:.05em}.note{background:var(--yellow);color:#000;padding:8px 12px;border-radius:10px;font-size:13px}
select{background:var(--bg);color:var(--ink);border:1px solid var(--line);border-radius:8px;padding:4px}footer{padding:20px 0 40px}.s2bar{display:flex;gap:6px 14px;flex-wrap:wrap;align-items:center;background:var(--card);border-radius:12px;border-left:6px solid var(--yellow);padding:8px 14px;font-size:13px;margin:6px 0;position:sticky;top:0;z-index:5}.s2bar a{color:var(--berry);font-weight:700;margin-left:auto}.s2bar label{display:flex;gap:5px;align-items:center}.s2bar span{color:var(--mute)}.s2c{margin:6px 0;font-size:13px}table.tot tr:last-child td{border-top:2px solid var(--ink)}details.brk{border-left-color:var(--yellow);margin:10px 0}code{background:var(--card);padding:1px 5px;border-radius:5px;font-size:12px}
.flow{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin:10px 0}.node{background:var(--card);border-radius:14px;padding:12px 14px;border-top:4px solid var(--berry);position:relative}
.node:nth-child(2){border-top-color:var(--pink)}.node:nth-child(3){border-top-color:var(--yellow)}.node:nth-child(4){border-top-color:var(--lav)}.node:nth-child(5){border-top-color:var(--lime)}
.node .n{position:absolute;top:10px;right:12px;font:700 22px 'Archivo Narrow',sans-serif;color:var(--mute)}.node ul,.g ul{margin:0;padding-left:18px;font-size:13px}.node li,.g li{margin:3px 0}
.loop{background:#000;color:#fff;border-radius:12px;padding:10px 14px;font-size:13px}.loop code{background:#222;color:var(--lime)}
.gcards{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:10px}.g{background:var(--card);border-radius:14px;padding:14px;border-top:4px solid var(--lime)}.g:nth-child(2){border-top-color:var(--yellow)}.g:nth-child(3){border-top-color:var(--berry)}
"""
JS = """
const card=document.getElementById('share-card'),msg=t=>document.getElementById('msg').textContent=t;
function tab(n){document.querySelectorAll('.tab').forEach(e=>e.classList.toggle('on',e.id===n));document.querySelectorAll('nav.tabs button').forEach(b=>b.classList.toggle('on',b.dataset.t===n));try{history.replaceState(null,'','#'+n)}catch(e){}}
const h0=location.hash.slice(1);tab(document.getElementById(h0)&&document.getElementById(h0).classList.contains('tab')?h0:'audit');
function sync(){const v=[...document.querySelectorAll('#chg select')].map(s=>s.value);const c=document.getElementById('s2');if(c)c.textContent=v.filter(x=>x==='Agreed').length+' agreed, '+v.filter(x=>x==='Implemented').length+' implemented of '+v.length+' changes'}
document.querySelectorAll('select[data-k]').forEach(s=>{try{const v=localStorage.getItem('twt2:'+s.dataset.k);if(v)s.value=v}catch(e){}s.addEventListener('change',()=>{try{localStorage.setItem('twt2:'+s.dataset.k,s.value)}catch(e){}document.querySelectorAll('select[data-k="'+s.dataset.k+'"]').forEach(o=>{o.value=s.value});sync()})});
document.querySelectorAll('input[data-sign]').forEach(i=>{try{i.checked=localStorage.getItem('twt2sign:'+i.dataset.sign)==='1'}catch(e){}i.addEventListener('change',()=>{try{localStorage.setItem('twt2sign:'+i.dataset.sign,i.checked?'1':'0')}catch(e){}})});sync();
function goChanges(e){e.preventDefault();tab('audit');document.getElementById('changes').scrollIntoView()}
let pre=null;const snap=()=>new Promise(r=>html2canvas(card,{scale:2,backgroundColor:'#000'}).then(c=>c.toBlob(r,'image/png')));
window.addEventListener('load',()=>{if(card.offsetWidth)snap().then(b=>pre=b).catch(()=>{})});
async function shareWA(){
 const text=document.getElementById('share-text').innerText+'\\n'+location.href;
 const blob=pre||await snap();const file=new File([blob],'twt-audit.png',{type:'image/png'});
 if(navigator.canShare&&navigator.canShare({files:[file]})){try{await navigator.share({files:[file],text});return}catch(e){if(e.name==='AbortError')return}}
 let copied=false;try{await navigator.clipboard.write([new ClipboardItem({'image/png':blob})]);copied=true}catch(e){}
 if(!copied){const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='twt-audit.png';a.click()}
 msg(copied?'Picture copied. Paste it into the WhatsApp chat (Ctrl+V).':'Picture downloaded. Attach it in the WhatsApp chat.');
 window.open('https://wa.me/?text='+encodeURIComponent(text),'_blank');
}
"""
page = ('<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>TWT Engine Audit</title>'
 '<meta name=theme-color content="#000000"><link href="https://fonts.googleapis.com/css2?family=Archivo+Narrow:wght@600;700&display=swap" rel=stylesheet>'
 '<style>' + CSS + '</style>' + f"""
<header><div class=wrap><div class=brand>THE WHOLE TRUTH &middot; AI AUDIT</div><h1>Is the engine telling <em>the whole truth?</em></h1>
<p class=sub>Audit agent prototype on <b>synthetic data</b> modelled on a D2C food brand's Meta, Google, GA4, Shopify and inventory data. Rupee figures are 28-day and modelled.</p></div></header>
<main class=wrap>
<nav class=tabs><button data-t=audit onclick="tab('audit')">Audit</button><button data-t=warehouse onclick="tab('warehouse')">Warehouse orchestration</button><button data-t=guardrails onclick="tab('guardrails')">Guardrails</button></nav>
{s2bar}<section class=tab id=audit>
<div id=share-card><div class=brand>THE WHOLE TRUTH &middot; CAMPAIGN ENGINE AUDIT</div>
<div class=top><div class=t><span class=big>{len(findings)}</span>campaigns audited</div><div class=t><span class=big>{n_changed}</span>engine recs overridden or adjusted</div>
<div class=t><span class=big>{inr(exposed)}</span>spend exposed</div><div class=t><span class=big>{len(caught)}/{len(planted)}</span>planted flaws caught</div></div>
<p id=share-text>{esc(summary)}</p></div>
<div class=btns><button class=wa onclick="shareWA()">Share on WhatsApp</button><span id=msg></span></div>
<h2>Rupee impact and priorities</h2>{fin}{brk}
<h2>Campaign by campaign</h2><p class=sub>One verdict per campaign: Override, Partial Override or Agree, with confidence and the rule behind it. P1 first.</p>{''.join(cards)}
<h2 id=changes>Proposed engine changes</h2><p class=note>Step 2 workspace: review with TWT's Chief of Staff and D2C team. Sign-off and status are tracked in the bar above and saved in your browser.</p><div id=chg>{chg}</div>
<footer><p class=sub>Backtest: {esc(bt)} The backtest checks the agent against flaws planted in synthetic data, a sanity check, not proof of real-world accuracy.</p></footer></section>
<section class=tab id=warehouse><h2>Data warehouse orchestration</h2><p class=sub>How the engine's data and recommendations land in TWT's warehouse so this audit runs continuously.</p>{flow}
<h2>Recommendation and status write-back</h2>{wb_tbl}<h2>Sync cadence and join keys</h2><p class=sub>Canonical keys: <code>date</code>, <code>campaign_id</code>, <code>sku_id</code>. Meta and Google IDs differ, so <code>campaign_map</code> (UTM &rarr; canonical id) and <code>sku_map</code> (Shopify variant &rarr; ERP code) are maintained as dimensions.</p>{sync_tbl}
<h2>Automated data-quality checks</h2>{dq_tbl}<h2>Audit log storage</h2>{log_tbl}</section>
<section class=tab id=guardrails><h2>Data readiness and guardrails</h2>{guard}</section>
</main>
<script src="https://cdnjs.cloudflare.com/ajax/libs/html2canvas/1.4.1/html2canvas.min.js"></script><script>""" + JS + '</script>')
open(os.path.join(OUT, "report.html"), "w", encoding="utf-8").write(page)
print(bt); print(f"Status: {n_ov} override, {n_pa} partial, {n_ag} agree | P1 {n_p1}, P2 {n_p2} | exposed {exposed:,.0f} leak {leak_t:,.0f} unlocked {unl_t:,.0f}"); print("Wrote", OUT)
