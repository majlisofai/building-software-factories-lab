# Fresh-reader review: prd-nimbus-rating.md

**Verdict:** This PRD is buildable as written — the plan prices, refusal set, cap, alert, bill and web
requirements are concrete and money-safe — but it leaves a handful of edge-case decisions unstated
that a developer would have to guess at, and since every guess touches exact cents or the
ground-truth refusal comparison, they should be settled before coding.

## Ranked gaps

1. **Refusal reason precedence is undefined (FR-1, RULE-6).** "Exactly one reason" per refused
   event, but an event can be defective in several ways at once: unknown plan *and* negative
   quantity; a duplicate event_id whose payload also has an unknown type. Which reason wins? And
   does a refused event (say, negative quantity) still count as the "first occurrence" of its
   `event_id`, or does the next repeat get judged on its own merits? UJ-1 compares per-reason
   counts against `ground-truth.json`, so a wrong precedence breaks SM-1 even when no valid event
   is refused.

2. **Rounding granularity for voice contradicts itself as literally stated (FR-5 + FR-7/RULE-5).**
   "Per started second, pro rata of the per-minute price" plus "every individual charge rounded
   half up" would make each second's charge €0.20/60 ≈ 0.0033 cents round to 0 — clearly not
   intended. Is the "individual charge" one per event (quantity × per-second rate, rounded once),
   or something else? Same question for data: can `quantity` in MB be fractional, and is the
   per-event charge `MB × cents/MB` rounded once? Money must be exact to the cent (SM-4), so the
   accumulation unit must be pinned down.

3. **Voice and SMS while roaming are unspecified (FR-5, FR-6, glossary).** The glossary says only
   "roaming *data* never comes out of the bundle" and the cap (FR-8, FR-9) is data-only. The
   natural reading is that a call or SMS from abroad draws the home voice/SMS allowance and pays
   home out-of-bundle prices like a domestic one — but the PRD never says so. One sentence
   confirming (or correcting) that would remove a money-affecting guess.

4. **Where the refusal report lives (FR-2, UJ-1).** FR-2 gives billing operations the refused
   counts per reason plus the list of refused event ids, but no feature surfaces it: the web
   index (FR-14) shows only a total refused count per subscriber, and the subscriber page (FR-15)
   shows rated usage, alerts and bills. Dana needs a page, an export, or stdout — the PRD should
   name the surface.

5. **The "bill export" is never given a medium or format (FR-12, FR-13, RULE-10).** FR-15 shows
   bills in the web view, but FR-13 and RULE-10 also speak of a bill *export* in which the raw
   token must never appear. Is the export a file the service writes (where, JSON or CSV?), or
   just the web page? UJ-1 says Dana "has a bill for every subscriber" — produced how?

6. **A subscriber's events disagree about their plan.** The `plan` travels on the event, and FR-1
   says "its subscriber's plan". If one subscriber's events carry different plan values, which
   plan governs the allowance, and does allowance/alert state reset on a plan change? Unlikely in
   the seed-42 feed, but the cheap answer ("rate each event against the plan on the event;
   allowance state follows the event's plan") should be written down.

7. **When rating runs.** The service "runs as `python -m product.web`"; nothing says events are
   rated once at startup, per request, or on a command. Any choice works for the sample feed —
   one sentence would stop a developer building a refresh loop or needlessly caching.

8. **Minor, listed for completeness:** whether exactly hitting 80%/100% (not crossing past it)
   triggers the alert; whether a `ROAMING_CAP` alert's "crossing time" is the started_at of the
   crossing session (implied by UJ-2, worth a word); how staff drill from a masked index to a
   page whose address carries the raw token (links suffice, but RULE-10's "only in the page
   address" then depends on the index never displaying the raw link text).

## What is NOT a gap

The plan sheet, allowance numbers, refusal set, cap value, masking formula, dataset and web entry
points are all pinned to the cent or the character; the rules (RULE-1…RULE-10) are testable as
written; and the non-goals genuinely keep the scope one person can build. None of the gaps above
require reopening the design — they are one-line clarifications each.
