import {backend} from "../backend";

export async function POST(request) {
  if (!request.headers.get("content-type")?.startsWith("application/json"))
    return new Response(null, {status:415});
  return backend(request.headers.get("accept")==="text/event-stream" ? "/ask/stream" : "/ask", "POST", {"Content-Type":"application/json"}, await request.text());
}
