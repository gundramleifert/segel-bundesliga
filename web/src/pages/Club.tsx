import { Button, Card, Spinner } from "@heroui/react";
import { useRef, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";

import {
  useDeleteClubHeader,
  useGetClub,
  useListClubMembers,
  useReachedContext,
  useUpdateClubPage,
  useUploadClubHeader,
} from "../api/generated/sbl";
import { Relation } from "../api/types";
import type { ClubDetail, ClubMemberSummary, Member } from "../api/types";
import { useAsync, useAccount, useInvalidate } from "../api/useApi";
import { Badge, ErrorMessage, Loading, Empty, StatusBadge } from "../components/Blocks";
import { AskToJoin } from "../components/AskToJoin";
import { Crest } from "../components/Crest";
import { CrestEditor } from "../components/CrestEditor";
import { EditPen, PenIcon } from "../components/EditPen";
import { Field } from "../components/Form";
import { Stack } from "../components/Layouts";
import { SailorName } from "../components/SailorName";
import { TabbedView } from "../components/Tabs";
import { Tip } from "../components/Tip";
import { INPUT_CLASS, errorText } from "../lib/admin";
import { locationText, roleText, eventDates } from "../lib/format";
import { PHOTO_ACCEPT } from "../lib/usePhotoUpload";

type ClubTeam = NonNullable<ClubDetail["teams"]>[number];
type ClubEvent = NonNullable<ClubTeam["events"]>[number];

/** B-7, B-11: the club page — a header that stays (crest, name, city, website), and three
 *  tabs in the URL (`?tab=team`, `?tab=competition`; none is Info).
 *
 *  V-11: the club's admin (the site's admin is every club's) keeps the page here — the
 *  crest from the crest, the About card from the pen on it. The right comes from the
 *  relations my space answers for the club; everyone else sees no trace of it. */
export function Club() {
  const { t } = useTranslation("club");
  const { id = "" } = useParams();
  const clubId = Number(id);
  const { account } = useAccount();
  const invalidate = useInvalidate();
  const { data, error, loading } = useAsync(useGetClub(clubId));
  // The same answer my space uses (`/me/club/:id`): 404 when I hold nothing there.
  const context = useReachedContext("club", clubId, {
    query: { enabled: Boolean(account) && Number.isInteger(clubId), retry: false },
  });
  const relations = context.data?.relations ?? [];
  const mayEdit = relations.includes(Relation.admin);
  const mayOrganize = mayEdit || relations.includes(Relation.manager);

  if (loading) return <Loading text={t("loading")} testId="club-loading" />;
  if (error) return <ErrorMessage text={error} testId="club-error" />;
  if (!data) return null;

  const changed = () => invalidate("/api/clubs", "/api/admin/clubs", "/api/me/contexts");

  return (
    <>
      <ClubHeader club={data} mayEdit={mayEdit} onChanged={changed} />
      <TabbedView
        param="tab"
        testIdPrefix="club"
        label={t("tabs.label")}
        tabs={[
          {
            key: "info",
            label: t("tabs.info"),
            render: () => <InfoTab club={data} mayEdit={mayEdit} onChanged={changed} />,
          },
          {
            key: "team",
            label: t("tabs.team"),
            render: () => <TeamTab club={data} signedIn={Boolean(account)} mayOrganize={mayOrganize} />,
          },
          {
            key: "competition",
            label: t("tabs.competition"),
            render: () => <CompetitionTab club={data} mayOrganize={mayOrganize} />,
          },
        ]}
      />
    </>
  );
}

/** Crest, name, abbreviation and city, the website — on every tab. */
function ClubHeader({ club, mayEdit, onChanged }: { club: ClubDetail; mayEdit: boolean; onChanged: () => void }) {
  const { t } = useTranslation("club");
  const title = (
    <div className="min-w-0 flex-1">
      <h1 data-testid="club-title" className="text-2xl font-semibold tracking-tight sm:text-3xl">
        {club.name}
      </h1>
      <p className="mt-1 text-muted" data-testid="club-subtitle">
        {[club.short_name, club.city].filter(Boolean).join(" · ")}
      </p>
      {club.website && (
        <a
          href={club.website}
          target="_blank"
          rel="noreferrer noopener"
          data-testid="club-website-link"
          className="mt-1 inline-flex items-center gap-1 text-sm text-link underline-offset-2 hover:underline"
        >
          {t("website")}
          <span aria-hidden>↗</span>
        </a>
      )}
    </div>
  );
  return (
    <header
      data-testid="club-header"
      className="mb-6 overflow-hidden rounded-2xl border border-separator border-t-4 border-t-accent bg-surface"
    >
      {(club.header || mayEdit) && <HeaderPicture club={club} mayEdit={mayEdit} onChanged={onChanged} />}
      <div className="flex flex-wrap items-center gap-5 p-5 sm:p-6">
        {mayEdit ? (
          // Story V-11: the crest is edited from the crest — the same editor as V-3.
          <CrestEditor club={club} size="lg" onChanged={onChanged} testIdPrefix="club-crest">
            {title}
          </CrestEditor>
        ) : (
          <>
            <Crest src={club.logo_url} short={club.short_name} size="lg" testId="club-crest" />
            {title}
          </>
        )}
        {/* Story V-15: signed in and not in it, I may ask; nothing for a guest. */}
        <AskToJoin clubId={club.id} testId="club-ask-to-join" />
      </div>
    </header>
  );
}

/** The page's own width at most: the header strip is drawn across it. */
const HEADER_SIZES = "(min-width: 72rem) 72rem, 100vw";

/** The header picture (Story V-11, 2026-12-04): a wide strip above the crest and the name,
 *  as wide as the screen on a phone. The club's admin changes it from the picture — the
 *  pen opens the file chooser; without a picture, the empty strip itself is the button.
 *  No library browsing: a file is picked, it goes into the library on the server, and it
 *  comes back as WebP in the sizes the screen needs (`srcset`). Everyone else sees the
 *  picture, or nothing at all. */
function HeaderPicture({ club, mayEdit, onChanged }: { club: ClubDetail; mayEdit: boolean; onChanged: () => void }) {
  const { t } = useTranslation("club");
  const fileInput = useRef<HTMLInputElement>(null);
  const upload = useUploadClubHeader({ mutation: { onSuccess: onChanged } });
  const remove = useDeleteClubHeader({ mutation: { onSuccess: onChanged } });
  const picture = club.header;
  const pick = () => fileInput.current?.click();
  return (
    <div className="group relative" data-testid="club-header-strip">
      {picture ? (
        <img
          src={picture.url}
          srcSet={picture.srcset}
          sizes={HEADER_SIZES}
          width={picture.width}
          height={picture.height}
          alt=""
          className="block aspect-[3/1] w-full object-cover sm:aspect-[4/1]"
          data-testid="club-header-picture"
        />
      ) : (
        <button
          type="button"
          onClick={pick}
          disabled={upload.isPending}
          data-testid="club-header-add"
          className="flex aspect-[6/1] w-full items-center justify-center gap-2 border-b border-dashed border-separator bg-surface-secondary text-sm text-muted outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-focus"
        >
          {upload.isPending ? <Spinner size="sm" /> : <PenIcon />}
          {t("header.add")}
        </button>
      )}
      {mayEdit && (
        <>
          <input
            ref={fileInput}
            type="file"
            accept={PHOTO_ACCEPT}
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              // Reset first: the same file picked again after a failure fires no change.
              e.target.value = "";
              if (file) upload.mutate({ clubId: club.id, data: { file } });
            }}
            data-testid="club-header-input"
          />
          {picture && (
            <>
              <EditPen label={t("header.replace")} onPress={pick} testId="club-header-edit" />
              {upload.isPending && (
                <span className="absolute inset-0 grid place-items-center bg-surface/60" data-testid="club-header-busy">
                  <Spinner size="sm" />
                </span>
              )}
              <button
                type="button"
                onClick={() => remove.mutate({ clubId: club.id })}
                disabled={remove.isPending}
                data-testid="club-header-remove"
                className="absolute bottom-3 right-3 rounded-full border border-separator bg-surface px-3 py-1 text-xs font-medium text-muted shadow-sm outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-focus pointer-fine:opacity-0 pointer-fine:group-hover:opacity-100 pointer-fine:focus-visible:opacity-100"
              >
                {t("header.remove")}
              </button>
            </>
          )}
        </>
      )}
      {(upload.isError || remove.isError) && (
        <div className="px-5 pt-3 sm:px-6">
          <ErrorMessage text={errorText(upload.error ?? remove.error)} testId="club-header-error" />
        </div>
      )}
    </div>
  );
}

// ------------------------------------------------------------------------------ Info

function InfoTab({ club, mayEdit, onChanged }: { club: ClubDetail; mayEdit: boolean; onChanged: () => void }) {
  const { t } = useTranslation("club");
  const series = club.teams ?? [];
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-5 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <AboutCard club={club} mayEdit={mayEdit} onChanged={onChanged} />
      <Card data-testid="club-glance">
        <Card.Header>
          <Card.Title className="text-base">{t("glance.title")}</Card.Title>
        </Card.Header>
        <Card.Content>
          <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-2 text-sm">
            <dt className="text-muted">{t("glance.shortName")}</dt>
            <dd data-testid="club-glance-short-name">{club.short_name}</dd>
            {club.city && (
              <>
                <dt className="text-muted">{t("glance.city")}</dt>
                <dd data-testid="club-glance-city">{club.city}</dd>
              </>
            )}
            {club.website && (
              <>
                <dt className="text-muted">{t("glance.website")}</dt>
                <dd className="break-all">
                  <a
                    href={club.website}
                    target="_blank"
                    rel="noreferrer noopener"
                    data-testid="club-glance-website"
                    className="text-link underline-offset-2 hover:underline"
                  >
                    {club.website.replace(/^https?:\/\//, "").replace(/\/$/, "")}
                  </a>
                </dd>
              </>
            )}
            <dt className="text-muted">{t("glance.sailsIn")}</dt>
            <dd data-testid="club-glance-series">
              {series.length ? (
                <ul className="flex flex-wrap gap-1.5">
                  {series.map((team) => (
                    <li key={team.id}>
                      <Link
                        to={`/series/${team.series.id}`}
                        data-testid={`club-glance-series-${team.series.id}`}
                        className="inline-block rounded-full bg-surface-tertiary px-2.5 py-0.5 text-xs font-medium hover:bg-default"
                      >
                        {team.series.name}
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : (
                <span className="text-muted">{t("glance.noSeries")}</span>
              )}
            </dd>
          </dl>
        </Card.Content>
      </Card>
    </div>
  );
}

/** The description, kept in place by the club's admin (Story V-11): a pen on the card
 *  turns it into the form; name and abbreviation are the league office's. */
function AboutCard({ club, mayEdit, onChanged }: { club: ClubDetail; mayEdit: boolean; onChanged: () => void }) {
  const { t } = useTranslation("club");
  const [editing, setEditing] = useState(false);
  const paragraphs = (club.description ?? "").split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean);

  return (
    <Card data-testid="club-about" className="group relative">
      <Card.Header>
        <Card.Title className="pr-10 text-base">{t("about.title")}</Card.Title>
      </Card.Header>
      <Card.Content>
        {editing ? (
          <AboutForm
            club={club}
            onDone={(saved) => {
              setEditing(false);
              if (saved) onChanged();
            }}
          />
        ) : paragraphs.length ? (
          <div data-testid="club-description" className="max-w-prose space-y-3 text-foreground">
            {paragraphs.map((paragraph, index) => (
              <p key={index} className="whitespace-pre-line">
                {paragraph}
              </p>
            ))}
          </div>
        ) : (
          <p data-testid="club-description-empty" className="text-sm text-muted">
            {t("about.empty")}
          </p>
        )}
      </Card.Content>
      {mayEdit && !editing && (
        <EditPen label={t("about.edit")} onPress={() => setEditing(true)} testId="club-about-edit" />
      )}
    </Card>
  );
}

function AboutForm({ club, onDone }: { club: ClubDetail; onDone: (saved: boolean) => void }) {
  const { t } = useTranslation("club");
  const [form, setForm] = useState({
    city: club.city ?? "",
    website: club.website ?? "",
    description: club.description ?? "",
  });
  const save = useUpdateClubPage({ mutation: { onSuccess: () => onDone(true) } });
  return (
    <form
      className="grid grid-cols-[minmax(0,1fr)] gap-4"
      data-testid="club-about-form"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate({ clubId: club.id, data: form });
      }}
    >
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 sm:grid-cols-2">
        <Field label={t("about.city")} testId="club-about-city">
          <input
            className={INPUT_CLASS}
            value={form.city}
            maxLength={120}
            onChange={(e) => setForm({ ...form, city: e.target.value })}
            data-testid="club-about-city-input"
          />
        </Field>
        <Field label={t("about.website")} testId="club-about-website">
          <input
            className={INPUT_CLASS}
            type="url"
            inputMode="url"
            placeholder="https://"
            value={form.website}
            maxLength={300}
            onChange={(e) => setForm({ ...form, website: e.target.value })}
            data-testid="club-about-website-input"
          />
        </Field>
      </div>
      <Field label={t("about.description")} hint={t("about.descriptionHint")} testId="club-about-description">
        <textarea
          className={`${INPUT_CLASS} min-h-40`}
          value={form.description}
          maxLength={2000}
          onChange={(e) => setForm({ ...form, description: e.target.value })}
          data-testid="club-about-description-input"
        />
      </Field>
      {save.isError && <ErrorMessage text={errorText(save.error)} testId="club-about-error" />}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" variant="primary" isDisabled={save.isPending} data-testid="club-about-save">
          {t("about.save")}
        </Button>
        <Button type="button" variant="ghost" onPress={() => onDone(false)} data-testid="club-about-cancel">
          {t("about.cancel")}
        </Button>
      </div>
    </form>
  );
}

// ------------------------------------------------------------------------------ Team

/** Two lists that must not be conflated (B-11): the squads are public — participation;
 *  the roster is the members' own — affiliation, and absent for anyone else. */
function TeamTab({ club, signedIn, mayOrganize }: { club: ClubDetail; signedIn: boolean; mayOrganize: boolean }) {
  const { t } = useTranslation("club");
  const squads = (club.teams ?? []).filter((team) => team.members?.length);
  return (
    <Stack gap={6}>
      {mayOrganize && (
        <OrganizerLink to={`/me/club/${club.id}/squads`} testId="club-organize-squads">
          {t("organize.squads")}
        </OrganizerLink>
      )}
      <section data-testid="club-squads-section">
        <h2 className="mb-3 text-lg font-semibold">{t("squadsTitle")}</h2>
        {squads.length ? (
          <div className="grid grid-cols-[minmax(0,1fr)] gap-5 lg:grid-cols-2">
            {squads.map((team) => (
              <Card key={team.id} data-testid={`club-squad-card-${team.id}`}>
                <Card.Header>
                  <Card.Title className="text-base">{team.series.name}</Card.Title>
                  <Card.Description>{t("squadCount", { count: team.members?.length ?? 0 })}</Card.Description>
                </Card.Header>
                <Card.Content>
                  <Squad members={team.members ?? []} />
                </Card.Content>
              </Card>
            ))}
          </div>
        ) : (
          <p data-testid="club-squads-empty" className="text-sm text-muted">
            {t("squadsEmpty")}
          </p>
        )}
      </section>
      {signedIn && <Members clubId={club.id} />}
    </Stack>
  );
}

/** The club's own membership roster (Story V-10) — rendered only for a signed-in active
 * member of *this* club, or staff. Anyone else gets 403 from the endpoint; since a guest
 * or another club's member landing on this page is the normal case, not a failure, that
 * simply hides the section instead of showing an error banner. */
function Members({ clubId }: { clubId: number }) {
  const { t } = useTranslation("club");
  const { data, error, loading } = useAsync(useListClubMembers(clubId));

  // The club's admin also gets the invitations and requests waiting; this page shows the
  // members only (Story V-15).
  const members = data?.filter((member) => member.status === "active");
  if (loading || error || !members?.length) return null;

  return (
    <section data-testid="club-members-section">
      <h2 className="mb-3 text-lg font-semibold">{t("members.title")}</h2>
      <Card>
        <Card.Content>
          <ul className="grid grid-cols-[minmax(0,1fr)] gap-x-6 divide-y divide-separator text-sm sm:grid-cols-2 sm:divide-y-0">
            {members.map((member: ClubMemberSummary) => (
              <li
                key={member.person_id}
                data-testid={`club-member-row-${member.user_id}`}
                className="flex items-center justify-between gap-3 py-2 sm:border-b sm:border-separator"
              >
                <span className="min-w-0 truncate">{member.display_name}</span>
                {isOrganizer(member) && <span className="shrink-0 text-muted">{t("organizer")}</span>}
              </li>
            ))}
          </ul>
        </Card.Content>
      </Card>
    </section>
  );
}

/** Who runs the club, as the roster shows it: a manager or admin tuple on it (Z-2). */
function isOrganizer(member: ClubMemberSummary): boolean {
  const relations = member.relations ?? [];
  return Boolean(member.organizer) || relations.includes("manager") || relations.includes("admin");
}

function Squad({ members }: { members: Member[] }) {
  return (
    <ul className="divide-y divide-separator text-sm">
      {members.map((member) => (
        <li
          key={member.id}
          data-testid={`club-squad-row-${member.id}`}
          className="flex items-center justify-between gap-3 py-2"
        >
          <SailorName member={member} testId={`club-squad-link-${member.id}`} className="font-medium" />
          <span className="shrink-0 text-muted">{roleText(member.role)}</span>
        </li>
      ))}
    </ul>
  );
}

// ----------------------------------------------------------------------- Competition

/** The series and the events (B-11) — "when do they sail next" and "how did they do":
 *  the club's place, computed by the server on read. */
function CompetitionTab({ club, mayOrganize }: { club: ClubDetail; mayOrganize: boolean }) {
  const { t } = useTranslation("club");
  const teams = club.teams ?? [];
  const others = club.events ?? [];
  return (
    <Stack gap={6}>
      {mayOrganize && (
        <OrganizerLink to={`/me/club/${club.id}/crews`} testId="club-organize-crews">
          {t("organize.crews")}
        </OrganizerLink>
      )}
      {teams.length ? (
        <div data-testid="club-teams-section" className="grid grid-cols-[minmax(0,1fr)] gap-5">
          {teams.map((team) => (
            <Card key={team.id} data-testid={`club-team-card-${team.id}`}>
              <Card.Header>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <Card.Title className="text-base">
                      <Link
                        to={`/series/${team.series.id}`}
                        data-testid={`club-team-series-link-${team.id}`}
                        className="underline-offset-2 hover:underline"
                      >
                        {team.series.name}
                      </Link>
                    </Card.Title>
                    <Card.Description>{t("stats_events", { events: team.events?.length ?? 0 })}</Card.Description>
                  </div>
                  {team.rank != null && team.of != null && (
                    <Place rank={team.rank} of={team.of} testId={`club-team-rank-${team.id}`} large />
                  )}
                </div>
              </Card.Header>
              <Card.Content>
                <Matchdays entries={team.events ?? []} clubId={club.id} />
              </Card.Content>
            </Card>
          ))}
        </div>
      ) : (
        <Empty testId="club-teams-empty">{t("unassigned")}</Empty>
      )}

      {others.length ? (
        <section data-testid="club-own-events-section">
          <h2 className="mb-1 text-lg font-semibold">{t("ownEvents")}</h2>
          <p className="mb-3 text-sm text-muted">{t("ownEvents_desc")}</p>
          <Card>
            <Card.Content>
              <Matchdays entries={others} clubId={club.id} />
            </Card.Content>
          </Card>
        </section>
      ) : null}
    </Stack>
  );
}

/** A place in a table: "3." large on a series card, a badge on an event's row. */
function Place({ rank, of, testId, large = false }: { rank: number; of: number; testId: string; large?: boolean }) {
  const { t } = useTranslation("club");
  if (large) {
    return (
      <div data-testid={testId} className="shrink-0 rounded-xl bg-accent px-3 py-1.5 text-center text-accent-foreground">
        <div className="text-xl font-bold leading-tight tabular-nums">{rank}.</div>
        <div className="text-xs">{t("place.of", { of })}</div>
      </div>
    );
  }
  return (
    <Badge tone="brand" testId={testId}>
      {t("place.short", { rank, of })}
    </Badge>
  );
}

/** Events with the club's place and its crews. */
function Matchdays({ entries, clubId }: { entries: ClubEvent[]; clubId: number }) {
  const { t } = useTranslation("club");

  if (!entries.length) {
    return (
      <p data-testid="club-events-empty" className="text-sm text-muted">
        {t("events_empty")}
      </p>
    );
  }

  return (
    <ul className="divide-y divide-separator text-sm">
      {entries.map(({ event, crews, placings }) => (
        <li key={event.id} data-testid={`club-event-row-${event.id}`} className="py-2.5">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <Link
              to={`/events/${event.id}`}
              data-testid={`club-event-link-${event.id}`}
              className="font-medium underline-offset-2 hover:underline"
            >
              {event.title}
            </Link>
            <StatusBadge status={event.status} />
            {event.host_club?.id === clubId && (
              <Badge tone="muted" testId={`club-event-host-${event.id}`}>
                {t("hostBadge")}
              </Badge>
            )}
            {placings?.map((placing, index) => (
              <Tip key={placing.team_name} text={placings.length > 1 ? placing.team_name : ""}>
                <span>
                  <Place rank={placing.rank} of={placing.of} testId={`club-event-place-${event.id}-${index}`} />
                </span>
              </Tip>
            ))}
          </div>
          <p className="text-muted">{[locationText(event), eventDates(event)].filter(Boolean).join(" · ")}</p>
          {crews?.length
            ? // One line per team (VA-13): a club's second team is its own crew, named.
              crews.map(({ team_id, team_name, members }) => (
                <p key={team_id} data-testid={`club-event-crew-${event.id}-${team_id}`} className="mt-0.5 text-muted">
                  {crews.length > 1 && <span className="font-medium">{team_name}: </span>}
                  {members?.map((member, index) => (
                    <span key={member.id}>
                      {index > 0 && ", "}
                      <SailorName member={member} testId={`club-crew-link-${event.id}-${member.id}`} />
                    </span>
                  ))}
                </p>
              ))
            : null}
        </li>
      ))}
    </ul>
  );
}

/** For the club's organizers: the way into their space for what this tab shows (V-11). */
function OrganizerLink({ to, testId, children }: { to: string; testId: string; children: ReactNode }) {
  return (
    <Link
      to={to}
      data-testid={testId}
      className="inline-flex items-center gap-1 justify-self-start rounded-lg border border-separator bg-surface px-3 py-2 text-sm font-medium text-link hover:bg-surface-secondary"
    >
      {children}
      <span aria-hidden>→</span>
    </Link>
  );
}
