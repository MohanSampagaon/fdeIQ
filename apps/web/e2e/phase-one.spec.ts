import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

async function signIn(page: Page, username: string, password: string): Promise<void> {
  await page.getByRole("button", { name: "Sign in" }).first().click();
  await page.locator("#username").fill(username);
  await page.locator("#password").fill(password);
  await page.locator("#kc-login").click();
}

interface MailpitMessage {
  ID: string;
  To?: Array<{ Address?: string }>;
}

async function findMailLink(
  page: Page,
  recipient: string,
  pathFragment: string,
): Promise<string | null> {
  const listResponse = await page.request.get(
    "http://127.0.0.1:8025/api/v1/messages?limit=100",
  );
  if (!listResponse.ok()) return null;
  const list = (await listResponse.json()) as { messages?: MailpitMessage[] };
  for (const message of list.messages ?? []) {
    if (!message.To?.some((address) => address.Address === recipient)) continue;
    const detailResponse = await page.request.get(
      `http://127.0.0.1:8025/api/v1/message/${message.ID}`,
    );
    if (!detailResponse.ok()) continue;
    const detail = (await detailResponse.json()) as { Text?: string; HTML?: string };
    const body = `${detail.Text ?? ""}\n${detail.HTML ?? ""}`.replaceAll("&amp;", "&");
    const match = body.match(
      new RegExp(`https?://localhost:(?:3000|8080)/[^\\s"'<>]*${pathFragment}[^\\s"'<>]*`),
    );
    if (match) return match[0];
  }
  return null;
}

test("a new customer registers and creates an organization", async ({ page }) => {
  const username = `phase1-${Date.now()}`;
  const email = `${username}@example.test`;
  await page.goto("/");
  await page.getByRole("button", { name: "Create account" }).first().click();
  await page.getByRole("link", { name: /register/i }).click();
  await page.locator("#firstName").fill("Taylor");
  await page.locator("#lastName").fill("Customer");
  await page.locator("#email").fill(email);
  await page.locator("#username").fill(username);
  await page.locator("#password").fill("Signup123!");
  await page.locator("#password-confirm").fill("Signup123!");
  await page.locator("#kc-register").click();

  let verificationUrl: string | null = null;
  await expect.poll(async () => {
    verificationUrl = await findMailLink(
      page,
      email,
      "/login-actions/action-token",
    );
    return verificationUrl;
  }).not.toBeNull();
  if (!verificationUrl) throw new Error("The Keycloak verification email was not received.");
  await page.goto(verificationUrl);
  if (await page.locator("#username").count() > 0) {
    await page.locator("#username").fill(username);
    await page.locator("#password").fill("Signup123!");
    await page.locator("#kc-login").click();
  }
  await expect(
    page.getByRole("heading", { name: "Set up your organization" }),
  ).toBeVisible();
  const onboardingA11y = await new AxeBuilder({ page }).analyze();
  expect(onboardingA11y.violations).toEqual([]);
  await page.getByLabel("Organization name").fill(`${username} Org`);
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByText(`${username} Org`)).toBeVisible();
});

test("an owner invites a teammate and a different role cannot open admin pages", async ({
  page,
}) => {
  await page.goto("/");
  await signIn(page, "customer", "Customer123!");
  await page.goto("/onboarding");
  await page.getByLabel("Organization name").fill("Invitation Journey Org");
  await page.getByRole("button", { name: "Create organization" }).click();

  await page.goto("/workspace/customer");
  const workspaceA11y = await new AxeBuilder({ page }).analyze();
  expect(workspaceA11y.violations).toEqual([]);
  await page.getByLabel("Teammate email").fill("fde@fdiq.local");
  await page.getByRole("button", { name: "Send invitation" }).click();

  let invitationUrl: string | null = null;
  await expect.poll(async () => {
    invitationUrl = await findMailLink(
      page,
      "fde@fdiq.local",
      "/invite/",
    );
    return invitationUrl;
  }).not.toBeNull();
  if (!invitationUrl) throw new Error("The invitation email was not received.");

  await page.goto("/");
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.goto(invitationUrl);
  const invitationA11y = await new AxeBuilder({ page }).analyze();
  expect(invitationA11y.violations).toEqual([]);
  await signIn(page, "fde", "Fde123456!");
  await page.getByRole("button", { name: "Accept invitation" }).click();
  await expect(page.getByText("Invitation Journey Org")).toBeVisible();

  await page.goto("/admin/audit");
  await expect(page.getByText(/could not be found/i)).toBeVisible();
});

test("each seeded platform role can open only its own workspace", async ({ page }) => {
  const roleJourneys = [
    { role: "customer", username: "customer", password: "Customer123!", heading: "Your requirements" },
    { role: "fde", username: "fde", password: "Fde123456!", heading: "Your FDE profile" },
    { role: "expert", username: "expert", password: "Expert123!", heading: "Expert review queue" },
    { role: "admin", username: "admin", password: "Admin123456!", heading: "Platform overview" },
  ];

  for (const journey of roleJourneys) {
    await page.goto("/");
    await signIn(page, journey.username, journey.password);
    for (const candidate of roleJourneys) {
      await page.goto(`/workspace/${candidate.role}`);
      if (candidate.role === journey.role) {
        await expect(page.getByRole("heading", { name: journey.heading })).toBeVisible();
      } else {
        await expect(page.getByText(/could not be found/i)).toBeVisible();
      }
    }

    await page.goto("/");
    await page.getByRole("button", { name: "Sign out" }).click();
  }
});

test("an FDE publishes a profile, an expert verifies it, and customers see only the status", async ({
  page,
}) => {
  const searchMarker = `Nebula${Date.now()}`;
  await page.goto("/");
  await signIn(page, "fde", "Fde123456!");
  await page.goto("/profile");
  await expect(page.getByRole("heading", { name: "Build your FDE profile" })).toBeVisible();
  const profileA11y = await new AxeBuilder({ page }).analyze();
  expect(profileA11y.violations).toEqual([]);

  await page.getByLabel("Professional headline").fill(`${searchMarker} forward deployed engineer`);
  await page.getByLabel("About you").fill(
    `I help product teams ship reliable production systems. ${searchMarker}`,
  );
  await page.getByLabel("Location").fill("London, UK");
  await page.getByLabel("Region").fill("Europe");
  await page.getByLabel("Timezone (IANA)").fill("Europe/London");
  await page.getByLabel("Languages (comma-separated)").fill("English, French");
  await page.getByLabel("Engagement preferences (comma-separated)").fill("Remote, Long-term");
  await page.getByLabel("Capacity hours per week").fill("30");
  await page.getByRole("checkbox", { name: "Python" }).check();
  await page.getByRole("checkbox", { name: "PostgreSQL" }).check();
  await page.getByRole("checkbox", { name: "Apache Spark" }).check();
  await page.getByRole("checkbox", { name: "Data engineering" }).check();
  await page.getByRole("checkbox", { name: "Snowflake" }).check();
  await page.getByLabel("Experience evidence (private to you and reviewers): Python").fill(
    "PRIVATE_EVIDENCE_MARKER",
  );
  await page.getByLabel("Project title").first().fill("Regional analytics launch");
  await page.getByLabel("Project summary").first().fill(
    "Launched an analytics platform with governed production data workflows.",
  );
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect(page.getByText("Profile saved as a draft.")).toBeVisible();
  await page.getByRole("button", { name: "Publish profile" }).click();
  await expect(page.getByText("Your profile is published and discoverable.")).toBeVisible();

  const pdf = Buffer.from("%PDF-1.4\nSynthetic verification evidence\n");
  await page.locator('input[name="evidence"]').first().setInputFiles({
    name: "identity-proof.pdf",
    mimeType: "application/pdf",
    buffer: pdf,
  });
  await page.getByRole("button", { name: "Submit for review" }).first().click();
  await expect(page.getByText("Evidence submitted for review.")).toBeVisible();

  await page.goto("/");
  await page.getByRole("button", { name: "Sign out" }).click();
  await signIn(page, "expert", "Expert123!");
  await page.goto("/experts/verifications");
  const reviewerA11y = await new AxeBuilder({ page }).analyze();
  expect(reviewerA11y.violations).toEqual([]);
  const reviewCard = page.locator(".card").filter({ hasText: searchMarker });
  await expect(reviewCard.getByRole("link", { name: "Review evidence" })).toBeVisible();
  await expect(reviewCard.getByRole("button", { name: "Verify" })).toBeVisible();
  await reviewCard.getByRole("button", { name: "Verify" }).click();
  await expect(page.getByText("There are no pending verification requests.")).toBeVisible();

  await page.goto("/");
  await page.getByRole("button", { name: "Sign out" }).click();
  await signIn(page, "customer", "Customer123!");
  await page.goto(`/engineers?query=${encodeURIComponent(searchMarker)}`);
  const discoveryA11y = await new AxeBuilder({ page }).analyze();
  expect(discoveryA11y.violations).toEqual([]);
  await expect(page.getByText("Identity verified").first()).toBeVisible();
  await expect(page.getByText("PRIVATE_EVIDENCE_MARKER")).toHaveCount(0);
});

test("taxonomy management is admin-only and preserves inactive nodes for reactivation", async ({
  page,
}) => {
  const slug = `e2e-capability-${Date.now()}`;
  const name = `E2E capability ${Date.now()}`;
  await page.goto("/");
  await signIn(page, "admin", "Admin123456!");
  await page.goto("/admin/taxonomy");
  await expect(page.getByRole("heading", { name: "Capability taxonomy" })).toBeVisible();
  const taxonomyA11y = await new AxeBuilder({ page }).analyze();
  expect(taxonomyA11y.violations).toEqual([]);
  await page.getByLabel("Kind").selectOption("skill");
  await page.getByLabel("Slug").fill(slug);
  await page.getByLabel("Name").first().fill(name);
  await page.getByLabel("Description").first().fill("A temporary test taxonomy node.");
  await page.getByLabel("Synonyms (comma-separated)").first().fill("E2E, acceptance test");
  await page.getByRole("button", { name: "Create taxonomy node" }).click();

  const taxonomyCard = page.locator(".card").filter({ hasText: slug });
  const activeCheckbox = taxonomyCard.locator('input[name="is_active"]');
  await expect(activeCheckbox).toBeChecked();
  await activeCheckbox.uncheck();
  await taxonomyCard.getByRole("button", { name: "Save changes" }).click();
  await expect(activeCheckbox).not.toBeChecked();
  await activeCheckbox.check();
  await taxonomyCard.getByRole("button", { name: "Save changes" }).click();
  await expect(activeCheckbox).toBeChecked();

  await page.goto("/");
  await page.getByRole("button", { name: "Sign out" }).click();
  await signIn(page, "customer", "Customer123!");
  await page.goto("/admin/taxonomy");
  await expect(page).toHaveURL("/");
});

test("a customer clarifies a requirement and an expert validates it", async ({ page }) => {
  const marker = `Phase3 ${Date.now()}`;
  await page.goto("/");
  await signIn(page, "customer", "Customer123!");
  await page.goto("/onboarding");
  await page.getByLabel("Organization name").fill(`${marker} Org`);
  await page.getByRole("button", { name: "Create organization" }).click();

  await page.goto("/workspace/customer");
  await page.locator(".card").filter({ hasText: `${marker} Org` })
    .getByRole("link", { name: "Your requirements" }).click();
  await page.getByLabel("Short title (optional)").fill(`${marker} project`);
  await page.getByLabel("What problem are you trying to solve?").fill(
    "Our teams cannot see reliable inventory levels across warehouses.",
  );
  await page.getByRole("button", { name: "Start clarification" }).click();

  const detailA11y = await new AxeBuilder({ page }).analyze();
  expect(detailA11y.violations).toEqual([]);
  const answers = [
    "We need trustworthy inventory levels updated in near real time.",
    "The first release should cover the warehouse operations system.",
    "We need a pilot ready within three months.",
  ];
  for (const [index, answer] of answers.entries()) {
    await page.getByRole("button", { name: "Continue" }).click();
    await expect(page.getByRole("heading", { name: /what/i })).toBeVisible();
    await page.locator("#clarification-answer").fill(answer);
    await page.getByRole("button", { name: "Send answer" }).click();
    if (index === 0) {
      await page.getByText("Edit this answer").click();
      await page.getByLabel("Your answer").fill(
        "We need trusted near real-time stock levels for the operations team.",
      );
      await page.getByRole("button", { name: "Save answer" }).click();
    }
  }
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByText("Simulated AI-generated summary draft")).toBeVisible();
  await page.getByRole("button", { name: "Confirm summary" }).click();
  await page.getByRole("button", { name: "Submit for expert validation" }).click();
  await expect(page.getByText("Your requirement is in the expert validation queue.")).toBeVisible();
  const requirementUrl = new URL(page.url());
  const requirementId = requirementUrl.pathname.split("/").at(-1);
  const orgId = requirementUrl.searchParams.get("orgId");
  if (!requirementId) throw new Error("The new requirement URL did not include its ID.");
  if (!orgId) throw new Error("The new requirement URL did not include its organization ID.");

  await page.goto("/");
  await page.getByRole("button", { name: "Sign out" }).click();
  await signIn(page, "expert", "Expert123!");
  await page.goto("/experts/requirements");
  await expect(page.getByRole("heading", { name: `${marker} project` })).toBeVisible();
  const queueA11y = await new AxeBuilder({ page }).analyze();
  expect(queueA11y.violations).toEqual([]);
  await page.getByRole("link", { name: `${marker} project` }).click();
  await page.getByRole("button", { name: "Assign to me" }).click();
  await page.getByLabel("Comment on this section").first().fill("The success measure is testable.");
  await page.getByRole("button", { name: "Add comment" }).first().click();
  await page.getByRole("button", { name: "Approve and validate" }).click();

  await page.goto("/");
  await page.getByRole("button", { name: "Sign out" }).click();
  await signIn(page, "customer", "Customer123!");
  await page.goto(`/requirements/${requirementId}?orgId=${encodeURIComponent(orgId)}`);
  await expect(page.getByText("This requirement has been validated by an expert.")).toBeVisible();
});
