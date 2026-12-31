import {notFound, redirect} from "next/navigation";
import {backend} from "../../api/backend";

export default async function Policy({params}) {
  const n = Number((await params).number);
  if (!Number.isInteger(n) || n<1 || n>143 || n===17) notFound();
  const response = await backend("/policy/"+n, "GET");
  if ([401,403].includes(response.status)) redirect("/signin");
  if (!response.ok) notFound();
  const page = await response.json();
  return <main className="reader">
    <a href="/">← SST Assistant</a>
    <h2>SST Policies 2024 · PDF page {n} of 143</h2>
    <h1>{page.heading}</h1>
    {n>=37 && n<=40 && <p>Historical version. <a href="/policy/41">See the August 2026 edition →</a></p>}
    <nav>{page.links.map(link=><a key={link.url} href={link.url} target="_blank" rel="noreferrer">{link.label} ↗</a>)}</nav>
    <pre>{page.text}</pre>
    <nav>{n>1 && <a href={"/policy/"+(n===18?16:n-1)}>← Previous</a>}
      {n<143 && <a href={"/policy/"+(n===16?18:n+1)}>Next →</a>}</nav>
  </main>;
}
