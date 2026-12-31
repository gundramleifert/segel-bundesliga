import { Button } from "@heroui/react";
import { Suspense, lazy, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router-dom";

import { useQueryClient } from "@tanstack/react-query";

import {
  getAdminListPagesQueryKey,
  useAdminListPages,
  useCreatePage,
  useDeletePage,
  useUpdatePage,
} from "../../api/generated/sbl";
import type { SitePageAdmin } from "../../api/types";
import { errorText, useAsync, useInvalidate } from "../../api/useApi";
import { ErrorMessage, Loading } from "../../components/Blocks";
import { ConfirmButton } from "../../components/ConfirmButton";
import { Field, Message } from "../../components/Form";
import { MediaPicker } from "../../components/MediaPicker";
import { Select } from "../../components/Select";
import { INPUT_CLASS } from "../../lib/admin";
import { href } from "../../lib/site";
import { useLeaveGuard } from "../../lib/useLeaveGuard";
import { NewEntryPage } from "../AdminNewPage";
import { SITE_PAGE_PATHS, pageTree } from "../../lib/sitePages";

// TipTap and ProseMirror are only needed here — not by a single reader of the site.
const RichTextEditor = lazy(() => import("../../components/RichTextEditor"));

/** The form's state: every text a string, an empty one sent as "none". */
type Draft = {
  title: string;
  slug: string;
  preview: string;
  body: string;
  parent_id: number | null;
  media_id: number | null;
  picture: string | null;
  published: boolean;
  shows_feeds: boolean;
};

const draftOf = (page?: SitePageAdmin): Draft => ({
  title: page?.title ?? "",
  slug: page?.slug ?? "",
  preview: page?.preview ?? "",
  body: page?.body ?? "",
  parent_id: page?.parent_id ?? null,
  media_id: page?.media_id ?? null,
  picture: page?.picture?.url ?? null,
  published: page?.published ?? false,
  shows_feeds: page?.shows_feeds ?? false,
});

/** `/office/pages/new` and `/office/pages/:id` — Story R-4: one page to write a page of
 *  the site's and to correct it. A new page is a draft until published, and comes last
 *  among its siblings; after the first save the page is its own address here. The
 *  server's refusals — a path the app uses, another page's path, the legal pages — are
 *  worded by their codes (`errors` namespace). */
export function SitePageEditPage() {
  const { t } = useTranslation("admin");
  const { id } = useParams();
  const pageId = id ? Number(id) : null;
  const pages = useAsync(useAdminListPages());
  const page = pages.data?.find((p) => p.id === pageId);
  const title = pageId === null ? t("sitePages.newButton") : (page?.title ?? t("sitePages.title"));
  return (
    <NewEntryPage title={title} area="pages" testId="site-page-editor-page">
      {pages.loading && <Loading testId="site-page-loading" />}
      {pages.error && <ErrorMessage text={pages.error} testId="site-page-error" />}
      {pages.data && pageId !== null && !page && <ErrorMessage text={t("sitePages.notFound")} testId="site-page-not-found" />}
      {pages.data && (pageId === null || page) && <PageForm key={page?.id ?? "new"} page={page} pages={pages.data} />}
    </NewEntryPage>
  );
}

function PageForm({ page, pages }: { page?: SitePageAdmin; pages: SitePageAdmin[] }) {
  const { t } = useTranslation("admin");
  const navigate = useNavigate();
  const invalidate = useInvalidate();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<Draft>(() => draftOf(page));
  const [saved, setSaved] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [picking, setPicking] = useState(false);
  useLeaveGuard(dirty, t("sitePages.leaveUnsaved"));
  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => {
    setSaved(false);
    setDirty(true);
    setDraft((d) => ({ ...d, [key]: value }));
  };

  const create = useCreatePage({
    mutation: {
      onSuccess: (created) => {
        // In the list at once, so its own address finds it before the list is asked again.
        queryClient.setQueryData<SitePageAdmin[]>(getAdminListPagesQueryKey(), (old) => [...(old ?? []), created]);
        invalidate(...SITE_PAGE_PATHS);
        setDirty(false);
        navigate(`/office/pages/${created.id}`, { replace: true });
      },
    },
  });
  const update = useUpdatePage({
    mutation: {
      onSuccess: (updated) => {
        invalidate(...SITE_PAGE_PATHS);
        // What the server now holds — its path, published or not — never what was asked.
        setDraft(draftOf(updated));
        setDirty(false);
        setSaved(true);
      },
    },
  });
  const pending = create.isPending || update.isPending;
  const failure = create.error ?? update.error;

  // A page cannot go under itself or one of its own pages: those are not offered.
  const tree = pageTree(pages);
  const below = new Set<number>();
  if (page) {
    below.add(page.id);
    for (const node of tree) if (node.page.parent_id != null && below.has(node.page.parent_id)) below.add(node.page.id);
  }
  /** Last among the siblings under `parent`. */
  const lastUnder = (parent: number | null) =>
    Math.max(0, ...pages.filter((p) => (p.parent_id ?? null) === parent && p.id !== page?.id).map((p) => p.position ?? 0)) + 1;

  const save = (published = draft.published) => {
    const fields = {
      title: draft.title,
      preview: draft.preview || null,
      body: draft.body,
      parent_id: draft.parent_id,
      media_id: draft.media_id,
      published,
      shows_feeds: draft.shows_feeds,
    };
    if (page) {
      update.mutate({
        pageId: page.id,
        data: {
          ...fields,
          ...(draft.slug.trim() ? { slug: draft.slug.trim() } : {}),
          // Moved under another parent, it comes last there.
          ...(draft.parent_id !== (page.parent_id ?? null) ? { position: lastUnder(draft.parent_id) } : {}),
        },
      });
    } else {
      create.mutate({ data: { ...fields, slug: draft.slug.trim() || null, position: lastUnder(draft.parent_id) } });
    }
  };

  return (
    <form
      className="grid grid-cols-[minmax(0,1fr)] gap-4"
      data-testid="site-page-form"
      onSubmit={(e: FormEvent) => {
        e.preventDefault();
        save();
      }}
    >
      <Field label={t("sitePages.titleLabel")}>
        <input
          className={`${INPUT_CLASS} text-lg font-semibold`}
          value={draft.title}
          onChange={(e) => set("title", e.target.value)}
          required
          maxLength={200}
          data-testid="site-page-title-input"
        />
      </Field>
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 sm:grid-cols-2">
        <Field label={t("sitePages.slugLabel")} hint={page ? t("sitePages.slugChangeHint") : t("sitePages.slugHint")}>
          <div className="flex items-center gap-1">
            <span className="text-muted" aria-hidden>/</span>
            <input
              className={INPUT_CLASS}
              value={draft.slug}
              onChange={(e) => set("slug", e.target.value)}
              maxLength={120}
              data-testid="site-page-slug-input"
            />
          </div>
        </Field>
        <Field label={t("sitePages.parentLabel")} hint={t("sitePages.parentHint")}>
          <Select
            value={draft.parent_id == null ? "" : String(draft.parent_id)}
            onChange={(e) => set("parent_id", e.target.value ? Number(e.target.value) : null)}
            testId="site-page-parent-select"
          >
            <option value="">{t("sitePages.parentNone")}</option>
            {tree
              .filter((node) => !below.has(node.page.id))
              .map((node) => (
                <option key={node.page.id} value={node.page.id}>
                  {"— ".repeat(node.depth)}
                  {node.page.title}
                </option>
              ))}
          </Select>
        </Field>
      </div>
      <Field label={t("sitePages.previewLabel")} hint={t("sitePages.previewHint")}>
        <textarea
          className={INPUT_CLASS}
          rows={2}
          maxLength={600}
          value={draft.preview}
          onChange={(e) => set("preview", e.target.value)}
          data-testid="site-page-preview-input"
        />
      </Field>
      <div className="text-sm">
        <p className="mb-1 font-medium text-foreground">{t("sitePages.bodyLabel")}</p>
        <Suspense fallback={<Loading testId="site-page-editor-loading" />}>
          <RichTextEditor value={draft.body} onChange={(html) => set("body", html)} testId="site-page-editor" />
        </Suspense>
      </div>

      {/* Which page lists the news gathered from other sites is editorial's choice (R-5). */}
      <label className="flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          className="mt-1"
          checked={draft.shows_feeds}
          onChange={(e) => set("shows_feeds", e.target.checked)}
          data-testid="site-page-shows-feeds-input"
        />
        <span>
          <span className="font-medium text-foreground">{t("sitePages.showsFeedsLabel")}</span>
          <span className="block text-muted">{t("sitePages.showsFeedsHint")}</span>
        </span>
      </label>

      {/* The page's picture, from the library: the chapter's and the page's backdrop. */}
      <div className="grid grid-cols-[minmax(0,1fr)] gap-3 text-sm sm:grid-cols-[12rem_minmax(0,1fr)]">
        {draft.picture ? (
          <img src={draft.picture} alt="" className="aspect-[3/2] w-full rounded-md object-cover" data-testid="site-page-picture-preview" />
        ) : (
          <div className="aspect-[3/2] w-full rounded-md border border-dashed border-border bg-surface-secondary" data-testid="site-page-picture-preview" />
        )}
        <div className="grid content-start gap-3">
          <p className="font-medium text-foreground">
            {t("sitePages.pictureLabel")}
            {!draft.picture && <span className="ml-2 font-normal text-muted">{t("sitePages.pictureNone")}</span>}
          </p>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="outline" onPress={() => setPicking((open) => !open)} data-testid="site-page-picture-button">
              {t("sitePages.pictureFromLibrary")}
            </Button>
            {draft.picture && (
              <Button
                size="sm"
                variant="ghost"
                onPress={() => {
                  set("media_id", null);
                  set("picture", null);
                }}
                data-testid="site-page-picture-remove"
              >
                {t("sitePages.pictureRemove")}
              </Button>
            )}
          </div>
          {picking && (
            <MediaPicker
              onPick={(item) => {
                set("media_id", item.id);
                set("picture", item.url);
                setPicking(false);
              }}
              onClose={() => setPicking(false)}
              testId="site-page-picture-picker"
            />
          )}
        </div>
      </div>

      <Message success={saved ? t("sitePages.saved") : null} error={failure ? errorText(failure) : null} testId="site-page-save" />

      <div className="flex flex-wrap items-center gap-3">
        {/* As a post's: on a draft, Publish is the one primary button; on a published
            page, Save is, and withdrawing is the quiet one. */}
        <Button type="submit" variant={draft.published ? "primary" : "outline"} isDisabled={pending} data-testid="site-page-save-button">
          {draft.published ? t("sitePages.saveButton") : t("sitePages.saveDraftButton")}
        </Button>
        <Button
          variant={draft.published ? "ghost" : "primary"}
          isDisabled={pending || !draft.title.trim()}
          onPress={() => save(!draft.published)}
          data-testid={draft.published ? "site-page-unpublish-button" : "site-page-publish-button"}
        >
          {draft.published ? t("sitePages.unpublishButton") : t("sitePages.publishButton")}
        </Button>
        {page?.published && (
          <Link to={href.page(page.slug)} className="text-sm font-medium text-link hover:underline" data-testid="site-page-view-link">
            {t("sitePages.viewLink")}
          </Link>
        )}
        <span className="flex-1" />
        <Link to="/office/pages" className="text-sm text-muted hover:underline" data-testid="site-page-back-link">
          {t("page.backButton")}
        </Link>
        {page && <DeleteButton pageId={page.id} />}
      </div>
    </form>
  );
}

function DeleteButton({ pageId }: { pageId: number }) {
  const { t } = useTranslation("admin");
  const navigate = useNavigate();
  const invalidate = useInvalidate();
  const remove = useDeletePage({
    mutation: {
      onSuccess: () => {
        invalidate(...SITE_PAGE_PATHS);
        navigate("/office/pages");
      },
    },
  });
  return (
    <span className="grid gap-2">
      <ConfirmButton
        label={t("sitePages.deleteButton")}
        confirmLabel={t("sitePages.deleteConfirm")}
        cancelLabel={t("sitePages.deleteCancel")}
        busy={remove.isPending}
        onConfirm={() => remove.mutate({ pageId })}
        testId="site-page-delete"
      />
      {remove.error && <ErrorMessage text={errorText(remove.error)} testId="site-page-delete-error" />}
    </span>
  );
}
