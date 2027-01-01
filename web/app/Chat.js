"use client";

import {useState, useRef, useEffect} from "react";
import {readEvents} from "./readEvents";
import Planner from "./Planner";
import Campus from "./Campus";

const icons = {
  book: "M12 6Q6 2 2 5v14q4-3 10 1 6-4 10-1V5q-4-3-10 1v14",
  plus:"M5 12h14M12 5v14", send:"M12 20V4m-7 7 7-7 7 7",
  out:"M5 19 19 5M6 5h13v13", enter:"M20 6v9H4m5-5-5 5 5 5",
  cap:"M2 9l10-5 10 5-10 5Zm4 2v6q6 4 12 0v-6m4-2v7",
  bag:"M3 7h18v13H3zM9 7V4h6v3M3 12q9 4 18 0m-9 1v3",
  award:"M18 9a6 6 0 1 1-12 0 6 6 0 1 1 12 0Zm-10 5-1 7 5-3 5 3-1-7"
};
function Icon({name}) {
  return <svg aria-hidden="true" viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.7"><path d={icons[name]}/></svg>;
}
const prompts = [
  ["award","What CGR do I need to keep my scholarship?"],
  ["bag","What CGR do I need for on-campus internships?"],
  ["cap","Where is the Batch 28 curriculum?"]
];

function Answer({result}) {
  const links = new Map();
  for (const source of result.sources) {
    links.set(source.citation, source.heading);
    for (const link of source.links) links.set(link.url, link.label || "Open resource");
  }
  return <>
    {result.generated && <small>AI answer · verify with the sources below</small>}
    {result.fallback && <small>Showing handbook evidence because the AI answer was unavailable.</small>}
    <p>{result.answer}</p>
    {result.status === "insufficient_evidence" && <small>Try a more specific question or check the academic policy.</small>}
    {links.size > 0 && <nav aria-label="Answer sources">{[...links].map(([url,label])=>
      (url.startsWith("https://") || /^\/policy\/\d+$/.test(url)) && <a key={url} href={url} target="_blank" rel="noopener noreferrer">{label}<Icon name="out"/></a>)}</nav>}
  </>;
}

export default function Chat({ai={provider:null}}) {
  const [approved,setApproved]=useState(false);
  const allowed=!ai.external || approved;
  const consent=ai.external && <label className="consent"><input type="checkbox" checked={approved}
    onChange={e=>setApproved(e.target.checked)}/> Send questions and policy evidence, or the coach conversation and upcoming batch deadlines, to {ai.provider} and its inference providers.</label>;
  const [planning,setPlanning] = useState(false);
  const [generation,setGeneration]=useState(0);
  const [draft,setDraft] = useState("");
  const [turns,setTurns] = useState([]);
  const current = useRef(null);
  const last = useRef(null);
  const input = useRef(null);
  const busy = turns.length > 0 && !turns.at(-1).result && !turns.at(-1).failed;

  useEffect(()=>{last.current?.scrollIntoView({block:"start"});},[turns]);

  async function ask(text, retry=false) {
    const question = text.trim();
    if (!question || current.current) return;
    const controller = new AbortController();
    current.current = controller;
    const previous = retry ? turns.slice(0,-1) : turns;
    setTurns([...previous,{question}]);
    if (!retry) setDraft("");
    try {
      const response = await fetch("/api/ask", {method:"POST", headers:{"Content-Type":"application/json",Accept:"text/event-stream"},
        body:JSON.stringify({question,ai:allowed && !!ai.provider,external:!!ai.external && allowed}), signal:controller.signal});
      if ([401,403].includes(response.status)) return window.location.replace("/signin");
      if (!response.ok) throw new Error();
      const result = response.headers.get("content-type")?.startsWith("text/event-stream")
        ? await readEvents(response, update=>{
          if (!controller.signal.aborted) setTurns([...previous,{question,...update}]);
        }) : await response.json();
      if (!controller.signal.aborted) setTurns([...previous,{question,result}]);
    } catch {
      if (!controller.signal.aborted) setTurns([...previous,{question,failed:true}]);
    } finally {
      if (current.current === controller) current.current = null;
    }
  }

  async function signOut() {
    current.current?.abort();
    try {
      const response = await fetch("/api/session", {method:"DELETE"});
      if (response.ok) return window.location.replace("/signin");
    } catch {}
    window.alert("Sign-out failed. Please try again.");
  }

  function reset(){
    current.current?.abort();
    current.current = null;
    setTurns([]);
    setDraft("");
    setGeneration(g=>g+1);
    setPlanning(false);
    input.current?.focus();
  }
  return <>
    <header>
      <strong><i><Icon name="book"/></i>SST Assistant</strong>
      <a className="policy" href="/policy/1" target="_blank" rel="noopener noreferrer">Handbook <Icon name="out"/></a>
      <button className="planButton" onClick={()=>setPlanning(!planning)}>{planning?"Chat":"Planner"}</button>
      <button aria-label="New chat" onClick={reset}><Icon name="plus"/>New chat</button>
      <button className="logout" onClick={signOut}>Sign out</button>
    </header>
    <div hidden={!planning}><Planner key={generation} ai={ai} allowed={allowed} consent={consent}/></div>
    {!planning && <main className={turns.length ? "chat" : "welcome"}>
      {!turns.length ? <section>
        <Campus/>
        <h1>What can I help you <em>find?</em></h1>
        <p>Ask about SST academics, scholarships and internships.</p>
      </section> : <div className="log" aria-live="polite">
        {turns.map(({question,result,failed,partial,progress},index)=><article key={index} ref={index===turns.length-1 ? last : null}>
          <div className="question">{question}</div>
          <strong><i><Icon name="book"/></i>SST Assistant</strong>
          {partial ? <Answer result={partial}/> : result ? <Answer result={result}/> : failed ?
            <p>Couldn’t reach the assistant. {index===turns.length-1 && <button onClick={()=>ask(question,true)}>Retry</button>}</p> :
            <p role="status" className="loading">{progress || "Checking the policy…"}</p>}
        </article>)}
      </div>}
      <div className="dock">
        {consent}
        <form onSubmit={e=>{e.preventDefault();ask(draft)}}>
          <textarea ref={input} aria-label="Ask SST Assistant" rows="2" maxLength={500} placeholder="Ask a question about SST…" value={draft}
            onChange={e=>setDraft(e.target.value)} onKeyDown={e=>{
              if(e.key==="Enter" && !e.shiftKey && !e.nativeEvent.isComposing){e.preventDefault();ask(draft)}
            }}/>
          <div><small>{draft.length ? draft.length+" / 500" : <><Icon name="book"/> {allowed && ai.provider ? ai.provider : "SST handbook"}</>}</small>
          <button disabled={busy || !draft.trim()} aria-label="Send question"><Icon name="send"/></button></div>
        </form>
        {turns.length ? <small>Each question is answered separately. Verify details in the linked policy.</small> :
          <aside><h2>Try asking</h2>{prompts.map(([icon,text])=><button key={icon} onClick={()=>ask(text)}>
            <Icon name={icon}/>{text}<Icon name="enter"/></button>)}</aside>}
      </div>
    </main>}
  </>;
}
