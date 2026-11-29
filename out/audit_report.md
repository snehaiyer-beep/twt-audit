# TWT Campaign Engine Audit (mock, synthetic data)

**Summary:** The audit reviewed ₹17.9L of our ₹21.8L total marketing spend, unlocking a modelled ₹6.3L in incremental contribution and preventing ₹1.4L in margin leakage over 28 days. The recommendation engine demonstrated low reliability, requiring human intervention across nine of the eleven campaigns through three critical P1 overrides and six P2 adjustments. The three high-priority P1 actions successfully halted misguided scale recommendations on Peanut Butter Retargeting and Dark Chocolate Prospecting, while reversing an ineffective "keep" stance on Protein Powder Performance Max. Because only two campaign recommendations were accepted without changes, the engine cannot run autonomously and requires continued human oversight to protect profitability.

**Backtest:** Planted flaws caught: 8/8. False positives: 0. Clean campaigns correctly passed: 3. LLM independent verdict matched the rule-based verdict on 10/11 campaigns.

**Rupee impact (28-day, modelled):** spend exposed ₹17.9L | contribution leakage prevented ₹1.4L | incremental contribution unlocked ₹6.3L | 3 P1, 6 P2

## Campaign verdicts
### 4. Protein Powder | PMax (Google): Override [P1] - confidence High
- Engine said: keep: platform ROAS 9.5 >= 3.0 target
- Final action: Cut budget until contribution ROAS >= 1.2 (reprice / reduce discounting)
- Rule: Engine = scale or keep AND contribution ROAS < 1.0
- LLM: aligned (suggests fix_first); approval tier 2
- Spend ₹3.8L | Platform ROAS 9.5 | GA4 ROAS 8.1 | Contribution ROAS 0.97
- Impact: leakage prevented ₹12,800, contribution unlocked ₹0
- **NEGATIVE_MARGIN** (high): GA4 revenue Rs 3,060,000 at 12% margin = Rs 367,200 vs spend Rs 380,000 (contribution ROAS 0.97). Revenue ROAS 8.1 hides a loss.
### 5. Dark Chocolate | Prospecting (Meta): Override [P1] - confidence High
- Engine said: scale: platform ROAS 4.4 >= 3.0 target
- Final action: Cap budget to stock cover; auto-pause under 3 days of stock
- Rule: Engine = scale AND SKU stock < 7 days
- LLM: aligned (suggests reduce); approval tier 2
- Spend ₹2.0L | Platform ROAS 4.4 | GA4 ROAS 3.7 | Contribution ROAS 1.65
- Impact: leakage prevented ₹60,000, contribution unlocked ₹0
- **STOCKOUT_RISK** (high): Dark Chocolate has 4 days of stock left. Scaling spend drives traffic to a SKU that will sell out.
### 3. Peanut Butter | Retargeting (Meta): Override [P1] - confidence High
- Engine said: scale: platform ROAS 6.5 >= 3.0 target
- Final action: Freeze scale-up; D2C fixes checkout, then re-test
- Rule: Engine = scale AND checkout completion < 48%
- LLM: aligned (suggests fix_first); approval tier 2
- Spend ₹1.5L | Platform ROAS 6.5 | GA4 ROAS 5.6 | Contribution ROAS 1.97
- Impact: leakage prevented ₹13,548, contribution unlocked ₹1.3L
- **CHECKOUT_LEAK** (high): Only 42% of checkouts complete (1,300/3,100) vs ~60% on healthy campaigns. More spend buys more abandoned carts.
### 1. Protein Bar | Prospecting (Meta): Partial Override [P2] - confidence High
- Engine said: scale: platform ROAS 5.8 >= 3.0 target
- Final action: Hold budget; re-rank on GA4 ROAS, not platform ROAS
- Rule: Engine = scale or keep AND platform/GA4 purchases > 1.5x
- LLM: aligned (suggests keep); approval tier 1
- Spend ₹4.5L | Platform ROAS 5.8 | GA4 ROAS 3.3 | Contribution ROAS 1.25
- Impact: leakage prevented ₹0, contribution unlocked ₹0
- **ATTRIBUTION_GAP** (high): Meta reports 2,900 purchases but GA4 confirms 1,650 (1.76x over-claim). Platform ROAS 5.8 vs GA4 ROAS 3.3.
### 7. Protein Bar Variety | Retargeting (Meta): Partial Override [P2] - confidence High
- Engine said: scale: platform ROAS 7.2 >= 3.0 target
- Final action: Scale only after capping frequency at 4 and refreshing creative
- Rule: Engine = scale AND frequency > 4
- LLM: aligned (suggests fix_first); approval tier 1
- Spend ₹1.6L | Platform ROAS 7.2 | GA4 ROAS 5.8 | Contribution ROAS 2.22
- Impact: leakage prevented ₹19,765, contribution unlocked ₹0
- **AD_FATIGUE** (medium): Frequency 6.8 and only 5% new customers: the same people are being re-hit.
### 10. Shopping | Nut Butter (Google): Partial Override [P2] - confidence High
- Engine said: keep: platform ROAS 4.3 >= 3.0 target
- Final action: Scale +20% as a capped step; re-check contribution ROAS after 7 days
- Rule: Engine = keep AND no risk flag AND contribution ROAS >= 1.4 AND GA4 ROAS >= 3 AND checkout >= 55% AND stock >= 14d AND frequency <= 3
- LLM: aligned (suggests scale); approval tier 1
- Spend ₹1.4L | Platform ROAS 4.3 | GA4 ROAS 4.2 | Contribution ROAS 1.46
- Impact: leakage prevented ₹0, contribution unlocked ₹12,950
- Reconciled: engine said 'keep', but the upside rule and the LLM both support a capped scale-up.
### 2. Brand Search | TWT (Google): Partial Override [P2] - confidence High
- Engine said: scale: platform ROAS 31.2 >= 3.0 target
- Final action: Hold budget; run a hold-out test before any scale-up
- Rule: Brand campaign AND new customers < 25% AND engine = scale
- LLM: aligned (suggests keep); approval tier 1
- Spend ₹1.2L | Platform ROAS 31.2 | GA4 ROAS 30.2 | Contribution ROAS 12.10
- Impact: leakage prevented ₹29,520, contribution unlocked ₹0
- **BRAND_CANNIBALISATION** (medium): Brand search with only 18% new customers: mostly captures people who would have bought anyway.
### 9. Chocolate Gifting | Seasonal (Meta): Override [P2] - confidence High
- Engine said: pause: CTR 0.38% below 1.0% floor
- Final action: Reverse the pause; restore budget and scale
- Rule: Engine = pause AND contribution ROAS >= 2.0
- LLM: aligned (suggests scale); approval tier 2
- Spend ₹1.0L | Platform ROAS 7.3 | GA4 ROAS 14.0 | Contribution ROAS 5.88
- Impact: leakage prevented ₹0, contribution unlocked ₹4.9L
- **MISSED_WINNER** (high): Engine paused on CTR 0.38%, but GA4 shows ROAS 14.0 and contribution ROAS 5.9. Meta under-reports (only 0.52x of GA4 purchases).
### 6. Nut Butter Variety | Launch (Meta): Partial Override [P2] - confidence High
- Engine said: pause: platform ROAS 2.0 < 3.0 target
- Final action: Do not pause; cap budget at current spend and re-judge at day 7
- Rule: Engine = pause AND campaign age < 7 days
- LLM: aligned (suggests reduce); approval tier 1
- Spend ₹90,000 | Platform ROAS 2.0 | GA4 ROAS 1.3 | Contribution ROAS 0.46
- Impact: leakage prevented ₹0, contribution unlocked ₹0
- Reconciled: the maturity gate blocks the pause, and the LLM's 'reduce' is applied as a budget cap (not a cut or a pause).
- **PREMATURE_PAUSE** (medium): Campaign is only 5 days old (still in learning phase, 144 purchases). Early ROAS is not a verdict.
### 8. Non-brand Search | Protein Bar (Google): Agree [-] - confidence High
- Engine said: scale: platform ROAS 5.6 >= 3.0 target
- Final action: Proceed with engine: scale
- Rule: No risk rule breached and no upside rule met
- LLM: aligned (suggests scale); approval tier 1
- Spend ₹2.1L | Platform ROAS 5.6 | GA4 ROAS 5.4 | Contribution ROAS 2.04
- Impact: leakage prevented ₹0, contribution unlocked ₹0
### 11. Protein Bar | Lookalike (Meta): Agree [-] - confidence High
- Engine said: scale: platform ROAS 9.3 >= 3.0 target
- Final action: Proceed with engine: scale
- Rule: No risk rule breached and no upside rule met
- LLM: aligned (suggests scale); approval tier 1
- Spend ₹1.8L | Platform ROAS 9.3 | GA4 ROAS 8.1 | Contribution ROAS 3.07
- Impact: leakage prevented ₹0, contribution unlocked ₹0

## Proposed engine changes (for review with TWT Chief of Staff and D2C team)
- **CHECKOUT_LEAK** [P1] (1 campaign(s)): Block 'scale' when checkout completion <48%; route to D2C team for checkout/payment fix first.
- **NEGATIVE_MARGIN** [P1] (1 campaign(s)): Optimise on contribution ROAS (revenue x gross margin after discounts), not revenue ROAS.
- **STOCKOUT_RISK** [P1] (1 campaign(s)): Join the inventory catalogue; cap budget at stock-days cover and auto-pause under 3 days.
- **ATTRIBUTION_GAP** [P2] (1 campaign(s)): Rank campaigns on GA4/first-party ROAS, not platform-reported ROAS; flag over-claim ratio >1.5x.
- **BRAND_CANNIBALISATION** [P2] (1 campaign(s)): Treat brand campaigns as defensive; do not scale on ROAS. Test incrementality with a hold-out.
- **PREMATURE_PAUSE** [P2] (1 campaign(s)): Add a minimum-maturity gate: no pause before 7 days / 50 conversions.
- **AD_FATIGUE** [P2] (1 campaign(s)): Cap frequency (~4) and refresh creative before any budget increase.
- **MISSED_WINNER** [P2] (1 campaign(s)): Don't use CTR as a kill metric; decide on downstream conversion and contribution ROAS.
- **UPSIDE_HEADROOM** [P2] (1 campaign(s)): Scale-up rule for clean, profitable 'keep' campaigns: +20% step while contribution ROAS >= 1.4.
