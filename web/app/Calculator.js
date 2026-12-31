"use client";
import {useState} from "react";
import {calculate} from "./plan.mjs";

const blank = {name:"", credits:"", rating:"", score:"", attended:"", held:""};
const fields = [
  ["name","Subject"],["credits","Credits",0.5,100,0.5],["rating","CGR rating",3,10,1],
  ["score","Score (%)",0,100,0.01],["attended","Attended",0,10000,1],["held","Classes held",1,10000,1]
];

export default function Calculator({close}) {
  const [rows,setRows] = useState([blank]);
  const [target,setTarget] = useState("8");
  const [plan,setPlan] = useState(null);
  function update(index,key,value){
    setRows(rows.map((s,i)=>i===index?{...s,[key]:value}:s));
    setPlan(null);
  }
  function submit(event){
    event.preventDefault();
    const subjects=rows.map(s=>Object.fromEntries(Object.entries(s).map(([k,v])=>[k,k==="name"?v.trim():Number(v)])));
    setPlan(calculate(subjects,Number(target)));
  }
  const focus=plan?.ranked[0];
  return <main className="reader planner">
    <button onClick={close}>← Back to planner</button>
    <h1>CGR calculator</h1>
    <p>Use one term’s instructor-issued ratings. Your entries stay in this tab and clear when you close the calculator or reload.</p>
    <form onSubmit={submit} autoComplete="off">
      <label>Target term CGR<input required type="number" min="3" max="10" step="0.01" value={target}
        onChange={e=>{setTarget(e.target.value);setPlan(null)}}/></label>
      {rows.map((row,i)=><fieldset key={i}>
        <legend>Subject {i+1}</legend>
        {fields.map(([key,label,min,max,step])=><label key={key}>{label}
          <input required type={key==="name"?"text":"number"} pattern={key==="name"?".*\\S.*":undefined}
            maxLength={60} min={min} max={key==="attended" && row.held ? row.held : max}
            step={step} value={row[key]} onChange={e=>update(i,key,e.target.value)}/>
        </label>)}
        {rows.length>1 && <button type="button" onClick={()=>{setRows(rows.filter((_,j)=>j!==i));setPlan(null)}}>Remove subject</button>}
      </fieldset>)}
      <footer>
        <button type="button" onClick={()=>{setRows([...rows,blank]);setPlan(null)}}>+ Add subject</button>
        <button type="submit">Build my plan</button>
      </footer>
    </form>
    {plan && <section aria-live="polite">
      <h2>Term snapshot · {plan.credits} credits</h2>
      <h1>{plan.average.toFixed(2)} / {target} CGR</h1>
      <p>{plan.deficit>0 ? `The gap is ${plan.deficit.toFixed(2)} weighted grade points across these subjects. This is a planning estimate, not a grade prediction.` : "Your entered ratings meet the target. Keep reviewing your lowest-scoring topics."}</p>
      {plan.ranked.map((s,i)=><article key={i}>
        <strong>{s.name} · {s.score}% score · {(100*s.attended/s.held).toFixed(1)}% attendance</strong>
        {s.recovery ? `Attend the next ${s.recovery} classes without missing one to reach 75%, if enough classes remain. Check the schedule with your instructor.` : "Keep attending every class to maintain your attendance."}
        {s.gap>0 && <p>Each one-point rating improvement here adds {(s.credits/plan.credits).toFixed(2)} to the weighted average if other ratings hold.</p>}
      </article>)}
      <h2>Your next four weeks</h2>
      <ol>
        <li>Start with {focus.name}. {focus.recovery ? "Confirm remaining classes and block them on your calendar." : "Review your last assessment and list three errors."} Check upcoming assignment dates.</li>
        <li>Schedule two practice sessions for {focus.name}. Redo missed questions and ask your instructor about unresolved gaps.</li>
        <li>Take a timed practice test in {plan.ranked[1]?.name || focus.name}. Compare it with your {plan.ranked[1]?.score ?? focus.score}% baseline.</li>
        <li>Update your attendance and official ratings. Recalculate against {target} and adjust next month’s study blocks.</li>
      </ol>
    </section>}
    <p>Scores guide practice. Grade cutoffs vary by instructor. The usual 75% minimum can vary by course. Use ratings already adjusted for any penalties.</p>
    <nav><a target="_blank" href="/policy/6">CGR formula · p. 6 ↗</a><a target="_blank" href="/policy/26">Attendance · p. 26 ↗</a></nav>
  </main>;
}
