Load the skill `bmad-code-review` and run a thorough, no-code review. This is non-interactive: an
Actions job runs the review, so do not ask questions.

The change under review is this branch against `{{base}}` (the diff `{{base}}...HEAD`), for GitHub
issue #{{iid}} "{{title}}". The intent and spec are `{{dir}}/intent.md` and `{{dir}}/specs.md`; the plans
are in `{{dir}}/plans/`. Change no code. Write the findings to `{{dir}}/code-review.md`, grouped by
severity (high, medium, low), each with `file:line` and the requirement it affects, or the line
"No findings." The factory posts the file as a comment on the pull request.
