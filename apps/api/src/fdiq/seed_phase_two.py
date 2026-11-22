from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from fdiq.models import (
    FDEProfile,
    FDEProfileDomain,
    FDEProfileProduct,
    FDEProfileSkill,
    FDEProject,
    FDEVerification,
    FDEVerificationPublicStatus,
    TaxonomyNode,
    User,
)

SYNTHETIC_ENGINEER_COUNT = 320


@dataclass(frozen=True)
class TaxonomySpec:
    kind: str
    slug: str
    name: str
    synonyms: tuple[str, ...] = ()
    parent_slug: str | None = None


TAXONOMY: tuple[TaxonomySpec, ...] = (
    TaxonomySpec("domain", "artificial-intelligence", "Artificial intelligence", ("AI", "ML")),
    TaxonomySpec("domain", "cloud-platforms", "Cloud platforms", ("Cloud infrastructure",)),
    TaxonomySpec("domain", "data-engineering", "Data engineering", ("Data platforms",)),
    TaxonomySpec("domain", "enterprise-software", "Enterprise software", ("Enterprise IT",)),
    TaxonomySpec("domain", "financial-services", "Financial services", ("Fintech",)),
    TaxonomySpec("domain", "healthcare", "Healthcare", ("Health technology", "HealthTech")),
    TaxonomySpec("domain", "manufacturing", "Manufacturing", ("Industry 4.0",)),
    TaxonomySpec("domain", "cybersecurity", "Cybersecurity", ("Information security",)),
    TaxonomySpec("domain", "customer-experience", "Customer experience", ("CX",)),
    TaxonomySpec("domain", "supply-chain", "Supply chain", ("Logistics",)),
    TaxonomySpec("domain", "developer-tools", "Developer tools", ("DevEx",)),
    TaxonomySpec("skill", "python", "Python", ("Python programming",), "artificial-intelligence"),
    TaxonomySpec(
        "skill", "machine-learning", "Machine learning", ("ML",), "artificial-intelligence"
    ),
    TaxonomySpec(
        "skill", "llm-integration", "LLM integration", ("Generative AI",), "artificial-intelligence"
    ),
    TaxonomySpec(
        "skill", "data-modeling", "Data modeling", ("Dimensional modeling",), "data-engineering"
    ),
    TaxonomySpec("skill", "apache-spark", "Apache Spark", ("Spark",), "data-engineering"),
    TaxonomySpec("skill", "postgresql", "PostgreSQL", ("Postgres",), "data-engineering"),
    TaxonomySpec("skill", "aws", "Amazon Web Services", ("AWS",), "cloud-platforms"),
    TaxonomySpec("skill", "azure", "Microsoft Azure", ("Azure",), "cloud-platforms"),
    TaxonomySpec("skill", "google-cloud", "Google Cloud", ("GCP",), "cloud-platforms"),
    TaxonomySpec("skill", "kubernetes", "Kubernetes", ("K8s",), "cloud-platforms"),
    TaxonomySpec("skill", "terraform", "Terraform", ("Infrastructure as code",), "cloud-platforms"),
    TaxonomySpec("skill", "salesforce", "Salesforce", ("SFDC",), "enterprise-software"),
    TaxonomySpec("skill", "servicenow", "ServiceNow", ("ITSM",), "enterprise-software"),
    TaxonomySpec("skill", "sap", "SAP", ("SAP S/4HANA",), "enterprise-software"),
    TaxonomySpec("skill", "react", "React", ("React.js",), "developer-tools"),
    TaxonomySpec("skill", "typescript", "TypeScript", ("TS",), "developer-tools"),
    TaxonomySpec("skill", "api-design", "API design", ("REST APIs",), "developer-tools"),
    TaxonomySpec(
        "skill", "identity-access", "Identity and access management", ("IAM",), "cybersecurity"
    ),
    TaxonomySpec(
        "skill", "threat-modeling", "Threat modeling", ("Security architecture",), "cybersecurity"
    ),
    TaxonomySpec(
        "skill", "data-governance", "Data governance", ("Data quality",), "financial-services"
    ),
    TaxonomySpec(
        "skill",
        "healthcare-interoperability",
        "Healthcare interoperability",
        ("FHIR",),
        "healthcare",
    ),
    TaxonomySpec("skill", "iot", "Industrial IoT", ("IIoT",), "manufacturing"),
    TaxonomySpec(
        "skill",
        "process-automation",
        "Process automation",
        ("Workflow automation",),
        "supply-chain",
    ),
    TaxonomySpec(
        "product", "salesforce-platform", "Salesforce Platform", ("Sales Cloud", "Service Cloud")
    ),
    TaxonomySpec("product", "servicenow-platform", "ServiceNow Platform", ("Now Platform",)),
    TaxonomySpec("product", "sap-s4hana", "SAP S/4HANA", ("S4",)),
    TaxonomySpec("product", "snowflake", "Snowflake", ("Snowflake Data Cloud",)),
    TaxonomySpec("product", "databricks", "Databricks", ("Lakehouse",)),
    TaxonomySpec("product", "amazon-bedrock", "Amazon Bedrock", ("Bedrock",)),
    TaxonomySpec("product", "azure-openai", "Azure OpenAI", ("Azure AI",)),
    TaxonomySpec("product", "kubernetes-product", "Kubernetes", ("K8s",)),
    TaxonomySpec("product", "epic", "Epic", ("Epic EHR",)),
    TaxonomySpec("role", "forward-deployed-engineer", "Forward Deployed Engineer", ("FDE",)),
    TaxonomySpec("role", "solutions-architect", "Solutions Architect", ("SA",)),
    TaxonomySpec("role", "data-engineer", "Data Engineer", ("Analytics Engineer",)),
    TaxonomySpec("role", "platform-engineer", "Platform Engineer", ("DevOps Engineer",)),
    TaxonomySpec("role", "implementation-lead", "Implementation Lead", ("Technical Consultant",)),
)

LOCATIONS = (
    ("North America", "New York, USA", "America/New_York", ("English", "Spanish")),
    ("North America", "Toronto, Canada", "America/Toronto", ("English", "French")),
    ("North America", "Austin, USA", "America/Chicago", ("English", "Spanish")),
    ("North America", "San Francisco, USA", "America/Los_Angeles", ("English", "Mandarin")),
    ("Europe", "London, UK", "Europe/London", ("English", "French")),
    ("Europe", "Berlin, Germany", "Europe/Berlin", ("German", "English")),
    ("Europe", "Amsterdam, Netherlands", "Europe/Amsterdam", ("Dutch", "English")),
    ("Europe", "Warsaw, Poland", "Europe/Warsaw", ("Polish", "English")),
    ("Asia Pacific", "Singapore", "Asia/Singapore", ("English", "Mandarin")),
    ("Asia Pacific", "Bengaluru, India", "Asia/Kolkata", ("English", "Hindi")),
    ("Asia Pacific", "Tokyo, Japan", "Asia/Tokyo", ("Japanese", "English")),
    ("Asia Pacific", "Sydney, Australia", "Australia/Sydney", ("English",)),
    ("Latin America", "Sao Paulo, Brazil", "America/Sao_Paulo", ("Portuguese", "English")),
    ("Latin America", "Mexico City, Mexico", "America/Mexico_City", ("Spanish", "English")),
    ("Middle East & Africa", "Nairobi, Kenya", "Africa/Nairobi", ("English", "Swahili")),
    ("Middle East & Africa", "Dubai, UAE", "Asia/Dubai", ("Arabic", "English")),
)

FIRST_NAMES = (
    "Amina",
    "Andre",
    "Anika",
    "Arjun",
    "Camila",
    "Chen",
    "Daniel",
    "Elena",
    "Fatima",
    "Gabriel",
    "Hana",
    "Idris",
    "Isabel",
    "Jae",
    "Jamal",
    "Jonas",
    "Kavita",
    "Leila",
    "Luca",
    "Mateo",
    "Mei",
    "Nadia",
    "Nikhil",
    "Noah",
    "Olivia",
    "Priya",
    "Rafael",
    "Sofia",
    "Tariq",
    "Yuki",
)
LAST_NAMES = (
    "Ahmed",
    "Alvarez",
    "Bauer",
    "Chen",
    "Costa",
    "Das",
    "Dubois",
    "Fischer",
    "Garcia",
    "Gupta",
    "Hassan",
    "Ivanov",
    "Johnson",
    "Kim",
    "Kowalski",
    "Lee",
    "Martin",
    "Mwangi",
    "Nguyen",
    "Patel",
    "Rossi",
    "Sato",
    "Silva",
    "Singh",
    "Smith",
    "Tanaka",
    "Taylor",
    "Williams",
    "Wilson",
    "Zhang",
)
PROJECTS = (
    (
        "Modernized a regional bank's data platform",
        "Designed a governed analytics foundation used by risk and operations teams.",
    ),
    (
        "Launched an AI support copilot",
        "Integrated retrieval, evaluation, and human review into an enterprise support workflow.",
    ),
    (
        "Connected clinical operations systems",
        "Delivered reliable clinical data exchange with auditable access controls.",
    ),
    (
        "Automated a global service workflow",
        "Reduced manual case handling through an integrated workflow and clear ownership.",
    ),
    (
        "Built a resilient cloud landing zone",
        "Standardized secure deployment patterns across multiple product teams.",
    ),
    (
        "Improved manufacturing visibility",
        "Unified equipment signals and production reporting for plant operations.",
    ),
    (
        "Delivered a customer identity platform",
        "Introduced secure identity flows and migration tooling for a large customer base.",
    ),
    (
        "Established a lakehouse analytics stack",
        "Moved batch workloads to a tested, observable analytics platform.",
    ),
)


async def seed_phase_two(
    session: AsyncSession, *, profile_count: int = SYNTHETIC_ENGINEER_COUNT
) -> None:
    if profile_count < 1:
        raise ValueError("Synthetic profile count must be at least one.")
    existing_nodes = list(await session.scalars(select(TaxonomyNode)))
    nodes = {node.slug: node for node in existing_nodes}
    for spec in TAXONOMY:
        if spec.slug in nodes:
            continue
        parent = nodes.get(spec.parent_slug) if spec.parent_slug else None
        node = TaxonomyNode(
            id=uuid4(),
            kind=spec.kind,
            parent_id=parent.id if parent else None,
            slug=spec.slug,
            name=spec.name,
            description=f"Capability taxonomy entry for {spec.name}.",
            synonyms=list(spec.synonyms),
            is_active=True,
        )
        session.add(node)
        nodes[spec.slug] = node
    await session.flush()

    subjects = [f"synthetic-fde-{index:04d}" for index in range(1, profile_count + 1)]
    existing_users = list(await session.scalars(select(User).where(User.idp_subject.in_(subjects))))
    users = {user.idp_subject: user for user in existing_users}
    for index, subject in enumerate(subjects, start=1):
        if subject in users:
            continue
        user = User(
            id=uuid4(),
            idp_subject=subject,
            email=f"engineer-{index:04d}@synthetic.fdiq.invalid",
            email_verified=True,
            display_name=_engineer_name(index),
            is_synthetic=True,
        )
        session.add(user)
        users[subject] = user
    await session.flush()

    user_ids = [user.id for user in users.values()]
    existing_profiles = set(
        await session.scalars(select(FDEProfile.user_id).where(FDEProfile.user_id.in_(user_ids)))
    )
    skill_nodes = [node for node in nodes.values() if node.kind == "skill"]
    product_nodes = [node for node in nodes.values() if node.kind == "product"]
    domain_nodes = [node for node in nodes.values() if node.kind == "domain"]
    now = datetime.now(UTC)
    for index, subject in enumerate(subjects, start=1):
        user = users[subject]
        if user.id in existing_profiles:
            continue
        rng = random.Random(index * 17 + 2026)
        region, location, timezone, languages = LOCATIONS[(index * 7) % len(LOCATIONS)]
        chosen_skills = rng.sample(skill_nodes, k=rng.randint(4, 7))
        chosen_products = rng.sample(product_nodes, k=rng.randint(1, 3))
        chosen_domains = rng.sample(domain_nodes, k=rng.randint(1, 3))
        project_count = rng.randint(1, 3)
        chosen_projects = rng.sample(PROJECTS, k=project_count)
        headline = f"{chosen_skills[0].name} FDE helping teams ship production systems"
        bio = (
            f"{user.display_name} partners with product and engineering teams to deliver "
            f"{chosen_domains[0].name.lower()} solutions, from discovery through "
            "production rollout."
        )
        search_text = " ".join(
            [
                headline,
                bio,
                location,
                region,
                timezone,
                *languages,
                *[node.name for node in chosen_skills],
                *[synonym for node in chosen_skills for synonym in node.synonyms],
                *[node.name for node in chosen_products],
                *[node.name for node in chosen_domains],
                *[part for project in chosen_projects for part in project],
            ]
        )
        profile_id = uuid4()
        profile = FDEProfile(
            id=profile_id,
            user_id=user.id,
            display_name=user.display_name,
            headline=headline,
            bio=bio,
            location=location,
            region=region,
            timezone=timezone,
            languages=list(languages),
            availability=rng.choice(("available", "limited", "unavailable")),
            capacity_hours=rng.choice((10, 20, 30, 40)),
            engagement_preferences=rng.sample(
                ["On-site", "Hybrid", "Remote", "Short-term", "Long-term"], k=2
            ),
            status="published",
            completeness=rng.randint(75, 100),
            version=1,
            is_synthetic=True,
            search_text=search_text,
            published_at=now - timedelta(days=rng.randint(0, 365)),
        )
        session.add(profile)
        session.add_all(
            [
                FDEProfileSkill(
                    profile_id=profile_id,
                    taxonomy_id=node.id,
                    proficiency=rng.randint(3, 5),
                    evidence="Synthetic sample experience; no real person or project.",
                )
                for node in chosen_skills
            ]
        )
        session.add_all(
            [
                FDEProfileProduct(profile_id=profile_id, taxonomy_id=node.id)
                for node in chosen_products
            ]
        )
        session.add_all(
            [
                FDEProfileDomain(profile_id=profile_id, taxonomy_id=node.id)
                for node in chosen_domains
            ]
        )
        session.add_all(
            [
                FDEProject(
                    id=uuid4(),
                    profile_id=profile_id,
                    title=title,
                    summary=summary,
                    role="Forward Deployed Engineer",
                    technologies=[node.name for node in chosen_skills[:3]],
                    is_synthetic=True,
                )
                for title, summary in chosen_projects
            ]
        )
        identity_status = "verified" if rng.random() < 0.42 else "not_started"
        for track in ("identity", "skills_assessment", "product_credential"):
            track_status = (
                identity_status
                if track == "identity"
                else ("verified" if rng.random() < 0.24 else "not_started")
            )
            expires_at = now + timedelta(days=365) if track_status == "verified" else None
            session.add(
                FDEVerification(
                    id=uuid4(),
                    user_id=user.id,
                    track=track,
                    status=track_status,
                    expires_at=expires_at,
                    is_synthetic=True,
                )
            )
            session.add(
                FDEVerificationPublicStatus(
                    user_id=user.id,
                    track=track,
                    status=track_status,
                    expires_at=expires_at,
                )
            )
    await session.flush()


def _engineer_name(index: int) -> str:
    first = FIRST_NAMES[(index * 11) % len(FIRST_NAMES)]
    last = LAST_NAMES[(index * 13 + index // len(FIRST_NAMES)) % len(LAST_NAMES)]
    return f"{first} {last}"
