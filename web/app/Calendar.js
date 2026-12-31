"use client";
import {useEffect,useState} from "react";

const empty = {kind:"assignment",subject:"",title:"",minutes:60,due:""};
export function dateLabel(iso) {
  return new Date(iso).toLocaleString("en-IN",{timeZone:"Asia/Kolkata",day:"numeric",month:"short",year:"numeric",hour:"numeric",minute:"2-digit"});
}

export default function Calendar({close}) {
  const [calendar,setCalendar]=useState(null);
  const [draft,setDraft]=useState(empty);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  async function refresh(){
    const response=await fetch("/api/events",{cache:"no-store"});
    if([401,403].includes(response.status)) return location.replace("/signin");
    if(!response.ok) throw Error();
    setCalendar(await response.json());
  }
  useEffect(()=>{refresh().catch(()=>setError("Calendar unavailable. Reopen to retry."))},[]);
  function field(name){
    return {value:draft[name],required:true,onChange:e=>setDraft({...draft,[name]:e.target.value})};
  }
  async function update(method,id) {
    setBusy(true);
    setError("");
    try{
      const response=await fetch("/api/events"+(id?"?id="+id:""),{
        method,headers:{"Content-Type":"application/json"},
        body:method==="POST"?JSON.stringify({...draft,due:draft.due+":00+05:30"}):undefined
      });
      if(response.status===401) return location.replace("/signin");
      if(response.status===422) return setError("Check the inputs and choose a future date in IST.");
      if(!response.ok) throw Error();
      setDraft(empty);
      await refresh();
    } catch {setError("Couldn’t update the calendar. Check the list before retrying.");}
    finally {setBusy(false);}
  }
  return <main className="reader planner">
    <button onClick={close}>← Back to planner</button>
    <h1>Batch calendar</h1>
    <p>Assignments and exams · India time. New plans use the latest dates.</p>
    {error && <p role="alert">{error}</p>}
    {calendar?.editable && <form onSubmit={e=>{e.preventDefault();update("POST",draft.id)}}>
      <strong>{draft.id?"Edit event":"Add an event for everyone"}</strong>
      <fieldset>
        <label>Type<select {...field("kind")}><option value="assignment">Assignment</option><option value="exam">Exam</option></select></label>
        <label>Subject<input maxLength={60} {...field("subject")}/></label>
        <label>Title<input maxLength={120} {...field("title")}/></label>
        <label className="due">Due or starts (IST)<input type="datetime-local" {...field("due")}/></label>
        <label>Prep minutes<input type="number" min="5" max="6000" {...field("minutes")}/></label>
      </fieldset>
      <footer><button disabled={busy}>{draft.id?"Save changes":"Add to calendar"}</button>
        {draft.id && <button type="button" onClick={()=>setDraft(empty)}>Cancel</button>}</footer>
    </form>}
    {calendar && !calendar.events.length && <p>No upcoming deadlines yet.</p>}
    {calendar?.events.map(event=><article key={event.id}>
      <small>{event.kind} · {event.subject}</small>
      <strong>{event.title}</strong>
      {dateLabel(event.due)} IST · {event.minutes} min estimated prep
      {calendar.editable && <nav>
        <button disabled={busy} onClick={()=>{setDraft({...event,due:event.due.slice(0,16)});window.scrollTo(0,0)}}>Edit</button>
        <button disabled={busy} onClick={()=>{if(confirm("Remove this event for the whole batch?"))update("DELETE",event.id)}}>Remove</button>
      </nav>}
    </article>)}
  </main>;
}
