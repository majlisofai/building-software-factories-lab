# Rubric review: PRD — Nimbus Mobile usage-rating service

Reviewed: `_bmad-output/prd-nimbus-usage-rating/prd-nimbus-usage-rating.md` (v1.1.0, 2026-11-26) against the authoritative signed intent `adlc/1/intent.md`. Rubric: `rubric-planning.md` (strong / adequate / thin / broken per dimension). Stakes: internal.

## Verdict

Strong. The PRD faithfully lifts the intent into eight one-checkable-result capabilities (FR-1..FR-8) and seven rules at initiative altitude — allowances, the four refusal reasons, late-event handling, the roaming cap, alert cardinalities, bill shape, masking and the web view all carry over without invention, and non-goals, assumptions A1–A5 and counter-metrics are explicit. The one substantive gap: the voice per-minute and SMS out-of-bundle prices were dropped, and the only complete price list lives in a brief the document itself demotes to "context, not a requirement source".

## The three fixes that matter most

1. **Restore the dropped prices (medium).** FR-3 restates only the data prices; add the voice per-minute prices (S €0.20, M €0.15, L/UNL €0.10) and SMS out-of-bundle prices (S €0.10, M €0.08, L/UNL €0.05) from the intent into the Glossary, so a story author can derive cent-exact voice/SMS charges without leaving the PRD.
2. **Resolve the brief's dual status (medium).** Document purpose says `briefs/nimbus-rating.md` is context, not a requirement source, while RULE-4 and Glossary "Plan" make its plan sheet the fixed normative reference; point those at the intent's requirement lines instead (fix 1 removes the practical sting).
3. **Name the refusal report's surface (low).** FR-2's check ("visible to the team") names no surface; say where the counts and refused ids land (run output and/or a web report) or leave it explicitly to the story.

## Findings by dimension

### Decision-ready — strong

- **(nit, Vision)** "last quarter most roaming bills over €50 were credited back" is carried from the intent verbatim and untagged as the requester's claim; fine for an internal PRD, no fix needed.

### Earned — strong

- No persona theater (journeys are one-liners per the template's stance for a single-operator internal tool, per memlog), no boilerplate NFRs (Quality names only cent-exactness and std-lib, each with the outcome it protects), no padding; ~1,700 words against the 3,000 ceiling. Nothing to fix.

### Testable — adequate

- **(low, FR-2, line 72)** The check is "the 4 counts and the refused ids are visible to the team" — no surface, no acceptance condition beyond visibility. Fix: name where the report lands (run output, web page, or both — UJ-1 says Dana "reads the refusal report" without saying where).
- **(low, FR-5, line 78)** The check ("the crossing events in the sample feed produce exactly those alerts, once each") is near-circular: no oracle is named for which alerts the seed-42 feed should produce (`ground-truth.json` lists anomalies, not alert expectations). Fix: acceptable at this altitude, but the alerts story should derive its own expected-alert list; a half-sentence saying so would help.
- FR-1, FR-3, FR-4, FR-6, FR-7, FR-8 checks are concrete and trace to the intent's success measures (600-cent M session, 500-cent France day, ground-truth refused count). No fix.

### Honest scope — strong

- **(low, Open questions, lines 130–133)** The intent says "Open questions: none", yet OQ-1/OQ-2 exist. Both are properly tagged as non-blocking judgement calls with owner Dana and needed-by dates, and OQ-1 legitimately derives from A4 — acceptable. OQ-2 (refusal reasons on the subscriber page) is a possible future requirement rather than an open question on this PRD; the text already says "a later story can add it if care asks", so no change required, but keep it from drifting into a requirement.
- Non-goals carry all four intent exclusions plus "changing the feed/generator/plan sheet"; inferences (counter-metrics) are recorded in the memlog. No other fix.

### Usable downstream — adequate

- **(medium, FR-3 line 74 + Glossary "Plan"/"Out-of-bundle" lines 57–59)** The intent's requirement lines carry the full plan sheet; the PRD restates allowances and data prices but drops the voice per-minute and SMS out-of-bundle prices entirely. A story author deriving cent-exact voice charges (per started second, pro rata, half-up rounding — S is 1/3 cent/second) cannot do it from the PRD alone. Fix: restate the full price list in the Glossary, sourced from the intent.
- **(medium, Document purpose line 30 vs RULE-4 line 93 / Glossary "Plan" line 57)** The PRD demotes `briefs/nimbus-rating.md` to "context, not a requirement source" while making that same brief's plan sheet the normative fixed reference. The two claims can coexist (the *sheet* is pinned by the intent's Must-not-change; the *brief prose* is context) but as written a downstream reader can't tell which parts of the brief bind. Fix: one clause in Document purpose, e.g. "the plan sheet it attaches is fixed via the intent's must-not-change".
- **(nit, UJ-1 line 46)** UJ-1's FR list omits FR-3/FR-4, which realize the bill beat she reads (the roaming part she verifies in UJ-2). Add FR-3, FR-4 to UJ-1's citation line for completeness.
- Ids resolve (FR-1..8, RULE-1..7, SM-1..3, UJ-1..3, OQ-1..2, A1–A5 all present and consistent); terms are used exactly as the glossary defines them (subscriber token, allowance, out-of-bundle, roaming, refusal, alert, bill, masking). No other fix.

## Template done-when check

- Every FR checkable at its altitude and traced to a journey or need: **pass** (each has a Check; FR-3/FR-4 trace via UJ-2 and the bill, see the UJ-1 nit).
- Every journey beat that needs the product has an FR: **pass** (index→FR-8, drill→FR-8, alerts→FR-5, bill→FR-6, refusal report→FR-2, masking→FR-7, healthz→FR-8).
- Non-goals and out-of-scope explicit: **pass**.
- Success metrics name counter-metrics (above hobby stakes): **pass** (SM-1 refusal rate on well-formed events, SM-2 overcharge spot-check, SM-3 gate edits).
- Shape fits the product: **pass** — reads as a capability spec for a single-operator internal tool; journeys appropriately downscaled.
- User remembers every decision; nothing invented to fill a section: **pass with the OQ note above** — headless draft, decisions and inferences recorded in the memlog; the only additions beyond the intent are the two inferred counter-metrics and the two tagged judgement calls.