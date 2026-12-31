import {redirect} from "next/navigation";
import {backend} from "./api/backend";
import Chat from "./Chat";

export default async function Home() {
  const session = await backend("/session", "GET");
  if (session.status === 401 || session.status === 403) redirect("/signin");
  if (!session.ok) return <main className="welcome">Couldn’t check your session. <a href="/">Retry</a></main>;
  const settings = await backend("/ai","GET");
  return <Chat ai={settings.ok ? await settings.json() : {provider:null}}/>;
}
