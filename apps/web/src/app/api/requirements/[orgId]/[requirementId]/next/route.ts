import { auth } from "@/auth";
import { getServerAccessToken } from "@/lib/api";

export async function POST(
  request: Request,
  context: { params: Promise<{ orgId: string; requirementId: string }> },
): Promise<Response> {
  const session = await auth();
  if (!session) {
    return Response.json({ detail: "Authentication is required." }, { status: 401 });
  }
  const { orgId, requirementId } = await context.params;
  if (!/^[0-9a-f-]{36}$/i.test(orgId) || !/^[0-9a-f-]{36}$/i.test(requirementId)) {
    return Response.json({ detail: "The requirement reference is invalid." }, { status: 400 });
  }
  const accessToken = await getServerAccessToken();
  const target = new URL(
    `/api/v1/organizations/${encodeURIComponent(orgId)}/requirements/${encodeURIComponent(requirementId)}/clarification/next`,
    process.env.API_URL ?? "http://localhost:8000",
  );
  const upstream = await fetch(target, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${accessToken}`,
      ...(request.headers.get("if-match")
        ? { "If-Match": request.headers.get("if-match")! }
        : {}),
    },
    cache: "no-store",
  });
  return new Response(upstream.body, {
    status: upstream.status,
    headers: {
      "content-type": upstream.headers.get("content-type") ?? "application/problem+json",
      "cache-control": "private, no-store",
      ...(upstream.headers.get("x-request-id")
        ? { "x-request-id": upstream.headers.get("x-request-id")! }
        : {}),
    },
  });
}
