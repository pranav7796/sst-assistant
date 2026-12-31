export function calculate(subjects, target) {
  const credits = subjects.reduce((sum,s)=>sum+s.credits,0);
  const points = subjects.reduce((sum,s)=>sum+s.credits*s.rating,0);
  const ranked = subjects.map(s=>({
    ...s,
    // (attended + x) / (held + x) >= 0.75
    recovery: Math.max(0,3*s.held-4*s.attended),
    gap: Math.max(0,target-s.rating)*s.credits
  })).sort((a,b)=>b.recovery-a.recovery || b.gap-a.gap || a.score-b.score);
  return {average:points/credits, credits, deficit:Math.max(0,target*credits-points), ranked};
}
