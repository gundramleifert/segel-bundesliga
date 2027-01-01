import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { href } from "../../lib/site";
import { TextCard, tone } from "./Cards";
import { DepthPage } from "./Frame";

/** An address the site does not know (Story B-27, REVIEW_2027-01 F.10, L.6): said so, in the
 *  site's frame, never a silent jump to the home page. `noindex`, so a search engine does
 *  not keep it; React hoists the tag into the head. */
export function NotFound() {
  const { t } = useTranslation("site");
  return (
    <DepthPage league={null} title={t("notFound.title")} subnav={false}>
      <meta name="robots" content="noindex" />
      <TextCard testId="site-not-found">
        <Link to={href.home()} className={`font-medium ${tone.link}`} data-testid="site-not-found-home">
          {t("notFound.home")}
        </Link>
      </TextCard>
    </DepthPage>
  );
}
