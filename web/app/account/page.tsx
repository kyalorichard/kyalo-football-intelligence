"use client";

import { useEffect, useState } from "react";
import { supabaseBrowser } from "@/lib/supabase";

export default function AccountPage(){
  const [info,setInfo]=useState<{email?:string;subscription?:{plan?:string;status?:string;current_period_end?:string}}|null>(null);
  const [error,setError]=useState("");
  useEffect(()=>{
    let active=true;
    async function load(){
      try{
        const {data}=await supabaseBrowser().auth.getSession();
        if(!data.session){window.location.href="/login";return;}
        const api=process.env.NEXT_PUBLIC_KFI_API_URL;
        if(!api)throw new Error("Account service is not configured.");
        const r=await fetch(`${api.replace(/\/$/,"")}/v1/account`,{headers:{Authorization:`Bearer ${data.session.access_token}`}});
        const body=await r.json();if(!r.ok)throw new Error(body.detail??"Could not load account.");
        if(active)setInfo(body);
      }catch(e){if(active)setError(e instanceof Error?e.message:"Could not load account.");}
    }
    load();return()=>{active=false;};
  },[]);
  return <main className="section pageSection"><a className="brand" href="/">KFI<span>●</span></a>
    <div className="eyebrow">MEMBER ACCOUNT</div><h2>Your membership</h2>
    {error&&<div className="error">{error}</div>}
    {info&&<div className="empty"><p>{info.email}</p><h3>{info.subscription?.plan??"Free"} plan</h3><p>Status: {info.subscription?.status??"inactive"}</p><a href="/subscribe">Manage membership</a></div>}
  </main>;
}
