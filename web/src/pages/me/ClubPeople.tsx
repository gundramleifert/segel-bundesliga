import { Button, Dropdown } from "@heroui/react";
import { keepPreviousData } from "@tanstack/react-query";
import { createColumnHelper } from "@tanstack/react-table";
import { createContext, useContext, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import {
  acceptClubMember,
  addClubMember,
  deleteTuple,
  getListMyMembershipsQueryKey,
  getListPeopleQueryKey,
  getReadTuplesQueryKey,
  invitePersonToAccount,
  removeClubMember,
  resendInvitation,
  useCreatePerson,
  useEndMyMembership,
  useGetClub,
  useListClubPeople,
  useListMyMemberships,
  useReadTuples,
  useUpdateClub,
  useInviteToAccount,
  useUpdatePerson,
  withdrawInvitation,
  writeTuple,
} from "../../api/generated/sbl";
import type { ClubPersonOut } from "../../api/generated/model/clubPersonOut";
import type { InvitationState } from "../../api/generated/model/invitationState";
import type { MembershipStatus } from "../../api/generated/model/membershipStatus";
import type { TupleOut } from "../../api/generated/model/tupleOut";
import { ApiError } from "../../api/http";
import { Relation, Role } from "../../api/types";
import { useAccount, useAsync, useInvalidate } from "../../api/useApi";
import { AddDialog } from "../../components/AddDialog";
import { Async } from "../../components/Async";
import { Badge, ErrorMessage } from "../../components/Blocks";
import { ConfirmButton } from "../../components/ConfirmButton";
import { CrestEditor } from "../../components/CrestEditor";
import { Field, Message } from "../../components/Form";
import { DataTable } from "../../components/DataTable";
import { GrantForm } from "../../components/GrantForm";
import { PersonDocuments } from "../../components/PersonDocuments";
import { NewPerson } from "../../components/SquadPanel";
import { INPUT_CLASS, errorText } from "../../lib/admin";
import { useListParams, type ListParams } from "../../lib/listParams";
import { TABLE_FEATURES } from "../../lib/table";
import { fullName } from "../../lib/format";
import { offeredRelations } from "../../lib/features";

/** Story Z-10: the club's *People* and its *Club page*. */

/** *Club › People* (#45, Stories V-8, V-10, V-15; `docs/PLAN_PEOPLE.md` §4) — one list of
 * the club's people where *Members* and *Sailors* were two: a page at a time, searched,
 * filtered and sorted on the server (`GET /api/clubs/{id}/people`, A-13), with the
 * filters in the address so a to-do can land on its rows.
 *
 * Who reads it decides how much it offers. A plain member reads the roster — names,
 * accounts and roles — and may leave. The club's organizers see everyone with a row,
 * the dates of birth (a missing one is set right on the row, which clears the club's
 * `person_without_birth_date`), and add people with *＋ Person*: a new person, created
 * for the club. The club's admin also adds someone on record by email, with roles at
 * once — someone in another club is invited (V-15) — accepts or declines requests, and
 * removes a role or a membership with its ✕.
 */
export function ClubPeopleSection({
  clubId,
  mayAdmin,
  mayOrganize,
  onLeft,
}: {
  clubId: number;
  /** The club's `admin` — who is in the club, and the roles. */
  mayAdmin: boolean;
  /** `admin` or `manager` — the whole list and dates of birth. New people are the
   *  admin's alone: a new person is a member, and who is in the club is the admin's to
   *  decide, the team manager's only who sails (Story V-4, decided 2026-10-28). */
  mayOrganize: boolean;
  onLeft?: () => void;
}) {
  const { t } = useTranslation("club");
  const invalidate = useInvalidate();
  const list = useListParams();
  const flag = (key: string) => (list.filter(key) === "" ? undefined : list.filter(key) === "true");
  const people = useAsync(
    useListClubPeople(
      clubId,
      {
        ...list.request,
        q: list.q || undefined,
        sort: list.sort ?? undefined,
        role: (list.filter("role") || undefined) as Relation | undefined,
        account: flag("account"),
        in_squad: flag("in_squad"),
        ...(mayOrganize
          ? {
              minor: flag("minor"),
              no_birth_date: flag("no_birth_date"),
              status: (list.filter("status") || undefined) as MembershipStatus | undefined,
              invitation: (list.filter("invitation") || undefined) as InvitationState | undefined,
            }
          : {}),
      },
      { query: { placeholderData: keepPreviousData } },
    ),
  );
  const tuples = useReadTuples({ object: `club:${clubId}` }, { query: { enabled: mayAdmin } });
  const refresh = () =>
    invalidate(
      `/api/clubs/${clubId}`,
      getReadTuplesQueryKey({ object: `club:${clubId}` }),
      "/api/clubs/mine",
      "/api/me",
      "/api/auth/me",
      getListPeopleQueryKey(),
    );
  const id = `my-club-people`;

  return (
    <section data-testid={id} className="grid grid-cols-[minmax(0,1fr)] gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="font-medium" data-testid={`${id}-count`}>
          {t("people.count", { count: people.data?.total ?? 0 })}
        </h3>
        {mayAdmin && <AddPerson clubId={clubId} onAdded={refresh} />}
      </div>
      <Async state={people} testId={id}>
        {(page) => (
          <PeopleTable
            clubId={clubId}
            page={page}
            list={list}
            mayAdmin={mayAdmin}
            mayOrganize={mayOrganize}
            tuples={tuples.data ?? []}
            onChanged={refresh}
          />
        )}
      </Async>
      <Leave clubId={clubId} onLeft={onLeft} />
    </section>
  );
}

/** *＋ Person*, the club's admin's: a new person for the club, or someone on record by
 *  email, with roles at once. An address nobody has turns the dialog into the invitation
 *  to an account (Story V-16, Journey step J-3.14) — instead of only refusing it. */
function AddPerson({ clubId, onAdded }: { clubId: number; onAdded: () => void }) {
  const { t } = useTranslation("club");
  const [mode, setMode] = useState<"new" | "email">("new");
  // The address no account and no record has: offer the invitation for it.
  const [unknown, setUnknown] = useState<string | null>(null);
  const create = useCreatePerson({ mutation: { onSuccess: onAdded } });
  const testId = `my-club-access-${clubId}`;
  return (
    <AddDialog label={t("people.newButton")} title={t("people.newTitle")} testId={testId}>
      {(close) => (
        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap gap-4 text-sm" role="radiogroup" data-testid={`${testId}-mode`}>
            {(["new", "email"] as const).map((m) => (
              <label key={m} className="flex items-center gap-2">
                <input type="radio" name={`${testId}-mode`} checked={mode === m} onChange={() => setMode(m)} data-testid={`${testId}-mode-${m}`} />
                {t(`people.mode.${m}`)}
              </label>
            ))}
          </div>
          {mode === "new" ? (
            <NewPerson
              testIdPrefix="my-club-people-new"
              pending={create.isPending}
              error={create.isError ? errorText(create.error) : null}
              onCancel={close}
              onCreate={(person) => create.mutate({ data: { ...person, club_id: clubId } }, { onSuccess: close })}
            />
          ) : unknown ? (
            <Invite
              clubId={clubId}
              email={unknown}
              onCancel={() => setUnknown(null)}
              onSent={() => {
                setUnknown(null);
                onAdded();
                close();
              }}
            />
          ) : (
            <>
              <p className="text-sm text-muted">{t("members.addHint")}</p>
              <GrantForm
                object={`club:${clubId}`}
                testId={testId}
                addMember={(email) =>
                  addClubMember(clubId, { email }).catch((error: unknown) => {
                    if (error instanceof ApiError && error.code === "membership-address-unknown") {
                      setUnknown(email.trim().toLowerCase());
                    }
                    throw error;
                  })
                }
                onWritten={onAdded}
                onDone={close}
              />
            </>
          )}
        </div>
      )}
    </AddDialog>
  );
}

/** Story V-16: the invitation to an account for an address nobody has — the name as the
 *  club knows it, then what follows, acknowledged before anything is sent. */
function Invite({
  clubId,
  email,
  onCancel,
  onSent,
}: {
  clubId: number;
  email: string;
  onCancel: () => void;
  onSent: () => void;
}) {
  const { t } = useTranslation("club");
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [confirming, setConfirming] = useState(false);
  const invite = useInviteToAccount({ mutation: { onSuccess: onSent } });
  const id = "my-club-invite";
  const named = firstName.trim() !== "" && lastName.trim() !== "";
  return (
    <form
      className="flex flex-col gap-3"
      data-testid={id}
      onSubmit={(e) => {
        e.preventDefault();
        if (!confirming) {
          setConfirming(true);
          return;
        }
        invite.mutate({
          clubId,
          data: { email, first_name: firstName.trim(), last_name: lastName.trim() },
        });
      }}
    >
      <p className="text-sm" data-testid={`${id}-unknown`}>{t("invite.unknown", { email })}</p>
      <div className="grid grid-cols-[minmax(0,1fr)] gap-3 sm:grid-cols-2">
        <Field label={t("invite.firstName")} testId={`${id}-first-name`}>
          <input className={INPUT_CLASS} required value={firstName} disabled={confirming} onChange={(e) => setFirstName(e.target.value)} data-testid={`${id}-first-name-input`} />
        </Field>
        <Field label={t("invite.lastName")} testId={`${id}-last-name`}>
          <input className={INPUT_CLASS} required value={lastName} disabled={confirming} onChange={(e) => setLastName(e.target.value)} data-testid={`${id}-last-name-input`} />
        </Field>
      </div>
      {confirming && (
        <div className="rounded-md bg-warning-soft p-3 text-sm" data-testid={`${id}-consequences`}>
          <p className="mb-1 font-medium">{t("invite.consequencesTitle")}</p>
          <ol className="list-decimal space-y-1 pl-5">
            <li>{t("invite.consequenceMail", { email })}</li>
            <li>{t("invite.consequencePending")}</li>
            <li>{t("invite.consequenceLink")}</li>
            <li>{t("invite.consequenceBlocks")}</li>
          </ol>
        </div>
      )}
      {invite.isError && <ErrorMessage text={errorText(invite.error)} testId={`${id}-error`} />}
      <div className="flex flex-wrap justify-end gap-2">
        <Button size="sm" variant="ghost" onPress={confirming ? () => setConfirming(false) : onCancel} data-testid={`${id}-back`}>
          {t("invite.back")}
        </Button>
        <Button size="sm" type="submit" isDisabled={!named || invite.isPending} data-testid={confirming ? `${id}-send` : `${id}-next`}>
          {confirming ? t("invite.send") : t("invite.next")}
        </Button>
      </div>
    </form>
  );
}

/** The filters of the list, each in the header of the column it narrows (`DataTable`) —
 *  a member gets those that reveal nothing personal. */
function useFilters(mayOrganize: boolean) {
  const { t } = useTranslation("club");
  const yesNo = (param: string, label: string) => ({
    param,
    label: t(`people.filters.${label}`),
    options: [
      { value: "true", label: t(`people.filters.${label}Yes`) },
      { value: "false", label: t(`people.filters.${label}No`) },
    ],
  });
  // Memoised: the columns depend on it, and a fresh object each render rebuilds the table.
  return useMemo(() => ({
    roles: [
      {
        param: "role",
        label: t("people.filters.role"),
        options: CLUB_ROLES.map((r) => ({
          value: r,
          label: t(`members.relations.${r}`),
        })),
      },
    ],
    membership: mayOrganize
      ? [
          {
            param: "status",
            label: t("people.filters.status"),
            options: ["active", "invited", "requested"].map((s) => ({ value: s, label: t(`join.status.${s}`) })),
          },
          {
            param: "invitation",
            label: t("people.filters.invitation"),
            options: [
              { value: "pending", label: t("people.filters.invitationPending") },
              { value: "expired", label: t("people.filters.invitationExpired") },
            ],
          },
        ]
      : [],
    account: [yesNo("account", "account")],
    squad: [yesNo("in_squad", "in_squad")],
    birth: mayOrganize ? [yesNo("minor", "minor"), yesNo("no_birth_date", "no_birth_date")] : [],
  // eslint-disable-next-line react-hooks/exhaustive-deps -- `yesNo` is built from `t` alone
  }), [t, mayOrganize]);
}

const column = createColumnHelper<typeof TABLE_FEATURES, ClubPersonOut>();

function PeopleTable({
  clubId,
  page,
  list,
  mayAdmin,
  mayOrganize,
  tuples,
  onChanged,
}: {
  clubId: number;
  page: { items: ClubPersonOut[]; total: number; limit: number; offset: number };
  list: ListParams;
  mayAdmin: boolean;
  mayOrganize: boolean;
  tuples: TupleOut[];
  onChanged: () => void;
}) {
  const { t } = useTranslation("club");
  const { account } = useAccount();
  // Each person's change that failed, said under the table rather than in a narrow cell —
  // one per person, so another row's success never hides it.
  const [failed, setFailed] = useState<Map<number, { name: string; error: unknown }>>(new Map());
  const filters = useFilters(mayOrganize);
  // The tuple behind each role chip, so the club's admin can take that one away.
  const tupleOf = new Map(tuples.map((row) => [`${row.user_id}:${row.relation}`, row.id]));
  const act = (person: ClubPersonOut, request: Promise<unknown>) => {
    const id = person.person_id;
    setFailed((all) => {
      const next = new Map(all);
      next.delete(id);
      return next;
    });
    request.then(onChanged, (error: unknown) =>
      setFailed((all) => new Map(all).set(id, { name: fullName(person), error })),
    );
  };

  const columns = useMemo(
    () =>
      column.columns([
        column.accessor("last_name", {
          header: t("people.name"),
          enableSorting: true,
          cell: ({ row }) => (
            <span className="flex flex-wrap items-center gap-2">
              <Link data-testid={`my-club-member-name-${row.original.person_id}`} to={`/people/${row.original.person_id}`} className="font-medium underline-offset-2 hover:underline">
                {fullName(row.original)}
              </Link>
              {isSelf(row.original, account?.id) && (
                <span className="text-xs text-muted">{t("members.you")}</span>
              )}
              {/* Only the organizers' (Story S-5) — a plain member would only be refused (#11). */}
              {mayOrganize && !isSelf(row.original, account?.id) && (
                <PersonDocuments
                  userId={row.original.user_id}
                  name={fullName(row.original)}
                  testId={`my-club-member-documents-${row.original.user_id}`}
                />
              )}
            </span>
          ),
        }),
        // Membership is no role: it is the person's row in the club — active, invited or
        // asking — and ends by leaving or by the admin, never as a chip's ✕.
        column.accessor("status", {
          header: t("people.membership"),
          enableSorting: false,
          meta: { filters: filters.membership },
          cell: ({ row }) => {
            const p = row.original;
            const key = rowKey(p);
            if (p.status === "active") {
              return <Badge tone="brand" testId={`my-club-member-relation-${key}-member`}>{t("members.relations.member")}</Badge>;
            }
            const pending = pendingLabel(p);
            if (pending) {
              return (
                <Badge
                  tone={pending.expired ? "danger" : "warning"}
                  testId={pending.expired ? `my-club-member-invitation-expired-${key}` : `my-club-member-pending-${key}`}
                >
                  {t(pending.label)}
                </Badge>
              );
            }
            return <span className="text-muted">—</span>;
          },
        }),
        column.accessor("roles", {
          header: t("people.roles"),
          enableSorting: false,
          meta: { filters: filters.roles },
          cell: ({ row }) => {
            const p = row.original;
            const key = rowKey(p);
            return (
              <span className="flex flex-wrap items-center gap-1">
                {(p.roles ?? []).map((relation) => (
                  <Badge key={relation} tone="brand" testId={`my-club-member-relation-${key}-${relation}`}>
                    {t(`members.relations.${relation}`, { defaultValue: relation })}
                  </Badge>
                ))}
              </span>
            );
          },
        }),
        column.accessor("user_id", {
          header: t("people.account"),
          enableSorting: false,
          meta: { filters: filters.account },
          // Every person has an account (#52): ✓ is one that signs in.
          cell: ({ row }) => <span className="text-muted">{row.original.signs_in ? "✓" : "—"}</span>,
        }),
        column.accessor("in_squad", {
          header: t("people.squad"),
          enableSorting: false,
          meta: { filters: filters.squad },
          cell: ({ row }) => <span className="text-muted">{row.original.in_squad ? "✓" : "—"}</span>,
        }),
        ...(mayOrganize
          ? [
              column.accessor("birth_date", {
                header: t("people.birthDate"),
                enableSorting: true,
                meta: { filters: filters.birth },
                cell: ({ row }) => <BirthDate person={row.original} />,
              }),
            ]
          : []),
        ...(mayAdmin
          ? [
              column.display({
                id: "actions",
                header: () => <span className="sr-only">{t("people.actions")}</span>,
                cell: ({ row }) => (
                  <RowActions person={row.original} self={isSelf(row.original, account?.id)} />
                ),
              }),
            ]
          : []),
      ]),
    [t, account?.id, mayAdmin, mayOrganize, filters],
  );

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-2">
      <RowContext.Provider value={{ clubId, tupleOf, onChanged, act }}>
        <DataTable
          columns={columns}
          page={page}
          params={list}
          testId="my-club-people"
          empty={t("people.empty")}
          search={t("people.search")}
          rowTestId={(p) => p.person_id}
        />
      </RowContext.Provider>
      {[...failed].map(([id, { name, error }]) => (
        <ErrorMessage key={id} text={`${name}: ${errorText(error)}`} testId={`my-club-member-error-${id}`} />
      ))}
    </div>
  );
}

/** What a row's cells act with. Handed down beside the table rather than closed over by
 *  the columns, so the columns are built once per role and a new callback or a newly read
 *  tuple re-renders the cells instead of rebuilding the table. */
const RowContext = createContext<{
  clubId: number;
  tupleOf: Map<string, number>;
  onChanged: () => void;
  /** Runs one row's request: refreshes on success, keeps the failure under the person. */
  act: (person: ClubPersonOut, request: Promise<unknown>) => void;
} | null>(null);

function useRow() {
  const row = useContext(RowContext);
  if (!row) throw new Error("a people row outside PeopleTable");
  return row;
}

/** The roles a club's admin hands out from a row — what `members.relations` names. */
const CLUB_ROLES = offeredRelations([Relation.admin, Relation.manager, Relation.treasurer]);

/** What a waiting row says: a lapsed invitation first, then an invitation to an account,
 *  a club's invitation (V-15) or a request — `null` for a row that waits for nothing. */
function pendingLabel(p: ClubPersonOut): { label: string; expired: boolean } | null {
  if (p.invitation?.state === "expired") return { label: "invite.expired", expired: true };
  if (p.status === "requested") return { label: "members.statusRequested", expired: false };
  if (p.status !== "invited") return null;
  return { label: p.invitation ? "invite.pending" : "members.statusInvited", expired: false };
}

/** A row's key in test ids: the account — every person has one (#52). */
const rowKey = (p: ClubPersonOut) => p.user_id;
const isSelf = (p: ClubPersonOut, accountId: number | undefined) => p.user_id === accountId;

/** Every change to a row, behind one "⋯" (the club's admin's): accept or decline a
 * request, withdraw an invitation, give or take a role (an account's — a person without
 * one holds none), end a membership. Ending one's own
 * membership is not offered here — that is *Leave*, with its own confirmation — and the
 * server keeps the club's last admin (Story A-8). */
function RowActions({ person, self }: { person: ClubPersonOut; self: boolean }) {
  const { t } = useTranslation("club");
  const { clubId, tupleOf, act } = useRow();
  const id = person.person_id;
  const onAccept = () => act(person, acceptClubMember(clubId, id));
  const onEnd = () => act(person, removeClubMember(clubId, id));
  const onRevoke = (tupleId: number) => act(person, deleteTuple(tupleId));
  const onGrant = (user: string, relation: Relation) =>
    act(person, writeTuple({ user, relation, object: `club:${clubId}` }));
  const items: { key: string; label: string; testId: string; danger?: boolean; run: () => void }[] = [];
  if (person.status === "requested") {
    items.push({ key: "accept", label: t("members.accept"), testId: `my-club-member-accept-${id}`, run: onAccept });
  }
  const invitation = person.invitation;
  if (invitation) {
    // Story V-16: an invitation to an account — a new link, or withdrawn with its row.
    items.push({
      key: "resend",
      label: t("invite.resend"),
      testId: `my-club-member-invitation-resend-${id}`,
      run: () => act(person, resendInvitation(clubId, id)),
    });
    items.push({
      key: "withdraw",
      label: t("members.withdrawInvitation"),
      testId: `my-club-member-invitation-withdraw-${id}`,
      danger: true,
      run: () => act(person, withdrawInvitation(clubId, id)),
    });
  } else if (!person.signs_in && person.email && person.status === "active") {
    // Journey step J-3.12: on record without an account — the link adds the account.
    items.push({
      key: "invite",
      label: t("invite.toAccount"),
      testId: `my-club-member-invite-${id}`,
      run: () => act(person, invitePersonToAccount(clubId, id)),
    });
  }
  if (!invitation && (person.status === "requested" || person.status === "invited")) {
    items.push({
      key: "decline",
      label: person.status === "requested" ? t("members.decline") : t("members.withdrawInvitation"),
      testId: `my-club-member-decline-${id}`,
      danger: true,
      run: onEnd,
    });
  }
  for (const relation of person.roles ?? []) {
    const tupleId = tupleOf.get(`${person.user_id}:${relation}`);
    if (tupleId === undefined) continue;
    items.push({
      key: `revoke-${relation}`,
      label: t("members.revokeRole", { role: t(`members.relations.${relation}`, { defaultValue: relation }) }),
      testId: `my-club-member-revoke-${relation}-${id}`,
      danger: true,
      run: () => onRevoke(tupleId),
    });
  }
  const account = person.account_email;
  if (account) {
    for (const relation of CLUB_ROLES.filter((r) => !(person.roles ?? []).includes(r))) {
      items.push({
        key: `grant-${relation}`,
        label: t("members.grantRole", { role: t(`members.relations.${relation}`) }),
        testId: `my-club-member-grant-${relation}-${id}`,
        run: () => onGrant(account, relation),
      });
    }
  }
  if (person.status === "active" && !self) {
    items.push({ key: "end", label: t("members.endMembership"), testId: `my-club-member-revoke-member-${id}`, danger: true, run: onEnd });
  }
  if (!items.length) return null;
  return (
    <Dropdown>
      <Dropdown.Trigger
        aria-label={t("people.actionsFor", { name: fullName(person) })}
        className="rounded-md p-1 text-muted hover:bg-surface-secondary hover:text-foreground"
        data-testid={`my-club-member-actions-${id}`}
      >
        <svg aria-hidden="true" viewBox="0 0 16 16" className="size-4" fill="currentColor">
          <circle cx="3" cy="8" r="1.5" />
          <circle cx="8" cy="8" r="1.5" />
          <circle cx="13" cy="8" r="1.5" />
        </svg>
      </Dropdown.Trigger>
      <Dropdown.Popover placement="bottom end">
        <Dropdown.Menu
          aria-label={t("people.actions")}
          onAction={(key) => items.find((item) => item.key === key)?.run()}
        >
          {items.map((item) => (
            <Dropdown.Item
              key={item.key}
              id={item.key}
              textValue={item.label}
              variant={item.danger ? "danger" : "default"}
              data-testid={item.testId}
            >
              {item.label}
            </Dropdown.Item>
          ))}
        </Dropdown.Menu>
      </Dropdown.Popover>
    </Dropdown>
  );
}

/** The date of birth — or, without one, the field to set it (S-3: no waiver without it). */
function BirthDate({ person }: { person: ClubPersonOut }) {
  const { onChanged } = useRow();
  const { t } = useTranslation("space");
  const { t: tc } = useTranslation("club");
  const id = person.person_id;
  const [birthDate, setBirthDate] = useState("");
  const save = useUpdatePerson({ mutation: { onSuccess: onChanged } });
  if (person.birth_date) {
    return (
      <span className="flex flex-wrap items-center gap-2">
        {person.birth_date}
        {person.minor && <Badge tone="warning">{tc("guardians.minor")}</Badge>}
      </span>
    );
  }
  return (
    <form
      className="flex flex-wrap items-center gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate({ personId: id, data: { birth_date: birthDate } });
      }}
    >
      <div className="w-40">
        <input
          type="date"
          required
          value={birthDate}
          onChange={(e) => setBirthDate(e.target.value)}
          aria-label={t("clubSections.birthDateLabel")}
          className={INPUT_CLASS}
          data-testid={`my-club-sailor-birth-date-${id}`}
        />
      </div>
      <Button size="sm" type="submit" isDisabled={save.isPending || !birthDate} data-testid={`my-club-sailor-birth-date-save-${id}`}>
        {t("clubSections.saveBirthDate")}
      </Button>
      {save.isError && <ErrorMessage text={errorText(save.error)} testId={`my-club-sailor-birth-date-error-${id}`} />}
    </form>
  );
}

/** *Leave the club* — for whoever is an active member here (Story Z-5). */
function Leave({ clubId, onLeft }: { clubId: number; onLeft?: () => void }) {
  const { t } = useTranslation("club");
  const invalidate = useInvalidate();
  const mine = useListMyMemberships();
  const leave = useEndMyMembership({
    mutation: {
      onSuccess: () => {
        invalidate(getListMyMembershipsQueryKey(), "/api/clubs/mine", "/api/me", `/api/clubs/${clubId}`);
        onLeft?.();
      },
    },
  });
  if (!mine.data?.some((m) => m.club_id === clubId && m.status === "active")) return null;
  return (
    <div className="flex flex-wrap items-center gap-3">
      <ConfirmButton
        size="sm"
        label={t("members.leave")}
        prompt={t("members.leaveConfirm")}
        confirmLabel={t("members.leave")}
        cancelLabel={t("members.leaveCancel")}
        busy={leave.isPending}
        onConfirm={() => leave.mutate({ clubId })}
        testId="my-club-leave"
      />
      {leave.isError && <ErrorMessage text={errorText(leave.error)} />}
    </div>
  );
}

/** The club's own page (Story V-3): its crest, kept by the club's `admin` — and its name,
 * short name, city and website as the public page shows them. Those are the league
 * office's to change (`PATCH /api/admin/clubs/{id}` is the site admin's): the site's
 * admin, who reaches every club from the office, gets the fields (#39); everyone else
 * reads them, rather than meeting fields that would answer 403.
 */
export function ClubPageSection({ clubId }: { clubId: number }) {
  const { t } = useTranslation("space");
  const { t: tc } = useTranslation("club");
  const invalidate = useInvalidate();
  const { hasRole } = useAccount();
  const club = useAsync(useGetClub(clubId));

  return (
    <Async state={club} testId="my-club-page">
      {(data) => (
        <div className="grid grid-cols-[minmax(0,1fr)] gap-5" data-testid={`my-club-page-${clubId}`}>
          <section className="flex flex-wrap items-center gap-3" data-testid={`my-club-crest-${clubId}-section`}>
            <CrestEditor
              club={data}
              onChanged={() => invalidate("/api/clubs", "/api/admin/clubs")}
              testIdPrefix="my-club-crest"
            >
              <p className="min-w-0 flex-1 text-sm text-muted">{tc("members.crestHint")}</p>
            </CrestEditor>
          </section>
          {hasRole(Role.admin) ? (
            <ClubFacts club={data} onSaved={() => invalidate("/api/clubs", "/api/admin/clubs", "/api/me/contexts")} />
          ) : (
            <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1 text-sm" data-testid={`my-club-page-${clubId}-facts`}>
              <dt className="text-muted">{t("clubSections.name")}</dt>
              <dd>{data.name}</dd>
              <dt className="text-muted">{t("clubSections.shortName")}</dt>
              <dd>{data.short_name}</dd>
              {data.city && (
                <>
                  <dt className="text-muted">{t("clubSections.city")}</dt>
                  <dd>{data.city}</dd>
                </>
              )}
              {data.website && (
                <>
                  <dt className="text-muted">{t("clubSections.website")}</dt>
                  <dd className="break-all">{data.website}</dd>
                </>
              )}
            </dl>
          )}
          {hasRole(Role.admin) || <p className="text-sm text-muted">{t("clubSections.factsByOffice")}</p>}
        </div>
      )}
    </Async>
  );
}

/** The league office's fields for a club's facts (#39) — name, short name, city, website. */
function ClubFacts({
  club,
  onSaved,
}: {
  club: { id: number; name: string; short_name: string; city?: string | null; website?: string | null };
  onSaved: () => void;
}) {
  const { t } = useTranslation("space");
  const [form, setForm] = useState({
    name: club.name,
    short_name: club.short_name,
    city: club.city ?? "",
    website: club.website ?? "",
  });
  const save = useUpdateClub({ mutation: { onSuccess: onSaved } });
  const field = (key: keyof typeof form, label: string) => (
    <Field label={label} testId={`my-club-page-${club.id}-${key}`}>
      <input
        className={INPUT_CLASS}
        value={form[key]}
        onChange={(e) => setForm({ ...form, [key]: e.target.value })}
        data-testid={`my-club-page-${club.id}-${key}-input`}
      />
    </Field>
  );
  return (
    <form
      className="grid grid-cols-[minmax(0,1fr)] gap-3"
      data-testid={`my-club-page-${club.id}-facts-form`}
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate({
          clubId: club.id,
          data: { name: form.name, short_name: form.short_name, city: form.city || null, website: form.website || null },
        });
      }}
    >
      {field("name", t("clubSections.name"))}
      {field("short_name", t("clubSections.shortName"))}
      {field("city", t("clubSections.city"))}
      {field("website", t("clubSections.website"))}
      <div>
        <Button type="submit" size="sm" isDisabled={save.isPending} data-testid={`my-club-page-${club.id}-facts-save`}>
          {t("clubSections.saveFacts")}
        </Button>
      </div>
      <Message
        success={save.isSuccess ? t("clubSections.factsSaved") : null}
        error={save.isError ? errorText(save.error) : null}
        testId={`my-club-page-${club.id}-facts`}
      />
    </form>
  );
}
