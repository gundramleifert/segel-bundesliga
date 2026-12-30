# Contributing

Thank you for wanting to improve this site. It is the website of the Deutsche Segel-Liga
e.V. and, from the same code, of other sailing clubs (`docs/PLAN_CLUB_INSTALLATIONS.md`).
The code is licensed under the **EUPL-1.2** (`LICENSE`); your contribution is too.

## Before you start

- **Read `CLAUDE.md`** — the project's rules in one place: the domain, the permission
  model, the tests, the language. `docs/workflow.md` has the path from issue to merge.
- **Open an issue first** for anything bigger than a fix, so we can agree on what it is
  before you build it. Small fixes may come as a pull request directly.
- **One code, several sites**: the difference between sites is configuration and database
  rows, never code (`test_rules.py::test_the_code_names_no_site`). A change only one club
  needs belongs in its settings or data — or is a feature every club can switch on.

## How a change is made here

1. The story (`docs/userstories/`) — what should happen, with acceptance criteria.
2. The test — and watch it fail.
3. The code.
4. `scripts/check.sh` green, and the Playwright specs your change touches
   (`docs/testing.md`).

English everywhere in code, docs, commits and the API; German is a full translation in
`web/src/i18n/locales/de/`.

A pull request is merged with a merge commit, never squashed, and only by the maintainer.

## Sign your commits off (DCO)

Every commit in a pull request carries a `Signed-off-by` line — `git commit -s` adds it:

```
Signed-off-by: Your Name <you@example.org>
```

By signing off you certify the **Developer Certificate of Origin 1.1**
(https://developercertificate.org/): that you wrote the change or otherwise have the
right to submit it under the project's licence (EUPL-1.2), and that you understand the
contribution and your sign-off are public and kept.

## What is not code

Names, logos, crests, photographs and the association's texts and results are not under
the EUPL (README, *Status and license*). Do not add pictures or texts you have no right to
publish; test data uses `example.com` addresses and invented names.

## Security

Found a security problem? Do not open a public issue — write to the address in the
site's legal notice (`/impressum`).
