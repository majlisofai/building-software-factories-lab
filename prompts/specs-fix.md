Factory job: specs lint for GitHub issue #{{iid}} "{{title}}" found problems in `{{dir}}/specs.md`.
Headless: do not ask questions.

Load the skill `bmad-agent-po` and act as Sofia, the Product Owner. Fix each problem below in
`{{dir}}/specs.md`, and in the initiative and `tickets.toml` files under `_bmad-output/` where the same
text appears, then commit the ticket tree. Change only what the problems name; keep everything else
as it is. The signed intent `{{dir}}/intent.md` stays the only source.

A subscriber token the lint does not find in the sample data is mistyped or invented: run
`python -m generator --seed 42 --days 3`, look in `data/usage/` for the subscriber that fits the
scenario, and use its raw token wherever the wrong one appears (paths, verify lines, Done when).

Problems:

{{problems}}
