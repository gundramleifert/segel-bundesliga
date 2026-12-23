import { keepPreviousData } from "@tanstack/react-query";
import { useState } from "react";
import { useListAllClubs } from "../api/generated/sbl";
import { useDebounced } from "../lib/useDebounced";
import { PAGE_SIZE, useAsync } from "../api/useApi";
import { TransferList } from "./TransferList";

interface ClubChoice {
  id: number;
  name: string;
  short_name: string;
}

interface Common {
  selectedIds: Set<number>;
  toggle: (id: number) => void;
  id?: string;
  /** Default `clubs-transfer-list`. */
  testId?: string;
}

const label = (club: ClubChoice) => club.name;
const secondary = (club: ClubChoice) => club.short_name;

/** Two-pane transfer list for choosing which clubs participate, out of **these** —
 * `TransferList` with a club's name and short name, filtered as typed: an event's
 * candidate clubs, a series organizer's hosts, each the answer of its own endpoint.
 * Every club on the site is {@link SiteClubSelector}'s. */
export function ClubSelector({ clubs, selectedIds, toggle, id, testId = "clubs-transfer-list" }: Common & { clubs: ClubChoice[] }) {
  return (
    <TransferList
      id={id}
      testId={testId}
      available={clubs.filter((club) => !selectedIds.has(club.id))}
      selected={clubs.filter((club) => selectedIds.has(club.id))}
      label={label}
      secondary={secondary}
      matches={(club, term) =>
        club.name.toLowerCase().includes(term) || club.short_name.toLowerCase().includes(term)
      }
      onSelect={(club) => toggle(club.id)}
      onDeselect={(club) => toggle(club.id)}
    />
  );
}

/** The same transfer list over **every club on the site**, searched on the server as one
 * types (`q` of `GET /api/admin/clubs`, #87) and a page at a time, "N more — type to
 * narrow" under it: the site is a service to other clubs, so that list grows past any
 * page, and filtering the first hundred in the browser left the rest unpickable. The
 * chosen clubs a search no longer shows keep their names from `chosen` (those already
 * stored) or from the answer they were picked out of. The league office's alone — the
 * endpoint is its. */
export function SiteClubSelector({
  chosen = [],
  selectedIds,
  toggle,
  id,
  testId = "clubs-transfer-list",
}: Common & { chosen?: ClubChoice[] }) {
  const [search, setSearch] = useState("");
  // The first page of matches, in name order: a search narrows it to the club one means.
  const q = useDebounced(search.trim()) || undefined;
  const found = useAsync(useListAllClubs({ q, limit: PAGE_SIZE }, { query: { placeholderData: keepPreviousData } }));
  const rows = found.data?.items ?? [];
  const [picked, setPicked] = useState<ClubChoice[]>([]);

  const known = new Map<number, ClubChoice>();
  for (const club of [...chosen, ...picked, ...rows]) known.set(club.id, club);
  const selected = [...selectedIds]
    .map((clubId) => known.get(clubId))
    .filter((club): club is ClubChoice => Boolean(club))
    .sort((a, b) => a.name.localeCompare(b.name));

  return (
    <TransferList
      id={id}
      testId={testId}
      available={rows.filter((club) => !selectedIds.has(club.id))}
      more={(found.data?.total ?? 0) - rows.length}
      selected={selected}
      label={label}
      secondary={secondary}
      filterValue={search}
      onFilterChange={setSearch}
      availableLoading={found.loading}
      onSelect={(club) => {
        setPicked((before) => [...before, club]);
        toggle(club.id);
      }}
      onDeselect={(club) => toggle(club.id)}
    />
  );
}
