import { getTranslations } from "next-intl/server";
import Link from "next/link";
import { auth, signIn } from "@/auth";
import { acceptInvitationAction } from "@/app/actions";
import { Button, Card } from "@/components/ui";

export default async function InvitePage({
  params,
}: {
  params: Promise<{ token: string }>;
}) {
  const { token } = await params;
  const session = await auth();
  const t = await getTranslations("phase1");
  return (
    <main className="shell">
      <header className="topbar"><Link className="wordmark" href="/">FDIQ<span>.</span></Link></header>
      <section className="workspace">
        <div>
          <p className="eyebrow">{t("invitationEyebrow")}</p>
          <h1>{t("invitationTitle")}</h1>
          <p className="muted">{t("invitationDescription")}</p>
        </div>
        <Card>
          {session ? (
            <form action={async () => { "use server"; await acceptInvitationAction(token); }}>
              <Button type="submit">{t("acceptInvitation")}</Button>
            </form>
          ) : (
            <form action={async () => { "use server"; await signIn("keycloak", { redirectTo: `/invite/${token}` }); }}>
              <Button type="submit">{t("signInToAccept")}</Button>
            </form>
          )}
        </Card>
      </section>
    </main>
  );
}
