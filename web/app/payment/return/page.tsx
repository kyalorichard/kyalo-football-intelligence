"use client";

import { useEffect, useState } from "react";
import { supabaseBrowser } from "@/lib/supabase";

type PaymentStatus={status?:string;plan?:string;currency?:string;amount_minor?:number};

export default function PaymentReturnPage(){
  const [txRef,setTxRef]=useState("");
  const [state,setState]=useState<"checking"|"paid"|"pending"|"failed">("checking");
  const [detail,setDetail]=useState("Confirming your payment with the payment provider…");

  useEffect(()=>{const params=new URLSearchParams(window.location.search);const ref=params.get("tx_ref")??params.get("OrderMerchantReference")??"";if(!ref){setState("failed");setDetail("Payment reference is missing. If you completed a payment, contact support with your receipt.");}setTxRef(ref);},[]);

  useEffect(()=>{
    if(!txRef)return;
    let active=true;
    let attempts=0;
    async function check(){
      if(!txRef){setState("failed");setDetail("Payment reference is missing. Please contact support if you were charged.");return;}
      try{
        const {data}=await supabaseBrowser().auth.getSession();
        const token=data.session?.access_token;
        const api=process.env.NEXT_PUBLIC_KFI_API_URL;
        if(!token||!api){setState("pending");setDetail("Sign in to view your payment status.");return;}
        const response=await fetch(`${api.replace(/\/$/,"")}/v1/payments/${encodeURIComponent(txRef)}`,{headers:{Authorization:`Bearer ${token}`}});
        if(!response.ok)throw new Error("Payment status is not available yet.");
        const payment:PaymentStatus=await response.json();
        if(!active)return;
        if(payment.status==="paid"){setState("paid");setDetail("Your payment is confirmed. Your KFI membership is active.");}
        else if(payment.status==="failed"||payment.status==="cancelled"||payment.status==="reversed"){setState("failed");setDetail("The payment was not completed. You can try again from the membership page.");}
        else{setState("pending");setDetail("Your payment is still being confirmed. This page will check again shortly.");}
      }catch{if(active){setState("pending");setDetail("Your payment is awaiting confirmation. Please refresh shortly if this message remains.");}}
    }
    check();
    const timer=window.setInterval(()=>{attempts+=1;if(attempts<=10)check();else window.clearInterval(timer);},5000);
    return()=>{active=false;window.clearInterval(timer);};
  },[txRef]);

  return <main className="authWrap"><section className="authCard">
    <a className="brand" href="/">KFI<span>●</span></a><div className="eyebrow">PAYMENT CONFIRMATION</div>
    <h1>{state==="paid"?"Membership activated":state==="failed"?"Payment not completed": "Verifying payment"}</h1>
    <p>{detail}</p>
    {state==="paid"&&<a className="checkoutButton" href="/predictions">Go to predictions</a>}
    {state==="failed"&&<a className="checkoutButton" href="/subscribe">Try again</a>}
    {state==="pending"&&<a className="authFoot" href="/account">View account</a>}
  </section></main>;
}
