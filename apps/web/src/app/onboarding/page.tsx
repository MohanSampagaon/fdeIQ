import { getTranslations } from "next-intl/server";
import Link from "next/link";
import { redirect } from "next/navigation";
import { auth } from "@/auth";
import { createOrganizationAction } from "@/app/actions";
import { Button, Card, Input } from "@/components/ui";
import { getApiClient } from "@/lib/api";

export default async function OnboardingPage() {
  const session = await auth();
  if (!session) redirect("/");
  if (session.error === "RefreshTokenError") {
    throw new Error("Your identity session expired. Sign in again to continue.");
  }
  if (session.user.role !== "customer") redirect(`/workspace/${session.user.role}`);

  const client = await getApiClient();
  const result = await client.GET("/api/v1/organizations");
  if (!result.response.ok || !result.data) {
    throw new Error(`Unable to load organizations (${result.response.status}).`);
  }
  if (result.data.length > 0) redirect("/");

  const t = await getTranslations("phase1");
  return (
    <main className="shell">
      <header className="topbar"><Link className="wordmark" href="/">FDIQ<span>.</span></Link></header>
      <section className="workspace">
        <div>
          <p className="eyebrow">{t("onboardingEyebrow")}</p>
          <h1>{t("onboardingTitle")}</h1>
          <p className="muted">{t("onboardingDescription")}</p>
        </div>
        <Card>
          <form action={createOrganizationAction} className="form-stack">
            <label htmlFor="organization-name">{t("organizationName")}</label>
            <Input id="organization-name" name="name" required minLength={2} maxLength={200} />
            <Button type="submit">{t("createOrganization")}</Button>
          </form>
        </Card>
      </section>
    </main>
  );
}
