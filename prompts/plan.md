Load the skill `bmad-build-auto` and run it with this invocation: ticket {{story}}. Halt after planning.

Factory context, not part of the intent: GitHub issue #{{iid}}. The spec is `{{dir}}/specs.md`, the
architecture `{{dir}}/architecture.md`. The story's acceptance test is `{{test}}`; it is frozen: the
plan makes it pass and never changes it. Read AGENTS.md for conventions and forbidden paths. If the
intent cannot answer a question the plan needs, halt `blocked` with `intent gap` and the question.
