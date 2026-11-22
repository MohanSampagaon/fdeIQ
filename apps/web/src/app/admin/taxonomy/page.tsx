import { getTranslations } from "next-intl/server";
import Link from "next/link";
import { redirect } from "next/navigation";
import { auth } from "@/auth";
import { createTaxonomyAction, updateTaxonomyAction } from "@/app/actions";
import { Button, Card, Input, Select } from "@/components/ui";
import { getApiClient } from "@/lib/api";

export default async function TaxonomyAdminPage() {
  const session = await auth();
  if (!session) redirect("/");
  if (session.error === "RefreshTokenError") {
    throw new Error("Your identity session expired. Sign in again to continue.");
  }
  if (session.user.role !== "admin") redirect("/");
  const client = await getApiClient();
  const result = await client.GET("/api/v1/taxonomy/admin");
  if (!result.response.ok || !result.data) {
    throw new Error(`Unable to load taxonomy (${result.response.status}).`);
  }
  const t = await getTranslations("phase2");
  const kindLabels: Record<string, string> = {
    skill: "taxonomySkill",
    domain: "taxonomyDomain",
    product: "taxonomyProduct",
    role: "taxonomyRole",
  };

  return (
    <main className="shell">
      <header className="topbar">
        <Link className="wordmark" href="/">FDIQ<span>.</span></Link>
        <nav aria-label={t("taxonomyEyebrow")}>
          <Link href="/">{t("taxonomyEyebrow")}</Link>
          <Link href="/engineers">{t("discoverEngineers")}</Link>
        </nav>
      </header>
      <section>
        <p className="eyebrow">{t("taxonomyEyebrow")}</p>
        <h1>{t("taxonomyTitle")}</h1>
        <p className="muted">{t("taxonomyDescription")}</p>
      </section>
      <Card>
        <form action={createTaxonomyAction} className="form-stack">
          <h2>{t("createTaxonomyNode")}</h2>
          <label htmlFor="taxonomy-kind">{t("taxonomyKind")}</label>
          <Select id="taxonomy-kind" name="kind" required>
            {Object.entries(kindLabels).map(([kind, label]) => <option key={kind} value={kind}>{t(label)}</option>)}
          </Select>
          <label htmlFor="taxonomy-parent">{t("taxonomyParent")}</label>
          <Select id="taxonomy-parent" name="parent_id" defaultValue="">
            <option value="">{t("noParent")}</option>
            {result.data.filter((node) => node.is_active).map((node) => (
              <option key={node.id} value={node.id}>{node.name} · {t(kindLabels[node.kind] ?? "taxonomySkill")}</option>
            ))}
          </Select>
          <label htmlFor="taxonomy-slug">{t("slug")}</label>
          <Input id="taxonomy-slug" name="slug" minLength={2} maxLength={100} pattern="[a-z0-9]+(?:-[a-z0-9]+)*" required />
          <label htmlFor="taxonomy-name">{t("name")}</label>
          <Input id="taxonomy-name" name="name" minLength={2} maxLength={160} required />
          <label htmlFor="taxonomy-description">{t("description")}</label>
          <Input id="taxonomy-description" name="description" maxLength={2000} />
          <label htmlFor="taxonomy-synonyms">{t("synonyms")}</label>
          <Input id="taxonomy-synonyms" name="synonyms" />
          <Button type="submit">{t("createTaxonomyNode")}</Button>
        </form>
      </Card>
      <section className="taxonomy-admin-list">
        <h2>{t("taxonomyTitle")}</h2>
        {result.data.length === 0 && <p>{t("noTaxonomy")}</p>}
        {result.data.map((node) => (
          <Card key={node.id}>
            <form action={updateTaxonomyAction} className="form-stack">
              <input type="hidden" name="node_id" value={node.id} />
              <p className="eyebrow">{t(kindLabels[node.kind] ?? "taxonomySkill")}</p>
              <h3>{node.name}</h3>
              <p className="muted">{node.slug}</p>
              <label>{t("name")}<Input name="name" defaultValue={node.name} required minLength={2} maxLength={160} /></label>
              <label>{t("description")}<Input name="description" defaultValue={node.description} maxLength={2000} /></label>
              <label>{t("synonyms")}<Input name="synonyms" defaultValue={node.synonyms.join(", ")} /></label>
              <label className="checkbox-label">
                <input type="checkbox" name="is_active" defaultChecked={node.is_active} />
                {node.is_active ? t("active") : t("inactive")}
              </label>
              <Button variant="quiet" type="submit">{t("updateTaxonomyNode")}</Button>
            </form>
          </Card>
        ))}
      </section>
    </main>
  );
}
