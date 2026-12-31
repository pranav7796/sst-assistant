import {backend, origin} from "../backend";

async function changeSession(request) {
  if (request.headers.get("origin") !== origin())
    return new Response(null, {status:403});
  return backend("/session", request.method, {
    Authorization: request.headers.get("authorization") || ""
  });
}

export {changeSession as POST, changeSession as DELETE};
