"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { supabaseBrowser } from "@/lib/supabase";

export default function LoginPage() {
  const [email,setEmail]=useState("");
  const [password,setPassword]=useState("");
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const router=useRouter();
  async function submit(event:FormEvent<HTMLFormElement>){
    event.preventDefault(); setBusy(true); setError("");
    try {
      const {error}=await supabaseBrowser().auth.signInWithPassword({email,password});
      if(error) throw error;
      router.push("/predictions"); router.refresh();
    } catch(e) { setError(e instanceof Error ? e.message : "Unable to sign in."); }
    finally { setBusy(false); }
  }
  return <main className="authWrap"><form className="authCard" onSubmit={submit}>
    <a className="brand" href="/">KFI<span>●</span></a><div className="eyebrow">MEMBER ACCESS</div>
    <h1>Welcome back.</h1><p>Sign in to access your football intelligence workspace.</p>
    <label>Email address<input type="email" autoComplete="email" required value={email} onChange={e=>setEmail(e.target.value)}/></label>
    <label>Password<input type="password" autoComplete="current-password" required value={password} onChange={e=>setPassword(e.target.value)}/></label>
    {error&&<div className="error">{error}</div>}<button disabled={busy}>{busy?"Signing in…":"Sign in"}</button>
    <div className="authFoot">New to KFI? <a href="/signup">Create an account</a></div>
  </form></main>;
}
