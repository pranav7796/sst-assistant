"use client";

import {useState} from "react";
import SignIn from "../SignIn";
import {clientId} from "../../google.json";

export default function Login() {
  const [message, setMessage] = useState("");

  async function signIn(credential) {
    setMessage("Checking your student access…");
    try {
      const response = await fetch("/api/session", {
        method:"POST", headers:{Authorization:"Bearer " + credential}
      });
      if (response.ok) return window.location.replace("/");
      if ([401,403].includes(response.status)) {
        setMessage((await response.json()).detail);
        return;
      }
    } catch {}
    setMessage("Couldn’t verify your account. Please try again.");
  }

  return <SignIn clientId={clientId} message={message} onCredential={signIn}/>;
}
