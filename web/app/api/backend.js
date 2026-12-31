import {cookies} from "next/headers";

export function origin() {
  if (!process.env.VERCEL) return "http://localhost:3010";
  return "https://" + process.env.VERCEL_PROJECT_PRODUCTION_URL;
}

export async function backend(path, method, headers = {}, body) {
  const session = (await cookies()).get("sst_session")?.value;
  if (session) headers.Cookie = "sst_session=" + encodeURIComponent(session);
  try {
    const base = process.env.VERCEL ? origin() + "/service" : "http://127.0.0.1:8765";
    const result = await fetch(base + path, {
      method, headers, body, redirect:"error", cache:"no-store", signal:AbortSignal.timeout(["/ask","/plan","/ask/stream"].includes(path) ? 125000 : 15000)
    });
    if (result.ok && result.headers.get("content-type")?.startsWith("text/event-stream"))
      return new Response(result.body,{headers:{"Content-Type":"text/event-stream","Cache-Control":"no-store","X-Accel-Buffering":"no"}});
    const response = Response.json(await result.json(), {
      status:result.status, headers:{"Cache-Control":"no-store"}
    });
    const cookie = result.headers.get("set-cookie");
    if (cookie) response.headers.set("Set-Cookie", cookie);
    return response;
  } catch {
    return Response.json({detail:"Assistant unavailable"}, {status:503});
  }
}
