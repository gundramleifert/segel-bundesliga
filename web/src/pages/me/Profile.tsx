import { Button, Card } from "@heroui/react";
import {
  useEffect,
  useState,
  type ChangeEvent,
  type FormEvent,
} from "react";
import { useNavigate } from "react-router-dom";
import { CardGrid } from "../../components/Layouts";
import { useTranslation } from "react-i18next";
import {
  deleteMyAccount,
  deleteMyPhoto,
  getGetPersonPhotoUrl,
  getMyPerson,
  removeMyPassword,
  setMyPassword,
  updateMyPerson,
  uploadMyPhoto,
} from "../../api/generated/sbl";
import { ApiError } from "../../api/http";
import type { Account as AccountData, PersonMe } from "../../api/types";
import { getToken, setToken } from "../../api/session";
import { ErrorMessage, Loading } from "../../components/Blocks";
import { ConfirmButton } from "../../components/ConfirmButton";
import { INPUT_CLASS, errorText } from "../../lib/admin";
import { sizedEdge } from "../../lib/pictures";

/** Who is signed in, and the way out — the head of `/me/profile`. */
export function AccountInfo({ account }: { account: AccountData }) {
  const { t } = useTranslation("account");
  const navigate = useNavigate();
  return (
    <Card data-testid="account-info-card">
      <Card.Header>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <Card.Title>{account.display_name}</Card.Title>
            <Card.Description>{account.email}</Card.Description>
          </div>
          <Button
            variant="outline"
            onPress={() => {
              setToken(null);
              navigate("/account");
            }}
            data-testid="account-signout-button"
          >
            {t("signOut")}
          </Button>
        </div>
      </Card.Header>
      <Card.Content>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
          <dt className="text-muted">{t("labels.status")}</dt>
          <dd>{account.is_active ? t("labels.active") : t("labels.disabled")}</dd>
        </dl>
      </Card.Content>
    </Card>
  );
}

/** Story Z-9: the ways into this account — Google, Microsoft, code, password — and the
 *  password itself: set a first one, change it (the current one is required), or remove
 *  it. Removing is never refused, because the one-time code is always a way in; it is
 *  also the reset, so there is no "forgot password" flow here. */
export function SignInMethods({ account, onChanged }: { account: AccountData; onChanged: () => void }) {
  const { t } = useTranslation("account");
  const providerNames = [...new Set(account.identities.map((i) => i.provider))];
  const hasPassword = providerNames.includes("password");
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function run(action: () => Promise<void>, done: string) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await action();
      setCurrent("");
      setNext("");
      setNotice(done);
      onChanged();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  function save(e: FormEvent) {
    e.preventDefault();
    void run(
      () => setMyPassword({ current_password: hasPassword ? current : null, new_password: next }),
      hasPassword ? t("password.changed") : t("password.set"),
    );
  }

  return (
    <Card data-testid="account-signin-methods-card">
      <Card.Header>
        <Card.Title>{t("labels.signInMethods")}</Card.Title>
        <Card.Description>{t("password.description")}</Card.Description>
      </Card.Header>
      <Card.Content>
        <div className="space-y-4">
          <ul className="flex flex-wrap gap-2 text-sm" data-testid="account-signin-methods">
            {providerNames.length ? (
              providerNames.map((name) => (
                <li
                  key={name}
                  data-testid={`account-signin-method-${name}`}
                  className="rounded-full bg-surface-tertiary px-2.5 py-0.5 text-foreground"
                >
                  {t(`password.providers.${name}`, { defaultValue: name })}
                </li>
              ))
            ) : (
              <li className="text-muted">—</li>
            )}
          </ul>

          <form onSubmit={save} data-testid="account-password-form" className="space-y-3">
            {hasPassword && (
              <div>
                <label htmlFor="password-current" className="mb-1 block text-sm font-medium text-foreground">
                  {t("password.currentLabel")}
                </label>
                <input
                  id="password-current"
                  type="password"
                  required
                  autoComplete="current-password"
                  value={current}
                  onChange={(e) => setCurrent(e.target.value)}
                  className={INPUT_CLASS}
                  data-testid="account-password-current-input"
                />
              </div>
            )}
            <div>
              <label htmlFor="password-new" className="mb-1 block text-sm font-medium text-foreground">
                {hasPassword ? t("password.newLabel") : t("password.firstLabel")}
              </label>
              <input
                id="password-new"
                type="password"
                required
                minLength={12}
                maxLength={128}
                autoComplete="new-password"
                value={next}
                onChange={(e) => setNext(e.target.value)}
                className={INPUT_CLASS}
                data-testid="account-password-new-input"
              />
              <p className="mt-1 text-sm text-muted">{t("password.rule")}</p>
            </div>
            {error && <ErrorMessage text={error} testId="account-password-error" />}
            {notice && (
              <p data-testid="account-password-message" className="text-sm text-success-soft-foreground">
                {notice}
              </p>
            )}
            <div className="flex flex-wrap items-center gap-3">
              <Button type="submit" isDisabled={busy || !next} data-testid="account-password-save-button">
                {hasPassword ? t("password.change") : t("password.setButton")}
              </Button>
              {hasPassword && (
                <Button
                  variant="outline"
                  isDisabled={busy}
                  onPress={() => void run(() => removeMyPassword(), t("password.removed"))}
                  data-testid="account-password-remove-button"
                >
                  {t("password.remove")}
                </Button>
              )}
            </div>
          </form>
        </div>
      </Card.Content>
    </Card>
  );
}

/** Story S-2: a sailor's self-service profile — own name, birthdate, and photo.
 *
 * Not every account has a linked `Sailor` row (an admin-only test account, for
 * instance) — that's not an error, just nothing to edit here, so the 404 the backend
 * sends for it (`no-linked-person-record`) gets its own quiet message instead of the
 * generic error banner.
 */
export function SailorProfile() {
  const { t } = useTranslation("account");
  const [sailor, setSailor] = useState<PersonMe | null>(null);
  const [noRecord, setNoRecord] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [birthDate, setBirthDate] = useState("");
  const [phone, setPhone] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [photoUrl, setPhotoUrl] = useState<string | null>(null);
  const [photoBusy, setPhotoBusy] = useState(false);
  const [visibilityBusy, setVisibilityBusy] = useState(false);
  const profilePublic = sailor?.profile_public ?? true;

  useEffect(() => {
    let active = true;
    setLoading(true);
    getMyPerson()
      .then((data) => {
        if (!active) return;
        setSailor(data);
        setFirstName(data.first_name);
        setLastName(data.last_name);
        setBirthDate(data.birth_date ?? "");
        setPhone(data.phone ?? "");
        setNoRecord(false);
        setLoadError(null);
      })
      .catch((err) => {
        if (!active) return;
        if (err instanceof ApiError && err.code === "no-linked-person-record") {
          setNoRecord(true);
        } else {
          setLoadError(errorText(err));
        }
      })
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, []);

  // The photo itself needs the bearer token — a plain `<img src>` never sends it, and a
  // minor's photo is only ever served to a signed-in, connected account (see
  // `app/routers/sailors.py::connected_to_person`). Fetching it here and turning it
  // into an object URL works for that case exactly as it does for a public, adult photo.
  useEffect(() => {
    if (!sailor?.has_photo) {
      setPhotoUrl(null);
      return;
    }
    let active = true;
    let localUrl: string | null = null;
    const token = getToken();
    // Drawn at 80 px: asked for as WebP in that size, for this screen's density (B-23).
    fetch(getGetPersonPhotoUrl(sailor.id, { w: sizedEdge(80 * (window.devicePixelRatio || 1)) }), {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
      .then((response) => (response.ok ? response.blob() : Promise.reject(response)))
      .then((blob) => {
        if (!active) return;
        localUrl = URL.createObjectURL(blob);
        setPhotoUrl(localUrl);
      })
      .catch(() => active && setPhotoUrl(null));
    return () => {
      active = false;
      if (localUrl) URL.revokeObjectURL(localUrl);
    };
  }, [sailor?.id, sailor?.has_photo]);

  async function save(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const updated = await updateMyPerson({
        first_name: firstName.trim(),
        last_name: lastName.trim(),
        birth_date: birthDate || null,
        phone: phone.trim() || null,
      });
      setSailor(updated);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  }

  async function uploadPhoto(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setPhotoBusy(true);
    setError(null);
    try {
      setSailor(await uploadMyPhoto({ file }));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setPhotoBusy(false);
    }
  }

  // Story S-4: the one setting only the sailor makes. It saves on its own, like a switch
  // does, rather than waiting for the name form's Save.
  async function setProfilePublic(profilePublic: boolean) {
    setVisibilityBusy(true);
    setError(null);
    try {
      setSailor(await updateMyPerson({ profile_public: profilePublic }));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setVisibilityBusy(false);
    }
  }

  async function removePhoto() {
    setPhotoBusy(true);
    setError(null);
    try {
      await deleteMyPhoto();
      setSailor((prev) => (prev ? { ...prev, has_photo: false } : prev));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setPhotoBusy(false);
    }
  }

  return (
    <Card data-testid="account-profile-card">
      <Card.Header>
        <Card.Title>{t("profile.title")}</Card.Title>
        <Card.Description>{t("profile.description")}</Card.Description>
      </Card.Header>
      <Card.Content>
        {loading ? (
          <Loading testId="account-profile-loading" />
        ) : loadError ? (
          <ErrorMessage text={loadError} testId="account-profile-load-error" />
        ) : noRecord ? (
          <p className="text-sm text-muted">{t("profile.noSailorRecord")}</p>
        ) : sailor ? (
          <div className="space-y-5">
            <div className="flex flex-wrap items-center gap-4">
              {photoUrl ? (
                <img
                  src={photoUrl}
                  alt={t("profile.photoAlt")}
                  data-testid="account-profile-photo"
                  className="h-20 w-20 rounded-full object-cover ring-1 ring-border"
                />
              ) : (
                <div
                  aria-hidden
                  data-testid="account-profile-photo-placeholder"
                  className="flex h-20 w-20 items-center justify-center rounded-full bg-surface-tertiary text-lg font-semibold text-faint ring-1 ring-border"
                >
                  {`${sailor.first_name.charAt(0)}${sailor.last_name.charAt(0)}`.toUpperCase()}
                </div>
              )}
              <div className="flex flex-wrap gap-2">
                <label
                  data-testid="account-profile-photo-upload-label"
                  className={
                    "inline-flex cursor-pointer items-center justify-center rounded-md " +
                    "border border-border px-3 py-2 text-sm font-medium hover:bg-surface-secondary " +
                    (photoBusy ? "pointer-events-none opacity-60" : "")
                  }
                >
                  {photoBusy
                    ? t("profile.photoUploading")
                    : sailor.has_photo
                      ? t("profile.replacePhoto")
                      : t("profile.uploadPhoto")}
                  <input
                    type="file"
                    accept="image/*"
                    className="hidden"
                    disabled={photoBusy}
                    onChange={uploadPhoto}
                    data-testid="account-profile-photo-upload-input"
                  />
                </label>
                {sailor.has_photo && (
                  <Button
                    variant="outline"
                    isDisabled={photoBusy}
                    onPress={removePhoto}
                    data-testid="account-profile-photo-remove-button"
                  >
                    {t("profile.removePhoto")}
                  </Button>
                )}
              </div>
            </div>

            <label className="flex items-start gap-2 text-sm">
              <input
                type="checkbox"
                checked={profilePublic}
                disabled={visibilityBusy}
                onChange={(e) => setProfilePublic(e.target.checked)}
                className="mt-0.5"
                data-testid="account-profile-public-toggle"
              />
              <span>
                <span className="font-medium text-foreground">{t("profile.publicLabel")}</span>
                <span className="block text-muted" data-testid="account-profile-public-hint">
                  {profilePublic ? t("profile.publicOn") : t("profile.publicOff")}
                </span>
              </span>
            </label>

            <form onSubmit={save} data-testid="account-profile-form" className="space-y-3">
              <CardGrid gap={3} as="div">
                <div>
                  <label
                    htmlFor="profile-first-name"
                    className="mb-1 block text-sm font-medium text-foreground"
                  >
                    {t("profile.firstNameLabel")}
                  </label>
                  <input
                    id="profile-first-name"
                    type="text"
                    required
                    value={firstName}
                    onChange={(e) => setFirstName(e.target.value)}
                    className={INPUT_CLASS}
                    data-testid="account-profile-first-name-input"
                  />
                </div>
                <div>
                  <label
                    htmlFor="profile-last-name"
                    className="mb-1 block text-sm font-medium text-foreground"
                  >
                    {t("profile.lastNameLabel")}
                  </label>
                  <input
                    id="profile-last-name"
                    type="text"
                    required
                    value={lastName}
                    onChange={(e) => setLastName(e.target.value)}
                    className={INPUT_CLASS}
                    data-testid="account-profile-last-name-input"
                  />
                </div>
              </CardGrid>
              <div>
                <label
                  htmlFor="profile-birth-date"
                  className="mb-1 block text-sm font-medium text-foreground"
                >
                  {t("profile.birthDateLabel")}
                </label>
                <input
                  id="profile-birth-date"
                  type="date"
                  value={birthDate}
                  max={new Date().toISOString().slice(0, 10)}
                  onChange={(e) => setBirthDate(e.target.value)}
                  className={INPUT_CLASS}
                  data-testid="account-profile-birth-date-input"
                />
              </div>
              {/* Story S-10: optional, mine alone, seen only by the organizers of the
                  events I work at as jury, race officer or helper. */}
              <div>
                <label htmlFor="profile-phone" className="mb-1 block text-sm font-medium text-foreground">
                  {t("profile.phoneLabel")}
                </label>
                <input
                  id="profile-phone"
                  type="tel"
                  autoComplete="tel"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  className={INPUT_CLASS}
                  data-testid="account-profile-phone-input"
                />
                <p className="mt-1 text-xs text-muted" data-testid="account-profile-phone-hint">
                  {t("profile.phoneHint")}
                </p>
              </div>
              {error && <ErrorMessage text={error} testId="account-profile-error" />}
              <Button type="submit" isDisabled={saving} data-testid="account-profile-save-button">
                {saving ? t("profile.saving") : t("profile.save")}
              </Button>
            </form>
          </div>
        ) : null}
      </Card.Content>
    </Card>
  );
}

/** Story Z-7: delete the signed-in account outright — a testing-phase convenience, not
 *  the permanent behavior (see the endpoint's docstring and docs/userstories.md). */
export function DeleteAccount() {
  const { t } = useTranslation("account");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function deleteAccount() {
    setBusy(true);
    setError(null);
    try {
      await deleteMyAccount();
      setToken(null);
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  }

  return (
    <Card className="border-danger/40" data-testid="account-delete-card">
      <Card.Header>
        <Card.Title>{t("deleteAccount.title")}</Card.Title>
        <Card.Description>{t("deleteAccount.description")}</Card.Description>
      </Card.Header>
      <Card.Content>
        {error && <ErrorMessage text={error} testId="account-delete-error" />}
        <div className="flex flex-wrap items-center gap-3">
          <ConfirmButton
            label={t("deleteAccount.button")}
            prompt={t("deleteAccount.confirmPrompt")}
            confirmLabel={t("deleteAccount.confirmButton")}
            cancelLabel={t("deleteAccount.cancelButton")}
            busy={busy}
            busyLabel={t("deleteAccount.deleting")}
            onConfirm={deleteAccount}
            testId="account-delete"
          />
        </div>
      </Card.Content>
    </Card>
  );
}
