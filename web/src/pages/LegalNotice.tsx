import { Navigate } from "react-router-dom";

import { Loading } from "../components/Blocks";
import { PageLoading } from "../components/site/Frame";
import { useSite } from "../lib/useSite";

/** `/legal-notice` and `/privacy`, the addresses the site had — each leads to the page the
 *  site's settings name (Story A-16): a page of the site's at its own path, `/impressum` and
 *  `/datenschutz` on the association's, written and kept as every page is. The texts are
 *  no longer in the code. */
function ToLegalPage({ which }: { which: "legal_notice" | "privacy" }) {
  const site = useSite();
  if (!site) return <PageLoading><Loading testId="legal-loading" /></PageLoading>;
  return <Navigate to={site[which]?.path ?? "/"} replace />;
}

export const LegalNotice = () => <ToLegalPage which="legal_notice" />;
export const Privacy = () => <ToLegalPage which="privacy" />;
