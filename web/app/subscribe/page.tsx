"use client";

import { useEffect, useState } from "react";
import { supabaseBrowser } from "@/lib/supabase";

const plans=[
  {id:"starter",name:"Starter",detail:"Core match forecasts and daily picks"},
  {id:"professional",name:"Professional",detail:"Expanded markets, model probabilities and performance"},
  {id:"vip",name:"VIP",detail:"Full premium intelligence and priority analysis"}
];

export default function SubscribePage(){
  const [plan,setPlan]=useState("professional");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [prices,setPrices]=useState<Record<string,number>>({});
  const [referralCode,setReferralCode]=useState("");
  useEffect(()=>{
    const initialReferral = new URLSearchParams(window.location.search).get("ref") ?? "";
    if (initialReferral) setReferralCode(initialReferral.toUpperCase());
    const api=process.env.NEXT_PUBLIC_KFI_API_URL;
    if(!api)return;
    fetch(`${api.replace(/\/$/,"")}/v1/plans`).then(r=>r.ok?r.json():null)
      .then(data=>{if(data?.items){const next:Record<string,number>={};for(const item of data.items)next[item.id]=item.amount;setPrices(next);}})
      .catch(()=>undefined);
  },[]);
  async function checkout(){
    setBusy(true);setError("");
    try{
      const {data,error:authError}=await supabaseBrowser().auth.getSession();
      if(authError)throw authError;
      const token=data.session?.access_token;
      if(!token){window.location.href="/login";return;}
      const api=process.env.NEXT_PUBLIC_KFI_API_URL;
      if(!api)throw new Error("Payment service is not configured.");
      const response=await fetch(`${api.replace(/\/$/,"")}/v1/payments/checkout`,{
        method:"POST",
        headers:{"Content-Type":"application/json","Authorization":`Bearer ${token}`},
        body:JSON.stringify({plan,referral_code:referralCode.trim()||null})
      });
      const result=await response.json();
      if(!response.ok)throw new Error(result.detail??"Unable to start checkout.");
      window.location.assign(result.checkout_url);
    }catch(e){setError(e instanceof Error?e.message:"Unable to start checkout.");setBusy(false);}
  }
  return <main className="section pageSection"><a className="brand" href="/">KFI<span>●</span></a>
    <div className="eyebrow">KFI MEMBERSHIP</div><h2>Choose your intelligence plan.</h2>
    <p className="sectionLead">Secure checkout powered by Pesapal. Pay using M-Pesa, Visa, Mastercard or another eligible card.</p>
    <div className="planChooser">{plans.map(p=><button key={p.id} className={plan===p.id?"planChoice selected":"planChoice"} onClick={()=>setPlan(p.id)}>
      <span>{p.name}</span><small>{p.detail}</small><strong>{prices[p.id]!==undefined?`KES ${prices[p.id].toLocaleString()}/month`:"Price configured at checkout"}</strong><b>{plan===p.id?"Selected":"Select plan"}</b>
    </button>)}</div>
    <div className="paymentMethods"><strong>Available payment methods</strong><span>M-Pesa · Visa · Mastercard · Eligible international cards</span></div>
    <label className="referralInput">Referral code (optional)<input value={referralCode} onChange={e=>setReferralCode(e.target.value.toUpperCase())} maxLength={32} placeholder="Enter a KFI referral code" /></label>
    {error&&<div className="error">{error}</div>}
    <button className="checkoutButton" onClick={checkout} disabled={busy}>{busy?"Connecting to secure checkout…":"Continue to secure payment"}</button>
    <p className="fine">The amount is calculated by KFI on the server. Your membership is activated only after the payment provider confirms the transaction. M-Pesa renewals are manual unless an eligible recurring payment arrangement is separately enabled.</p>
  </main>;
}
