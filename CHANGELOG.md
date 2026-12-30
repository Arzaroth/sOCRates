# Changelog

## Unreleased

- Decline a review estimated above 600,000 tokens without using an attempt, and suggest a smaller PR.
- Stop retrying a commit that ran out of token budget. A new commit can use the remaining attempt.
- Report budget stops as such when OCR stops just before its limit.
- Return the attempt when a rebase or merge blocks the follow-up.
- Add an optional private review dashboard with exact revision links to Mergeval.
- Include Blood files in OCR reviews and exercise a Blood change in the worker smoke check.
- Port review processing, GitHub publication and Remuda routing to Blood.
- Keep existing review markers and on-disk history. Require a consistent OCR preview before running a model.
- Run the Linux integration suite, service fixtures and coverage check in Blood.
- Add decision records and baseline checks.
