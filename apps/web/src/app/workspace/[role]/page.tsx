import { getTranslations } from "next-intl/server";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { auth } from "@/auth";
import { inviteMemberAction } from "@/app/actions";
import { Button, Card, Input } from "@/components/ui";
import { getApiClient } from "@/lib/api";

const roleTitles: Record<string, string> = {
  customer: "customerWorkspace",
  fde: "fdeWorkspace",
  expert: "expertWorkspace",
  admin: "adminWorkspace",
};

export default async function RoleWorkspacePage({
  params,
}: {
  params: Promise<{ role: string }>;
}) {
  const { role } = await params;
  const session = await auth();
  if (!session) redirect("/");
  if (session.error === "RefreshTokenError") {
    throw new Error("Your identity session expired. Sign in again to continue.");
  }
  if (!roleTitles[role] || role !== session.user.role) notFound();

  const client = await getApiClient();
  const organizations = await client.GET("/api/v1/organizations");
  if (!organizations.response.ok || !organizations.data) {
    throw new Error(`Unable to load organizations (${organizations.response.status}).`);
  }
  const t = await getTranslations("phase1");
  const phase3 = await getTranslations("phase3");
  return (
    <main className="shell">
      <header className="topbar"><Link className="wordmark" href="/">FDIQ<span>.</span></Link></header>
      <section className="workspace">
        <div>
          <p className="eyebrow">{t("workspaceEyebrow")}</p>
          <h1>{t(roleTitles[role])}</h1>
          {organizations.data.length === 0 && role === "customer" && (
            <Link className="button" href="/onboarding">{t("createOrganization")}</Link>
          )}
        </div>
        <div className="form-stack">
          {organizations.data.map((organization) => (
            <Card key={organization.id}>
              <h2>{organization.name}</h2>
              <p>{t("organizationRole")}: {organization.role}</p>
              {organization.role === "owner" && (
                <form action={inviteMemberAction} className="form-stack">
                  <input type="hidden" name="org_id" value={organization.id} />
                  <label htmlFor={`invite-${organization.id}`}>{t("inviteEmail")}</label>
                  <Input
                    id={`invite-${organization.id}`}
                    name="email"
                    type="email"
                    required
                  />
                  <Button variant="quiet" type="submit">{t("sendInvitation")}</Button>
                </form>
              )}
              {role === "customer" && (
                <Link className="button button-quiet" href={`/requirements?orgId=${encodeURIComponent(organization.id)}`}>
                  {phase3("requirementsTitle")}
                </Link>
              )}
            </Card>
          ))}
        </div>
        {role === "expert" && (
          <Card>
            <h2>{phase3("expertValidation")}</h2>
            <Link className="button" href="/experts/requirements">{phase3("validationQueue")}</Link>
          </Card>
        )}
      </section>
    </main>
  );
}
