---
id: admin-accounts
type: guide
order: 220
audience: [administration]
stories: [Z-2, A-8, Z-6, A-11, A-13, A-15, S-9]
journey: null
route: null
tags: [account, konto, access, zugriff, role, rolle, grant, revoke, password, search, suche]
title: Accounts and who may do what
---

## Accounts and who may do what

The *League office* has a section per area; a role sees only the sections it may use.
*Access* is the site admin's alone.

![The league office's sections, in the order a season is set up](shot:help-admin-tabs)

### Where accounts come from {#admin-accounts-create}

- A person registers on [their account page](/account) and confirms the emailed code
  ([register](#account-register)).
- Signing in with an unknown address creates nothing; it is refused.
- Or you make it: *＋ New account* in *Access* — first name, last name, email, and the role
  it starts with, in one go. The person then signs in with a code sent to that address.
- *＋ Grant access* on a row needs an account: an unknown address is refused there.

### Grant access {#admin-accounts-grant}

With pictures: [Make someone a club's admin](#guide-access-grant-steps).

1. [*Access*](place:admin.accounts): search the person by name or email.
2. *Access* column: *＋ Grant access*.
3. *On* (*Whole site*, *One club*, *One series*, *One event*), *As*, *Which*.
4. *Grant*: a new line shows the role and where.

- **A club's first admin comes from you:** *One club*, *Admin*. Then the club's admin
  adds its people and names its organizers in [*People*](place:club.people)
  ([club members](#club-members-add)). *Access* shows roles, not club memberships.
- Roles on the *Whole site* — *Admin*, *Editor*, *Race officer* — are granted only here.
- Also on the *People* panel of a series ([series manager](#admin-series-manager)), and
  at *the event* › [*People*](place:event.people) — from [*Events*](place:admin.events),
  *Open in My space*.
- Refused: a role already held there. Changes apply at once ([roles](#roles-list)).

### Take access away {#admin-accounts-remove}

- ✕ *Revoke* removes exactly that line; the person's other roles stay.
- Refused: your own site *Admin* (another admin revokes it); a club's last *Admin* —
  name another first.
- *Clear password*: the person signs in with a code and may set a new one.
- No button removes or blocks an account; one without roles still signs in.

### Find one account among hundreds {#admin-accounts-lists}

| | |
|---|---|
| Pages | *Access*, *People* and the *Events* list: 25 rows a page, *Previous* and *Next* |
| Search | anywhere in name or email (events: title, venue, host club), any case |
| Sort | *Name* or *Email* sorts *Access* or *People*; again reverses |
| Address | holds page, sort and search: a reload keeps them; a sent link shows exactly this list |
| *Clubs*, *Series* | every row at once, without a search |

### Feedback {#admin-accounts-feedback}

*Feedback*, in the user menu on every page, takes the page, language, release, window and
browser along. [*Feedback*](place:admin.feedback) lists it newest first for the site's
admin and each *Feedback receiver* (a *Whole site* role), who is also mailed each one:
filter by kind and *Open*/*Handled*; *Mark handled*, *Open again*. Answers go by mail.

[Open the league office](place:admin.accounts)
