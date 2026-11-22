"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";
import {
  answerClarificationAction,
  confirmRequirementSummaryAction,
  editClarificationAnswerAction,
  editRequirementSummaryAction,
  submitRequirementValidationAction,
} from "@/app/actions";
import { Button, Card } from "@/components/ui";
import type { components } from "@/lib/api-types";

type Requirement = components["schemas"]["RequirementRead"];
type ClarificationEvent = components["schemas"]["ClarificationEvent"];
type RequirementSummary = components["schemas"]["RequirementSummaryRead"];

export function ClarificationPanel({
  orgId,
  requirement,
}: {
  orgId: string;
  requirement: Requirement;
}) {
  const t = useTranslations("phase3");
  const questions = requirement.questions ?? [];
  const [event, setEvent] = useState<ClarificationEvent | null>(null);
  const [version, setVersion] = useState(requirement.version);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const activeQuestion =
    event?.kind === "question"
      ? event.question
      : questions.find((item) => item.id === requirement.active_question_id) ?? null;
  const summary: RequirementSummary | null =
    (event?.kind === "summary" ? event.summary : requirement.summary) ?? null;
  const simulated = event?.simulated ?? activeQuestion?.ai_simulated ?? summary?.simulated ?? false;

  async function nextQuestion() {
    setLoading(true);
    setError("");
    try {
      const response = await fetch(
        `/api/requirements/${encodeURIComponent(orgId)}/${encodeURIComponent(requirement.id)}/next`,
        {
          method: "POST",
          headers: { "If-Match": `"${version}"` },
          cache: "no-store",
        },
      );
      if (!response.ok) {
        const problem = (await response.json()) as { detail?: string };
        throw new Error(problem.detail ?? t("aiRequestFailed"));
      }
      if (!response.body) throw new Error(t("aiStreamMissing"));
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const blocks = buffer.split("\n\n");
        buffer = blocks.pop() ?? "";
        for (const block of blocks) {
          const data = block.split("\n").find((line) => line.startsWith("data: "));
          if (!data) continue;
          const parsed = JSON.parse(data.slice(6)) as ClarificationEvent;
          setEvent(parsed);
          setVersion(parsed.requirement_version);
        }
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("aiRequestFailed"));
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="requirement-workflow" aria-label={t("clarificationConversation")}>
      <div className="requirement-timeline">
        <h2>{t("progress")}</h2>
        <ol>
          {(["clarifying", "summary_review", "confirmed", "in_validation", "validated"] as const).map(
            (status) => (
              <li key={status} aria-current={requirement.status === status ? "step" : undefined}>
                {t(`status.${status}`)}
              </li>
            ),
          )}
        </ol>
      </div>
      {questions.length > 0 && (
        <Card>
          <h2>{t("conversation")}</h2>
          <ol className="conversation-list">
            {questions.map((turn) => (
              <li key={turn.id}>
                <p><strong>{turn.question}</strong></p>
                <p className="muted">
                  {turn.skipped ? t("answerSkipped") : turn.answer ?? t("awaitingAnswer")}
                </p>
                {turn.answer !== null && requirement.status !== "in_validation" &&
                  requirement.status !== "validated" && requirement.status !== "archived" && (
                    <details>
                      <summary>{t("editAnswer")}</summary>
                      <form action={editClarificationAnswerAction} className="form-stack">
                        <input type="hidden" name="org_id" value={orgId} />
                        <input type="hidden" name="requirement_id" value={requirement.id} />
                        <input type="hidden" name="turn_id" value={turn.id} />
                        <input type="hidden" name="version" value={version} />
                        <label>{t("yourAnswer")}
                          <textarea className="textarea" name="answer" defaultValue={turn.answer} maxLength={4000} />
                        </label>
                        <Button variant="quiet" type="submit">{t("saveAnswer")}</Button>
                      </form>
                    </details>
                  )}
              </li>
            ))}
          </ol>
        </Card>
      )}
      {requirement.status === "clarifying" && (
        <Card>
          {activeQuestion ? (
            <>
              <div className="ai-label" role="note">
                {simulated ? t("simulatedAiLabel") : t("aiLabel")}
              </div>
              <form action={answerClarificationAction} className="form-stack">
                <input type="hidden" name="org_id" value={orgId} />
                <input type="hidden" name="requirement_id" value={requirement.id} />
                <input type="hidden" name="turn_id" value={activeQuestion.id} />
                <input type="hidden" name="version" value={version} />
                <h2>{activeQuestion.question}</h2>
                <label htmlFor="clarification-answer">{t("yourAnswer")}</label>
                <textarea id="clarification-answer" name="answer" className="textarea" maxLength={4000} />
                <div className="button-row">
                  <Button type="submit">{t("sendAnswer")}</Button>
                  <Button variant="quiet" type="submit" name="skip" value="true">{t("skipQuestion")}</Button>
                </div>
              </form>
            </>
          ) : (
            <div className="form-stack">
              <h2>{t("readyToClarify")}</h2>
              <p className="muted">{t("oneQuestionAtATime")}</p>
              {error && <p role="alert">{error}</p>}
              <Button type="button" onClick={nextQuestion} disabled={loading}>
                {loading ? t("thinking") : t("nextQuestion")}
              </Button>
            </div>
          )}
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
          <form action={editRequirementSummaryAction} className="form-stack">
            <input type="hidden" name="org_id" value={orgId} />
            <input type="hidden" name="requirement_id" value={requirement.id} />
            <input type="hidden" name="version" value={version} />
            <label>{t("summary.problem")}<textarea className="textarea" name="problem" defaultValue={summary.problem} required minLength={10} /></label>
            <label>{t("summary.outcome")}<textarea className="textarea" name="outcome" defaultValue={summary.outcome} required minLength={10} /></label>
            <label>{t("summary.scope")}<textarea className="textarea" name="scope" defaultValue={summary.scope} required minLength={10} /></label>
            <label>{t("summary.constraints")}<textarea className="textarea" name="constraints" defaultValue={summary.constraints} required minLength={5} /></label>
            {(summary.tags ?? []).length > 0 && (
              <div>
                <h3>{t("capabilityTags")}</h3>
                <ul className="chip-list">
                  {(summary.tags ?? []).map((tag) => (
                    <li className="chip" key={tag.taxonomy_id}>
                      {tag.name} · {Math.round(tag.confidence * 100)}%
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {(requirement.status === "summary_review" ||
              requirement.status === "changes_requested" ||
              requirement.status === "confirmed") && (
              <>
                <Button variant="quiet" type="submit">{t("saveSummary")}</Button>
                {(requirement.status === "summary_review" ||
                  requirement.status === "changes_requested") && (
                  <Button
                    type="submit"
                    formAction={confirmRequirementSummaryAction}
                    name="confirm"
                    value="true"
                  >
                    {t("confirmSummary")}
                  </Button>
                )}
              </>
            )}
          </form>
          {requirement.status === "confirmed" && (
            <form action={submitRequirementValidationAction}>
              <input type="hidden" name="org_id" value={orgId} />
              <input type="hidden" name="requirement_id" value={requirement.id} />
              <input type="hidden" name="version" value={version} />
              <Button type="submit">{t("submitValidation")}</Button>
            </form>
          )}
        </Card>
      )}
      {requirement.status === "in_validation" && (
        <Card><p role="status">{t("awaitingExpert")}</p></Card>
      )}
      {requirement.status === "validated" && (
        <Card><p role="status">{t("requirementValidated")}</p></Card>
      )}
    </section>
  );
}
