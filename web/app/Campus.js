function Tree({x,y,s}) {
  return <g transform={`translate(${x} ${y}) scale(${s})`}>
    <path fill="#d6e2cd" d="M-5 -7Q-26 -9 -17 -25Q-23 -37 -11 -41Q-10 -59 0 -60Q11 -59 12 -42Q22 -36 16 -25Q27 -8 5 -7Z"/>
    <path d="M0 0v-49m0 29 11-11M0-26l-10-10m10 0 6-7M0-14l-10-8"/>
  </g>
}

export default function Campus() {
  return <svg className="campus" viewBox="0 0 400 125" fill="none" stroke="#255847" strokeWidth="1.45" strokeLinejoin="round" strokeLinecap="round" aria-hidden="true">
    <circle cx="253" cy="53" r="38" fill="#f5bd79" stroke="none"/>
    <path d="M80 34q6-1 9 5 3-6 9-6m6-14q4 0 7 4 3-5 7-5m179 18q5 0 7 4 4-5 8-5M24 115h352M54 119h45m172 0h65"/>
    {[0,1].map(i=><g key={i} transform={i?"translate(400) scale(-1 1)":""}>
      <path fill="#e7eddf" d="M82 115V67h80v48Z"/>
      <path fill="#749784" d="M76 67l16-16h65v16Z"/>
      <path d="M82 71h77M80 91h80M82 111h80"/>
      {[92,108,124,140].map(x=><path key={x} fill="#467260" d={`M${x} 87v-9a3 3 0 0 1 6 0v9Zm0 20v-9a3 3 0 0 1 6 0v9Z`}/>)}
      <Tree x={51} y={115} s={0.83}/><Tree x={76} y={115} s={1.27}/>
      <Tree x={105} y={115} s={0.61}/>
      <path fill="#9cbaa1" d="M27 115q-1-11 9-9 6-12 16 0 9-5 12 3 9-6 15 0 10-14 21-1 10-6 16 0 11-8 14 7Z"/>
    </g>)}
    <path fill="#faf8ef" d="M176 60V37h48v23"/>
    <path fill="#42735e" d="M176 37q1-18 24-25 23 7 24 25Z"/>
    <path stroke="#ecede0" d="M187 35q0-11 12-21m14 21q0-11-12-21"/>
    <path d="M200 12V3m0 1h13l-3 3 3 2h-13M173 38h54m-53 3h52"/>
    <path fill="#faf8ef" d="M149 115V68h102v47Z"/>
    <path fill="#e3eadb" d="M143 68l57-25 57 25Zm10 0v5h94v-5M156 65l44-18 44 18Z"/>
    <circle cx="200" cy="58" r="4" fill="#f8dea5"/>
    <path fill="#285846" d="M191 106V88a9 9 0 0 1 18 0v18Z"/>
    {[156,175,218,237].map(x=><path key={x} fill="#d1dfca" d={`M${x} 73h8v4h-1v25h1v4h-8v-4h1V77h-1ZM${x} 77h8m-8 25h8`}/>)}
    <path fill="#faf8ef" d="M151 106h98v4h4v5H147v-5h4Zm0 4h98"/>
  </svg>
}
