import NextAuth from "next-auth";
import type { JWT } from "next-auth/jwt";
import type { OAuthConfig } from "next-auth/providers";
import { roleFromClaims } from "@/lib/role";

interface KeycloakProfile {
  sub: string;
  name?: string;
  email?: string;
  preferred_username?: string;
}

interface KeycloakTokenResponse {
  access_token: string;
  expires_in: number;
  refresh_token?: string;
  id_token?: string;
}

const realm = process.env.KEYCLOAK_REALM ?? "fdiq";
const publicUrl = process.env.KEYCLOAK_PUBLIC_URL ?? "http://localhost:8080";
const internalUrl = process.env.KEYCLOAK_URL ?? "http://keycloak:8080";
const issuer = `${publicUrl}/realms/${realm}`;
const internalIssuer = `${internalUrl}/realms/${realm}`;
const tokenEndpoint = `${internalIssuer}/protocol/openid-connect/token`;
const clientId = process.env.KEYCLOAK_CLIENT_ID ?? "fdiq-web";
const clientSecret = process.env.KEYCLOAK_CLIENT_SECRET ?? "fdiq-web-local-secret";

function rolesFromAccessToken(accessToken: string): string[] {
  const payload = accessToken.split(".")[1];
  if (!payload) return [];
  const decoded: unknown = JSON.parse(Buffer.from(payload, "base64url").toString("utf8"));
  if (typeof decoded !== "object" || decoded === null || !("realm_access" in decoded)) {
    return [];
  }
  const realmAccess = decoded.realm_access;
  if (typeof realmAccess !== "object" || realmAccess === null || !("roles" in realmAccess)) {
    return [];
  }
  return Array.isArray(realmAccess.roles)
    ? realmAccess.roles.filter((role): role is string => typeof role === "string")
    : [];
}

async function refreshKeycloakToken(token: JWT): Promise<JWT> {
  if (!token.refreshToken) {
    console.error("Keycloak token refresh failed: no refresh token is available.");
    return { ...token, error: "RefreshTokenError" };
  }
  try {
    const response = await fetch(tokenEndpoint, {
      method: "POST",
      headers: { "content-type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({
        grant_type: "refresh_token",
        client_id: clientId,
        client_secret: clientSecret,
        refresh_token: token.refreshToken,
      }),
      cache: "no-store",
    });
    if (!response.ok) {
      console.error(`Keycloak token refresh failed with status ${response.status}.`);
      return { ...token, error: "RefreshTokenError" };
    }
    const refreshed = (await response.json()) as KeycloakTokenResponse;
    return {
      ...token,
      accessToken: refreshed.access_token,
      accessTokenExpires: Date.now() + refreshed.expires_in * 1000,
      refreshToken: refreshed.refresh_token ?? token.refreshToken,
      idToken: refreshed.id_token ?? token.idToken,
      role: roleFromClaims(rolesFromAccessToken(refreshed.access_token)),
      error: undefined,
    };
  } catch {
    console.error("Keycloak token refresh request failed.");
    return { ...token, error: "RefreshTokenError" };
  }
}

const keycloakProvider: OAuthConfig<KeycloakProfile> = {
  id: "keycloak",
  name: "Keycloak",
  type: "oauth",
  issuer,
  wellKnown: `${internalIssuer}/.well-known/openid-configuration`,
  clientId,
  clientSecret,
  authorization: {
    url: `${issuer}/protocol/openid-connect/auth`,
    params: { scope: "openid email profile" },
  },
  token: tokenEndpoint,
  userinfo: `${internalIssuer}/protocol/openid-connect/userinfo`,
  checks: ["pkce", "state"],
  profile(profile) {
    return {
      id: profile.sub,
      name: profile.name ?? profile.preferred_username ?? "FDIQ user",
      email: profile.email,
      role: "customer",
    };
  },
};

const endSession = new URL(`${issuer}/protocol/openid-connect/logout`);
endSession.searchParams.set("client_id", clientId);
endSession.searchParams.set("post_logout_redirect_uri", process.env.NEXTAUTH_URL ?? "http://localhost:3000");

export { endSession };

export const { handlers, auth, signIn, signOut } = NextAuth({
  providers: [keycloakProvider],
  session: { strategy: "jwt" },
  callbacks: {
    async jwt({ token, account }) {
      if (account?.access_token) {
        token.accessToken = account.access_token;
        token.accessTokenExpires = (account.expires_at ?? 0) * 1000;
        token.refreshToken = account.refresh_token;
        token.idToken = account.id_token;
        token.role = roleFromClaims(rolesFromAccessToken(account.access_token));
        token.error = undefined;
      }
      if (!token.accessTokenExpires) return token;
      if (Date.now() < token.accessTokenExpires - 30_000) return token;
      return refreshKeycloakToken(token);
    },
    async session({ session, token }) {
      if (session.user) {
        session.user.role = typeof token.role === "string" ? token.role : "customer";
      }
      if (token.error === "RefreshTokenError") session.error = "RefreshTokenError";
      return session;
    },
    async redirect({ url, baseUrl }) {
      const target = new URL(url, baseUrl);
      if (
        target.origin === endSession.origin &&
        target.pathname === endSession.pathname &&
        target.searchParams.get("client_id") === clientId &&
        target.searchParams.get("post_logout_redirect_uri") ===
          endSession.searchParams.get("post_logout_redirect_uri")
      ) {
        return target.toString();
      }
      if (target.origin === baseUrl) return target.toString();
      return baseUrl;
    },
  },
  events: {
    async signOut(message) {
      const refreshToken = "token" in message ? message.token?.refreshToken : undefined;
      if (typeof refreshToken !== "string") return;
      try {
        const response = await fetch(
          `${internalIssuer}/protocol/openid-connect/revoke`,
          {
            method: "POST",
            headers: { "content-type": "application/x-www-form-urlencoded" },
            body: new URLSearchParams({
              client_id: clientId,
              client_secret: clientSecret,
              token: refreshToken,
              token_type_hint: "refresh_token",
            }),
            cache: "no-store",
          },
        );
        if (!response.ok) {
          console.error(`Keycloak token revocation failed with status ${response.status}.`);
        }
      } catch {
        console.error("Keycloak token revocation request failed.");
      }
    },
  },
});
