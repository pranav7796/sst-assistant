import {backend, origin} from "../backend";

export function GET(){
  return backend("/events","GET");
}

async function edit(request) {
  if (request.headers.get("origin") !== origin()) return new Response(null,{status:403});
  const id = new URL(request.url).searchParams.get("id");
  const path = id ? "/events?id="+encodeURIComponent(id) : "/events";
  return backend(path, request.method, {"Content-Type":"application/json"},
    request.method==="POST" ? await request.text() : undefined);
}

export {edit as POST,edit as DELETE};
