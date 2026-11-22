import { getTranslations } from "next-intl/server";
import Link from "next/link";
import { auth, endSession, signIn, signOut } from "@/auth";
import { Button, Card, Chip } from "@/components/ui";
import { getApiClient } from "@/lib/api";

const roleTitles: Record<string, string> = {
  customer: "home.customerTitle",
  fde: "home.fdeTitle",
  expert: "home.expertTitle",
  admin: "home.adminTitle",
};

export default async function HomePage() {
  const t = await getTranslations("home");
  const session = await auth();
  const role = session?.user?.role ?? "customer";
  const title = roleTitles[role] ?? roleTitles.customer;
  const organizations = session && !session.error
    ? await (async () => {
        const client = await getApiClient();
        const result = await client.GET("/api/v1/organizations");
        if (!result.response.ok || !result.data) {
          throw new Error(`Unable to load organizations (${result.response.status}).`);
        }
        return result.data;
      })()
    : [];

  return (
    <main className="shell">
      <header className="topbar">
        <Link className="wordmark" href="/" aria-label="FDIQ home">FDIQ<span>.</span></Link>
        <nav aria-label="Main navigation">
        <a href="#how-it-works">{t("navHowItWorks")}</a>
        <a href="#workspace">{t("navWorkspace")}</a>
        </nav>
        {session ? (
          <form action={async () => { "use server"; await signOut({ redirectTo: endSession.href }); }}>
            <Button variant="quiet" type="submit">{t("signOut")}</Button>
          </form>
        ) : (
          <div className="button-row">
            <form action={async () => { "use server"; await signIn("keycloak"); }}>
              <Button variant="quiet" type="submit">{t("signIn")}</Button>
            </form>
            <form action={async () => { "use server"; await signIn("keycloak", { redirectTo: "/onboarding" }); }}>
              <Button type="submit">{t("signUp")}</Button>
            </form>
          </div>
        )}
      </header>

      <section className="hero">
        <div className="hero-copy">
          <Chip>{t("demoLabel")}{process.env.AI_PROVIDER === "fake" ? ` · ${t("simulatedAI")}` : ""}</Chip>
          <p className="eyebrow">{t("eyebrow")}</p>
          <h1>{t("title")}</h1>
          <p className="hero-description">{t("description")}</p>
          {!session && (
            <div className="button-row">
              <form action={async () => { "use server"; await signIn("keycloak"); }}>
                <Button size="large" type="submit">{t("signIn")} <span aria-hidden="true">→</span></Button>
              </form>
              <form action={async () => { "use server"; await signIn("keycloak", { redirectTo: "/onboarding" }); }}>
                <Button variant="quiet" size="large" type="submit">{t("signUp")}</Button>
              </form>
            </div>
          )}
        </div>
        <div className="hero-art" aria-hidden="true">
          <div className="orbit orbit-one" />
          <div className="orbit orbit-two" />
          <div className="art-center">F<span>↗</span></div>
          <div className="art-caption">Understand<br />then build.</div>
        </div>
      </section>

      {session && (
        <section id="workspace" className="workspace">
          <div>
            <p className="eyebrow">{t("roleLabel")}</p>
            <h2>{t(title)}</h2>
            <p className="muted">{t("signedInAs", { name: session.user?.name ?? session.user?.email ?? "user" })}</p>
            {session.error === "RefreshTokenError" && (
              <p role="alert">{t("sessionExpired")}</p>
            )}
            <div className="button-row">
              {role === "customer" && organizations.length === 0 ? (
                <Link className="button" href="/onboarding">{t("createOrganization")}</Link>
              ) : (
                <Link className="button" href={`/workspace/${role}`}>{t("openWorkspace")}</Link>
              )}
              {role === "customer" && (
                <Link className="button button-quiet" href="/requirements">
                  {t("customerTitle")}
                </Link>
              )}
              <Link className="button button-quiet" href="/settings">{t("accountSettings")}</Link>
              {role === "admin" && (
                <>
                  <Link className="button button-quiet" href="/admin/audit">{t("auditLog")}</Link>
                  <Link className="button button-quiet" href="/admin/taxonomy">{t("manageTaxonomy")}</Link>
                </>
              )}
              {role === "fde" && (
                <Link className="button button-quiet" href="/profile">{t("editFDEProfile")}</Link>
              )}
              {role === "expert" && (
                <>
                  <Link className="button button-quiet" href="/experts/requirements">
                    {t("validationQueue")}
                  </Link>
                  <Link className="button button-quiet" href="/experts/verifications">
                    {t("verificationQueue")}
                  </Link>
                </>
              )}
              {role === "admin" && (
                <Link className="button button-quiet" href="/experts/verifications">
                  {t("verificationQueue")}
                </Link>
              )}
              <Link className="button button-quiet" href="/engineers">{t("discoverEngineers")}</Link>
            </div>
          </div>
          <Card>
            <p className="eyebrow">{t("gettingStarted")}</p>
            {organizations.length > 0 ? (
              <>
                <h3>{t("yourOrganizations")}</h3>
                <ul>
                  {organizations.map((organization) => (
                    <li key={organization.id}>{organization.name} · {organization.role}</li>
                  ))}
                </ul>
              </>
            ) : (
              <>
                <h3>{t("challengeTitle")}</h3>
                <p className="muted">{t("onboardingDescription")}</p>
              </>
            )}
          </Card>
        </section>
      )}

      <section id="how-it-works" className="steps" aria-label={t("howItWorksLabel")}>
        <div><span>01</span><h2>{t("clarifyTitle")}</h2><p>{t("clarifyDescription")}</p></div>
        <div><span>02</span><h2>{t("validateTitle")}</h2><p>{t("validateDescription")}</p></div>
        <div><span>03</span><h2>{t("assembleTitle")}</h2><p>{t("assembleDescription")}</p></div>
      </section>
      <footer><span>FDIQ</span><span>{t("tagline")}</span></footer>
    </main>
  );
}
