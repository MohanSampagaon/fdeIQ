"use server";

import { auth } from "@/auth";
import { getServerAccessToken } from "@/lib/api";
import { getApiClient } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

async function requireSession(): Promise<void> {
  const session = await auth();
  if (!session) redirect("/");
  if (session.error === "RefreshTokenError") {
    throw new Error("Your identity session expired. Sign in again to continue.");
  }
}

async function assertSuccess(response: Response): Promise<void> {
  if (!response.ok) {
    throw new Error(`The API request failed with status ${response.status}.`);
  }
}

export async function createOrganizationAction(formData: FormData): Promise<void> {
  await requireSession();
  const client = await getApiClient();
  const result = await client.POST("/api/v1/organizations", {
    body: { name: String(formData.get("name") ?? "") },
  });
  await assertSuccess(result.response);
  revalidatePath("/");
  redirect("/");
}

export async function inviteMemberAction(formData: FormData): Promise<void> {
  await requireSession();
  const orgId = String(formData.get("org_id") ?? "");
  const email = String(formData.get("email") ?? "");
  const client = await getApiClient();
  const result = await client.POST("/api/v1/organizations/{org_id}/invitations", {
    params: { path: { org_id: orgId } },
    body: { email },
  });
  await assertSuccess(result.response);
  revalidatePath(`/workspace/customer`);
}

export async function acceptInvitationAction(token: string): Promise<void> {
  await requireSession();
  const client = await getApiClient();
  const result = await client.POST("/api/v1/organizations/invitations/accept", {
    body: { token },
  });
  await assertSuccess(result.response);
  revalidatePath("/");
  redirect("/");
}

export async function updateAccountSettingsAction(formData: FormData): Promise<void> {
  await requireSession();
  const client = await getApiClient();
  const result = await client.PATCH("/api/v1/account/settings", {
    headers: { "If-Match": String(formData.get("version") ?? "") },
    body: {
      display_name: String(formData.get("display_name") ?? ""),
      language: String(formData.get("language") ?? "en"),
      timezone: String(formData.get("timezone") ?? "UTC"),
      notification_preferences: {
        email: formData.get("email_notifications") === "on",
        product_updates: formData.get("product_updates") === "on",
      },
    },
  });
  await assertSuccess(result.response);
  revalidatePath("/settings");
}

export async function requestAccountAction(
  kind: "export" | "deletion",
): Promise<void> {
  await requireSession();
  const client = await getApiClient();
  const result = await client.POST("/api/v1/account/requests/{kind}", {
    params: { path: { kind } },
  });
  await assertSuccess(result.response);
  revalidatePath("/settings");
}

export async function saveFDEProfileAction(formData: FormData): Promise<void> {
  await requireSession();
  const client = await getApiClient();
  const skillIds = formData.getAll("skill_id").map(String);
  const titles = formData.getAll("project_title").map(String);
  const summaries = formData.getAll("project_summary").map(String);
  const roles = formData.getAll("project_role").map(String);
  const technologies = formData.getAll("project_technologies").map(String);
  const projects = titles.flatMap((title, index) => {
    const summary = summaries[index] ?? "";
    if (!title.trim() && !summary.trim()) return [];
    return [{
      title,
      summary,
      role: roles[index] ?? "",
      technologies: parseList(technologies[index] ?? ""),
    }];
  });
  const body: components["schemas"]["FDEProfileUpdate"] = {
    headline: String(formData.get("headline") ?? ""),
    bio: String(formData.get("bio") ?? ""),
    location: String(formData.get("location") ?? ""),
    region: String(formData.get("region") ?? ""),
    timezone: String(formData.get("timezone") ?? ""),
    languages: parseList(String(formData.get("languages") ?? "")),
    availability: parseAvailability(String(formData.get("availability") ?? "")),
    capacity_hours: Number(formData.get("capacity_hours") ?? 0),
    engagement_preferences: parseList(String(formData.get("engagement_preferences") ?? "")),
    skills: skillIds.map((taxonomy_id) => ({
      taxonomy_id,
      proficiency: Number(formData.get(`skill_proficiency_${taxonomy_id}`) ?? 3),
      evidence: String(formData.get(`skill_evidence_${taxonomy_id}`) ?? ""),
    })),
    domains: formData.getAll("domain_id").map(String),
    products: formData.getAll("product_id").map(String),
    projects,
  };
  const result = await client.PATCH("/api/v1/fde/profile", {
    headers: { "If-Match": String(formData.get("version") ?? "") },
    body,
  });
  await assertSuccess(result.response);
  revalidatePath("/profile");
  revalidatePath("/engineers");
  redirect("/profile?saved=1");
}

export async function publishFDEProfileAction(formData: FormData): Promise<void> {
  await requireSession();
  const client = await getApiClient();
  const result = await client.POST("/api/v1/fde/profile/publish", {
    headers: { "If-Match": String(formData.get("version") ?? "") },
  });
  await assertSuccess(result.response);
  revalidatePath("/profile");
  revalidatePath("/engineers");
  redirect("/profile?published=1");
}

export async function uploadVerificationEvidenceAction(
  track: components["schemas"]["VerificationStatusRead"]["track"],
  formData: FormData,
): Promise<void> {
  await requireSession();
  const file = formData.get("evidence");
  if (!(file instanceof File) || file.size === 0) {
    throw new Error("Choose a non-empty evidence file.");
  }
  const accessToken = await getServerAccessToken();
  const response = await fetch(
    `${process.env.API_URL ?? "http://localhost:8000"}/api/v1/fde/profile/verifications/${track}/evidence`,
    {
      method: "PUT",
      headers: {
        Authorization: `Bearer ${accessToken}`,
        "Content-Type": file.type || "application/octet-stream",
        "X-Filename": file.name,
      },
      body: new Uint8Array(await file.arrayBuffer()),
      cache: "no-store",
    },
  );
  await assertSuccess(response);
  revalidatePath("/profile");
  revalidatePath("/experts/verifications");
  redirect("/profile?verificationSubmitted=1");
}

export async function reviewVerificationAction(formData: FormData): Promise<void> {
  await requireSession();
  const userId = String(formData.get("user_id") ?? "");
  const track = parseVerificationTrack(String(formData.get("track") ?? ""));
  const status = parseReviewStatus(String(formData.get("status") ?? ""));
  const client = await getApiClient();
  const result = await client.POST(
    "/api/v1/experts/verifications/{user_id}/{track}/review",
    {
      params: { path: { user_id: userId, track } },
      body: { status, review_notes: String(formData.get("review_notes") ?? "") },
    },
  );
  await assertSuccess(result.response);
  revalidatePath("/experts/verifications");
  revalidatePath("/engineers");
  redirect("/experts/verifications?reviewed=1");
}

export async function createTaxonomyAction(formData: FormData): Promise<void> {
  await requireSession();
  const client = await getApiClient();
  const kind = parseTaxonomyKind(String(formData.get("kind") ?? ""));
  const parentId = String(formData.get("parent_id") ?? "");
  const result = await client.POST("/api/v1/taxonomy", {
    body: {
      kind,
      slug: String(formData.get("slug") ?? ""),
      name: String(formData.get("name") ?? ""),
      description: String(formData.get("description") ?? ""),
      synonyms: parseList(String(formData.get("synonyms") ?? "")),
      ...(parentId ? { parent_id: parentId } : {}),
    },
  });
  await assertSuccess(result.response);
  revalidatePath("/admin/taxonomy");
  redirect("/admin/taxonomy?created=1");
}

export async function updateTaxonomyAction(formData: FormData): Promise<void> {
  await requireSession();
  const nodeId = String(formData.get("node_id") ?? "");
  const client = await getApiClient();
  const result = await client.PATCH("/api/v1/taxonomy/{node_id}", {
    params: { path: { node_id: nodeId } },
    body: {
      name: String(formData.get("name") ?? ""),
      description: String(formData.get("description") ?? ""),
      synonyms: parseList(String(formData.get("synonyms") ?? "")),
      is_active: formData.get("is_active") === "on",
    },
  });
  await assertSuccess(result.response);
  revalidatePath("/admin/taxonomy");
}

export async function createRequirementAction(formData: FormData): Promise<void> {
  await requireSession();
  const orgId = String(formData.get("org_id") ?? "");
  const client = await getApiClient();
  const result = await client.POST("/api/v1/organizations/{org_id}/requirements", {
    params: { path: { org_id: orgId } },
    headers: { "Idempotency-Key": crypto.randomUUID() },
    body: {
      title: String(formData.get("title") ?? ""),
      problem: String(formData.get("problem") ?? ""),
    },
  });
  await assertSuccess(result.response);
  if (!result.data) throw new Error("The API did not return the created requirement.");
  redirect(`/requirements/${result.data.id}?orgId=${encodeURIComponent(orgId)}`);
}

export async function updateRequirementAction(formData: FormData): Promise<void> {
  await requireSession();
  const orgId = String(formData.get("org_id") ?? "");
  const requirementId = String(formData.get("requirement_id") ?? "");
  const client = await getApiClient();
  const result = await client.PATCH("/api/v1/organizations/{org_id}/requirements/{requirement_id}", {
    params: { path: { org_id: orgId, requirement_id: requirementId } },
    headers: { "If-Match": String(formData.get("version") ?? "") },
    body: {
      title: String(formData.get("title") ?? ""),
      problem: String(formData.get("problem") ?? ""),
    },
  });
  await assertSuccess(result.response);
  revalidatePath(`/requirements/${requirementId}`);
  redirect(`/requirements/${requirementId}?orgId=${encodeURIComponent(orgId)}`);
}

export async function resumeRequirementAction(formData: FormData): Promise<void> {
  await requireSession();
  const orgId = String(formData.get("org_id") ?? "");
  const requirementId = String(formData.get("requirement_id") ?? "");
  const client = await getApiClient();
  const result = await client.POST(
    "/api/v1/organizations/{org_id}/requirements/{requirement_id}/resume",
    {
      params: { path: { org_id: orgId, requirement_id: requirementId } },
      headers: { "If-Match": String(formData.get("version") ?? "") },
    },
  );
  await assertSuccess(result.response);
  redirect(`/requirements/${requirementId}?orgId=${encodeURIComponent(orgId)}`);
}

export async function archiveRequirementAction(formData: FormData): Promise<void> {
  await requireSession();
  const orgId = String(formData.get("org_id") ?? "");
  const requirementId = String(formData.get("requirement_id") ?? "");
  const client = await getApiClient();
  const result = await client.POST(
    "/api/v1/organizations/{org_id}/requirements/{requirement_id}/archive",
    {
      params: { path: { org_id: orgId, requirement_id: requirementId } },
      headers: { "If-Match": String(formData.get("version") ?? "") },
    },
  );
  await assertSuccess(result.response);
  redirect(`/requirements?orgId=${encodeURIComponent(orgId)}`);
}

export async function uploadRequirementAttachmentAction(formData: FormData): Promise<void> {
  await requireSession();
  const orgId = String(formData.get("org_id") ?? "");
  const requirementId = String(formData.get("requirement_id") ?? "");
  const version = String(formData.get("version") ?? "");
  const file = formData.get("attachment");
  if (!(file instanceof File) || file.size === 0) {
    throw new Error("Choose a non-empty attachment.");
  }
  if (file.size > 10 * 1024 * 1024) {
    throw new Error("Attachments must be no larger than 10 MB.");
  }
  const accessToken = await getServerAccessToken();
  const response = await fetch(
    `${process.env.API_URL ?? "http://localhost:8000"}/api/v1/organizations/${encodeURIComponent(orgId)}/requirements/${encodeURIComponent(requirementId)}/attachments`,
    {
      method: "PUT",
      headers: {
        Authorization: `Bearer ${accessToken}`,
        "Content-Type": file.type || "application/octet-stream",
        "X-Filename": file.name,
        "If-Match": version,
      },
      body: new Uint8Array(await file.arrayBuffer()),
      cache: "no-store",
    },
  );
  await assertSuccess(response);
  revalidatePath(`/requirements/${requirementId}`);
  redirect(`/requirements/${requirementId}?orgId=${encodeURIComponent(orgId)}`);
}

export async function answerClarificationAction(formData: FormData): Promise<void> {
  await requireSession();
  const orgId = String(formData.get("org_id") ?? "");
  const requirementId = String(formData.get("requirement_id") ?? "");
  const turnId = String(formData.get("turn_id") ?? "");
  const client = await getApiClient();
  const result = await client.POST(
    "/api/v1/organizations/{org_id}/requirements/{requirement_id}/turns/{turn_id}/answer",
    {
      params: { path: { org_id: orgId, requirement_id: requirementId, turn_id: turnId } },
      headers: { "If-Match": String(formData.get("version") ?? "") },
      body: {
        answer: String(formData.get("answer") ?? ""),
        skip: formData.get("skip") === "true",
      },
    },
  );
  await assertSuccess(result.response);
  redirect(`/requirements/${requirementId}?orgId=${encodeURIComponent(orgId)}`);
}

export async function editClarificationAnswerAction(formData: FormData): Promise<void> {
  await requireSession();
  const orgId = String(formData.get("org_id") ?? "");
  const requirementId = String(formData.get("requirement_id") ?? "");
  const turnId = String(formData.get("turn_id") ?? "");
  const client = await getApiClient();
  const result = await client.PATCH(
    "/api/v1/organizations/{org_id}/requirements/{requirement_id}/turns/{turn_id}",
    {
      params: { path: { org_id: orgId, requirement_id: requirementId, turn_id: turnId } },
      headers: { "If-Match": String(formData.get("version") ?? "") },
      body: {
        answer: String(formData.get("answer") ?? ""),
        skip: formData.get("skip") === "true",
      },
    },
  );
  await assertSuccess(result.response);
  redirect(`/requirements/${requirementId}?orgId=${encodeURIComponent(orgId)}`);
}

export async function editRequirementSummaryAction(formData: FormData): Promise<void> {
  await requireSession();
  const orgId = String(formData.get("org_id") ?? "");
  const requirementId = String(formData.get("requirement_id") ?? "");
  const client = await getApiClient();
  const result = await client.PATCH(
    "/api/v1/organizations/{org_id}/requirements/{requirement_id}/summary",
    {
      params: { path: { org_id: orgId, requirement_id: requirementId } },
      headers: { "If-Match": String(formData.get("version") ?? "") },
      body: {
        problem: String(formData.get("problem") ?? ""),
        outcome: String(formData.get("outcome") ?? ""),
        scope: String(formData.get("scope") ?? ""),
        constraints: String(formData.get("constraints") ?? ""),
      },
    },
  );
  await assertSuccess(result.response);
  redirect(`/requirements/${requirementId}?orgId=${encodeURIComponent(orgId)}`);
}

export async function confirmRequirementSummaryAction(formData: FormData): Promise<void> {
  await requireSession();
  const orgId = String(formData.get("org_id") ?? "");
  const requirementId = String(formData.get("requirement_id") ?? "");
  const client = await getApiClient();
  const result = await client.POST(
    "/api/v1/organizations/{org_id}/requirements/{requirement_id}/confirm",
    {
      params: { path: { org_id: orgId, requirement_id: requirementId } },
      headers: { "If-Match": String(formData.get("version") ?? "") },
    },
  );
  await assertSuccess(result.response);
  redirect(`/requirements/${requirementId}?orgId=${encodeURIComponent(orgId)}`);
}

export async function submitRequirementValidationAction(formData: FormData): Promise<void> {
  await requireSession();
  const orgId = String(formData.get("org_id") ?? "");
  const requirementId = String(formData.get("requirement_id") ?? "");
  const client = await getApiClient();
  const result = await client.POST(
    "/api/v1/organizations/{org_id}/requirements/{requirement_id}/submit",
    {
      params: { path: { org_id: orgId, requirement_id: requirementId } },
      headers: { "If-Match": String(formData.get("version") ?? "") },
    },
  );
  await assertSuccess(result.response);
  redirect(`/requirements/${requirementId}?orgId=${encodeURIComponent(orgId)}`);
}

export async function assignRequirementAction(formData: FormData): Promise<void> {
  await requireSession();
  const requirementId = String(formData.get("requirement_id") ?? "");
  const client = await getApiClient();
  const result = await client.POST(
    "/api/v1/experts/requirements/{requirement_id}/assign",
    {
      params: { path: { requirement_id: requirementId } },
      headers: { "If-Match": String(formData.get("version") ?? "") },
    },
  );
  await assertSuccess(result.response);
  redirect(`/experts/requirements/${requirementId}`);
}

export async function addRequirementCommentAction(formData: FormData): Promise<void> {
  await requireSession();
  const requirementId = String(formData.get("requirement_id") ?? "");
  const client = await getApiClient();
  const result = await client.POST(
    "/api/v1/experts/requirements/{requirement_id}/comments",
    {
      params: { path: { requirement_id: requirementId } },
      body: {
        section: parseSummarySection(String(formData.get("section") ?? "")),
        body: String(formData.get("body") ?? ""),
      },
    },
  );
  await assertSuccess(result.response);
  revalidatePath(`/experts/requirements/${requirementId}`);
}

export async function reviewRequirementAction(formData: FormData): Promise<void> {
  await requireSession();
  const requirementId = String(formData.get("requirement_id") ?? "");
  const client = await getApiClient();
  const result = await client.POST(
    "/api/v1/experts/requirements/{requirement_id}/review",
    {
      params: { path: { requirement_id: requirementId } },
      headers: { "If-Match": String(formData.get("version") ?? "") },
      body: {
        decision: parseRequirementDecision(String(formData.get("decision") ?? "")),
        notes: String(formData.get("notes") ?? ""),
      },
    },
  );
  await assertSuccess(result.response);
  redirect("/experts/requirements");
}

function parseList(value: string): string[] {
  return [...new Set(value.split(",").map((item) => item.trim()).filter(Boolean))];
}

function parseAvailability(
  value: string,
): components["schemas"]["FDEProfileUpdate"]["availability"] {
  if (value === "available" || value === "limited" || value === "unavailable") return value;
  throw new Error("Choose a valid availability.");
}

function parseVerificationTrack(
  value: string,
): components["schemas"]["VerificationStatusRead"]["track"] {
  if (value === "identity" || value === "skills_assessment" || value === "product_credential") {
    return value;
  }
  throw new Error("The verification track is invalid.");
}

function parseReviewStatus(value: string): "verified" | "rejected" {
  if (value === "verified" || value === "rejected") return value;
  throw new Error("The verification decision is invalid.");
}

function parseTaxonomyKind(value: string): components["schemas"]["TaxonomyNodeCreate"]["kind"] {
  if (value === "skill" || value === "domain" || value === "product" || value === "role") {
    return value;
  }
  throw new Error("The taxonomy kind is invalid.");
}

function parseSummarySection(
  value: string,
): components["schemas"]["RequirementCommentCreate"]["section"] {
  if (
    value === "problem" ||
    value === "outcome" ||
    value === "scope" ||
    value === "constraints"
  ) {
    return value;
  }
  throw new Error("The summary section is invalid.");
}

function parseRequirementDecision(value: string): "validated" | "changes_requested" {
  if (value === "validated" || value === "changes_requested") return value;
  throw new Error("The validation decision is invalid.");
}
