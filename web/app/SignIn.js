"use client";

import {useRef, useState} from "react";
import Script from "next/script";
import Campus from "./Campus";

export default function SignIn({clientId, onCredential, message}) {
  const button = useRef(null);
  const [error, setError] = useState(false);

  function renderGoogleButton() {
    const id = window.google.accounts.id;
    id.initialize({
      client_id: clientId,
      hd: "sst.scaler.com",
      callback: ({credential}) => onCredential(credential)
    });
    id.renderButton(button.current, {theme: "outline", size: "large", shape: "pill"});
  }

  return <main className="welcome">
    <section>
      <Campus/>
      <h1>SST <em>Assistant</em></h1>
      <p>Sign in with your @sst.scaler.com account.<br/>
        Access is limited to verified students in the pilot batch.</p>
      {clientId && <Script src="https://accounts.google.com/gsi/client"
        onReady={renderGoogleButton} onError={()=>setError(true)}/>}
      <div ref={button} style={{display:"flex",justifyContent:"center"}}/>
      <p role="status">{error ? "Google sign-in couldn’t load. Refresh to retry." : message}</p>
    </section>
  </main>;
}
