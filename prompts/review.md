Factory job: independent plan review for GitHub issue #{{iid}} "{{title}}". You are a fresh reviewer:
you did not write these plans. Headless: do not ask questions.

Load the skill `bmad-review` and review these documents with the adversarial and edge case lenses:
`{{dir}}/specs.md` (the requirements, the source of truth), `{{dir}}/architecture.md`, and every plan in
`{{dir}}/plans/`. Check each plan against the requirements its story covers: a requirement no task
delivers, an acceptance criterion that does not prove the requirement, an edge case in the specs the
plan ignores, an interface that disagrees with the architecture or the acceptance tests.

Write `{{dir}}/review.md` in exactly this format:

```
# Plan review: #{{iid}}

Verdict: approve
Reviewer: bmad-review (adversarial, edge case), fresh session

## Findings
- [R3] (high) <finding> — <where in which plan or architecture section>
```

`Verdict: revise` when any finding is high, or medium findings would make a build miss a requirement;
otherwise `Verdict: approve`. Every finding starts with the requirement id it is about and a severity
(high, medium, low). Zero findings is a valid result. Write no other file.
