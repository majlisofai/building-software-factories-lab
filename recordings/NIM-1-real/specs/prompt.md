Factory job: specs for GitLab issue #1 "Nimbus Mobile usage-rating service". Headless: no person is present. Do not ask
questions; record each gap as an `Open question:` line and each choice you make as an `Assumption:` line.

The requester's signed intent is `adlc/1/intent.md`. Read it in full: it is the only source.
The original brief is `briefs/nimbus-rating.md` (context only).

1. Load the skill `bmad-agent-pm` and act as John, the Product Manager. Write the PRD from the intent
   (create, template `prd`), headless, in BMad's usual place under `_bmad-output/`.
2. Load the skill `bmad-agent-po` and act as Sofia, the Product Owner, headless. Write the initiative
   from the PRD (its Requirements with `R<n>` ids and sources, Constraints, Done when, Boundaries),
   split it into epics in build order, and slice each epic into stories the way Sofia does: a story is
   one complete capability a person can verify end to end, not a technical layer; do not shrink stories
   artificially. Every story entry has `covers`, `verify`, and `after`; story ids are `<epic>.<entry>`
   (1.1, 1.2, ...). An entry whose question must be answered before it can start keeps it in `unknown`.
   Commit the ticket tree.
3. Write `adlc/1/specs.md` from Sofia's initiative and tickets.toml files, in exactly this format:

   ```
   # Specs: <title>

   Source: intent.md

   ## Requirements
   - **R1** <one testable line> (source: intent Requirements 1)
   ## Constraints
   - <rule> (source: intent Must not change 2)
   ## Done when
   - <check with a concrete value>         (3 to 6 checks)
   ## Boundaries
   - <out of scope, or a unit the work only touches>
   ## Stories
   ### 1.1 <title>
   - covers: R1, R2
   - verify: <how a person checks the story end to end, with concrete values>
   - after: none
   - test: tests/acceptance/test_story_1_1.py
   - unknown: none
   ## Evidence scenarios
   - **E1** <what the approver should see> (R5) — path: `/subscribers/sub_...` — look for: <what on the page proves it>
   ## Notes
   - Open question: <question> (blocks 1.2)      ← only if it blocks a story
   - Open question: <question>
   - Assumption: <choice you made>
   ```

   Every requirement is covered by a story; `after` names story ids or `none`; `unknown` is `none` or the
   blocking question. Evidence scenarios are 3 to 6 pages of the product's web view an approver looks at
   to see the requirements working (for example a subscriber at 80% of the allowance, one at 100%, a
   roaming day at the cap, a masked bill). Pick real subscriber tokens from the sample data:
   run `python -m generator --seed 42 --days 3` and look in `data/usage/` for subscribers that fit each
   scenario; write their raw tokens in the paths.

Do not write code or tests in this step. The factory checks specs.md with its specs lint and posts your
open questions and assumptions on the issue.
