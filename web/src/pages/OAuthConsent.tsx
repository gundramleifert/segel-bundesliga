import { Button, Card } from "@heroui/react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router-dom";

import { useDecideOauthRequest, useGetOauthRequest } from "../api/generated/sbl";
import type { OAuthRequestOut } from "../api/generated/model/oAuthRequestOut";
import { getToken, onTokenChange } from "../api/session";
import { errorText, useAsync } from "../api/useApi";
import { Async } from "../components/Async";
import { ErrorMessage, PageHeader } from "../components/Blocks";
import { TokenChoice, areasToSend, type TokenChoiceValue } from "../components/TokenChoice";
import { MCP_AREAS, inDays } from "../lib/mcp";
import { SignIn } from "./Account";

/** Story S-11: an AI app asks to act as me — the page OAuth's `/authorize` sends me to.
 *  Signed out, the site's own sign-in first (no second way in); then who asks, where the
 *  answer goes, and what it may: read or read and write, the areas (the one it asked for
 *  preselected), until when. *Allow* makes the grant — an access token of mine, listed
 *  under *Me › Access tokens* — and sends me back to the app; *Deny* sends me back empty. */
export function OAuthConsent() {
  const { t } = useTranslation("space");
  const [params] = useSearchParams();
  const request = params.get("request") ?? "";
  const [signedIn, setSignedIn] = useState(() => !!getToken());
  useEffect(() => onTokenChange(() => setSignedIn(!!getToken())), []);

  return (
    <>
      <PageHeader title={t("consent.title")} testId="oauth-consent-header" />
      {signedIn ? (
        <Ask request={request} />
      ) : (
        <Card data-testid="oauth-consent-signin">
          <Card.Header>
            <Card.Description>{t("consent.signInFirst")}</Card.Description>
          </Card.Header>
          <Card.Content>
            <SignIn />
          </Card.Content>
        </Card>
      )}
    </>
  );
}

function Ask({ request }: { request: string }) {
  const asked = useAsync(useGetOauthRequest({ request }, { query: { retry: false } }));
  return (
    <Async state={asked} testId="oauth-consent">
      {(data) => <Decide request={request} asked={data} />}
    </Async>
  );
}

function Decide({ request, asked }: { request: string; asked: OAuthRequestOut }) {
  const { t } = useTranslation("space");
  const [choice, setChoice] = useState<TokenChoiceValue>({
    scope: asked.scope,
    expires: inDays(30),
    areas: asked.areas ?? MCP_AREAS,
  });
  const decide = useDecideOauthRequest({ mutation: { onSuccess: (answer) => window.location.assign(answer.redirect) } });
  const answer = (allow: boolean) =>
    decide.mutate({
      data: { request, allow, scope: choice.scope, expires_on: choice.expires, areas: areasToSend(choice.areas) },
    });
  return (
    <Card data-testid="oauth-consent-ask">
      <Card.Header>
        <Card.Title data-testid="oauth-consent-client">{t("consent.asks", { client: asked.client_name })}</Card.Title>
        <Card.Description>
          {t("consent.actsAsYou")}{" "}
          <span data-testid="oauth-consent-redirect">{t("consent.sendsBackTo", { host: asked.redirect_host })}</span>
        </Card.Description>
      </Card.Header>
      <Card.Content className="grid grid-cols-[minmax(0,1fr)] items-end gap-3 sm:grid-cols-2">
        <TokenChoice value={choice} onChange={setChoice} testId="oauth-consent" />
        <p className="col-span-full text-xs text-muted">{t("consent.revokeLater")}</p>
        <div className="col-span-full flex flex-wrap gap-2">
          <Button
            onPress={() => answer(true)}
            isDisabled={decide.isPending || choice.areas.length === 0 || !choice.expires}
            data-testid="oauth-consent-allow"
          >
            {t("consent.allow")}
          </Button>
          <Button variant="ghost" onPress={() => answer(false)} isDisabled={decide.isPending} data-testid="oauth-consent-deny">
            {t("consent.deny")}
          </Button>
        </div>
        {decide.error && <ErrorMessage text={errorText(decide.error)} testId="oauth-consent-error" />}
      </Card.Content>
    </Card>
  );
}
