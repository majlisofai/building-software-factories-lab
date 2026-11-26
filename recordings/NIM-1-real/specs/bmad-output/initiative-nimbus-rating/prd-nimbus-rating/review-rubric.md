# Rubric review: prd-nimbus-rating

Reviewed against `.claude/skills/bmad-facilitate/references/rubric-planning.md`, the template's
"done when" lines, and the signed source `adlc/1/intent.md`. Stakes: internal back-office;
altitude: initiative PRD.

## Verdict

A faithful, decision-ready initiative PRD — every FR is checkable at this altitude, traces to a
journey, and matches the signed intent's numbers and words — that passes with only minor
downstream-hygiene fixes (missing counter-metrics on two SMs, one dropped intent assumption, and
small consistency slips), none of which block the epics below.

## Top 3 fixes

1. **[medium] Success metrics — add counter-metrics to SM-4 and SM-5.** The template's done-when
   requires counter-metrics above hobby stakes; SM-1…SM-3 have them, SM-4 and SM-5 do not.
2. **[medium] Honest scope — intent assumption A4 was dropped without trace.** The signed intent
   records "a short detail text on each alert is nice to have, not required"; the PRD never says
   so, so an epic can neither cite it nor know detail text is optional.
3. **[low] Usable downstream — the MVP-scope assumption is stated twice and the Assumptions
   section is missing from the Table of Contents.** Same `[ASSUMPTION: …]` appears inline at
   MVP scope and again under Assumptions, and a reader following the ToC never reaches the
   Assumptions section.

## Findings by dimension

### 1. Decision-ready — strong

- Decisions are stated with the alternative each beat (deterministic mask over random pseudonym;
  closed four-reason refusal set over free text; `started_at` order over arrival order), and each
  one is the requester's decision in the signed intent, not invented. MVP scope is correctly
  framed as a mandate ("nothing in it is deferred, and nothing was added"), which matches the
  template's coaching-leanness guidance to ease off when a mandate fixes scope.
- **[low] Decisions / Open questions** — "None. The signed intent records none" is honest, but
  the two-line section could name what the intake interview settled (late events, mask formula)
  so a later reader knows what was already closed. Fix: one clause per settled boundary, or leave
  as is; not blocking.

### 2. Earned — strong

- No persona, novelty or boilerplate-NFR theater. The vision restates the intent's problem in the
  requester's own numbers (roaming bills over €50 credited back). Quality and constraints carries
  only two rules, each with a threshold and the user outcome it protects (RULE-9 → SM-2…SM-4,
  RULE-10 → UJ-2) — no generic non-functional list. Data and compliance invents no obligation the
  requester did not name. No padding found; length is well under the initiative ceiling.

### 3. Testable — strong

- Every FR-1…FR-16 is checkable at initiative altitude with the intent's exact numbers (600-cent
  M-plan example, 500-cent roaming cap, half-up rounding, mask formula `sub_******4d5e` verified
  character-for-character against the intent). Edge behavior the epics will meet (crossing
  session pays only what is left, one-session jump past both thresholds) is stated without
  dipping into story detail. SM-1 names its current value (0 events rated) and the ground-truth
  file it is checked against.
- **[low] RULE-9** — "a few seconds" is a vague ceiling. The signed intent says the same, so do
  not invent a number unilaterally; if a bound is wanted, ask the requester for one (e.g.
  "under 30 s for 3 days of data") and record it as her decision. Until then, acceptable.

### 4. Honest scope — adequate

- Non-goals match the intent's out-of-scope list exactly, plus the honest additions the intent's
  "Must not change" implies (no schema/plan-sheet/generator change). Out-of-scope items in MVP
  scope each carry a reason. The one inference (sample feed, not live feed) is tagged
  `[ASSUMPTION]` and traced to intent A1.
- **[medium] Glossary (Alert) / F4** — intent assumption A4 ("a short detail text on each alert
  is nice to have, not required (kind, subscriber, time are)") is silently dropped. Fix: add one
  clause to the glossary's Alert entry or F4 — "a detail text is optional, not required" — so an
  epic neither builds it as mandatory nor wonders whether it was considered.
- **[low] Assumptions section** — intent assumptions A2, A3, A5 are correctly absorbed into the
  requirements/non-goals (per-token cap, no auth, months present), but the absorption is silent;
  a one-line trace per absorbed assumption (as A1 already has) would let a reviewer confirm
  nothing was lost. Fix: fold the traces into the existing Assumptions section.

### 5. Usable downstream — adequate

- Domain nouns are used as the glossary defines them; ids resolve (every FR, RULE, SM, UJ is
  referenced elsewhere and consistent); every journey beat that needs the product has an FR
  (index → FR-14, drill → FR-15, refusal counts → FR-2, healthz → FR-16/RULE-8); each feature
  names the journeys it realizes; feature order is by dependency as the template asks.
- **[medium] Success metrics (SM-4, SM-5)** — no counter-metrics, which the template's done-when
  requires above hobby stakes. Fix: SM-4's counter-metric could be "runtime stays within RULE-9's
  ceiling — exactness is never traded for it"; SM-5's could be "no test was skipped, xfailed or
  deleted to achieve it" (mirroring the repo's own gate). Keep both to one line each.
- **[low] Table of Contents / Assumptions** — the `## Assumptions` section exists but is not in
  the ToC, and its single entry duplicates the inline `[ASSUMPTION: MVP scope]` in MVP scope.
  Fix: add the section to the ToC and keep the assumption in one place (the Assumptions section,
  with a pointer from MVP scope, or vice versa).
- **[low] Table of Contents line 19 / Rules vs Quality and constraints** — the ToC advertises
  "RULE-1…RULE-8" under Rules, but RULE-9 and RULE-10 live in Quality and constraints; a reader
  scanning for the complete rule set per the ToC will miss two. Fix: extend the ToC's Rules line
  to "RULE-1…RULE-10, split with Quality and constraints", or say "RULE-1…RULE-8 here; RULE-9 and
  RULE-10 under Quality and constraints".
- **[low] Vision (line 50) vs FR-9 / glossary** — the vision says "caps roaming data charges at
  exactly €5 per subscriber per UTC day" while FR-9 and the glossary say "per subscriber token
  per UTC day" (intent A2 pinned the token reading). Fix: change the vision line to "per
  subscriber token per UTC day" so the term is used exactly as the glossary defines it.
- **[low] FR-7 vs RULE-5** — FR-7 restates RULE-5 verbatim (half-up rounding to whole cents).
  Harmless, but an epic citing both may double-count the constraint. Fix: keep RULE-5 as the
  rule and let FR-7 cite it ("rounded per RULE-5"), or accept the redundancy and note it is
  deliberate.

## Done-when check

- Every FR checkable at its altitude and traces to a journey/need: **pass** (FR-1…FR-16; each
  feature names its UJs).
- Every journey beat that needs the product has an FR: **pass** (UJ-1 → FR-2/12/14; UJ-2 →
  FR-9/11/12/13/15; UJ-3 → FR-14/15/16).
- Non-goals and out-of-scope explicit: **pass** (with the A4 omission noted above).
- Success metrics name their counter-metrics: **partial** — SM-1/2/3 yes, SM-4/5 no (top fix 1).
- Shape fits the product: **pass** — an internal capability spec with correctly downscaled
  journeys for three staff audiences.
- The user remembers making every decision; nothing invented to fill a section: **pass** — every
  decision, number and boundary traces to the signed intent; the added sections (Decisions, Data
  and compliance) only restate or honestly bound what the intent says.

No critical or high findings. Apply the two medium fixes and the ToC/assumption cleanup, and the
document is ready for Sofia's initiative ticket to cite.
