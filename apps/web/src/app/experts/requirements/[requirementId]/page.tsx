import { getLocale, getTranslations } from "next-intl/server";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { auth } from "@/auth";
import {
  addRequirementCommentAction,
  assignRequirementAction,
  reviewRequirementAction,
} from "@/app/actions";
import { Button, Card, Input } from "@/components/ui";
import { getApiClient } from "@/lib/api";

const sections = ["problem", "outcome", "scope", "constraints"] as const;

export default async function ExpertRequirementDetailPage({
  params,
}: {
  params: Promise<{ requirementId: string }>;
}) {
  const session = await auth();
  if (!session) redirect("/");
  if (session.error === "RefreshTokenError") {
    throw new Error("Your identity session expired. Sign in again to continue.");
  }
  if (!["expert", "admin"].includes(session.user.role)) redirect("/");
  const { requirementId } = await params;
  const client = await getApiClient();
  const [result, comments] = await Promise.all([
    client.GET("/api/v1/experts/requirements/{requirement_id}", {
      params: { path: { requirement_id: requirementId } },
    }),
    client.GET("/api/v1/experts/requirements/{requirement_id}/comments", {
      params: { path: { requirement_id: requirementId } },
    }),
  ]);
  if (result.response.status === 404) notFound();
  if (!result.response.ok || !result.data || !comments.response.ok || !comments.data) {
    throw new Error("Unable to load the requirement review.");
  }
  const t = await getTranslations("phase3");
  const locale = await getLocale();
  const item = result.data;
  const summary = item.summary;
  return (
    <main className="shell">
      <header className="topbar">
        <Link className="wordmark" href="/">FDIQ<span>.</span></Link>
        <nav aria-label={t("expertValidation")}>
          <Link href="/experts/requirements">{t("validationQueue")}</Link>
        </nav>
      </header>
      <section>
        <p className="eyebrow">{t("expertValidation")}</p>
        <h1>{item.title || item.problem}</h1>
        <p className="muted">{t(`status.${item.status}`)}</p>
        {item.sla_due_at && <p className="muted">{t("slaDue", {
          date: new Date(item.sla_due_at).toLocaleString(locale, { timeZone: "UTC" }),
        })}</p>}
      </section>
      {item.status === "in_validation" && !item.assigned_to_me && (
        <Card>
          <form action={assignRequirementAction}>
            <input type="hidden" name="requirement_id" value={item.id} />
            <input type="hidden" name="version" value={item.version} />
            <Button type="submit">{t("assignToMe")}</Button>
          </form>
        </Card>
      )}
      {summary && (
        <Card>
          {summary.ai_generated && (
            <div className="ai-label" role="note">
              {summary.simulated ? t("simulatedAiSummaryLabel") : t("aiSummaryLabel")}
            </div>
          )}
          <h2>{t("summaryTitle", { version: summary.version })}</h2>
          {sections.map((section) => (
            <section className="summary-section" key={section}>
              <h3>{t(`summary.${section}`)}</h3>
              <p>{summary[section]}</p>
              {item.status === "in_validation" && item.assigned_to_me && (
                  <form action={addRequirementCommentAction} className="form-stack">
                    <input type="hidden" name="requirement_id" value={item.id} />
                    <input type="hidden" name="section" value={section} />
                    <label htmlFor={`comment-${section}`}>{t("inlineComment")}</label>
                    <Input id={`comment-${section}`} name="body" maxLength={2000} required />
                    <Button variant="quiet" type="submit">{t("addComment")}</Button>
                  </form>
                )}
            </section>
          ))}
          {(summary.tags ?? []).length > 0 && (
            <div>
              <h3>{t("capabilityTags")}</h3>
              <ul className="chip-list">
                {(summary.tags ?? []).map((tag) => (
                  <li className="chip" key={tag.taxonomy_id}>{tag.name} · {Math.round(tag.confidence * 100)}%</li>
                ))}
              </ul>
            </div>
          )}
        </Card>
      )}
      <Card>
        <h2>{t("expertComments")}</h2>
        {comments.data.length === 0 ? <p>{t("noComments")}</p> : (
          <ul className="comment-list">
            {comments.data.map((comment) => (
              <li key={comment.id}>
                <p className="eyebrow">
                  {comment.section === "general" ? t("reviewNotes") : t(`summary.${comment.section}`)}
                  {" · "}v{comment.summary_version}
                </p>
                <p>{comment.body}</p>
                <p className="muted">{new Date(comment.created_at).toLocaleString(locale, { timeZone: "UTC" })}</p>
              </li>
            ))}
          </ul>
        )}
      </Card>
      {item.status === "in_validation" && item.assigned_to_me && (
        <Card>
          <form action={reviewRequirementAction} className="form-stack">
            <h2>{t("submitValidationDecision")}</h2>
            <input type="hidden" name="requirement_id" value={item.id} />
            <input type="hidden" name="version" value={item.version} />
            <label htmlFor="review-notes">{t("reviewNotes")}</label>
            <textarea id="review-notes" name="notes" className="textarea" maxLength={4000} />
            <div className="button-row">
              <Button type="submit" name="decision" value="validated">{t("approveRequirement")}</Button>
              <Button variant="quiet" type="submit" name="decision" value="changes_requested">
                {t("requestChanges")}
              </Button>
            </div>
          </form>
        </Card>
      )}
    </main>
  );
}
