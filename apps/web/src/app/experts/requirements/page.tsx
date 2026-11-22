import { getLocale, getTranslations } from "next-intl/server";
import Link from "next/link";
import { redirect } from "next/navigation";
import { auth } from "@/auth";
import { Card } from "@/components/ui";
import { getApiClient } from "@/lib/api";

export default async function ExpertRequirementsPage() {
  const session = await auth();
  if (!session) redirect("/");
  if (session.error === "RefreshTokenError") {
    throw new Error("Your identity session expired. Sign in again to continue.");
  }
  if (!["expert", "admin"].includes(session.user.role)) redirect("/");
  const client = await getApiClient();
  const queue = await client.GET("/api/v1/experts/requirements");
  if (!queue.response.ok || !queue.data) {
    throw new Error(`Unable to load validation queue (${queue.response.status}).`);
  }
  const t = await getTranslations("phase3");
  const locale = await getLocale();
  return (
    <main className="shell">
      <header className="topbar">
        <Link className="wordmark" href="/">FDIQ<span>.</span></Link>
        <nav aria-label={t("validationQueue")}><Link href="/">{t("home")}</Link></nav>
      </header>
      <section>
        <p className="eyebrow">{t("expertValidation")}</p>
        <h1>{t("validationQueue")}</h1>
      </section>
      {queue.data.length === 0 ? (
        <Card><p>{t("validationQueueEmpty")}</p></Card>
      ) : (
        <div className="requirements-list">
          {queue.data.map((item) => (
            <Card key={item.id}>
              <Link href={`/experts/requirements/${item.id}`}>
                <span className="status-badge">{t(`status.${item.status}`)}</span>
                <h2>{item.title || item.problem}</h2>
                <p className="muted">{item.problem}</p>
                {item.sla_due_at && (
                  <p className="muted">{t("slaDue", {
                    date: new Date(item.sla_due_at).toLocaleString(locale, { timeZone: "UTC" }),
                  })}</p>
                )}
              </Link>
            </Card>
          ))}
        </div>
      )}
    </main>
  );
}
