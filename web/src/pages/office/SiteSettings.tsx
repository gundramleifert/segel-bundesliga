import { Button } from "@heroui/react";
import { useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import {
  getGetSiteQueryKey,
  useAdminListPages,
  useGetSite,
  useListAllClubs,
  useUpdateSite,
} from "../../api/generated/sbl";
import type { Site, SitePageAdmin, SiteUpdate } from "../../api/types";
import { WHOLE_LIST, errorText, useAsync, useAsyncRows, useInvalidate } from "../../api/useApi";
import { ErrorMessage, Loading } from "../../components/Blocks";
import { Field, Message, Section } from "../../components/Form";
import { MediaPicker } from "../../components/MediaPicker";
import { Select } from "../../components/Select";
import { INPUT_CLASS } from "../../lib/admin";

/** The form's state: every text a string, an empty one sent as "none". */
type Draft = Record<"name" | "short_name" | "logo_url" | "accent" | "contact_email" | "press_email" | "address", string> & {
  legal_notice_page_id: number | null;
  privacy_page_id: number | null;
  club_id: number | null;
};

/** The settings as the form holds them. `GET /api/site` names the legal pages by their
 *  path; the form chooses among the pages, by id. */
function draftOf(site: Site, pages: SitePageAdmin[]): Draft {
  const idOf = (slug?: string) => pages.find((p) => p.slug === slug)?.id ?? null;
  return {
    name: site.name,
    short_name: site.short_name,
    logo_url: site.logo_url ?? "",
    accent: site.accent ?? "",
    contact_email: site.contact_email ?? "",
    press_email: site.press_email ?? "",
    address: site.address ?? "",
    legal_notice_page_id: idOf(site.legal_notice?.slug),
    privacy_page_id: idOf(site.privacy?.slug),
    club_id: site.club?.id ?? null,
  };
}

/** Story A-16: the league office's *Site* — what the site is, for its admin: its name and
 *  short name, its logo, accent, contact, press and postal address, which of its published
 *  pages is the legal notice and which the privacy policy, and the club whose site it is
 *  (then `/` is the club's home, Story B-24). The whole row is saved at once. */
export function SiteSettingsAdmin() {
  const { t } = useTranslation("admin");
  const site = useAsync(useGetSite());
  const pages = useAsync(useAdminListPages());
  const loading = site.loading || pages.loading;
  const error = site.error ?? pages.error;
  return (
    <Section title={t("siteSettings.title")} testId="site-settings">
      {loading && <Loading testId="site-settings-loading" />}
      {error && <ErrorMessage text={error} testId="site-settings-error" />}
      {site.data && pages.data && <SettingsForm site={site.data} pages={pages.data} />}
    </Section>
  );
}

function SettingsForm({ site, pages }: { site: Site; pages: SitePageAdmin[] }) {
  const { t } = useTranslation("admin");
  // The clubs to choose from, narrowed on the server by a search (`app/filters.py`) — the
  // association's database has more than one list holds; the chosen one always stays.
  const [clubQuery, setClubQuery] = useState("");
  const found = useAsyncRows(useListAllClubs({ limit: WHOLE_LIST, q: clubQuery || undefined, sort: "name" }));
  const queryClient = useQueryClient();
  const invalidate = useInvalidate();
  const [draft, setDraft] = useState<Draft>(() => draftOf(site, pages));
  const [saved, setSaved] = useState(false);
  const [picking, setPicking] = useState(false);
  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => {
    setSaved(false);
    setDraft((d) => ({ ...d, [key]: value }));
  };
  const save = useUpdateSite({
    mutation: {
      onSuccess: (answer) => {
        // The answer is the site as it now is: the frame, the footer and the tab read it.
        queryClient.setQueryData(getGetSiteQueryKey(), answer);
        invalidate("/api/site");
        setDraft(draftOf(answer, pages));
        setSaved(true);
      },
    },
  });
  // Only a published page can be named (`site-legal-page-draft`); a draft is offered all
  // the same, so the refusal says why.
  const pageOptions = pages.map((p) => (
    <option key={p.id} value={p.id}>
      {p.title}
      {p.published ? "" : ` (${t("manage.draftBadge")})`}
    </option>
  ));
  const text = (key: keyof Draft, label: string, testId: string, props: Record<string, unknown> = {}) => (
    <Field label={label}>
      <input
        className={INPUT_CLASS}
        value={draft[key] as string}
        onChange={(e) => set(key, e.target.value as never)}
        data-testid={testId}
        {...props}
      />
    </Field>
  );

  return (
    <form
      className="grid grid-cols-[minmax(0,1fr)] gap-4"
      data-testid="site-settings-form"
      onSubmit={(e: FormEvent) => {
        e.preventDefault();
        const data: SiteUpdate = { ...draft };
        save.mutate({ data });
      }}
    >
      <p className="text-sm text-muted">{t("siteSettings.hint")}</p>
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 sm:grid-cols-2">
        {text("name", t("siteSettings.nameLabel"), "site-settings-name-input", { required: true, maxLength: 200 })}
        {text("short_name", t("siteSettings.shortNameLabel"), "site-settings-short-name-input", { required: true, maxLength: 80 })}
      </div>

      <div className="grid grid-cols-[minmax(0,1fr)] gap-3 text-sm sm:grid-cols-[12rem_minmax(0,1fr)]">
        <div className="grid h-24 place-items-center rounded-md border border-dashed border-border bg-surface p-2" data-testid="site-settings-logo-preview">
          {draft.logo_url ? <img src={draft.logo_url} alt={draft.short_name} className="max-h-full max-w-full object-contain" /> : null}
        </div>
        <div className="grid content-start gap-2">
          <Field label={t("siteSettings.logoLabel")} hint={t("siteSettings.logoHint")}>
            <input
              className={INPUT_CLASS}
              value={draft.logo_url}
              onChange={(e) => set("logo_url", e.target.value)}
              maxLength={500}
              data-testid="site-settings-logo-input"
            />
          </Field>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="outline" onPress={() => setPicking((open) => !open)} data-testid="site-settings-logo-library-button">
              {t("siteSettings.logoFromLibrary")}
            </Button>
          </div>
          {picking && (
            <MediaPicker
              onPick={(item) => {
                set("logo_url", item.url);
                setPicking(false);
              }}
              onClose={() => setPicking(false)}
              testId="site-settings-logo-picker"
            />
          )}
        </div>
      </div>

      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 sm:grid-cols-3">
        {text("accent", t("siteSettings.accentLabel"), "site-settings-accent-input", { placeholder: "#1d4ed8", pattern: "#[0-9a-fA-F]{6}" })}
        {text("contact_email", t("siteSettings.contactLabel"), "site-settings-contact-email-input", { type: "email" })}
        {text("press_email", t("siteSettings.pressLabel"), "site-settings-press-email-input", { type: "email" })}
      </div>
      <Field label={t("siteSettings.addressLabel")} hint={t("siteSettings.addressHint")}>
        <textarea
          className={INPUT_CLASS}
          rows={4}
          maxLength={500}
          value={draft.address}
          onChange={(e) => set("address", e.target.value)}
          data-testid="site-settings-address-input"
        />
      </Field>

      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 sm:grid-cols-3">
        <Field label={t("siteSettings.legalNoticeLabel")}>
          <Select
            value={draft.legal_notice_page_id == null ? "" : String(draft.legal_notice_page_id)}
            onChange={(e) => set("legal_notice_page_id", e.target.value ? Number(e.target.value) : null)}
            testId="site-settings-legal-notice-select"
          >
            <option value="">{t("siteSettings.none")}</option>
            {pageOptions}
          </Select>
        </Field>
        <Field label={t("siteSettings.privacyLabel")}>
          <Select
            value={draft.privacy_page_id == null ? "" : String(draft.privacy_page_id)}
            onChange={(e) => set("privacy_page_id", e.target.value ? Number(e.target.value) : null)}
            testId="site-settings-privacy-select"
          >
            <option value="">{t("siteSettings.none")}</option>
            {pageOptions}
          </Select>
        </Field>
        <Field label={t("siteSettings.clubLabel")} hint={t("siteSettings.clubHint")}>
          <Select
            value={draft.club_id == null ? "" : String(draft.club_id)}
            onChange={(e) => set("club_id", e.target.value ? Number(e.target.value) : null)}
            testId="site-settings-club-select"
          >
            <option value="">{t("siteSettings.noClub")}</option>
            {[
              ...(site.club && !(found.data ?? []).some((c) => c.id === site.club?.id) ? [site.club] : []),
              ...(found.data ?? []),
            ].map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </Select>
        </Field>
      </div>
      <Field label={t("siteSettings.clubSearchLabel")}>
        <input
          className={INPUT_CLASS}
          type="search"
          value={clubQuery}
          onChange={(e) => setClubQuery(e.target.value)}
          data-testid="site-settings-club-search"
        />
      </Field>

      <Message
        success={saved ? t("siteSettings.saved") : null}
        error={save.error ? errorText(save.error) : null}
        testId="site-settings-save"
      />
      <div>
        <Button type="submit" isDisabled={save.isPending} data-testid="site-settings-save-button">
          {t("siteSettings.saveButton")}
        </Button>
      </div>
    </form>
  );
}
