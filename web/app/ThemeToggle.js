"use client";

import {useState} from "react";

export default function ThemeToggle({initialTheme}) {
  const [theme, setTheme] = useState(initialTheme);
  const next = theme === "black" ? "light" : "black";
  const label = "Switch to " + next + " theme";

  function toggle() {
    document.documentElement.dataset.theme = next;
    document.cookie = `sst_theme=${next}; Path=/; Max-Age=31536000; SameSite=Lax`;
    setTheme(next);
  }

  return <button className="theme" type="button" onClick={toggle} aria-label={label} title={label}>
    <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {next === "light" ? <>
        <circle cx="12" cy="12" r="4"/>
        <path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/>
      </> : <path d="M21 13A9 9 0 0 1 11 3a9 9 0 1 0 10 10Z"/>}
    </svg>
  </button>;
}
