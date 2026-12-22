import { Button } from "@heroui/react";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { getGetEventAccessQueryKey, useListOfficials, useSetChatGroups } from "../../../api/generated/sbl";
import { ChatGroup } from "../../../api/generated/model/chatGroup";
import type { ChatGroupLink } from "../../../api/generated/model/chatGroupLink";
import { useAsync, useEventAccess, useInvalidate } from "../../../api/useApi";
import { Async } from "../../../components/Async";
import { Field, Message } from "../../../components/Form";
import { INPUT_CLASS, errorText } from "../../../lib/admin";

/** Story VA-16: the event's chat groups stay on WhatsApp; the event keeps their links,
 *  and the server answers each person only the groups they belong to (the access answer,
 *  `chat_groups`) — all three for the organizers, who keep them here. */
const GROUPS = Object.values(ChatGroup);

/** The links of my groups, on the event's overview — nothing while there are none. */
export function EventChatGroupLinks({ eventId }: { eventId: number }) {
  const { t } = useTranslation("space");
  const groups = useEventAccess(eventId).chat_groups ?? [];
  if (groups.length === 0) return null;
  return (
    <section className="flex flex-col gap-2 rounded-lg border border-separator p-4" data-testid="me-event-chat-groups">
      <h2 className="text-sm font-semibold text-foreground">{t("chatGroups.title")}</h2>
      <ul className="flex flex-col gap-1 text-sm">
        {groups.map((g) => (
          <li key={g.group}>
            <a
              href={g.url}
              target="_blank"
              rel="noopener noreferrer"
              className="font-medium text-link underline-offset-2 hover:underline"
              data-testid={`me-event-chat-group-${g.group}`}
            >
              {t(`chatGroups.${g.group}`)} →
            </a>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** *Set up › People*: the three links, then the officials' phone list to fill the groups. */
export function EventChatGroupsSetup({ eventId }: { eventId: number }) {
  const access = useEventAccess(eventId);
  return (
    <>
      {!access.loading && <ChatGroupsForm key={eventId} eventId={eventId} initial={access.chat_groups ?? []} />}
      <Officials eventId={eventId} />
    </>
  );
}

function ChatGroupsForm({ eventId, initial }: { eventId: number; initial: ChatGroupLink[] }) {
  const { t } = useTranslation("space");
  const invalidate = useInvalidate();
  const save = useSetChatGroups({ mutation: { onSuccess: () => invalidate(getGetEventAccessQueryKey(eventId)) } });
  const [links, setLinks] = useState<Record<string, string>>(() =>
    Object.fromEntries(GROUPS.map((g) => [g, initial.find((l) => l.group === g)?.url ?? ""])),
  );
  return (
    <form
      className="grid grid-cols-[minmax(0,1fr)] gap-3"
      data-testid="me-event-chat-groups-form"
      onSubmit={(e: FormEvent) => {
        e.preventDefault();
        save.mutate({ eventId, data: Object.fromEntries(GROUPS.map((g) => [g, links[g].trim() || null])) });
      }}
    >
      <h3 className="text-sm font-semibold text-foreground">{t("chatGroups.title")}</h3>
      <p className="text-sm text-muted">{t("chatGroups.hint")}</p>
      {GROUPS.map((g) => (
        <Field key={g} label={t(`chatGroups.${g}`)}>
          <input
            className={INPUT_CLASS}
            type="url"
            placeholder="https://chat.whatsapp.com/…"
            value={links[g]}
            onChange={(e) => setLinks({ ...links, [g]: e.target.value })}
            data-testid={`me-event-chat-groups-${g}`}
          />
        </Field>
      ))}
      <div>
        <Button type="submit" isDisabled={save.isPending} data-testid="me-event-chat-groups-save">
          {t("eventSections.save")}
        </Button>
      </div>
      <Message
        testId="me-event-chat-groups-message"
        error={save.isError ? errorText(save.error) : null}
        success={save.isSuccess ? t("eventSections.saved") : null}
      />
    </form>
  );
}

/** The event's own jury, race officers and helpers with the number each gave in their
 *  profile (Story S-10) — the organizers' alone. */
function Officials({ eventId }: { eventId: number }) {
  const { t } = useTranslation("space");
  const officials = useAsync(useListOfficials(eventId));
  return (
    <section className="flex flex-col gap-2" data-testid="me-event-officials">
      <h3 className="text-sm font-semibold text-foreground">{t("chatGroups.officials")}</h3>
      <p className="text-sm text-muted">{t("chatGroups.officialsHint")}</p>
      <Async state={officials} testId="me-event-officials">
        {(rows) =>
          rows.length === 0 ? (
            <p className="text-sm text-muted" data-testid="me-event-officials-empty">
              {t("chatGroups.officialsNone")}
            </p>
          ) : (
            <ul className="flex flex-col divide-y divide-separator text-sm">
              {rows.map((o) => (
                <li key={o.person_id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2" data-testid={`me-event-official-${o.person_id}`}>
                  <span className="min-w-0 flex-1 font-medium">{o.name}</span>
                  <span className="text-muted">{o.relations.map((r) => t(`relations.${r}`)).join(", ")}</span>
                  {o.phone ? (
                    <a href={`tel:${o.phone.replace(/[^+0-9]/g, "")}`} className="tabular-nums text-link" data-testid={`me-event-official-${o.person_id}-phone`}>
                      {o.phone}
                    </a>
                  ) : (
                    <span className="text-muted" data-testid={`me-event-official-${o.person_id}-no-phone`}>
                      {t("chatGroups.noPhone")}
                    </span>
                  )}
                </li>
              ))}
            </ul>
          )
        }
      </Async>
    </section>
  );
}
