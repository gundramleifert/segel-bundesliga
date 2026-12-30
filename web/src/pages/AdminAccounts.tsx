import { keepPreviousData } from "@tanstack/react-query";
import { createColumnHelper } from "@tanstack/react-table";
import { Button } from "@heroui/react";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";

import {
  createUser,
  useClearPassword,
  useDeleteTuple,
  useGetModel,
  useListAllClubs,
  useListAllEvents,
  useListAllSeries,
  useListUsers,
  useWriteTuple,
} from "../api/generated/sbl";
import { ObjectType } from "../api/generated/model/objectType";
import type { Relation } from "../api/generated/model/relation";
import type { Account } from "../api/types";
import { PAGE_SIZE, useAsync, useInvalidate } from "../api/useApi";
import { SearchSelect, useSearchTerm } from "../components/SearchSelect";
import { DataTable } from "../components/DataTable";
import { TABLE_FEATURES } from "../lib/table";
import { useListParams, type ListParams } from "../lib/listParams";
import { ErrorMessage, Loading } from "../components/Blocks";
import { INPUT_CLASS, errorText } from "../lib/admin";
import { Section, Field } from "../components/Form";
import { Select } from "../components/Select";
import { AddDialog } from "../components/AddDialog";
import { offeredRelations } from "../lib/features";

/** Stories Z-2 and Z-3: search accounts, write and delete the relation tuples that give
 *  them access. Admin only — the accounts list is admin-exclusive on the backend, and showing this to an editor would just mean every
 *  click ends in a 403. */
export function AccountsAdmin() {
  const { t } = useTranslation("admin");
  const invalidate = useInvalidate();

  // One account per registered sailor plus the officials — a few hundred rows, so paged,
  // sorted and searched on the server with all three in the URL (Story A-13).
  const list = useListParams();
  const accounts = useAsync(
    useListUsers(
      { ...list.request, q: list.q || undefined, sort: list.sort ?? undefined },
      { query: { placeholderData: keepPreviousData } },
    ),
  );

  return (
    <Section
      title={t("accounts.title")}
      testId="admin-accounts-section"
      action={
        <AddDialog label={t("accounts.newButton")} title={t("accounts.newTitle")} testId="admin-accounts-new">
          {(close) => (
            <NewAccount
              onDone={(email) => {
                close();
                invalidate("/api/auth/users");
                list.setQuery(email);
              }}
            />
          )}
        </AddDialog>
      }
    >
      <Field label={t("accounts.searchLabel")} hint={t("accounts.searchHint")}>
        <input
          className={INPUT_CLASS}
          value={list.q}
          onChange={(e) => list.setQuery(e.target.value)}
          placeholder={t("accounts.searchPlaceholder")}
          data-testid="admin-accounts-search-input"
        />
      </Field>

      {accounts.loading && <Loading text={t("accounts.loadingText")} testId="admin-accounts-loading" />}
      {accounts.error && <ErrorMessage text={accounts.error} testId="admin-accounts-error" />}
      {accounts.data && (
        <AccountTable
          page={accounts.data}
          params={list}
          onChanged={() => invalidate("/api/auth/users")}
        />
      )}
    </Section>
  );
}

const accountColumn = createColumnHelper<typeof TABLE_FEATURES, Account>();

function AccountTable({
  page,
  params,
  onChanged,
}: {
  page: { items: Account[]; total: number; limit: number; offset: number };
  params: ListParams;
  onChanged: () => void;
}) {
  const { t } = useTranslation("admin");
  // Memoised, as the library asks — a fresh column array every render rebuilds the table.
  const columns = useMemo(
    () =>
      accountColumn.columns([
        accountColumn.accessor("display_name", {
          header: t("accounts.nameHeader"),
          // Sortable exactly where the server can sort (`USER_SORT` in `app/routers/auth.py`).
          enableSorting: true,
          cell: ({ row }) => (
            <span className="font-medium text-foreground">{row.original.display_name}</span>
          ),
        }),
        accountColumn.accessor("email", {
          header: t("accounts.emailHeader"),
          enableSorting: true,
          cell: ({ row }) => <EmailCell account={row.original} onChanged={onChanged} />,
        }),
        accountColumn.display({
          id: "roles",
          header: t("accounts.rolesHeader"),
          cell: ({ row }) => <TuplesCell account={row.original} onChanged={onChanged} />,
        }),
      ]),
    [t, onChanged],
  );

  return (
    <DataTable
      columns={columns}
      page={page}
      params={params}
      testId="admin-accounts"
      empty={t("accounts.emptyText")}
      rowTestId={(account) => account.id}
    />
  );
}

/** The address, and — where the account has a password — the admin's "clear" (Story
 *  Z-9): the person then signs in by code and sets a new one. */
function EmailCell({ account, onChanged }: { account: Account; onChanged: () => void }) {
  const { t } = useTranslation("admin");
  const clear = useClearPassword({ mutation: { onSuccess: onChanged } });
  const hasPassword = account.identities.some((i) => i.provider === "password");
  return (
    <div className="flex flex-col items-start gap-1">
      <span className="text-muted">{account.email}</span>
      {hasPassword && (
        <button
          type="button"
          title={t("accounts.clearPasswordHint")}
          disabled={clear.isPending}
          onClick={() => clear.mutate({ userId: account.id })}
          data-testid={`admin-accounts-clear-password-${account.id}`}
          className="text-xs text-muted underline underline-offset-2 hover:text-foreground"
        >
          {t("accounts.clearPassword")}
        </button>
      )}
      {clear.error && (
        <span className="text-xs text-danger" data-testid={`admin-accounts-clear-password-error-${account.id}`}>
          {errorText(clear.error)}
        </span>
      )}
    </div>
  );
}

/** Story Z-2: one line per tuple — relation, then the object it is held on — with a
 *  revoke on each, and a "＋" that asks object type, relation and object in that order.
 *  Deleting is per tuple, never a rewrite of the list: the checkbox grid this replaced
 *  rebuilt every row on each click and silently dropped the per-club grants. */
function TuplesCell({ account, onChanged }: { account: Account; onChanged: () => void }) {
  const { t } = useTranslation("admin");
  const [adding, setAdding] = useState(false);
  const remove = useDeleteTuple({ mutation: { onSuccess: onChanged } });

  return (
    <div className="flex flex-col gap-1.5" data-testid={`admin-accounts-tuples-${account.id}`}>
      {account.tuples.length === 0 && !adding && (
        <span className="text-faint">{t("accounts.tupleNone")}</span>
      )}
      {account.tuples.map((row) => (
        <div key={row.id} className="flex items-center gap-2">
          <span data-testid={`admin-accounts-tuple-${row.id}`}>
            <span className="font-medium">
              {t(`accounts.relationLabels.${row.relation}`, { defaultValue: row.relation })}
            </span>
            <span className="text-muted"> · {row.object_name ?? t("accounts.tupleSite")}</span>
          </span>
          <button
            type="button"
            className="text-faint hover:text-danger"
            aria-label={t("accounts.revoke")}
            title={t("accounts.revoke")}
            disabled={remove.isPending}
            onClick={() => remove.mutate({ tupleId: row.id })}
            data-testid={`admin-accounts-revoke-${row.id}`}
          >
            ✕
          </button>
        </div>
      ))}
      {remove.error && (
        <p data-testid={`admin-accounts-error-${account.id}`} className="text-danger">
          {errorText(remove.error)}
        </p>
      )}
      {adding ? (
        <TupleForm
          id={account.id}
          email={async () => account.email}
          onDone={() => { setAdding(false); onChanged(); }}
          onCancel={() => setAdding(false)}
        />
      ) : (
        <button
          type="button"
          className="self-start text-accent-soft-foreground hover:underline"
          onClick={() => setAdding(true)}
          data-testid={`admin-accounts-tuple-add-${account.id}`}
        >
          ＋ {t("accounts.tupleAdd")}
        </button>
      )}
    </div>
  );
}

/** Object type → relation → object. The model comes from the server (`GET /api/auth/model`),
 *  not from a copy here, so the form can only offer what the server would accept. */
/** Story A-8 (2026-12-01): an account made by the league office — first name, last name
 *  and address — with the role it starts with, in one dialog. The account is created when
 *  the role is granted, so there is no account left without the role it was made for.
 *  Someone who registered themselves needs only the role (*＋ Grant access* on their row). */
function NewAccount({ onDone }: { onDone: (email: string) => void }) {
  const { t } = useTranslation("admin");
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [email, setEmail] = useState("");
  // Made once, even if granting the role fails and is tried again.
  const [made, setMade] = useState<string | null>(null);
  const field = (label: string, value: string, set: (v: string) => void, key: string, type = "text") => (
    <label className="flex flex-col text-xs text-muted">
      {label}
      <input
        className={INPUT_CLASS}
        type={type}
        value={value}
        disabled={made !== null}
        onChange={(e) => set(e.target.value)}
        data-testid={`admin-accounts-new-${key}`}
      />
    </label>
  );
  const named = firstName.trim() !== "" && lastName.trim() !== "" && email.includes("@");
  return (
    <div className="flex flex-col gap-3">
      <div className="grid grid-cols-[minmax(0,1fr)] gap-2 sm:grid-cols-2">
        {field(t("accounts.newFirstName"), firstName, setFirstName, "first-name")}
        {field(t("accounts.newLastName"), lastName, setLastName, "last-name")}
      </div>
      {field(t("accounts.newEmail"), email, setEmail, "email", "email")}
      <p className="text-sm text-muted">{t("accounts.newRoleHint")}</p>
      <TupleForm
        id="new"
        disabled={!named}
        email={async () => {
          if (made) return made;
          const account = await createUser({
            email: email.trim().toLowerCase(),
            first_name: firstName.trim(),
            last_name: lastName.trim(),
          });
          setMade(account.email);
          return account.email;
        }}
        onDone={() => onDone(made ?? email.trim().toLowerCase())}
      />
    </div>
  );
}

const PICKABLE: readonly ObjectType[] = [ObjectType.site, ObjectType.club, ObjectType.series, ObjectType.event];

/** Object type → relation → object, for one account — by `email`, which may make the
 *  account first (`NewAccount`). */
function TupleForm({
  id,
  email,
  onDone,
  onCancel,
  disabled = false,
}: {
  id: number | string;
  email: () => Promise<string>;
  onDone: () => void;
  onCancel?: () => void;
  disabled?: boolean;
}) {
  const { t } = useTranslation("admin");
  const model = useAsync(useGetModel());
  const write = useWriteTuple({ mutation: { onSuccess: onDone } });
  const [failed, setFailed] = useState<unknown>(null);

  const [objectType, setObjectType] = useState<ObjectType>(ObjectType.event);
  const [relation, setRelation] = useState<Relation | "">("");
  const [objectId, setObjectId] = useState<number | "">("");

  // Only the types this form can pick an object of: a person's tuples (a guardian) are
  // linked on the person, by their club (V-12) — offered here, `person` had no list and no
  // label (2026-12-22).
  const types = (model.data?.types ?? []).filter((entry) => PICKABLE.includes(entry.type));
  const relations = offeredRelations(types.find((entry) => entry.type === objectType)?.relations ?? []);
  const chosen = relation && relations.includes(relation) ? relation : relations[0];

  // The object is searched on the server — the one list of the type picked (#90).
  const search = useSearchTerm();
  const page = { q: search.q, limit: PAGE_SIZE };
  const only = (type: ObjectType) => ({ query: { enabled: objectType === type, placeholderData: keepPreviousData } });
  const clubs = useListAllClubs(page, only(ObjectType.club));
  const series = useListAllSeries(page, only(ObjectType.series));
  const events = useListAllEvents(page, only(ObjectType.event));
  const found =
    objectType === ObjectType.club
      ? { total: clubs.data?.total, options: (clubs.data?.items ?? []).map((c) => ({ value: String(c.id), label: c.name })) }
      : objectType === ObjectType.series
        ? { total: series.data?.total, options: (series.data?.items ?? []).map((s) => ({ value: String(s.id), label: s.name })) }
        : objectType === ObjectType.event
          ? { total: events.data?.total, options: (events.data?.items ?? []).map((e) => ({ value: String(e.id), label: e.title })) }
          : { total: 0, options: [] };
  const needsObject = objectType !== ObjectType.site;
  const ready = Boolean(chosen) && (!needsObject || objectId !== "");

  async function submit() {
    if (!chosen) return;
    const object = needsObject ? `${objectType}:${objectId}` : "site";
    setFailed(null);
    try {
      write.mutate({ data: { user: await email(), relation: chosen, object } });
    } catch (error) {
      setFailed(error);
    }
  }
  const error = failed ?? write.error;

  return (
    <div
      className="flex flex-wrap items-end gap-2 rounded border border-separator p-2"
      data-testid={`admin-accounts-tuple-form-${id}`}
    >
      <label className="flex flex-col text-xs text-muted">
        {t("accounts.tupleTypeLabel")}
        <Select
          value={objectType}
          onChange={(e) => { setObjectType(e.target.value as ObjectType); setObjectId(""); search.setText(""); }}
          testId={`admin-accounts-tuple-type-${id}`}
        >
          {types.map((entry) => (
            <option key={entry.type} value={entry.type}>
              {t(`accounts.objectTypeLabels.${entry.type}`)}
            </option>
          ))}
        </Select>
      </label>
      <label className="flex flex-col text-xs text-muted">
        {t("accounts.tupleRelationLabel")}
        <Select
          value={chosen ?? ""}
          onChange={(e) => setRelation(e.target.value as Relation)}
          testId={`admin-accounts-tuple-relation-${id}`}
        >
          {relations.map((r) => (
            <option key={r} value={r}>{t(`accounts.relationLabels.${r}`)}</option>
          ))}
        </Select>
      </label>
      {needsObject && (
        <label className="flex flex-col text-xs text-muted">
          {t("accounts.tupleObjectLabel")}
          <SearchSelect
            search={search}
            options={found.options}
            total={found.total}
            value={String(objectId)}
            onChange={(value) => setObjectId(value ? Number(value) : "")}
            none="—"
            label={t("accounts.tupleObjectLabel")}
            size="inline"
            testId={`admin-accounts-tuple-object-${id}`}
          />
        </label>
      )}
      <Button
        size="sm"
        isDisabled={!ready || disabled || write.isPending}
        onPress={() => void submit()}
        data-testid={`admin-accounts-tuple-submit-${id}`}
      >
        {t("accounts.tupleButton")}
      </Button>
      {onCancel && (
        <Button size="sm" variant="ghost" onPress={onCancel} data-testid={`admin-accounts-tuple-cancel-${id}`}>
          {t("accounts.tupleCancel")}
        </Button>
      )}
      {error ? (
        <p className="w-full text-danger" data-testid={`admin-accounts-tuple-error-${id}`}>
          {errorText(error)}
        </p>
      ) : null}
    </div>
  );
}
