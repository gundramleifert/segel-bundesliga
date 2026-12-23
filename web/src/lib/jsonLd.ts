import { EventStatus, type EventSummary, type League, type Post } from "../api/types";
import { href } from "./site";

/** Story B-26: schema.org structured data for the public pages, built from what a page
 *  already loaded — a search engine or an AI assistant reads the event, the organisation
 *  and the article without parsing the layout. Pure functions, so the shape is tested
 *  (`web/tests/test_json_ld.ts`); `components/JsonLd.tsx` puts one into the page. */

export type JsonLdThing = Record<string, unknown>;

const CONTEXT = "https://schema.org";

/** schema.org's event states for ours: a cancelled event is `EventCancelled`, every other
 *  one runs as scheduled. */
function eventStatus(status: EventSummary["status"]): string {
  return status === EventStatus.cancelled ? `${CONTEXT}/EventCancelled` : `${CONTEXT}/EventScheduled`;
}

/** An act or an event page: its name, dates, venue and host club. */
export function sportsEvent(event: EventSummary, name: string, url: string): JsonLdThing {
  return {
    "@context": CONTEXT,
    "@type": "SportsEvent",
    name,
    url,
    sport: "Sailing",
    eventStatus: eventStatus(event.status),
    eventAttendanceMode: `${CONTEXT}/OfflineEventAttendanceMode`,
    ...(event.starts_on ? { startDate: event.starts_on } : {}),
    ...(event.ends_on ?? event.starts_on ? { endDate: event.ends_on ?? event.starts_on } : {}),
    ...(event.venue
      ? {
          location: {
            "@type": "Place",
            name: event.venue.water ? `${event.venue.name}, ${event.venue.water}` : event.venue.name,
            address: { "@type": "PostalAddress", addressLocality: event.venue.city },
          },
        }
      : {}),
    ...(event.host_club
      ? {
          organizer: {
            "@type": "SportsOrganization",
            name: event.host_club.name,
            ...(event.host_club.website ? { url: event.host_club.website } : {}),
          },
        }
      : {}),
  };
}

/** The site's own organisation, on its home page: its name and its leagues. */
export function sportsOrganization(name: string, origin: string, leagues: readonly League[]): JsonLdThing {
  return {
    "@context": CONTEXT,
    "@type": "SportsOrganization",
    name,
    url: `${origin}/`,
    sport: "Sailing",
    subOrganization: leagues.map((league) => ({
      "@type": "SportsOrganization",
      name: league.name,
      url: `${origin}${href.league(league.slug)}`,
    })),
  };
}

/** A post: its headline, date, teaser, picture and author. */
export function newsArticle(post: Post, url: string, publisher: string): JsonLdThing {
  return {
    "@context": CONTEXT,
    "@type": "NewsArticle",
    headline: post.title,
    url,
    datePublished: post.published_on,
    ...(post.teaser ? { description: post.teaser } : {}),
    ...(post.photo_url ? { image: [post.photo_url] } : {}),
    ...(post.author ? { author: { "@type": "Person", name: post.author } } : {}),
    publisher: { "@type": "Organization", name: publisher },
  };
}
