import { getLocale, getTranslations } from "next-intl/server";
import Link from "next/link";
import { redirect } from "next/navigation";
import { auth } from "@/auth";
import { createRequirementAction } from "@/app/actions";
import { Button, Card, Input, Select } from "@/components/ui";
import { getApiClient } from "@/lib/api";

export default async function RequirementsPage({
  searchParams,
}: {
  searchParams: Promise<{ orgId?: string; includeArchived?: string }>;
}) {
  const session = await auth();
  if (!session) redirect("/");
  if (session.error === "RefreshTokenError") {
    throw new Error("Your identity session expired. Sign in again to continue.");
  }
  if (session.user.role !== "customer") redirect(`/workspace/${session.user.role}`);
  const client = await getApiClient();
  const organizations = await client.GET("/api/v1/organizations");
  if (!organizations.response.ok || !organizations.data) {
    throw new Error(`Unable to load organizations (${organizations.response.status}).`);
  }
  const params = await searchParams;
  const locale = await getLocale();
  const selectedOrg = organizations.data.find((org) => org.id === params.orgId)
    ?? organizations.data[0];
  const t = await getTranslations("phase3");
  if (!selectedOrg) {
    return (
      <main className="shell">
        <header className="topbar"><Link className="wordmark" href="/">FDIQ<span>.</span></Link></header>
        <Card>
          <h1>{t("requirementsTitle")}</h1>
          <p>{t("createOrganizationFirst")}</p>
          <Link className="button" href="/onboarding">{t("createOrganization")}</Link>
        </Card>
      </main>
    );
  }
  const requirements = await client.GET("/api/v1/organizations/{org_id}/requirements", {
    params: {
      path: { org_id: selectedOrg.id },
      query: { include_archived: params.includeArchived === "true" },
    },
  });
  if (!requirements.response.ok || !requirements.data) {
    throw new Error(`Unable to load requirements (${requirements.response.status}).`);
  }
  return (
    <main className="shell">
      <header className="topbar">
        <Link className="wordmark" href="/">FDIQ<span>.</span></Link>
        <nav aria-label={t("requirementsTitle")}>
          <Link href="/workspace/customer">{t("customerWorkspace")}</Link>
          <Link href="/requirements">{t("requirementsTitle")}</Link>
        </nav>
      </header>
      <section>
        <p className="eyebrow">{t("requirementsEyebrow")}</p>
        <h1>{t("requirementsTitle")}</h1>
        <p className="muted">{t("requirementsDescription")}</p>
      </section>
      <Card>
        <form action="/requirements" method="get" className="form-stack">
          <label htmlFor="requirement-org">{t("organization")}</label>
          <Select id="requirement-org" name="orgId" defaultValue={selectedOrg.id}>
            {organizations.data.map((org) => (
              <option value={org.id} key={org.id}>{org.name}</option>
            ))}
          </Select>
          <Button type="submit" variant="quiet">{t("changeOrganization")}</Button>
        </form>
      </Card>
      <div className="requirements-layout">
        <section>
          <h2>{t("yourRequirements")}</h2>
          {requirements.data.length === 0 ? (
            <Card><p>{t("requirementsEmpty")}</p></Card>
          ) : (
            <div className="requirements-list">
              {requirements.data.map((item) => (
                <Card key={item.id}>
                  <Link href={`/requirements/${item.id}?orgId=${encodeURIComponent(selectedOrg.id)}`}>
                    <span className="status-badge">{t(`status.${item.status}`)}</span>
                    <h3>{item.title || item.problem}</h3>
                    <p className="muted">{item.problem}</p>
                    <p className="muted">{t("updatedAt", {
                      date: new Date(item.updated_at).toLocaleDateString(locale, {
                        timeZone: "UTC",
                        dateStyle: "medium",
                      }),
                    })}</p>
                  </Link>
                </Card>
              ))}
            </div>
          )}
        </section>
        <Card>
          <form action={createRequirementAction} className="form-stack">
            <h2>{t("newRequirement")}</h2>
            <input type="hidden" name="org_id" value={selectedOrg.id} />
            <label htmlFor="requirement-title">{t("requirementTitle")}</label>
            <Input id="requirement-title" name="title" maxLength={200} />
            <label htmlFor="requirement-problem">{t("problemPrompt")}</label>
            <textarea
              id="requirement-problem"
              name="problem"
              className="textarea"
              minLength={12}
              maxLength={8000}
              required
              placeholder={t("problemPlaceholder")}
            />
            <Button type="submit">{t("startClarifying")}</Button>
          </form>
        </Card>
      </div>
    </main>
  );
}
