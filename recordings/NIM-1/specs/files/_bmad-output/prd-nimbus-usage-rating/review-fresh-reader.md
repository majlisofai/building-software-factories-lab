# Fresh-reader review: prd-nimbus-usage-rating (v1.1.0, draft)

Judged only from this document. Overall: solid and unusually concrete for an
initiative PRD (good glossary, per-FR checks, named scenarios), with one real
spec gap — the out-of-bundle prices it charges to are not in the document — and
a handful of cent-exactness ambiguities that block a build team building from
this file alone.

## What I would still need answered, ranked

1. **Voice and SMS out-of-bundle prices.** FR-3 charges voice "per started
   second pro rata of the per-minute price" and SMS "per event", but no
   per-minute or per-SMS price for any plan appears in this document. The
   glossary points to "the plan sheet in `briefs/nimbus-rating.md`", while
   Document purpose demotes that same brief to "context, not a requirement
   source". As written, no one can compute a cent-exact voice or SMS bill (or
   pass SM-2 for them) from this PRD alone. Either inline the price table or
   re-promote the plan sheet to a normative reference.
2. **What one "individual charge" is, and how a session straddling the home
   allowance boundary is split.** RULE-1 rounds "every individual charge" half
   up, but the PRD never says whether the unit is the event, the MB, or the
   second; FR-3's only worked example (10 GB used, then a 300 MB session → 600
   cents) has the allowance exactly exhausted, so it never exercises the
   straddle case. Is a session that begins in-bundle charged only on its excess
   MB (and is the excess fractional)? "No tolerance" (SM-2) is untestable until
   this is pinned.
3. **Roaming treatment of voice/SMS, and the bill's "roaming part".** Roaming
   is defined as *data* with country other than NL, and the cap/alerts are
   data-only — but nothing says how a voice or SMS event carrying a non-NL
   country is rated. Likewise "the roaming part separately" (Bill, FR-6) is
   unstructured: a fourth line? a breakdown of the data line? Two sentences
   would close both.
4. **"Per run" in FR-2, and months with no events.** FR-2 reports refusals
   "per run" — is a run the whole feed, a month, a day? And FR-6's check
   ("every one of the 500 subscribers has a bill for each month present in the
   sample data") leaves open whether a subscriber with zero rated events in a
   month gets a zero bill or none. Minor, but both affect acceptance fixtures.
5. **Tie-break for equal `started_at`.** FR-1 rates in `started_at` order; ties
   are unorderable as stated. Only matters for duplicate-resolution and
   alert-crossing time, so low.

## Internal inconsistency

- The sharpest one is inside item 1: Document purpose says the brief (which
  holds the plan sheet) is *not a requirement source*, yet RULE-4 fixes the
  plan sheet as what the service "rates against" and FR-3 depends on it for
  prices. Both cannot hold as written.
- Softer: Vision says the service "refuses the malformed ones", but the
  duplicate-event_id refusal is a policy, not malformedness — wording only.

## Terms used before defined

Out-of-bundle, roaming (and "roaming cap"), allowance, and plan appear in
Vision before the Glossary defines them. Conventional order; a reader who
goes top-down hits them one section early. Not worth restructuring.

## Requirements not checkable as stated

- FR-2's check ("the 4 counts and the refused ids are visible to the team;
  nothing refused is hidden") is subjective — no criterion a test could
  assert. Give it a form (a refusal report file/page with the four counts).
- FR-8's check ("the index and subscriber pages render") asserts rendering
  without stating what must render on them; the FR-8 body is more testable
  than its own check.
- FR-7's "wherever it lands" and SM-2's "spot-checked bills" leave the
  sampling procedure undefined — fine for a human reviewer, thin for a gate.

## Length

Fits. ~130 lines, seven sections plus per-FR checks — right-sized for an
internal initiative-altitude PRD; no padding, no missing boilerplate.