import { describe, expect, test } from "vitest";

import { ContextRelation, Relation, Role, type MyContext, type Todo } from "../src/api/types";
import declaration from "../src/lib/workspace.json";
import { PLACES, resolvePlace } from "../src/handbook/places";
import { juryEventPath } from "../src/lib/jury";
import { clubEventPath, clubTeamPath } from "../src/lib/club";
import de from "../src/i18n/locales/de/space.json";
import en from "../src/i18n/locales/en/space.json";
import {
  fold,
  groupTodos,
  mayCreate,
  mayCreateIn,
  needPath,
  officeAddress,
  hasSection,
  isLive,
  liveNow,
  readVisits,
  rememberVisit,
  pushRecent,
  readRecent,
  refKey,
  SAILOR,
  rememberRecent,
  searchWorkspace,
  sectionPath,
  sectionsFor,
  showsSearch,
  sidebar,
  switcherEntries,
  WORKSPACE,
  type ContextRef,
  type GroupDecl,
  type SwitcherEntry,
  type WorkspaceKind,
} from "../src/lib/workspace";

/** Story Z-10: the declaration of the workspace (issue #30), walked against the table of
 *  real people in Story Z-10 (`docs/userstories/sailor.md`) — what each of them finds in the switcher
 *  and in the sidebar of each of their contexts. */

const TODAY = "2026-10-25";

function context(kind: MyContext["kind"], id: number, name: string, extra: Partial<MyContext> = {}): MyContext {
  return { kind, id, name, relations: [], needs: [], teams: [], ...extra };
}

describe("Story Z-10: the sections each person of Z-10's table has", () => {
  test("an adult sailor of ASVW: the club read, their team, their crew", () => {
    expect(sectionsFor("club", [Relation.member])).toEqual(["overview", "people", "squads", "crews", "my-claims"]);
    expect(sectionsFor("series", [SAILOR])).toEqual(["overview", "team", "events", "standings"]);
    expect(sectionsFor("event", [SAILOR])).toEqual(["overview", "crew"]);
  });

  test("a parent with no club: Me with My children, and nothing else in the switcher", () => {
    expect(sectionsFor("me", [Relation.guardian])).toEqual([
      "overview", "account", "clubs", "waivers", "claims", "documents", "bank", "tokens", "children",
    ]);
    expect(sectionsFor("me", [])).not.toContain("children");
    const s = switcherEntries({ contexts: [], today: TODAY });
    expect(s.head.map((e) => e.ref.kind)).toEqual(["me"]);
    expect([...s.clubs, ...s.series, ...s.events]).toEqual([]);
  });

  test("the team manager of ASVW: the club's people and racing, not its money, page or hosted events", () => {
    const sections = sectionsFor("club", [Relation.member, Relation.manager]);
    expect(sections).toEqual([
      "overview", "people", "minors", "waivers", "squads", "crews", "my-claims",
    ]);
  });

  test("a club admin who is also its treasurer: one Money group with all four pages, each once", () => {
    const money = sidebar("club", [Relation.member, Relation.admin, Relation.treasurer]).find((g) => g.key === "money");
    expect(money).toEqual({
      key: "money",
      sections: ["my-claims", "decide-claims", "payment-runs", "bank-account"],
      heading: true,
      folded: false,
    });
    expect(hasSection("club", "club-page", [Relation.member, Relation.admin, Relation.treasurer])).toBe(true);
  });

  test("a treasurer who is no member: the club's money, not its people", () => {
    expect(sectionsFor("club", [Relation.treasurer])).toEqual(["overview", "decide-claims", "payment-runs", "bank-account"]);
  });

  test("the event manager of act 3: set-up, race day and their own claims, no editorial", () => {
    const groups = sidebar("event", [Relation.manager]);
    expect(groups.map((g) => g.key)).toEqual([null, "setup", "raceday", "money"]);
    expect(sectionsFor("event", [Relation.manager])).not.toContain("news");
    // Deciding claims is the treasurer's, not the manager's (REVIEW_2026-11 1.2).
    expect(groups.find((g) => g.key === "money")?.sections).toEqual(["my-claims"]);
    expect(sectionsFor("event", [Relation.treasurer])).toContain("decide-claims");
    // Issue #37: the event's tuples are its admin's, results and trackers its race
    // committee's — a manager starts and closes the day, nothing the server refuses.
    expect(groups.find((g) => g.key === "setup")?.sections).toEqual([
      "general", "clubs", "boats", "pairing", "scoring", "publication",
    ]);
    expect(groups.find((g) => g.key === "raceday")?.sections).toEqual(["check-in", "race-control", "notice-board"]);
    expect(sectionsFor("event", [Relation.admin])).toEqual(expect.arrayContaining(["people", "results", "trackers"]));
  });

  test("race officer at act 2, jury at act 3", () => {
    expect(sectionsFor("event", [Relation.race_officer])).toEqual([
      "overview", "check-in", "race-control", "results", "trackers", "notice-board", "my-claims",
    ]);
    const jury = sidebar("event", [Relation.jury]);
    expect(jury.flatMap((g) => g.sections)).toEqual(["overview", "notice-board", "my-claims"]);
    // A group with one section shows as that section, without a heading.
    expect(jury.every((g) => !g.heading)).toBe(true);
  });

  test("the series manager of the Junioren-Liga: organizing, and the series in the switcher by year", () => {
    expect(sectionsFor("series", [Relation.manager])).toEqual([
      "overview", "events", "standings", "registrations", "dates", "scoring",
    ]);
    // Who holds what on the series is its admin's (#37).
    expect(sectionsFor("series", [Relation.admin])).toContain("officials");
    const s = switcherEntries({
      contexts: [
        context("series", 12, "Junioren-Segelliga 2027", { relations: [Relation.manager], year: 2027, published: false }),
        context("series", 11, "Junioren-Segelliga 2026", { relations: [Relation.manager], year: 2026 }),
      ],
      today: TODAY,
    });
    expect(s.series.map((e) => e.context?.name)).toEqual(["Junioren-Segelliga 2026", "Junioren-Segelliga 2027"]);
  });

  test("the series editor: the series to read and its news, nothing to organize", () => {
    expect(sectionsFor("series", [Relation.editor])).toEqual(["overview", "events", "standings", "news"]);
  });

  test("the site editor: the league office with News and Media only", () => {
    const s = switcherEntries({ contexts: [], site: [Relation.editor], today: TODAY });
    expect(s.head.map((e) => e.ref.kind)).toEqual(["me", "office"]);
    expect(sectionsFor("office", [Relation.editor])).toEqual(["overview", "news", "media"]);
  });

  test("the site admin: the league office complete", () => {
    expect(sectionsFor("office", [Relation.admin])).toEqual([
      "overview", "clubs", "series", "events", "people", "accounts", "news", "media", "imports", "feedback",
    ]);
    expect(sectionsFor("office", [Relation.race_officer])).toEqual(["overview", "events"]);
  });

  test("Story JU-1: the jury organizer has the jury office, a judge Me › Jury (#91)", () => {
    // Each event opens in place inside *Events*, as a club's teams do — no context of its own.
    expect(sectionsFor("jury", [Relation.jury_organizer])).toEqual(["overview", "events", "pool", "season"]);
    expect(Object.keys(WORKSPACE)).not.toContain("jury-event");
    // The site's admin is a jury organizer by the model; nobody else is.
    expect(sectionsFor("jury", [Relation.admin])).toEqual(["overview", "events", "pool", "season"]);
    expect(sectionsFor("jury", [Relation.editor, Relation.race_officer, Relation.feedback_receiver, Relation.jury])).toEqual([]);
    // The league office has no Jury any more: a jury organizer alone has nothing there.
    expect(sectionsFor("office", [Relation.jury_organizer])).toEqual(["overview"]);
    expect(hasSection("me", "jury", [Relation.judge])).toBe(true);
    expect(hasSection("me", "jury", [])).toBe(false);
  });

  test("Story JU-1: the switcher offers the jury office to its organizer, the league office only with work there (#91)", () => {
    const head = (site: Relation[]) => switcherEntries({ contexts: [], site, today: TODAY }).head;
    expect(head([Relation.jury_organizer]).map((e) => e.ref.kind)).toEqual(["me", "jury"]);
    expect(head([Relation.jury_organizer])[1].relations).toEqual([Relation.jury_organizer]);
    expect(head([Relation.admin]).map((e) => e.ref.kind)).toEqual(["me", "office", "jury"]);
    expect(head([Relation.editor]).map((e) => e.ref.kind)).toEqual(["me", "office"]);
  });

  test("Story A-15: a feedback receiver has the office's Feedback alone", () => {
    expect(sectionsFor("office", [Relation.feedback_receiver])).toEqual(["overview", "feedback"]);
  });

  test("a sailor who also helps at an event: their crew and their claims", () => {
    expect(sectionsFor("event", [SAILOR, Relation.helper])).toEqual(["overview", "crew", "my-claims"]);
  });

  test("a section someone cannot use does not exist for them", () => {
    expect(hasSection("event", "race-control", [Relation.helper])).toBe(false);
    expect(hasSection("club", "minors", [Relation.member])).toBe(false);
  });
});

describe("Story Z-10: the event's state orders its groups", () => {
  test("before the start Set up leads and Race day is folded; from the first race the reverse", () => {
    const before = sidebar("event", [Relation.manager]);
    expect(before.map((g) => [g.key, g.folded])).toEqual([[null, false], ["setup", false], ["raceday", true], ["money", false]]);
    const after = sidebar("event", [Relation.manager], { started: true });
    expect(after.map((g) => [g.key, g.folded])).toEqual([[null, false], ["raceday", false], ["setup", true], ["money", false]]);
  });

  test("someone with only race day has nothing folded", () => {
    expect(sidebar("event", [Relation.race_officer]).some((g) => g.folded)).toBe(false);
  });
});

describe("Story Z-10: the switcher", () => {
  const contexts = [
    context("event", 3, "Act 3 · Warnemünde", { relations: [Relation.manager], starts_on: "2026-11-06", needs: [{ code: "claims", count: 3, section: "decide-claims", severity: "soon" }] }),
    context("event", 1, "Act 1 · Berlin", { relations: [SAILOR], starts_on: "2026-05-01", ends_on: "2026-05-03" }),
    context("event", 2, "Act 2 · Kiel", { relations: [Relation.race_officer], starts_on: "2026-10-30" }),
    context("club", 8, "NRV", { relations: [Relation.member] }),
    context("club", 7, "ASVW", { relations: [Relation.member, Relation.admin] }),
    context("series", 5, "2. Segel-Bundesliga 2026", { relations: [SAILOR], year: 2026 }),
    context("series", 4, "1. Segel-Bundesliga 2025", { relations: [SAILOR], year: 2025 }),
  ];
  const s = switcherEntries({ contexts, site: [Relation.admin], meWaiting: 1, today: TODAY });

  test("Me, the league office, clubs by name, series current year first, events next first and past folded", () => {
    expect(s.head.map((e) => [e.ref.kind, e.waiting])).toEqual([["me", 1], ["office", 0], ["jury", 0]]);
    expect(s.clubs.map((e) => e.context?.name)).toEqual(["ASVW", "NRV"]);
    expect(s.series.map((e) => e.context?.year)).toEqual([2026, 2025]);
    expect(s.events.map((e) => [e.context?.id, e.past])).toEqual([[2, false], [3, false], [1, true]]);
  });

  test("each entry carries its relations and its waiting count", () => {
    const act3 = s.events.find((e) => e.context?.id === 3);
    expect(act3?.relations).toEqual([Relation.manager]);
    expect(act3?.waiting).toBe(3);
  });

  test("no league office without a site relation", () => {
    expect(switcherEntries({ contexts, today: TODAY }).head.map((e) => e.ref.kind)).toEqual(["me"]);
  });

  test("Recent keeps what was opened from inside, never what is listed already", () => {
    const recent: ContextRef[] = [{ kind: "event", id: 99 }, { kind: "club", id: 7 }, { kind: "me" }];
    expect(switcherEntries({ contexts, recent, today: TODAY }).recent).toEqual([{ kind: "event", id: 99 }]);
  });
});

describe("Story Z-10: recent, per browser", () => {
  function memory(): Storage {
    const data = new Map<string, string>();
    return {
      getItem: (k) => data.get(k) ?? null,
      setItem: (k, v) => void data.set(k, v),
      removeItem: (k) => void data.delete(k),
      clear: () => data.clear(),
      key: () => null,
      get length() {
        return data.size;
      },
    };
  }

  test("the last five, latest first, each once", () => {
    const storage = memory();
    for (const id of [1, 2, 3, 4, 5, 6, 3]) rememberRecent({ kind: "event", id }, storage);
    expect(readRecent(storage).map(refKey)).toEqual(["event:3", "event:6", "event:5", "event:4", "event:2"]);
  });

  test("blocked or garbled storage reads as nothing and never throws", () => {
    const blocked = {
      getItem: () => {
        throw new Error("SecurityError");
      },
      setItem: () => {
        throw new Error("SecurityError");
      },
    };
    expect(readRecent(blocked)).toEqual([]);
    expect(() => rememberRecent({ kind: "me" }, blocked)).not.toThrow();
    expect(readRecent({ getItem: () => "{not json" })).toEqual([]);
    expect(readRecent({ getItem: () => JSON.stringify([{ kind: "club" }, { kind: "club", id: 7 }]) })).toEqual([
      { kind: "club", id: 7 },
    ]);
  });

  test("pushRecent is pure", () => {
    const list = [1, 2];
    expect(pushRecent(list, 3, String, 2)).toEqual([3, 1]);
    expect(list).toEqual([1, 2]);
  });
});

describe("Story Z-10: addresses and the sections a screen has", () => {
  test("each section has one address, the overview the bare one", () => {
    expect(sectionPath({ kind: "me" })).toBe("/me");
    expect(sectionPath({ kind: "me" }, "waivers")).toBe("/me/profile/waivers");
    expect(sectionPath({ kind: "club", id: 7 })).toBe("/me/club/7");
    expect(sectionPath({ kind: "club", id: 7 }, "minors")).toBe("/me/club/7/minors");
    expect(sectionPath({ kind: "office" }, "clubs")).toBe("/office/clubs");
    expect(sectionPath({ kind: "office" })).toBe("/office");
    // The jury office (#91): its own sections under /me/jury, an event a page inside *Events*.
    expect(sectionPath({ kind: "jury" })).toBe("/me/jury");
    expect(sectionPath({ kind: "jury" }, "season")).toBe("/me/jury/season");
    expect(juryEventPath(5)).toBe("/me/jury/events/5");
    // A club's squad and event entry are pages inside their sections, not rows opening in
    // place (decided 2026-12-23).
    expect(clubTeamPath(7, 12)).toBe("/me/club/7/squads/12");
    expect(clubEventPath(7, "40-2")).toBe("/me/club/7/crews/40-2");
  });

  test("a declared section without a panel is not listed, and a group left with one loses its heading", () => {
    const groups = sidebar("club", [Relation.member, Relation.manager], { only: ["overview", "people", "squads", "crews"] });
    expect(groups.map((g) => [g.key, g.sections, g.heading])).toEqual([
      [null, ["overview"], false],
      ["people", ["people"], false],
      ["racing", ["squads", "crews"], true],
    ]);
  });
});

describe("Story Z-10: Live now, To do, Last visited", () => {
  const event = (id: number, relations: string[], extra: Partial<MyContext> = {}) =>
    context("event", id, `Act ${id}`, { relations: relations as MyContext["relations"], ...extra });

  test("an event is live while running, or on a race day still planned — not when over or called off", () => {
    expect(isLive(event(1, [], { status: "live", starts_on: "2026-10-01" }), TODAY)).toBe(true);
    expect(isLive(event(2, [], { status: "planned", starts_on: "2026-10-24", ends_on: "2026-10-26" }), TODAY)).toBe(true);
    expect(isLive(event(3, [], { status: "planned", starts_on: "2026-11-06" }), TODAY)).toBe(false);
    expect(isLive(event(4, [], { status: "cancelled", starts_on: TODAY }), TODAY)).toBe(false);
    expect(isLive(event(5, [], { status: "final", starts_on: TODAY }), TODAY)).toBe(false);
  });

  test("Live now offers what my relations give there, race control first for the race committee", () => {
    const contexts = [
      event(1, [Relation.race_officer], { status: "live" }),
      event(2, [Relation.jury], { status: "live" }),
      event(3, [SAILOR, Relation.helper], { status: "live" }),
      event(4, [Relation.race_officer], { status: "planned", starts_on: "2027-01-01" }),
    ];
    const blocks = liveNow(contexts, TODAY);
    expect(blocks.map((b) => [b.context.id, b.sections, b.publicLive])).toEqual([
      [1, ["race-control", "results", "check-in", "notice-board"], false],
      [2, ["notice-board"], false],
      [3, ["overview", "my-claims", "crew"], true],
    ]);
  });

  test("the to-dos are grouped by context, each group where its most urgent one came", () => {
    const todo = (kind: string, id: number | null, code: string): Todo =>
      ({ code, count: 1, section: "overview", severity: "soon", context: { kind, id } }) as Todo;
    const groups = groupTodos([todo("event", 3, "checkin_waivers_missing"), todo("club", 7, "minor_without_guardian"), todo("event", 3, "claims"), todo("me", null, "waiver")]);
    expect(groups.map((g) => [refKey(g.ref), g.todos.map((t) => t.code)])).toEqual([
      ["event:3", ["checkin_waivers_missing", "claims"]],
      ["club:7", ["minor_without_guardian"]],
      ["me", ["waiver"]],
    ]);
  });

  test("last visited keeps five sections, the latest first, each once", () => {
    const data = new Map<string, string>();
    const storage = { getItem: (k: string) => data.get(k) ?? null, setItem: (k: string, v: string) => void data.set(k, v) };
    for (const section of ["members", "squads", "crews", "waivers", "hosting", "members", "my-claims"]) {
      rememberVisit({ ref: { kind: "club", id: 7 }, section, name: "ASVW", label: section }, storage);
    }
    expect(readVisits(storage).map((v) => v.section)).toEqual(["my-claims", "members", "hosting", "waivers", "crews"]);
  });
});

describe("Story Z-10: the switcher's search (#34)", () => {
  type Lang = { workspace: { sectionLabels: Record<string, Record<string, string>>; kinds: Record<string, string> } };
  const asvw = context("club", 7, "Akademischer Segler-Verein in Warnemünde", {
    short_name: "ASVW",
    relations: [Relation.member, Relation.admin],
  });
  const series = context("series", 3, "2. Segel-Bundesliga 2026", { relations: [SAILOR], year: 2026 });
  const event = context("event", 11, "Act 3 · Warnemünde", { relations: [Relation.helper], starts_on: "2026-11-01" });
  const all = (contexts: MyContext[], site?: string[]) => {
    const s = switcherEntries({ contexts, site, today: TODAY });
    return [...s.head, ...s.clubs, ...s.series, ...s.events];
  };
  const hits = (query: string, entries: SwitcherEntry[], lang: Lang = en) => {
    const r = searchWorkspace(
      query,
      entries,
      (kind: WorkspaceKind, section: string) => lang.workspace.sectionLabels[kind][section],
      (e) => e.context?.name ?? lang.workspace.kinds[e.ref.kind],
    );
    return {
      contexts: r.contexts.map((e) => refKey(e.ref)),
      sections: r.sections.map((h) => `${refKey(h.entry.ref)}/${h.section}`),
    };
  };

  test("every declared section of every context has its label, in English and in German", () => {
    for (const lang of [en, de] as Lang[]) {
      for (const [kind, groups] of Object.entries(WORKSPACE)) {
        for (const g of groups as readonly GroupDecl[]) {
          for (const section of Object.keys(g.sections)) {
            expect(lang.workspace.sectionLabels[kind]?.[section], `${kind}.${section}`).toBeTruthy();
          }
        }
      }
    }
  });

  test("a club's admin types minors and is offered ASVW's minors — in German too, accents ignored", () => {
    const entries = all([asvw, series, event]);
    expect(hits("minors", entries)).toEqual({ contexts: [], sections: ["club:7/minors"] });
    expect(hits("MINDERJÄHRIGE", entries, de).sections).toEqual(["club:7/minors"]);
    expect(hits("minderjahrige", entries, de).sections).toEqual(["club:7/minors"]);
  });

  test("a section I do not have is never offered", () => {
    const member = { ...asvw, relations: [Relation.member] };
    expect(hits("minors", all([member])).sections).toEqual([]);
    // The helper has their claims on the event, not its results.
    expect(hits("results", all([event])).sections).toEqual([]);
    expect(hits("claims", all([event])).sections).toEqual(["me/claims", "event:11/my-claims"]);
  });

  test("contexts by name or short name; several words narrow, across name and label", () => {
    const entries = all([asvw, series, event]);
    expect(hits("warnemunde", entries).contexts).toEqual(["club:7", "event:11"]);
    expect(hits("asvw", entries)).toEqual({ contexts: ["club:7"], sections: [] });
    expect(hits("asvw claims", entries).sections).toEqual(["club:7/my-claims", "club:7/decide-claims"]);
    expect(hits("claims", entries).sections).toEqual([
      "me/claims", "club:7/my-claims", "club:7/decide-claims", "event:11/my-claims",
    ]);
    expect(hits("   ", entries)).toEqual({ contexts: [], sections: [] });
  });

  test("the league office's own sections are found by the site's admin, not by editorial", () => {
    expect(hits("imports", all([], [Relation.admin])).sections).toEqual(["office/imports"]);
    expect(hits("imports", all([], [Relation.editor])).sections).toEqual([]);
  });

  test("the box: from 8 entries on, and always with a site relation", () => {
    const few = switcherEntries({ contexts: [asvw, series], today: TODAY });
    expect(showsSearch(few, false)).toBe(false);
    expect(showsSearch(few, true)).toBe(true);
    const many = switcherEntries({
      contexts: Array.from({ length: 7 }, (_, i) => context("event", i + 1, `Event ${i}`)),
      today: TODAY,
    });
    expect(showsSearch(many, false)).toBe(true);
  });

  test("fold drops case and accents", () => {
    expect(fold("Straße Überlingen")).toBe("strasse uberlingen");
  });
});

describe("Story A-11: the league office (#32)", () => {
  const roles =
    (...held: Role[]) =>
    (...wanted: Role[]) =>
      wanted.some((r) => held.includes(r));
  const none = roles();

  test("the old addresses go to their /office ones, other query parameters kept", () => {
    expect(officeAddress("", "")).toBe("/office");
    expect(officeAddress("", "?tab=clubs")).toBe("/office/clubs");
    expect(officeAddress("", "?tab=nonsense")).toBe("/office");
    // `sailors` is `people` since #42.
    expect(officeAddress("", "?tab=sailors&sort=-last_name&q=mann")).toBe("/office/people?sort=-last_name&q=mann");
    expect(officeAddress("sailors/new", "")).toBe("/office/people/new");
    expect(officeAddress("clubs/new", "")).toBe("/office/clubs/new");
    expect(officeAddress("events/new", "?series=3")).toBe("/office/events/new?series=3");
    expect(officeAddress("news/12", "")).toBe("/office/news/12");
    expect(officeAddress("nonsense/deeper/still", "?q=x")).toBe("/office?q=x");
  });

  test("creating is the office's where its section is — and an event also an organizer's", () => {
    expect(mayCreateIn("clubs", [Relation.admin])).toBe(true);
    expect(mayCreateIn("series", [Relation.editor])).toBe(false);
    expect(mayCreateIn("news", [Relation.editor])).toBe(true);
    expect(mayCreateIn("events", [Relation.race_officer])).toBe(true);
    expect(mayCreateIn("events", [])).toBe(false);
    expect(mayCreate("events", [], roles(Role.series_manager))).toBe(true);
    expect(mayCreate("events", [], roles(Role.club_admin))).toBe(true);
    // The team manager runs who sails; hosting does not make them an organizer (4.1).
    expect(mayCreate("events", [], roles(Role.team_manager))).toBe(false);
    // A race officer or jury *somewhere* creates nothing.
    expect(mayCreate("events", [], roles(Role.race_officer, Role.jury, Role.event_manager))).toBe(false);
    // A series' editor writes posts, and creates nothing else.
    expect(mayCreate("news", [], roles(Role.editor))).toBe(true);
    expect(mayCreate("clubs", [], roles(Role.editor, Role.team_manager))).toBe(false);
  });

  test("the help's places of the office lead only to a section the reader has", () => {
    expect(resolvePlace(PLACES["admin.clubs"], none, [], [Relation.admin])).toEqual([{ key: "/office", to: "/office/clubs" }]);
    expect(resolvePlace(PLACES["admin.clubs"], none, [], [Relation.editor])).toEqual([]);
    // The jury office's places (#91): for its organizers, nobody else.
    expect(resolvePlace(PLACES["jury.season"], none, [], [Relation.jury_organizer])).toEqual([{ key: "/me/jury", to: "/me/jury/season" }]);
    expect(resolvePlace(PLACES["jury"], none, [], [Relation.admin])).toEqual([{ key: "/me/jury", to: "/me/jury" }]);
    expect(resolvePlace(PLACES["jury.events"], none, [], [Relation.jury_organizer])).toEqual([{ key: "/me/jury", to: "/me/jury/events" }]);
    expect(resolvePlace(PLACES["jury.pool"], none, [], [Relation.editor])).toEqual([]);
    expect(resolvePlace(PLACES["admin.news"], none, [], [Relation.editor])).toEqual([{ key: "/office", to: "/office/news" }]);
    // A summary role is no site relation: without `office`, no office.
    expect(resolvePlace(PLACES["admin"], roles(Role.admin), [], [])).toEqual([]);
    expect(resolvePlace(PLACES["admin.new-event"], roles(Role.club_admin), [], [])).toEqual([
      { key: "/office/events/new", to: "/office/events/new" },
    ]);
    expect(resolvePlace(PLACES["admin.new-series"], roles(Role.series_manager), [], [])).toEqual([]);
  });
});

describe("#45: the club's People — one list, where the to-dos land filtered", () => {
  test("Members and Sailors are People; a to-do opens the list narrowed to it", () => {
    expect(sectionsFor("club", [Relation.admin])).toContain("people");
    expect(sectionsFor("club", [Relation.admin])).not.toContain("members");
    expect(sectionsFor("club", [Relation.admin])).not.toContain("sailors");
    const club = { kind: "club", id: 7 } as const;
    expect(needPath(club, { code: "person_without_birth_date", section: "people" })).toBe(
      "/me/club/7/people?no_birth_date=true",
    );
    expect(needPath(club, { code: "membership_requested", section: "people" })).toBe("/me/club/7/people?status=requested");
    expect(needPath(club, { code: "claims", section: "decide-claims" })).toBe("/me/club/7/decide-claims");
  });
});

describe("Story Z-10: the declaration is data both sides read (#37)", () => {
  const known = new Set<string>([...Object.values(Relation), ...Object.values(ContextRelation)]);
  const holders = Object.keys(declaration.holders);
  const rules = Object.values(declaration.kinds).flatMap((groups) =>
    (groups as { sections: Record<string, { for?: string[]; feature?: string; routes?: string[]; parts?: { for: string[] }[] }> }[])
      .flatMap((g) => Object.entries(g.sections)),
  );

  test("every `for` names a relation or a holders group, and every feature is one", () => {
    for (const [key, rule] of rules) {
      for (const name of [...(rule.for ?? []), ...(rule.parts ?? []).flatMap((p) => p.for)]) {
        expect(known.has(name) || holders.includes(name), `${key}: ${name}`).toBe(true);
      }
      if (rule.feature) expect(["payments", "jury", "mcp"], key).toContain(rule.feature);
    }
    for (const list of Object.values(declaration.holders)) for (const name of list) expect(known.has(name), name).toBe(true);
  });

  test("a section for some names its routes, so the backend can hold them against their who-may rows", () => {
    for (const [key, rule] of rules) if (rule.for) expect(rule.routes, key).toBeDefined();
  });
});
