import { auth } from "@/auth";
import { getServerAccessToken } from "@/lib/api";

const uuid = /^[0-9a-f-]{36}$/i;

export async function GET(
  _request: Request,
  context: {
    params: Promise<{ orgId: string; requirementId: string; attachmentId: string }>;
  },
): Promise<Response> {
  const session = await auth();
  if (!session) {
    return Response.json({ detail: "Authentication is required." }, { status: 401 });
  }
  const { orgId, requirementId, attachmentId } = await context.params;
  if (![orgId, requirementId, attachmentId].every((id) => uuid.test(id))) {
    return Response.json({ detail: "The attachment reference is invalid." }, { status: 400 });
  }
  const accessToken = await getServerAccessToken();
  const target = new URL(
    `/api/v1/organizations/${encodeURIComponent(orgId)}/requirements/${encodeURIComponent(requirementId)}/attachments/${encodeURIComponent(attachmentId)}`,
    process.env.API_URL ?? "http://localhost:8000",
  );
  const upstream = await fetch(target, {
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
  return new Response(upstream.body, {
    status: upstream.status,
    headers: {
      "content-type": upstream.headers.get("content-type") ?? "application/problem+json",
      ...(upstream.headers.get("content-disposition")
        ? { "content-disposition": upstream.headers.get("content-disposition")! }
        : {}),
      "cache-control": "private, no-store",
    },
  });
}
