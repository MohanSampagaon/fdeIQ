import { auth } from "@/auth";
import { getServerAccessToken } from "@/lib/api";

export async function GET(request: Request): Promise<Response> {
  const session = await auth();
  if (!session) {
    return Response.json({ detail: "Authentication is required." }, { status: 401 });
  }
  const accessToken = await getServerAccessToken();
  const incoming = new URL(request.url);
  const target = new URL("/api/v1/discovery/engineers", process.env.API_URL ?? "http://localhost:8000");
  target.search = incoming.searchParams.toString();
  const upstream = await fetch(target, {
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
  return new Response(upstream.body, {
    status: upstream.status,
    headers: {
      "content-type": upstream.headers.get("content-type") ?? "application/problem+json",
      "cache-control": "private, no-store",
    },
  });
}
