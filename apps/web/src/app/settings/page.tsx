import { getTranslations } from "next-intl/server";
import Link from "next/link";
import { redirect } from "next/navigation";
import { auth } from "@/auth";
import {
  requestAccountAction,
  updateAccountSettingsAction,
} from "@/app/actions";
import { Button, Card, Input, Select } from "@/components/ui";
import { getApiClient } from "@/lib/api";

export default async function SettingsPage() {
  const session = await auth();
  if (!session) redirect("/");
  if (session.error === "RefreshTokenError") {
    throw new Error("Your identity session expired. Sign in again to continue.");
  }
  const client = await getApiClient();
  const [settingsResult, requestsResult] = await Promise.all([
    client.GET("/api/v1/account/settings"),
    client.GET("/api/v1/account/requests"),
  ]);
  if (
    !settingsResult.response.ok ||
    !settingsResult.data ||
    !requestsResult.response.ok ||
    !requestsResult.data
  ) {
    throw new Error("Unable to load account settings.");
  }

  const t = await getTranslations("phase1");
  const settings = settingsResult.data;
  return (
    <main className="shell">
      <header className="topbar"><Link className="wordmark" href="/">FDIQ<span>.</span></Link></header>
      <section className="workspace">
        <div>
          <p className="eyebrow">{t("settingsEyebrow")}</p>
          <h1>{t("settingsTitle")}</h1>
          <p className="muted">{settings.email ?? t("emailUnavailable")}</p>
        </div>
        <Card>
          <form action={updateAccountSettingsAction} className="form-stack">
            <input type="hidden" name="version" value={settings.version} />
            <label htmlFor="display-name">{t("displayName")}</label>
            <Input id="display-name" name="display_name" defaultValue={settings.display_name} required />
            <label htmlFor="language">{t("language")}</label>
            <Select id="language" name="language" defaultValue={settings.language}>
              <option value="en">{t("english")}</option>
            </Select>
            <label htmlFor="timezone">{t("timezone")}</label>
            <Input id="timezone" name="timezone" defaultValue={settings.timezone} required />
            <label>
              <input
                type="checkbox"
                name="email_notifications"
                defaultChecked={settings.notification_preferences.email}
              />{" "}
              {t("emailNotifications")}
            </label>
            <label>
              <input
                type="checkbox"
                name="product_updates"
                defaultChecked={settings.notification_preferences.product_updates}
              />{" "}
              {t("productUpdates")}
            </label>
            <Button type="submit">{t("saveSettings")}</Button>
          </form>
        </Card>
      </section>
      <section className="workspace">
        <div>
          <p className="eyebrow">{t("privacyEyebrow")}</p>
          <h2>{t("privacyTitle")}</h2>
        </div>
        <Card>
          <p>{t("exportDescription")}</p>
          <form action={async () => { "use server"; await requestAccountAction("export"); }}>
            <Button variant="quiet" type="submit">{t("requestExport")}</Button>
          </form>
          <p>{t("deletionDescription")}</p>
          <form action={async () => { "use server"; await requestAccountAction("deletion"); }}>
            <Button variant="quiet" type="submit">{t("requestDeletion")}</Button>
          </form>
          <h3>{t("requests")}</h3>
          <ul>
            {requestsResult.data.items.map((item) => (
              <li key={item.id}>{t(item.kind === "export" ? "exportRequest" : "deletionRequest")} · {item.status}</li>
            ))}
          </ul>
        </Card>
      </section>
    </main>
  );
}
