"use client";

import { FormEvent, useState } from "react";
import { supabaseBrowser } from "@/lib/supabase";

export default function SignupPage() {
  const [email,setEmail]=useState("");
  const [password,setPassword]=useState("");
  const [message,setMessage]=useState("");
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  async function submit(event:FormEvent<HTMLFormElement>){
    event.preventDefault(); setBusy(true); setError(""); setMessage("");
    try {
      const {error}=await supabaseBrowser().auth.signUp({email,password});
      if(error) throw error;
      setMessage("Account request received. Check your email for the verification link before signing in.");
    } catch(e) { setError(e instanceof Error ? e.message : "Unable to create your account."); }
    finally { setBusy(false); }
  }
  return <main className="authWrap"><form className="authCard" onSubmit={submit}>
    <a className="brand" href="/">KFI<span>●</span></a><div className="eyebrow">JOIN KFI</div>
    <h1>Create your account.</h1><p>Start with free football match intelligence. Upgrade when you need deeper analysis.</p>
    <label>Email address<input type="email" autoComplete="email" required value={email} onChange={e=>setEmail(e.target.value)}/></label>
    <label>Password<input type="password" autoComplete="new-password" minLength={8} required value={password} onChange={e=>setPassword(e.target.value)}/></label>
    {error&&<div className="error">{error}</div>}{message&&<div className="success">{message}</div>}
    <button disabled={busy}>{busy?"Creating account…":"Create free account"}</button>
    <div className="authFoot">Already registered? <a href="/login">Sign in</a></div>
  </form></main>;
}
