"use client";

import {useEffect,useRef,useState} from "react";
import Calculator from "./Calculator";
import Calendar,{dateLabel} from "./Calendar";

export default function Planner({ai,allowed,consent}) {
  const [view,setView]=useState("coach");
  const [turns,setTurns]=useState([]);
  const [completed,setCompleted]=useState([]);
  const [draft,setDraft]=useState("");
  const [minutes,setMinutes]=useState(Array(7).fill("60"));
  const [manual,setManual]=useState(!ai.provider);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const current=useRef(null);
  useEffect(()=>()=>current.current?.abort(),[]);
  useEffect(()=>{if(view==="coach" && turns.length) document.getElementById("latest")?.scrollIntoView()},[turns,view]);
  function back(){setView("coach")}
  if(view==="calendar")return <Calendar close={back}/>;
  if(view==="calculator")return <Calculator close={back}/>;

  async function send(e){
    e.preventDefault();
    if(!draft.trim() || busy || (!manual && !allowed))return;
    setBusy(true);
    setError("");
    const controller=new AbortController();
    current.current=controller;
    try{
      const response=await fetch("/api/plan",{method:"POST",headers:{"Content-Type":"application/json"},
        signal:controller.signal,body:JSON.stringify({messages:manual?[draft.trim()]:[...turns.map(t=>t.message),draft.trim()],
          availability:manual?minutes.map(Number):undefined,
          previous:manual?[]:turns.map(t=>t.reply),completed,external:!manual && !!ai.external})});
      if([401,403].includes(response.status))return location.replace("/signin");
      const data=await response.json();
      if(!response.ok)throw Error(response.status===422&&!manual?"This chat is full. Start a new plan.":data.detail);
      setTurns([...(manual?[]:turns),{...data,message:draft.trim()}]);
      if(!manual)setDraft("");
    }catch(err){if(!controller.signal.aborted)setError(err.message || "Try sending again.")}
    finally{setBusy(false)}
  }
  return <main className="reader coach">
    <nav>
      {ai.provider && <button disabled={busy} onClick={()=>{setManual(!manual);setDraft("");setTurns([]);setError("");setCompleted([])}}>{manual?"Study coach":"Plan without AI"}</button>}
      <button onClick={()=>setView("calendar")}>Batch calendar</button>
      <button onClick={()=>setView("calculator")}>CGR calculator</button>
      {turns.length>0 && <button disabled={busy} onClick={()=>{setTurns([]);setCompleted([]);setError("");setDraft("")}}>Clear chat</button>}
    </nav>
    {manual && <>
      <h1>Plan your week</h1>
      <p>Enter your focus and available minutes for each day. Use zero for rest days. Upcoming batch deadlines take priority when the calendar is connected.</p>
      <form onSubmit={send}>
        <label>Study focus<input required maxLength={250} value={draft} onChange={e=>setDraft(e.target.value)} placeholder="Practice SQL joins"/></label>
        <fieldset><legend>Minutes available · India time</legend>
          {minutes.map((value,i)=><label key={i}>
            {new Date(Date.now()+86400000*i).toLocaleDateString("en-IN",{timeZone:"Asia/Kolkata",weekday:"short",day:"numeric",month:"short"})}
            <input type="number" required min="0" max="1440" value={value}
              onChange={e=>setMinutes(minutes.map((m,j)=>i===j?e.target.value:m))}/>
          </label>)}
        </fieldset>
        {error && <p role="alert">{error}</p>}
        <button disabled={busy||!draft.trim()}>Build weekly plan</button>
      </form>
    </>}
    {!manual && !turns.length && <>
      <h1>What’s on your mind?</h1>
      <p>You can start with what feels difficult. We’ll find one next step together. For a weekly plan, share your subjects, goals and time available each day.</p>
      <aside>{["I’m overwhelmed and I don’t know where to start.","I have an hour each evening. Help me prepare for my exams."].map(q=>
        <button key={q} onClick={()=>setDraft(q)}>{q}</button>)}</aside>
    </>}
    {turns.map((t,i)=><article key={i} id={i===turns.length-1?"latest":undefined}>
      <div className="question">{t.message}</div>
      <strong>{manual?"Study planner":"Study coach"}</strong>
      <p>{t.reply}</p>
      {t.days.length>0 && <>
        <h2>Your next seven days</h2>
        {t.warnings.map((warning,j)=><p key={j} className="warning">{warning}</p>)}
        {t.days.map(d=><div className="day" key={d.date}>
          <strong>{new Date(d.date+"T00:00:00").toLocaleDateString("en-IN",{weekday:"short",day:"numeric",month:"short"})}</strong>
          <div>{d.tasks.map((task,j)=><p key={j}>{task.title} · {task.minutes} min</p>)}
            {!d.tasks.length && (d.free?"Unallocated time":"Rest day")}</div>
        </div>)}
        <small>We reserve the due date itself. Check the estimated workload and tell me what needs changing.</small>
      </>}
      {t.events.length>0 && <details><summary>Upcoming exams and assignments ({t.events.length})</summary>
        {t.events.map(event=><label className="consent" key={event.id}>
          <input type="checkbox" checked={completed.includes(event.id)}
            onChange={e=>setCompleted(e.target.checked?[...completed,event.id]:completed.filter(id=>id!==event.id))}/>
          Skip in next plan · {event.subject} · {event.title} · {dateLabel(event.due)} IST</label>)}</details>}
    </article>)}
    {!manual && <div className="dock">
      {error && <p role="alert">{error}</p>}
      {consent}
      <form onSubmit={send}>
        <textarea aria-label="Talk to the study coach" rows="3" maxLength={3000} value={draft} disabled={busy}
          placeholder="Tell me how things are going…" onChange={e=>setDraft(e.target.value)}
          onKeyDown={e=>{if(e.key==="Enter"&&!e.shiftKey&&!e.nativeEvent.isComposing)send(e)}}/>
        <div><small>{ai.provider || "AI not configured"}</small><button disabled={busy||!allowed||!draft.trim()||!ai.provider}>{busy?"Thinking…":"Send"}</button></div>
      </form>
      <small>Use academic details only. Omit names, IDs and confidential records. Reload to clear this chat.</small>
    </div>}
  </main>;
}
