import { getLocale, getTranslations } from "next-intl/server";
import Link from "next/link";
import { redirect } from "next/navigation";
import { auth } from "@/auth";
import { reviewVerificationAction } from "@/app/actions";
import { Button, Card, Input } from "@/components/ui";
import { getApiClient } from "@/lib/api";

export default async function VerificationQueuePage() {
  const session = await auth();
  if (!session) redirect("/");
  if (session.error === "RefreshTokenError") {
    throw new Error("Your identity session expired. Sign in again to continue.");
  }
  if (!["expert", "admin"].includes(session.user.role)) redirect("/");
  const client = await getApiClient();
  const result = await client.GET("/api/v1/experts/verifications");
  if (!result.response.ok || !result.data) {
    throw new Error(`Unable to load verification requests (${result.response.status}).`);
  }
  const locale = await getLocale();
  const t = await getTranslations("phase2");
  const trackLabels: Record<string, string> = {
    identity: "identityTrack",
    skills_assessment: "skillsTrack",
    product_credential: "productTrack",
  };

  return (
    <main className="shell">
      <header className="topbar">
        <Link className="wordmark" href="/">FDIQ<span>.</span></Link>
        <nav aria-label="Reviewer navigation"><Link href="/">{t("verificationEyebrow")}</Link></nav>
      </header>
      <section>
        <p className="eyebrow">{t("verificationEyebrow")}</p>
        <h1>{t("verificationTitle")}</h1>
      </section>
      {result.data.length === 0 ? (
        <Card><p>{t("verificationQueueEmpty")}</p></Card>
      ) : (
        <div className="verification-grid">
          {result.data.map((item) => (
            <Card key={`${item.user_id}-${item.track}`}>
              <p className="eyebrow">{t(trackLabels[item.track] ?? "identityTrack")}</p>
              <h2>{item.display_name}</h2>
              <p className="muted">{item.headline}</p>
              <p>{item.evidence_available ? t("evidenceAvailable") : t("evidenceUnavailable")}</p>
              {item.evidence_available && (
                <p><Link className="button button-quiet" href={`/api/verification-evidence/${item.user_id}/${item.track}`}>
                  {t("downloadEvidence")}
                </Link></p>
              )}
              {item.submitted_at && (
                <p className="muted">
                  {new Date(item.submitted_at).toLocaleString(locale, {
                    timeZone: "UTC",
                    timeZoneName: "short",
                  })}
                </p>
              )}
              <form action={reviewVerificationAction} className="form-stack">
                <input type="hidden" name="user_id" value={item.user_id} />
                <input type="hidden" name="track" value={item.track} />
                <label htmlFor={`notes-${item.user_id}-${item.track}`}>{t("reviewNotes")}</label>
                <Input id={`notes-${item.user_id}-${item.track}`} name="review_notes" maxLength={2000} />
                <div className="button-row">
                  <Button type="submit" name="status" value="verified">{t("approveVerification")}</Button>
                  <Button variant="quiet" type="submit" name="status" value="rejected">{t("rejectVerification")}</Button>
                </div>
              </form>
            </Card>
          ))}
        </div>
      )}
    </main>
  );
}
