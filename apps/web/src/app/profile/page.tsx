import { getLocale, getTranslations } from "next-intl/server";
import Link from "next/link";
import { redirect } from "next/navigation";
import { auth } from "@/auth";
import {
  publishFDEProfileAction,
  saveFDEProfileAction,
  uploadVerificationEvidenceAction,
} from "@/app/actions";
import { Button, Card, Input, Select } from "@/components/ui";
import { getApiClient } from "@/lib/api";
import type { components } from "@/lib/api-types";

type VerificationTrack = components["schemas"]["VerificationStatusRead"]["track"];

const verificationTracks: Array<{ id: VerificationTrack; label: string }> = [
  { id: "identity", label: "identityTrack" },
  { id: "skills_assessment", label: "skillsTrack" },
  { id: "product_credential", label: "productTrack" },
];

export default async function FDEProfilePage({
  searchParams,
}: {
  searchParams: Promise<{ saved?: string; published?: string; verificationSubmitted?: string }>;
}) {
  const session = await auth();
  if (!session) redirect("/");
  if (session.error === "RefreshTokenError") {
    throw new Error("Your identity session expired. Sign in again to continue.");
  }
  if (session.user.role !== "fde") redirect(`/workspace/${session.user.role}`);

  const client = await getApiClient();
  const [profileResult, skillsResult, domainsResult, productsResult, verificationsResult] =
    await Promise.all([
      client.GET("/api/v1/fde/profile"),
      client.GET("/api/v1/taxonomy", { params: { query: { kind: "skill" } } }),
      client.GET("/api/v1/taxonomy", { params: { query: { kind: "domain" } } }),
      client.GET("/api/v1/taxonomy", { params: { query: { kind: "product" } } }),
      client.GET("/api/v1/fde/profile/verifications"),
    ]);
  if (
    !profileResult.response.ok ||
    !profileResult.data ||
    !skillsResult.response.ok ||
    !skillsResult.data ||
    !domainsResult.response.ok ||
    !domainsResult.data ||
    !productsResult.response.ok ||
    !productsResult.data ||
    !verificationsResult.response.ok ||
    !verificationsResult.data
  ) {
    throw new Error("Unable to load your FDE profile.");
  }

  const profile = profileResult.data;
  const skillNodes = skillsResult.data;
  const domainNodes = domainsResult.data;
  const productNodes = productsResult.data;
  const skillById = new Map(profile.skills.map((skill) => [skill.taxonomy_id, skill]));
  const domainIds = new Set(profile.domains.map((node) => node.id));
  const productIds = new Set(profile.products.map((node) => node.id));
  const params = await searchParams;
  const locale = await getLocale();
  const t = await getTranslations("phase2");
  const projects =
    profile.projects.length < 8
      ? [...profile.projects, { title: "", summary: "", role: "", technologies: [] }]
      : profile.projects;
  const statusText = (status: string) => {
    const labels: Record<string, string> = {
      not_started: "notStarted",
      pending: "pending",
      verified: "verified",
      rejected: "rejected",
      expired: "expired",
    };
    return t(labels[status] ?? "notStarted");
  };

  return (
    <main className="shell">
      <header className="topbar">
        <Link className="wordmark" href="/">FDIQ<span>.</span></Link>
        <nav aria-label="Profile navigation">
          <Link href="/engineers">{t("discoveryTitle")}</Link>
          <Link href="/">{t("profileEyebrow")}</Link>
        </nav>
      </header>
      <section>
        <p className="eyebrow">{t("profileEyebrow")}</p>
        <h1>{t("profileTitle")}</h1>
        <p className="muted">{t("profileDescription")}</p>
        {params.saved === "1" && <p role="status">{t("profileSaved")}</p>}
        {params.published === "1" && <p role="status">{t("profilePublished")}</p>}
        {params.verificationSubmitted === "1" && <p role="status">{t("evidenceSubmitted")}</p>}
        <div className="profile-progress">
          <label htmlFor="profile-completeness">{t("profileCompleteness")}: {profile.completeness}%</label>
          <progress id="profile-completeness" max={100} value={profile.completeness} />
          <span className="chip">{profile.status === "published" ? t("publishedStatus") : t("draftStatus")}</span>
        </div>
      </section>

      <Card>
        <form action={saveFDEProfileAction} className="form-stack">
          <input type="hidden" name="version" value={profile.version} />
          <label htmlFor="headline">{t("profileHeadline")}</label>
          <Input id="headline" name="headline" defaultValue={profile.headline} required minLength={3} />
          <label htmlFor="bio">{t("profileBio")}</label>
          <textarea id="bio" name="bio" className="textarea" defaultValue={profile.bio} required minLength={20} />
          <div className="field-grid">
            <label>{t("profileLocation")}<Input name="location" defaultValue={profile.location} required /></label>
            <label>{t("profileRegion")}<Input name="region" defaultValue={profile.region} required /></label>
            <label>{t("profileTimezone")}<Input name="timezone" defaultValue={profile.timezone} required /></label>
            <label>{t("profileLanguages")}<Input name="languages" defaultValue={profile.languages.join(", ")} required /></label>
            <label>
              {t("profileAvailability")}
              <Select name="availability" defaultValue={profile.availability}>
                <option value="available">{t("available")}</option>
                <option value="limited">{t("limited")}</option>
                <option value="unavailable">{t("unavailable")}</option>
              </Select>
            </label>
            <label>
              {t("profileCapacity")}
              <Input name="capacity_hours" type="number" min={0} max={60} defaultValue={profile.capacity_hours} required />
            </label>
          </div>
          <label htmlFor="engagement-preferences">{t("engagementPreferences")}</label>
          <Input
            id="engagement-preferences"
            name="engagement_preferences"
            defaultValue={profile.engagement_preferences.join(", ")}
            required
          />

          <fieldset className="taxonomy-picker">
            <legend>{t("selectSkills")}</legend>
            <div className="taxonomy-options">
              {skillNodes.map((node) => {
                const current = skillById.get(node.id);
                return (
                  <div className="taxonomy-option" key={node.id}>
                    <label>
                      <input type="checkbox" name="skill_id" value={node.id} defaultChecked={Boolean(current)} />
                      {node.name}
                    </label>
                    <label>
                      <span className="sr-only">{t("proficiency")}: {node.name}</span>
                      <Select name={`skill_proficiency_${node.id}`} defaultValue={current?.proficiency ?? 3}>
                        {[1, 2, 3, 4, 5].map((level) => <option key={level} value={level}>{level}</option>)}
                      </Select>
                    </label>
                    <label>
                      <span className="sr-only">{t("evidence")}: {node.name}</span>
                      <Input
                        name={`skill_evidence_${node.id}`}
                        defaultValue={current?.evidence ?? ""}
                        placeholder={t("evidence")}
                      />
                    </label>
                  </div>
                );
              })}
            </div>
          </fieldset>

          <fieldset className="taxonomy-picker">
            <legend>{t("selectDomains")}</legend>
            <div className="taxonomy-options taxonomy-options-compact">
              {domainNodes.map((node) => (
                <label key={node.id}>
                  <input type="checkbox" name="domain_id" value={node.id} defaultChecked={domainIds.has(node.id)} />
                  {node.name}
                </label>
              ))}
            </div>
          </fieldset>

          <fieldset className="taxonomy-picker">
            <legend>{t("selectProducts")}</legend>
            <div className="taxonomy-options taxonomy-options-compact">
              {productNodes.map((node) => (
                <label key={node.id}>
                  <input type="checkbox" name="product_id" value={node.id} defaultChecked={productIds.has(node.id)} />
                  {node.name}
                </label>
              ))}
            </div>
          </fieldset>

          <fieldset className="taxonomy-picker">
            <legend>{t("projectsHeading")}</legend>
            <div className="project-fields">
              {projects.map((project, index) => (
                <div className="project-form" key={`${project.title}-${index}`}>
                  <label>{t("projectTitle")}<Input name="project_title" defaultValue={project.title} /></label>
                  <label>{t("projectSummary")}<textarea name="project_summary" className="textarea" defaultValue={project.summary} /></label>
                  <label>{t("projectRole")}<Input name="project_role" defaultValue={project.role} /></label>
                  <label>{t("projectTechnologies")}<Input name="project_technologies" defaultValue={project.technologies?.join(", ") ?? ""} /></label>
                </div>
              ))}
            </div>
          </fieldset>

          <Button type="submit">{t("saveDraft")}</Button>
        </form>
        <form action={publishFDEProfileAction} className="publish-form">
          <input type="hidden" name="version" value={profile.version} />
          <Button variant="quiet" type="submit">{t("publishProfile")}</Button>
        </form>
      </Card>

      <section className="verification-section">
        <p className="eyebrow">{t("verificationHeading")}</p>
        <h2>{t("verificationDescription")}</h2>
        <div className="verification-grid">
          {verificationTracks.map(({ id, label }) => {
            const verification = verificationsResult.data.find((item) => item.track === id);
            return (
              <Card key={id}>
                <h3>{t(label)}</h3>
                <p className="chip" role="status">{statusText(verification?.status ?? "not_started")}</p>
                {verification?.expires_at && (
                  <p className="muted">
                    {t("expiresAt", {
                      date: new Date(verification.expires_at).toLocaleDateString(locale, {
                        timeZone: profile.timezone,
                      }),
                    })}
                  </p>
                )}
                <form action={uploadVerificationEvidenceAction.bind(null, id)} className="form-stack">
                  <label>{t("chooseEvidence")}
                    <Input name="evidence" type="file" accept=".pdf,.png,.jpg,.jpeg,.txt,application/pdf,image/png,image/jpeg,text/plain" required />
                  </label>
                  <Button variant="quiet" type="submit">{t("submitEvidence")}</Button>
                </form>
              </Card>
            );
          })}
        </div>
      </section>
    </main>
  );
}
