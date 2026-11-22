import { getLocale, getTranslations } from "next-intl/server";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { auth } from "@/auth";
import {
  archiveRequirementAction,
  resumeRequirementAction,
  uploadRequirementAttachmentAction,
  updateRequirementAction,
} from "@/app/actions";
import { Button, Card, Input } from "@/components/ui";
import { getApiClient } from "@/lib/api";
import { ClarificationPanel } from "@/app/requirements/clarification-panel";

export default async function RequirementDetailPage({
  params,
  searchParams,
}: {
  params: Promise<{ requirementId: string }>;
  searchParams: Promise<{ orgId?: string }>;
}) {
  const session = await auth();
  if (!session) redirect("/");
  if (session.error === "RefreshTokenError") {
    throw new Error("Your identity session expired. Sign in again to continue.");
  }
  if (session.user.role !== "customer") redirect(`/workspace/${session.user.role}`);
  const [{ requirementId }, query] = await Promise.all([params, searchParams]);
  if (!query.orgId) notFound();
  const orgId = query.orgId;
  const client = await getApiClient();
  const path = { org_id: orgId, requirement_id: requirementId };
  const [requirement, attachments, comments] = await Promise.all([
    client.GET("/api/v1/organizations/{org_id}/requirements/{requirement_id}", {
      params: { path },
    }),
    client.GET(
      "/api/v1/organizations/{org_id}/requirements/{requirement_id}/attachments",
      { params: { path } },
    ),
    client.GET(
      "/api/v1/organizations/{org_id}/requirements/{requirement_id}/comments",
      { params: { path } },
    ),
  ]);
  if (requirement.response.status === 404) notFound();
  if (!requirement.response.ok || !requirement.data) {
    throw new Error(`Unable to load requirement (${requirement.response.status}).`);
  }
  if (!attachments.response.ok || !attachments.data || !comments.response.ok || !comments.data) {
    throw new Error("Unable to load requirement attachments or review comments.");
  }
  const t = await getTranslations("phase3");
  const locale = await getLocale();
  const item = requirement.data;
  return (
    <main className="shell">
      <header className="topbar">
        <Link className="wordmark" href="/">FDIQ<span>.</span></Link>
        <nav aria-label={t("requirementDetail")}>
          <Link href={`/requirements?orgId=${encodeURIComponent(orgId)}`}>
            {t("requirementsTitle")}
          </Link>
          <Link href="/">{t("home")}</Link>
        </nav>
      </header>
      <section>
        <p className="eyebrow">{t("requirementDetail")}</p>
        <h1>{item.title || item.problem}</h1>
        <p className="muted">{t(`status.${item.status}`)}</p>
      </section>
      <div className="requirement-detail-layout">
        <div className="form-stack">
          <Card>
            <form action={updateRequirementAction} className="form-stack">
              <h2>{t("editProblem")}</h2>
              <input type="hidden" name="org_id" value={query.orgId} />
              <input type="hidden" name="requirement_id" value={item.id} />
              <input type="hidden" name="version" value={item.version} />
              <label htmlFor="requirement-detail-title">{t("requirementTitle")}</label>
              <Input id="requirement-detail-title" name="title" defaultValue={item.title} maxLength={200} />
              <label htmlFor="requirement-detail-problem">{t("problemPrompt")}</label>
              <textarea
                id="requirement-detail-problem"
                name="problem"
                className="textarea"
                defaultValue={item.problem}
                minLength={12}
                maxLength={8000}
                required
              />
              <Button variant="quiet" type="submit">{t("saveProblem")}</Button>
            </form>
          </Card>
          <ClarificationPanel orgId={orgId} requirement={item} />
          <Card>
            <h2>{t("attachments")}</h2>
            {attachments.data.length === 0 ? (
              <p className="muted">{t("noAttachments")}</p>
            ) : (
              <ul>
                {attachments.data.map((attachment) => (
                  <li key={attachment.id}>
                    <a href={`/api/requirements/${encodeURIComponent(orgId)}/${item.id}/attachments/${attachment.id}`}>
                      {attachment.filename}
                    </a>
                    <span className="muted"> · {Math.ceil(attachment.size_bytes / 1024)} KB</span>
                  </li>
                ))}
              </ul>
            )}
            {item.status !== "validated" && item.status !== "archived" && (
              <form action={uploadRequirementAttachmentAction} className="form-stack">
                <input type="hidden" name="org_id" value={orgId} />
                <input type="hidden" name="requirement_id" value={item.id} />
                <input type="hidden" name="version" value={item.version} />
                <label htmlFor="requirement-attachment">{t("addAttachment")}</label>
                <Input
                  id="requirement-attachment"
                  name="attachment"
                  type="file"
                  accept=".pdf,.png,.jpg,.jpeg,.txt,application/pdf,image/png,image/jpeg,text/plain"
                  required
                />
                <Button variant="quiet" type="submit">{t("uploadAttachment")}</Button>
              </form>
            )}
          </Card>
          <Card>
            <h2>{t("expertComments")}</h2>
            {comments.data.length === 0 ? (
              <p className="muted">{t("noComments")}</p>
            ) : (
              <ul className="comment-list">
                {comments.data.map((comment) => (
                  <li key={comment.id}>
                    <p className="eyebrow">{t(`summary.${comment.section === "general" ? "constraints" : comment.section}`)} · v{comment.summary_version}</p>
                    <p>{comment.body}</p>
                    <p className="muted">{new Date(comment.created_at).toLocaleString(locale, { timeZone: "UTC" })}</p>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <div className="button-row">
            {item.status === "changes_requested" && (
              <form action={resumeRequirementAction}>
                <input type="hidden" name="org_id" value={orgId} />
                <input type="hidden" name="requirement_id" value={item.id} />
                <input type="hidden" name="version" value={item.version} />
                <Button variant="quiet" type="submit">{t("resumeRequirement")}</Button>
              </form>
            )}
            {item.status !== "archived" && item.status !== "validated" && (
              <form action={archiveRequirementAction}>
                <input type="hidden" name="org_id" value={orgId} />
                <input type="hidden" name="requirement_id" value={item.id} />
                <input type="hidden" name="version" value={item.version} />
                <Button variant="quiet" type="submit">{t("archiveRequirement")}</Button>
              </form>
            )}
          </div>
        </div>
      </div>
    </main>
  );
}
