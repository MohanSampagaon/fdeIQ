import { auth } from "@/auth";
import { getServerAccessToken } from "@/lib/api";

const tracks = new Set(["identity", "skills_assessment", "product_credential"]);

export async function GET(
  _request: Request,
  context: { params: Promise<{ userId: string; track: string }> },
): Promise<Response> {
  const session = await auth();
  if (!session || !["expert", "admin"].includes(session.user.role)) {
    return Response.json({ detail: "Reviewer access is required." }, { status: 403 });
  }
  const { userId, track } = await context.params;
  if (!/^[0-9a-f-]{36}$/i.test(userId) || !tracks.has(track)) {
    return Response.json({ detail: "The evidence reference is invalid." }, { status: 400 });
  }
  const accessToken = await getServerAccessToken();
  const target = new URL(
    `/api/v1/experts/verifications/${encodeURIComponent(userId)}/${encodeURIComponent(track)}/evidence`,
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
