Factory job: acceptance tests for GitLab issue #{{iid}}, written before any code exists. Headless:
do not ask questions.

Read `{{dir}}/specs.md` in full: each story's `verify` line, the requirements it covers, and the
Done when checks. For each story write the file its `test:` line names (for example
`tests/acceptance/test_story_1_1.py`): pytest tests that check the story's verify line and the
requirements it covers, with concrete values (amounts in cents, UTC timestamps, counts).

Test the product's public surface: import from `product.<module>` using the module and function
names the story implies, and keep them simple and stable; the architecture step will adopt the names
your tests use. The web view story is tested through `product.web.create_app(data_dir)` as a WSGI app.
The tests fail now because the product is empty; that is expected. Standard library and pytest only.
Do not write product code and do not change any other file. After this job the files are protected:
builds may not change them.
