---
id: site-feeds
type: guide
order: 270
audience: [administration]
stories: [R-5, B-25]
journey: null
route: null
tags: [feeds, feed, rss, atom, gathered news, club news, vereinsleben, neuigkeiten, quellen]
title: Gather the news of other sites
---

## Gather the news of other sites

For the site's *Editor* and *Admin*: [*League office* › *Feeds*](place:admin.feeds). The
site fetches the feeds of other sites — the clubs' own — every hour and keeps each feed's
newest 20 headlines: the title, the date, the feed's short summary and the link to the
article on its own site. Nothing of the article is copied.

### Add a feed {#site-feeds-add}

1. Choose *Add feed*, enter the feed's *Address* (RSS or Atom; on a WordPress site its
   address followed by `/feed/`) and the *Label* readers see beside a headline, and
   optionally its *Club*.
2. *Add and fetch* fetches it at once.

### A feed's status {#site-feeds-status}

Each feed shows when it was last fetched and how many headlines it holds — or why it
failed: *Unreachable*, *Not a feed*, *Too large*, *Not on the public internet*. A feed
that fails keeps its headlines. *Fetch now* asks again; ↑ and ↓ order the feeds; *Remove*
removes a feed and its headlines.

### Show them on a page {#site-feeds-page}

On a page under [*Pages*](place:admin.pages), tick *Shows the news gathered from other
sites*: the page lists the headlines under its text, newest first, with a choice of
source. A top page that shows them carries the three newest in its chapter on the home
page.
