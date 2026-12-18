---
name: feedback
description: Reads the feedback people sent on deutsche-segelliga.de (the *Feedback* button, Stories S-9, A-15) straight from the production database, and judges each message — is it justified, is it already fixed or planned, should we build it, and what would it take — then, on the user's word, files issues, fixes small things on a branch, drafts the answer and marks messages handled. Use for "/feedback", "what did people send", "neues Feedback?", "guck dir das Feedback an", "ist das Feedback berechtigt", or now and then to clear the office's feedback list. NOT for feedback that arrives by mail outside the site (paste it and ask), nor for GitHub issues (the issue skill).
argument-hint: "[all | <id> … | handled <id> …]"
---

# Feedback from the site

People press *Feedback* on any page; the message lands in production's `feedback` table
with the page, the app version, the screen size and the browser. This skill reads it there
and answers, per message, the user's two questions: **Is it justified?** and **Should we
build it?** Nothing is decided here: the skill reports, the user says what happens.

`$ARGUMENTS`: empty — the open messages; `all` — handled ones too; `<id> …` — just these;
`handled <id> …` — mark them handled (only after the user said so, step 5).

## The rules

- **Production is read, not written.** `scripts/feedback.py list` runs in a READ ONLY
  transaction. The one write is `scripts/feedback.py handled <id> --yes` — the same flag
  as *Office › Feedback*, with an audit_log row — and only on the user's word. Never any
  other SQL on production (CLAUDE.md: prod data is final).
- **The repository is public.** No sender's name, address or verbatim message goes into a
  commit, an issue, a PR, a story or a gotcha. Paraphrase the matter ("a club admin
  asks …"), never who asked. `--who` (name, address) is only for drafting an answer, in
  the conversation.
- **The site's rules still decide.** A wish that breaks a domain decision in CLAUDE.md
  (the site is not "Segel-Bundesliga", points are computed, permissions are tuples, …) is
  answered with the reason, not built around it.
- Answer the user in their language (German), in plain words; the sender's own words may
  be quoted to the user, since they read the office anyway.

## 1 · Read

```bash
scripts/feedback.py list            # open ones; `list --all` for handled ones too
```

JSON, newest first: `id`, `created_at`, `category` (bug, feature, question, other — the
sender's own word, often wrong), `message`, `path` (the page the dialog was opened on),
`app_version`, `locale`, `viewport`, `user_agent`. None open: say so and stop.

Then what was released since each message — the version it was sent from against now:

```bash
scripts/deploy.py status            # what prod and staging run
git log --oneline v<app_version>..origin/main
```

## 2 · Judge each message

For every message, find out before you judge — do not guess from the words alone:

1. **What does the person mean?** Open the page they were on (`path`) in the code
   (`web/src/pages/…`, the route in `web/src/App.tsx`) and, for public pages, on the live
   site (`curl https://deutsche-segelliga.de/api/…`). Their screen size and browser say
   whether it is a phone problem.
2. **Is it true?** A bug: reproduce it — read the code path, call the API, or run the page
   (`scripts/dev-stack.sh`, the `run` skill). Data ("the club is wrong"): read the live
   public API; production's tables only read-only through `scripts/feedback.py`'s way of
   calling psql, never with names into the repo.
3. **Is it known?** Already fixed after their version (`git log v<app_version>..`), on a
   branch or open PR (`gh pr list`), an issue (`gh issue list --search "<words>"`), a
   story with ○/◐ (`docs/userstories/`), a plan (`docs/PLAN_*.md`), or a gotcha.
4. **Is it allowed?** Against the domain decisions and the permission table in CLAUDE.md.

Each message gets exactly one verdict:

| Verdict | Means | Typical next step |
|---|---|---|
| **fixed** | already on main or released after their version | answer them; mark handled |
| **bug** | true, the site is wrong | fix on a feature branch (small) or an issue |
| **data** | the site works, a row is wrong | the office corrects it (who, where); a prod data fix only on the user's word, backup first + audit_log |
| **wish — yes** | justified, fits the site, worth building | a story (`docs/userstories/`) or an issue, with a size |
| **wish — later / no** | not now, or against a decision | the reason, for the answer |
| **office task** | a request for something people do, not the code (rights, a club, a correction) | who in the office does it, where |
| **unclear** | cannot tell what they mean | the question to ask them |

Size a change honestly: *small* (one file, an hour, a test), *medium* (a story, a day),
*large* (a plan first).

## 3 · Report

One table, newest first, then a short recommendation:

| # | Date · page | What they say (short) | Verdict | Why (what you checked) | Proposal · size |
|---|---|---|---|---|---|

Below it: what you would do now (the small bugs), what needs a decision, and a reply line
per sender if one is due. Ask once, at the end, what to do — numbered, so the user can
answer "1, 3, not 2".

## 4 · Act — only what the user said

- **A bug to fix:** CLAUDE.md's order on a feature branch, never main — the story, a test
  seen failing, the code, `scripts/check.sh`; a PR (the `issue` skill, `pr`). Refer to the
  feedback by its number only ("feedback #7").
- **An issue:** the `issue` skill, `new <title>` — the matter paraphrased, the page, the
  version, no sender.
- **A story or plan line:** where the wish belongs in `docs/userstories/`, with ○.
- **An office task or a data correction:** say who does it where (*Office › Accounts*, the
  club's *People*, …). Doing it yourself on production only on the user's explicit word,
  for that one change.
- **An answer to the sender:** a draft in the conversation (`scripts/feedback.py list
  --who` for name and address). The site sends nothing back; the user mails it.

## 5 · Mark handled

When a message is answered or its work is on its way and the user agrees:

```bash
scripts/feedback.py handled 7 9 --yes
```

It prints the ids it marked; one already handled is skipped. Then `scripts/feedback.py
list` again shows what is left.
