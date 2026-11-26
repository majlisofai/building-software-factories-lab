Factory job: architecture for GitLab issue #{{iid}} "{{title}}". Headless: no person is present.
Do not ask questions; pick the option you would recommend and record the alternatives.

Read `{{dir}}/specs.md`, `{{dir}}/intent.md`, and the acceptance tests in `tests/acceptance/` in full.
The acceptance tests are frozen: the interfaces they call are requirements.

Load the skill `bmad-agent-architect` and act as Winston, the System Architect. Write the architecture
spine (create, template `arch-spine`) headless in BMad's usual place under `_bmad-output/`, then write
`{{dir}}/architecture.md` with exactly these sections:
`# Architecture: <title>`, `## Stack`, `## Modules` (table: module, story, responsibility),
`## Interfaces` (Python signatures in code blocks, matching what the acceptance tests import),
`## Decisions` (ADR-style `### D1 <title>` with Context, Options, Decision, Consequences; 3 to 5).
Prefer boring choices that fit AGENTS.md: Python 3.11 standard library, the `product` package, the web
view in `product/web.py` (wsgiref). Write no code.
