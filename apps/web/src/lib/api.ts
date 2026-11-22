import "server-only";

import { headers } from "next/headers";
import { getToken } from "next-auth/jwt";
import createClient from "openapi-fetch";
import type { paths } from "./api-types";

export async function getServerAccessToken(): Promise<string> {
  const requestHeaders = await headers();
  const request = new Request("http://localhost", { headers: requestHeaders });
  const token = await getToken({
    req: request,
    secret: process.env.AUTH_SECRET ?? process.env.NEXTAUTH_SECRET,
  });
  if (typeof token?.accessToken !== "string") {
    throw new Error("An authenticated server session with an API access token is required.");
  }
  if (token.error === "RefreshTokenError") {
    throw new Error("The identity session expired; sign in again to continue.");
  }
  return token.accessToken;
}

export async function getApiClient() {
  const accessToken = await getServerAccessToken();
  return createClient<paths>({
    baseUrl: process.env.API_URL ?? "http://localhost:8000",
    headers: { Authorization: `Bearer ${accessToken}` },
  });
}
