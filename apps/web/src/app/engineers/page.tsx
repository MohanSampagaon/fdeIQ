import { getTranslations } from "next-intl/server";
import Link from "next/link";
import { redirect } from "next/navigation";
import { Suspense } from "react";
import { auth } from "@/auth";
import { Card } from "@/components/ui";
import { DiscoveryClient } from "@/app/engineers/discovery-client";
import { getApiClient } from "@/lib/api";
import type { components } from "@/lib/api-types";

type SearchParams = Record<string, string | string[] | undefined>;

function listParam(value: string | string[] | undefined): string[] {
  if (Array.isArray(value)) return value;
  return value ? [value] : [];
}

function singleParam(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

export default async function EngineersPage({
  searchParams,
}: {
  searchParams: Promise<SearchParams>;
}) {
  const session = await auth();
  if (!session) redirect("/");
  if (session.error === "RefreshTokenError") {
    throw new Error("Your identity session expired. Sign in again to continue.");
  }
  const params = await searchParams;
  const client = await getApiClient();
  const [results, facets] = await Promise.all([
    client.GET("/api/v1/discovery/engineers", {
      params: {
        query: {
          query: singleParam(params.query),
          skill: listParam(params.skill),
          domain: listParam(params.domain),
          product: listParam(params.product),
          availability: singleParam(params.availability),
          region: singleParam(params.region),
          timezone: singleParam(params.timezone),
          verified_only: singleParam(params.verified_only) === "true",
          sort: singleParam(params.sort) ?? "relevance",
          limit: 20,
          cursor: singleParam(params.cursor),
        },
      },
    }),
    client.GET("/api/v1/discovery/facets"),
  ]);
  if (
    !results.response.ok ||
    !results.data ||
    !facets.response.ok ||
    !facets.data
  ) {
    throw new Error("Unable to load engineer discovery.");
  }
  const t = await getTranslations("phase2");
  return (
    <main className="shell">
      <header className="topbar">
        <Link className="wordmark" href="/">FDIQ<span>.</span></Link>
        <nav aria-label="Discovery navigation">
          <Link href="/">{t("profileEyebrow")}</Link>
        </nav>
      </header>
      <section>
        <p className="eyebrow">{t("discoveryEyebrow")}</p>
        <h1>{t("discoveryTitle")}</h1>
        <p className="muted">{t("discoveryDescription")}</p>
      </section>
      <Suspense fallback={<Card><div className="skeleton" aria-label={t("loadingResults")} /></Card>}>
        <DiscoveryClient
          initialPage={results.data as components["schemas"]["DiscoveryPage"]}
          facets={facets.data as components["schemas"]["DiscoveryFacets"]}
        />
      </Suspense>
    </main>
  );
}
