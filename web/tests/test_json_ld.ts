import { describe, expect, test } from "vitest";

import type { EventSummary, League, Post } from "../src/api/types";
import { newsArticle, sportsEvent, sportsOrganization } from "../src/lib/jsonLd";

/** Story B-26: the public pages' schema.org JSON-LD, built from what they loaded. */
const ORIGIN = "https://example.com";

const event = {
  id: 7,
  slug: "act-3",
  title: "Act 3",
  status: "final",
  starts_on: "2026-08-14",
  ends_on: "2026-08-16",
  venue: { id: 1, slug: "kiel", name: "Kiel-Schilksee", city: "Kiel", water: "Kieler Förde" },
  host_club: { id: 2, slug: "kyc", name: "Example Yacht Club", short_name: "EYC", website: "https://club.example.com" },
  team_count: 18,
  boat_count: 6,
  flight_count: 16,
  crew_size: 4,
} as unknown as EventSummary;

describe("B-26: structured data", () => {
  test("an event is a SportsEvent with its dates, venue, host club and state", () => {
    const ld = sportsEvent(event, "Act 3 · Kiel", `${ORIGIN}/1-liga/2026/act-3`);
    expect(ld).toEqual({
      "@context": "https://schema.org",
      "@type": "SportsEvent",
      name: "Act 3 · Kiel",
      url: `${ORIGIN}/1-liga/2026/act-3`,
      sport: "Sailing",
      eventStatus: "https://schema.org/EventScheduled",
      eventAttendanceMode: "https://schema.org/OfflineEventAttendanceMode",
      startDate: "2026-08-14",
      endDate: "2026-08-16",
      location: {
        "@type": "Place",
        name: "Kiel-Schilksee, Kieler Förde",
        address: { "@type": "PostalAddress", addressLocality: "Kiel" },
      },
      organizer: { "@type": "SportsOrganization", name: "Example Yacht Club", url: "https://club.example.com" },
    });
  });

  test("a cancelled event says so; one without venue, host or dates leaves them out", () => {
    const bare = { ...event, status: "cancelled", venue: null, host_club: null, starts_on: null, ends_on: null } as EventSummary;
    const ld = sportsEvent(bare, "Act 4", `${ORIGIN}/events/8`);
    expect(ld.eventStatus).toBe("https://schema.org/EventCancelled");
    for (const key of ["location", "organizer", "startDate", "endDate"]) expect(ld).not.toHaveProperty(key);
  });

  test("the site is a SportsOrganization with its leagues", () => {
    const leagues = [{ id: 1, slug: "1-liga", name: "First League", short_name: "1." }] as unknown as League[];
    expect(sportsOrganization("An Association", ORIGIN, leagues)).toEqual({
      "@context": "https://schema.org",
      "@type": "SportsOrganization",
      name: "An Association",
      url: `${ORIGIN}/`,
      sport: "Sailing",
      subOrganization: [{ "@type": "SportsOrganization", name: "First League", url: `${ORIGIN}/1-liga` }],
    });
  });

  test("a post is a NewsArticle with headline, date, teaser, picture and author", () => {
    const post = {
      id: 1, kind: "news", slug: "won", title: "Club wins", published_on: "2026-08-17", body: "<p>x</p>",
      teaser: "In Kiel.", photo_url: "https://example.com/p.webp", author: "A. Writer",
    } as unknown as Post;
    expect(newsArticle(post, `${ORIGIN}/news/won`, "An Association")).toEqual({
      "@context": "https://schema.org",
      "@type": "NewsArticle",
      headline: "Club wins",
      url: `${ORIGIN}/news/won`,
      datePublished: "2026-08-17",
      description: "In Kiel.",
      image: ["https://example.com/p.webp"],
      author: { "@type": "Person", name: "A. Writer" },
      publisher: { "@type": "Organization", name: "An Association" },
    });
  });
});
