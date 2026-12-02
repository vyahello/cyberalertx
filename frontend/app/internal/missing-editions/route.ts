import { revalidatePath } from "next/cache";
import { takeMissingEditions } from "@/lib/missingEditions";

/**
 * Invalidate the article 404s this server just cached (lib/missingEditions.ts,
 * O89). Called only by the server itself over loopback. It takes no input:
 * it can only revalidate paths the server recorded, so a stray call does no
 * more than an early flush. Requests that came through nginx (which always
 * sets X-Real-IP) are refused. (X-Forwarded-For cannot be used: Next's own
 * server adds it to every request.)
 */
export const dynamic = "force-dynamic";

export async function POST(req: Request): Promise<Response> {
  if (req.headers.get("x-real-ip")) {
    return new Response("Not Found", { status: 404, headers: { "Cache-Control": "no-store" } });
  }
  const paths = takeMissingEditions();
  for (const p of paths) revalidatePath(p);
  return Response.json({ revalidated: paths.length }, { headers: { "Cache-Control": "no-store" } });
}
