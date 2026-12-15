"use client";

import { useCallback, useEffect, useState } from "react";
import { supabaseBrowser } from "@/lib/supabase";

type Tab = "invoices" | "revenue" | "support" | "admins" | "settings";
type Ticket = {id:string;ticket_number:string;user_id:string;subject:string;category:string;priority:string;status:string;updated_at:string};
type Invoice = {id:string;invoice_number:string;advertiser:string;description:string;amount_minor:number;currency:string;status:string;due_at:string|null};
type Admin = {user_id:string;role:string;status:string;created_at:string};
type Setting = {setting_key:string;setting_value:any;description:string;updated_at:string};
type Message = {author_role:string;message:string;created_at:string};
type Revenue = {subscriptions:any[];advertising:any[];monthly_subscriptions:any[];note:string};

export default function AdminCommercialPanels(){
 const [tab,setTab]=useState<Tab>("invoices"),[token,setToken]=useState(""),[role,setRole]=useState("");
 const [invoices,setInvoices]=useState<Invoice[]>([]),[revenue,setRevenue]=useState<Revenue|null>(null),[tickets,setTickets]=useState<Ticket[]>([]),[admins,setAdmins]=useState<Admin[]>([]),[settings,setSettings]=useState<Setting[]>([]);
 const [ticket,setTicket]=useState<Ticket|null>(null),[messages,setMessages]=useState<Message[]>([]),[reply,setReply]=useState("");
 const [advertiser,setAdvertiser]=useState(""),[description,setDescription]=useState(""),[amount,setAmount]=useState(""),[currency,setCurrency]=useState("KES"),[due,setDue]=useState("");
 const [userId,setUserId]=useState(""),[newRole,setNewRole]=useState("support_admin");
 const [busy,setBusy]=useState(false),[error,setError]=useState(""),[notice,setNotice]=useState("");
 const api=process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\/$/,"");
 const request=useCallback(async(path:string,options:RequestInit={})=>{
   if(!api) throw new Error("KFI API URL is not configured.");
   const r=await fetch(api+path,{...options,headers:{Authorization:"Bearer "+token,"Content-Type":"application/json",...(options.headers??{})},signal:options.signal??AbortSignal.timeout(15000)});
   const data=await r.json().catch(()=>({}));
   if(!r.ok) throw new Error(data.detail??"Request failed.");
   return data;
 },[api,token]);
 const load=useCallback(async()=>{
   if(!token)return;
   setError("");
   try{
    const s=await request("/v1/admin/summary");setRole(s.role);
    const tasks:Promise<any>[]=[];const keys:string[]=[];
    const add=(k:string,p:string)=>{keys.push(k);tasks.push(request(p));};
    if(tab==="invoices"&&["super_admin","finance_admin","operations_admin"].includes(s.role))add("invoices","/v1/admin/advertiser-invoices");
    if(tab==="revenue"&&["super_admin","finance_admin","operations_admin"].includes(s.role))add("revenue","/v1/admin/revenue");
    if(tab==="support"&&["super_admin","operations_admin","support_admin"].includes(s.role))add("tickets","/v1/admin/support/tickets");
    if(tab==="admins"&&s.role==="super_admin")add("admins","/v1/admin/users");
    if(tab==="settings"&&s.role==="super_admin")add("settings","/v1/admin/settings");
    const setters:Record<string,(value:any)=>void>={
      invoices:value=>setInvoices(value.items??[]),
      revenue:value=>setRevenue(value),
      tickets:value=>setTickets(value.items??[]),
      admins:value=>setAdmins(value.items??[]),
      settings:value=>setSettings(value.items??[]),
    };
    const results=await Promise.allSettled(tasks.map((task,index)=>task.then(value=>{setters[keys[index]]?.(value);return value;})));
    const failed=keys.filter((key,index)=>results[index].status==="rejected");
    if(failed.length) setError(`Some commercial panels could not load: ${failed.join(", ")}. Other available panels remain usable. Use Refresh to retry.`);
   }catch(e){setError(e instanceof Error?e.message:"Could not load commercial workspaces.");}
 },[request,token,tab]);
 useEffect(()=>{let active=true;(async()=>{try{const {data}=await supabaseBrowser().auth.getSession();if(!data.session?.access_token){window.location.assign("/login");return;}if(active)setToken(data.session.access_token);}catch(e){if(active)setError("Sign-in is required.");}})();return()=>{active=false;};},[]);
 useEffect(()=>{if(token)void load();},[token,load]);
 const act=async(fn:()=>Promise<void>,success:string)=>{setBusy(true);setError("");setNotice("");try{await fn();setNotice(success);await load();}catch(e){setError(e instanceof Error?e.message:"Action failed.");}finally{setBusy(false);}};
 const money=(n:number,c:string)=>new Intl.NumberFormat("en",{style:"currency",currency:c}).format(n/100);
 const openTicket=async(t:Ticket)=>{setTicket(t);try{const d=await request("/v1/admin/support/tickets/"+t.id);setMessages(d.messages??[]);}catch(e){setError(e instanceof Error?e.message:"Could not load ticket.");}};
 const tabs: {id:Tab;label:string;roles:string[]}[]=[
  {id:"invoices",label:"Advertiser invoices",roles:["super_admin","finance_admin","operations_admin"]},
  {id:"revenue",label:"Revenue reports",roles:["super_admin","finance_admin","operations_admin"]},
  {id:"support",label:"Support desk",roles:["super_admin","operations_admin","support_admin"]},
  {id:"admins",label:"Admin accounts",roles:["super_admin"]},
  {id:"settings",label:"Platform settings",roles:["super_admin"]},
 ];
 const allowedTabs=tabs.filter(t=>t.roles.includes(role));
 useEffect(()=>{
  if(!role)return;
  if(!allowedTabs.some(t=>t.id===tab)&&allowedTabs.length)setTab(allowedTabs[0].id);
 },[role,tab]);
 return <section className="adminPanel adminCommercial"><div className="adminCommercialHead"><div><div className="eyebrow">COMMERCIAL OPERATIONS</div><h3>Business operations workspace</h3><p>Invoicing, revenue, customer support and platform administration.</p></div><button className="adminRefresh" disabled={busy} onClick={()=>void load()}>Refresh</button></div>
 {error&&<div className="error" role="alert">{error}</div>}{notice&&<div className="adminNotice" role="status">{notice}</div>}
 {allowedTabs.length===0?<p className="empty">No commercial workspace is assigned to this administrator role.</p>:<div className="adminTabs" role="tablist">{allowedTabs.map(t=><button key={t.id} className={tab===t.id?"active":""} onClick={()=>setTab(t.id)} role="tab" aria-selected={tab===t.id}>{t.label}</button>)}</div>}
 {allowedTabs.length>0&&tab==="invoices"&&<div><h4>Advertiser billing</h4><p className="sectionLead">Record advertising receivables. Mark an invoice paid only after independently reconciling the funds.</p>
 <form className="adminCampaignForm" onSubmit={e=>{e.preventDefault();void act(async()=>{await request("/v1/admin/advertiser-invoices",{method:"POST",body:JSON.stringify({advertiser,description,amount_minor:Math.round(Number(amount)*100),currency,due_at:due?new Date(due+"T23:59:59").toISOString():null})});setAdvertiser("");setDescription("");setAmount("");setDue("");},"Draft invoice created.");}}>
 <label>Advertiser<input required value={advertiser} onChange={e=>setAdvertiser(e.target.value)}/></label><label>Invoice description<input required value={description} onChange={e=>setDescription(e.target.value)}/></label><label>Amount<input required type="number" min="0.01" step="0.01" value={amount} onChange={e=>setAmount(e.target.value)}/></label><label>Currency<select value={currency} onChange={e=>setCurrency(e.target.value)}><option>KES</option><option>USD</option><option>ETB</option></select></label><label>Due date<input type="date" value={due} onChange={e=>setDue(e.target.value)}/></label><button className="checkoutButton" disabled={busy}>Create draft invoice</button></form>
 <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Invoice</th><th>Advertiser</th><th>Description</th><th>Amount</th><th>Due</th><th>Status</th><th>Actions</th></tr></thead><tbody>{invoices.map(i=><tr key={i.id}><td>{i.invoice_number}</td><td>{i.advertiser}</td><td>{i.description}</td><td>{money(i.amount_minor,i.currency)}</td><td>{i.due_at?new Date(i.due_at).toLocaleDateString():"—"}</td><td>{i.status}</td><td><div className="adminActions">{i.status==="draft"&&<button disabled={busy} onClick={()=>void act(async()=>{await request("/v1/admin/advertiser-invoices/"+i.id,{method:"PATCH",body:JSON.stringify({status:"issued"})});},"Invoice issued.")}>Issue</button>}{["issued","overdue"].includes(i.status)&&<button disabled={busy} onClick={()=>{const ref=window.prompt("Verified payment reference");if(ref?.trim())void act(async()=>{await request("/v1/admin/advertiser-invoices/"+i.id,{method:"PATCH",body:JSON.stringify({status:"paid",payment_reference:ref.trim()})});},"Payment reference recorded; invoice marked paid.");}}>Mark paid</button>}{!["paid","void"].includes(i.status)&&<button disabled={busy} onClick={()=>void act(async()=>{await request("/v1/admin/advertiser-invoices/"+i.id,{method:"PATCH",body:JSON.stringify({status:"void"})});},"Invoice voided.")}>Void</button>}</div></td></tr>)}</tbody></table>{!invoices.length&&<p className="empty">No invoices recorded.</p>}</div></div>}
 {allowedTabs.length>0&&tab==="revenue"&&<div><h4>Revenue reporting</h4><p className="sectionLead">{revenue?.note}</p>{[{title:"Subscription payments",rows:revenue?.subscriptions??[],cols:["currency","paid_orders","paid_minor","pending_orders"]},{title:"Advertising invoices",rows:revenue?.advertising??[],cols:["currency","paid_invoices","paid_minor","outstanding_invoices","outstanding_minor"]},{title:"Monthly subscription revenue",rows:revenue?.monthly_subscriptions??[],cols:["month","currency","transactions","paid_minor"]}].map(group=><div key={group.title}><h4>{group.title}</h4><div className="adminTableWrap"><table className="adminTable"><thead><tr>{group.cols.map(k=><th key={k}>{k.replaceAll("_"," ")}</th>)}</tr></thead><tbody>{group.rows.map((r:any,i:number)=><tr key={i}>{group.cols.map(k=><td key={k}>{k.includes("minor")?money(r[k],r.currency):String(r[k]??"—")}</td>)}</tr>)}</tbody></table></div></div>)}</div>}
 {allowedTabs.length>0&&tab==="support"&&<div><h4>Customer support queue</h4><div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Ticket</th><th>Account</th><th>Subject</th><th>Priority</th><th>Status</th><th>Updated</th><th></th></tr></thead><tbody>{tickets.map(t=><tr key={t.id}><td>{t.ticket_number}</td><td>{t.user_id.slice(0,8)}…</td><td>{t.subject}</td><td><select className="adminInlineSelect" value={t.priority} onChange={e=>void act(async()=>{await request("/v1/admin/support/tickets/"+t.id,{method:"PATCH",body:JSON.stringify({priority:e.target.value})});},"Ticket priority updated.")}><option>low</option><option>normal</option><option>high</option><option>urgent</option></select></td><td><select className="adminInlineSelect" value={t.status} onChange={e=>void act(async()=>{await request("/v1/admin/support/tickets/"+t.id,{method:"PATCH",body:JSON.stringify({status:e.target.value})});},"Ticket status updated.")}><option>open</option><option>in_progress</option><option>waiting_customer</option><option>resolved</option><option>closed</option></select></td><td>{new Date(t.updated_at).toLocaleString()}</td><td><button className="adminRefresh" onClick={()=>void openTicket(t)}>View</button></td></tr>)}</tbody></table>{!tickets.length&&<p className="empty">No support requests yet.</p>}</div>
 {ticket&&<div className="adminTicketConversation"><div className="adminTicketHead"><strong>{ticket.ticket_number} · {ticket.subject}</strong><button className="adminRefresh" onClick={()=>setTicket(null)}>Close</button></div><div className="adminMessages">{messages.map((m,i)=><article className="adminMessage" key={i}><small>{m.author_role} · {new Date(m.created_at).toLocaleString()}</small><p>{m.message}</p></article>)}</div><form className="adminReplyForm" onSubmit={e=>{e.preventDefault();void act(async()=>{await request("/v1/admin/support/tickets/"+ticket.id+"/messages",{method:"POST",body:JSON.stringify({message:reply})});setReply("");await openTicket(ticket);},"Support reply recorded.");}}><textarea required maxLength={10000} value={reply} onChange={e=>setReply(e.target.value)} placeholder="Reply to customer…"/><button className="checkoutButton" disabled={busy||!reply.trim()}>Send reply</button></form></div>}</div>}
 {allowedTabs.length>0&&tab==="admins"&&<div><h4>Administrator access</h4><p className="sectionLead">Use an existing Supabase Auth UUID. This action assigns a role; it does not create an account or send an invitation. Super-admin assignment remains a manual bootstrap.</p><form className="adminCampaignForm" onSubmit={e=>{e.preventDefault();void act(async()=>{await request("/v1/admin/users",{method:"POST",body:JSON.stringify({user_id:userId.trim(),role:newRole})});setUserId("");},"Administrator role provisioned.");}}><label>Auth user UUID<input required value={userId} onChange={e=>setUserId(e.target.value)}/></label><label>Role<select value={newRole} onChange={e=>setNewRole(e.target.value)}><option value="operations_admin">Operations</option><option value="finance_admin">Finance</option><option value="content_admin">Content</option><option value="support_admin">Support</option></select></label><button className="checkoutButton" disabled={busy}>Provision role</button></form><div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Auth UUID</th><th>Role</th><th>Status</th><th>Created</th><th></th></tr></thead><tbody>{admins.map(a=><tr key={a.user_id}><td>{a.user_id}</td><td><select className="adminInlineSelect" value={a.role} onChange={e=>void act(async()=>{await request("/v1/admin/users/"+a.user_id,{method:"PATCH",body:JSON.stringify({role:e.target.value})});},"Role updated.")}><option value="operations_admin">Operations</option><option value="finance_admin">Finance</option><option value="content_admin">Content</option><option value="support_admin">Support</option></select></td><td>{a.status}</td><td>{new Date(a.created_at).toLocaleDateString()}</td><td><button className="adminRefresh" onClick={()=>void act(async()=>{await request("/v1/admin/users/"+a.user_id,{method:"PATCH",body:JSON.stringify({status:a.status==="active"?"suspended":"active"})});},"Administrator status updated.")}>{a.status==="active"?"Suspend":"Reactivate"}</button></td></tr>)}</tbody></table></div></div>}
 {allowedTabs.length>0&&tab==="settings"&&<div><h4>Platform configuration</h4><p className="sectionLead">Settings are audit logged. A setting affects live behaviour only where the application explicitly reads it.</p><div className="adminServiceGrid">{settings.map(s=><article className="adminService" key={s.setting_key}><small>{s.setting_key}</small><h4>{s.description}</h4>{["maintenance_mode","advertising_enabled"].includes(s.setting_key)?<label className="adminSettingToggle"><input type="checkbox" checked={s.setting_value===true} disabled={busy} onChange={e=>void act(async()=>{await request("/v1/admin/settings/"+s.setting_key,{method:"PATCH",body:JSON.stringify({setting_value:e.target.checked})});},"Setting saved.")}/>{s.setting_value?"Enabled":"Disabled"}</label>:s.setting_key==="default_currency"?<select className="adminInlineSelect" value={String(s.setting_value).replaceAll('"',"")} onChange={e=>void act(async()=>{await request("/v1/admin/settings/"+s.setting_key,{method:"PATCH",body:JSON.stringify({setting_value:e.target.value})});},"Currency setting saved.")}><option>KES</option><option>USD</option><option>ETB</option></select>:<pre>{JSON.stringify(s.setting_value)}</pre>}</article>)}</div></div>}
 </section>;
}
