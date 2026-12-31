import {backend} from "../backend";

export async function POST(request) {
  if (!request.headers.get("content-type")?.startsWith("application/json"))
    return new Response(null, {status:415});
  return backend("/plan", "POST", {"Content-Type":"application/json"}, await request.text());
}
