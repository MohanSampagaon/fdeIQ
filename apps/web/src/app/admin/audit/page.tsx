import { getTranslations } from "next-intl/server";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { auth } from "@/auth";
import { Card } from "@/components/ui";
import { getApiClient } from "@/lib/api";

export default async function AdminAuditPage() {
  const session = await auth();
  if (!session) redirect("/");
  if (session.user.role !== "admin") notFound();
  if (session.error === "RefreshTokenError") {
    throw new Error("Your identity session expired. Sign in again to continue.");
  }
  const client = await getApiClient();
  const result = await client.GET("/api/v1/admin/audit");
  if (!result.response.ok || !result.data) {
    throw new Error(`Unable to load the audit log (${result.response.status}).`);
  }
  const t = await getTranslations("phase1");
  return (
    <main className="shell">
      <header className="topbar"><Link className="wordmark" href="/">FDIQ<span>.</span></Link></header>
      <section>
        <p className="eyebrow">{t("auditEyebrow")}</p>
        <h1>{t("auditTitle")}</h1>
        <div className="form-stack">
          {result.data.items.map((entry) => (
            <Card key={entry.id}>
              <h2>{entry.action}</h2>
              <p>{entry.entity_type} · {entry.entity_id}</p>
              <p>{new Date(entry.created_at).toLocaleString()}</p>
              <p>{t("requestId")}: {entry.request_id}</p>
            </Card>
          ))}
          {result.data.items.length === 0 && <p>{t("auditEmpty")}</p>}
        </div>
      </section>
    </main>
  );
}
