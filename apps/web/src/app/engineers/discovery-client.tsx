"use client";

import { useTranslations } from "next-intl";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState, useTransition } from "react";
import type { components } from "@/lib/api-types";
import { Button, Card, Select } from "@/components/ui";

type DiscoveryPage = components["schemas"]["DiscoveryPage"];
type DiscoveryFacets = components["schemas"]["DiscoveryFacets"];
type DiscoveryProfile = components["schemas"]["DiscoveryProfileRead"];

export function DiscoveryClient({
  initialPage,
  facets,
}: {
  initialPage: DiscoveryPage;
  facets: DiscoveryFacets;
}) {
  const t = useTranslations("phase2");
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const serializedSearch = searchParams.toString();
  const [results, setResults] = useState(initialPage);
  const [loading, setLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState(false);
  const [isPending, startTransition] = useTransition();
  const firstRender = useRef(true);

  useEffect(() => {
    if (firstRender.current) {
      firstRender.current = false;
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    setError(false);
    void fetch(`/api/discovery/engineers?${serializedSearch}`, {
      signal: controller.signal,
      cache: "no-store",
    })
      .then(async (response) => {
        if (!response.ok) throw new Error("Discovery request failed.");
        return (await response.json()) as DiscoveryPage;
      })
      .then(setResults)
      .catch((cause: unknown) => {
        if (cause instanceof DOMException && cause.name === "AbortError") return;
        setError(true);
      })
      .finally(() => setLoading(false));
    return () => controller.abort();
  }, [serializedSearch]);

  function applyFilters(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const next = new URLSearchParams();
    for (const field of ["query", "availability", "region", "timezone", "sort"]) {
      const value = String(data.get(field) ?? "").trim();
      if (value) next.set(field, value);
    }
    for (const field of ["skill", "domain", "product"]) {
      for (const value of data.getAll(field)) {
        if (typeof value === "string" && value) next.append(field, value);
      }
    }
    if (data.get("verified_only") === "on") next.set("verified_only", "true");
    startTransition(() => {
      router.replace(`${pathname}?${next.toString()}`, { scroll: false });
    });
  }

  function clearFilters() {
    startTransition(() => router.replace(pathname, { scroll: false }));
  }

  async function loadMore() {
    if (!results.next_cursor) return;
    setLoadingMore(true);
    setError(false);
    const next = new URLSearchParams(serializedSearch);
    next.set("cursor", results.next_cursor);
    try {
      const response = await fetch(`/api/discovery/engineers?${next.toString()}`, {
        cache: "no-store",
      });
      if (!response.ok) throw new Error("Discovery request failed.");
      const page = (await response.json()) as DiscoveryPage;
      setResults((current) => ({
        ...page,
        items: [...current.items, ...page.items],
      }));
    } catch {
      setError(true);
    } finally {
      setLoadingMore(false);
    }
  }

  const identityLabel = (profile: DiscoveryProfile) => {
    const labels: Record<string, string> = {
      verified: "identityVerified",
      pending: "identityPending",
      rejected: "identityRejected",
      expired: "identityExpired",
      not_started: "identitySelfDeclared",
    };
    return t(labels[profile.identity_status] ?? "identitySelfDeclared");
  };
  const currentSkills = searchParams.getAll("skill");
  const currentDomains = searchParams.getAll("domain");
  const currentProducts = searchParams.getAll("product");
  const hasFilters = serializedSearch.length > 0;

  return (
    <div className="discovery-layout">
      <form className="discovery-filters" onSubmit={applyFilters} key={serializedSearch}>
        <label htmlFor="engineer-search">{t("searchLabel")}</label>
        <input
          id="engineer-search"
          className="input"
          name="query"
          type="search"
          defaultValue={searchParams.get("query") ?? ""}
          placeholder={t("searchPlaceholder")}
        />
        <label htmlFor="skill-filter">{t("skills")}</label>
        <Select id="skill-filter" name="skill" multiple defaultValue={currentSkills}>
          {facets.skills.map((node) => <option key={node.id} value={node.id}>{node.name}</option>)}
        </Select>
        <label htmlFor="domain-filter">{t("domains")}</label>
        <Select id="domain-filter" name="domain" multiple defaultValue={currentDomains}>
          {facets.domains.map((node) => <option key={node.id} value={node.id}>{node.name}</option>)}
        </Select>
        <label htmlFor="product-filter">{t("products")}</label>
        <Select id="product-filter" name="product" multiple defaultValue={currentProducts}>
          {facets.products.map((node) => <option key={node.id} value={node.id}>{node.name}</option>)}
        </Select>
        <label htmlFor="availability-filter">{t("availability")}</label>
        <Select id="availability-filter" name="availability" defaultValue={searchParams.get("availability") ?? ""}>
          <option value="">{t("anyAvailability")}</option>
          <option value="available">{t("available")}</option>
          <option value="limited">{t("limited")}</option>
          <option value="unavailable">{t("unavailable")}</option>
        </Select>
        <label htmlFor="region-filter">{t("region")}</label>
        <Select id="region-filter" name="region" defaultValue={searchParams.get("region") ?? ""}>
          <option value="">{t("anyRegion")}</option>
          {facets.regions.map((region) => <option key={region} value={region}>{region}</option>)}
        </Select>
        <label htmlFor="timezone-filter">{t("timezone")}</label>
        <Select id="timezone-filter" name="timezone" defaultValue={searchParams.get("timezone") ?? ""}>
          <option value="">{t("anyTimezone")}</option>
          {facets.timezones.map((timezone) => <option key={timezone} value={timezone}>{timezone}</option>)}
        </Select>
        <label htmlFor="sort-filter">{t("sort")}</label>
        <Select id="sort-filter" name="sort" defaultValue={searchParams.get("sort") ?? "relevance"}>
          <option value="relevance">{t("relevance")}</option>
          <option value="recent">{t("recent")}</option>
          <option value="completeness">{t("sortCompleteness")}</option>
        </Select>
        <label className="checkbox-label">
          <input type="checkbox" name="verified_only" defaultChecked={searchParams.get("verified_only") === "true"} />
          {t("verifiedOnly")}
        </label>
        <div className="form-stack">
          <Button type="submit" disabled={isPending}>{t("applyFilters")}</Button>
          {hasFilters && <Button variant="quiet" type="button" onClick={clearFilters}>{t("clearFilters")}</Button>}
        </div>
      </form>

      <section aria-live="polite" aria-busy={loading}>
        <p className="muted">{t("resultsCount", { count: results.total })}</p>
        {error && <p role="alert">{t("emptyDescription")}</p>}
        {loading ? (
          <div className="engineer-results" aria-label={t("loadingResults")}>
            {Array.from({ length: 6 }, (_, index) => (
              <div className="card skeleton" aria-hidden="true" key={index} />
            ))}
          </div>
        ) : results.items.length === 0 ? (
          <Card>
            <h2>{t("emptyTitle")}</h2>
            <p className="muted">{t("emptyDescription")}</p>
          </Card>
        ) : (
          <>
            <div className="engineer-results">
              {results.items.map((profile) => (
                <EngineerCard
                  key={profile.user_id}
                  profile={profile}
                  identityLabel={identityLabel(profile)}
                  t={t}
                />
              ))}
            </div>
            {results.next_cursor && (
              <div className="load-more">
                <Button type="button" variant="quiet" onClick={() => void loadMore()} disabled={loadingMore}>
                  {loadingMore ? t("loadingMore") : t("loadMore")}
                </Button>
              </div>
            )}
          </>
        )}
      </section>
    </div>
  );
}

function EngineerCard({
  profile,
  identityLabel,
  t,
}: {
  profile: DiscoveryProfile;
  identityLabel: string;
  t: ReturnType<typeof useTranslations<"phase2">>;
}) {
  return (
    <Card>
      <div className="engineer-card-header">
        <div>
          <p className="eyebrow">{profile.region} · {profile.timezone}</p>
          <h2>{profile.display_name}</h2>
          <p className="muted">{profile.headline}</p>
        </div>
        <span className={`status-badge status-${profile.identity_status}`}>{identityLabel}</span>
      </div>
      <p>{profile.bio}</p>
      <p className="muted">{profile.location} · {profile.languages.join(", ")}</p>
      <p className="muted">{t("capacityHours", { hours: profile.capacity_hours })}</p>
      {profile.is_synthetic && <span className="chip">{t("syntheticLabel")}</span>}
      {profile.skills.length > 0 && (
        <section>
          <h3>{t("skillsHeading")}</h3>
          <ul className="chip-list">
            {profile.skills.map((skill) => (
              <li className="chip" key={skill.id}>{skill.name} · {skill.proficiency}/5</li>
            ))}
          </ul>
        </section>
      )}
      {profile.products.length > 0 && (
        <section>
          <h3>{t("productsHeading")}</h3>
          <ul className="chip-list">{profile.products.map((product) => <li className="chip" key={product}>{product}</li>)}</ul>
        </section>
      )}
      {profile.projects.length > 0 && (
        <section>
          <h3>{t("projects")}</h3>
          <ul className="project-summary-list">
            {profile.projects.map((project) => (
              <li key={`${project.title}-${project.summary}`}>
                <strong>{project.title}</strong>
                <p className="muted">{project.summary}</p>
              </li>
            ))}
          </ul>
        </section>
      )}
      <p className="muted">{t("profileCompleteness", { percent: profile.completeness })}</p>
    </Card>
  );
}
