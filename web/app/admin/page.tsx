"use client";

import { useCallback, useEffect, useState } from "react";
import { supabaseBrowser } from "@/lib/supabase";
import AdminCommercialPanels from "@/components/AdminCommercialPanels";

type Tab = "overview" | "customers" | "subscriptions" | "payments" | "adverts" | "services" | "audit";
type Summary = { role: string; currency: string; metrics: Record<string, number> };
type Subscription = { id: string; user_id: string; plan: string; status: string; provider: string; amount_minor: number | null; currency: string | null; current_period_end: string | null; created_at: string };
type Payment = { id: string; user_id: string; tx_ref: string; plan: string; provider: string; amount_minor: number; currency: string; status: string; payment_method: string | null; created_at: string; paid_at: string | null };
type Campaign = { id: string; name: string; advertiser: string | null; placement: string; format: string; headline: string; status: string; starts_at: string | null; ends_at: string | null; impressions: number; clicks: number; budget_minor: number | null; currency: string };
type Service = { id: string; service_key: string; name: string; description: string | null; access_level: string; status: string; category: string };
type Customer = { user_id: string; subscription_records: number; paid_orders: number; lifetime_paid_minor: number; currency: string | null; latest_plan: string | null; latest_subscription_status: string | null; first_seen_at: string; last_seen_at: string };
type Audit = { actor_user_id: string; action: string; entity_type: string; entity_id: string | null; created_at: string; details: Record<string, unknown> };

const tabs: { id: Tab; label: string }[] = [
  { id: "overview", label: "Overview" }, { id: "customers", label: "Customers" }, { id: "subscriptions", label: "Subscriptions" },
  { id: "payments", label: "Payments" }, { id: "adverts", label: "Adverts" },
  { id: "services", label: "Services" }, { id: "audit", label: "Audit log" },
];

export default function AdminPage() {
  const [tab, setTab] = useState<Tab>("overview");
  const [token, setToken] = useState("");
  const [summary, setSummary] = useState<Summary | null>(null);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [subscriptions, setSubscriptions] = useState<Subscription[]>([]);
  const [payments, setPayments] = useState<Payment[]>([]);
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [services, setServices] = useState<Service[]>([]);
  const [audit, setAudit] = useState<Audit[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [campaignName, setCampaignName] = useState("");
  const [advertiser, setAdvertiser] = useState("");
  const [placement, setPlacement] = useState("homepage");
  const [headline, setHeadline] = useState("");
  const [destinationUrl, setDestinationUrl] = useState("");
  const [campaignStatus, setCampaignStatus] = useState("draft");
  const [campaignStarts, setCampaignStarts] = useState("");
  const [campaignEnds, setCampaignEnds] = useState("");
  const [campaignBudget, setCampaignBudget] = useState("");

  const api = process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\/$/, "");

  const request = useCallback(async (path: string, options: RequestInit = {}) => {
    if (!api) throw new Error("The KFI API URL is not configured.");
    const response = await fetch(`${api}${path}`, {
      ...options,
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json", ...(options.headers ?? {}) },
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body.detail ?? "Administrator request failed.");
    return body;
  }, [api, token]);

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError("");
    try {
      const s = await request("/v1/admin/summary");
      const role = s.role as string;
      setSummary(s);
      const jobs: Promise<any>[] = [];
      const keys: string[] = [];
      const add = (key: string, path: string) => { keys.push(key); jobs.push(request(path)); };
      if (["super_admin", "operations_admin", "support_admin"].includes(role)) add("customers", "/v1/admin/customers");
      if (["super_admin", "finance_admin", "operations_admin", "support_admin"].includes(role)) add("subscriptions", "/v1/admin/subscriptions");
      if (["super_admin", "finance_admin", "support_admin"].includes(role)) add("payments", "/v1/admin/payments");
      if (["super_admin", "content_admin", "operations_admin"].includes(role)) {
        add("campaigns", "/v1/admin/ad-campaigns"); add("services", "/v1/admin/services");
      }
      if (["super_admin", "operations_admin", "finance_admin"].includes(role)) add("audit", "/v1/admin/audit-log");
      const results = await Promise.all(jobs);
      const mapped = Object.fromEntries(keys.map((key, index) => [key, results[index]]));
      setCustomers(mapped.customers?.items ?? []); setSubscriptions(mapped.subscriptions?.items ?? []);
      setPayments(mapped.payments?.items ?? []); setCampaigns(mapped.campaigns?.items ?? []);
      setServices(mapped.services?.items ?? []); setAudit(mapped.audit?.items ?? []);
    } catch (e) { setError(e instanceof Error ? e.message : "Could not load the administration centre."); }
    finally { setLoading(false); }
  }, [request, token]);

  useEffect(() => {
    let active = true;
    async function initialise() {
      try {
        const { data, error: authError } = await supabaseBrowser().auth.getSession();
        if (authError) throw authError;
        if (!data.session?.access_token) { window.location.assign("/login"); return; }
        if (active) setToken(data.session.access_token);
      } catch (e) { if (active) { setError(e instanceof Error ? e.message : "Sign-in is required."); setLoading(false); } }
    }
    void initialise();
    return () => { active = false; };
  }, []);

  useEffect(() => { if (token) void load(); }, [token, load]);

  async function updateSubscription(item: Subscription, changes: { status?: string; plan?: string; current_period_end?: string }) {
    setSaving(true); setNotice(""); setError("");
    try {
      await request(`/v1/admin/subscriptions/${item.id}`, { method: "PATCH", body: JSON.stringify(changes) });
      setNotice(`Subscription ${item.id.slice(0,8)} updated.`); await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Subscription update failed."); }
    finally { setSaving(false); }
  }

  async function updateCampaign(item: Campaign, status: string) {
    setSaving(true); setNotice(""); setError("");
    try {
      await request(`/v1/admin/ad-campaigns/${item.id}`, { method: "PATCH", body: JSON.stringify({ status }) });
      setNotice(`Campaign "${item.name}" updated.`); await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Campaign update failed."); }
    finally { setSaving(false); }
  }

  async function createCampaign(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault(); setSaving(true); setNotice(""); setError("");
    try {
      await request("/v1/admin/ad-campaigns", { method: "POST", body: JSON.stringify({
        name: campaignName, advertiser: advertiser || null, placement, format: "banner",
        headline, destination_url: destinationUrl || null, status: campaignStatus, currency: "KES",
        starts_at: campaignStarts ? new Date(campaignStarts).toISOString() : null,
        ends_at: campaignEnds ? new Date(campaignEnds).toISOString() : null,
        budget_minor: campaignBudget ? Math.round(Number(campaignBudget) * 100) : null,
      }) });
      setCampaignName(""); setAdvertiser(""); setHeadline(""); setDestinationUrl(""); setCampaignStarts(""); setCampaignEnds(""); setCampaignBudget("");
      setNotice("Advert campaign created."); await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Campaign could not be created."); }
    finally { setSaving(false); }
  }

  async function updateService(item: Service, status: string) {
    setSaving(true); setNotice(""); setError("");
    try {
      await request(`/v1/admin/services/${item.id}`, { method: "PATCH", body: JSON.stringify({ status }) });
      setNotice(`Service "${item.name}" updated.`); await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Service update failed."); }
    finally { setSaving(false); }
  }

  async function updateServiceAccess(item: Service, access_level: string) {
    setSaving(true); setNotice(""); setError("");
    try {
      await request(`/v1/admin/services/${item.id}`, { method: "PATCH", body: JSON.stringify({ access_level }) });
      setNotice(`Access tier for "${item.name}" updated.`); await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Service access update failed."); }
    finally { setSaving(false); }
  }

  const visibleTabs = tabs.filter(item =>
    item.id === "overview" ||
    (item.id === "customers" && ["super_admin","operations_admin","support_admin"].includes(summary?.role ?? "")) ||
    (item.id === "subscriptions" && ["super_admin","finance_admin","operations_admin","support_admin"].includes(summary?.role ?? "")) ||
    (item.id === "payments" && ["super_admin","finance_admin","support_admin"].includes(summary?.role ?? "")) ||
    (["adverts","services"].includes(item.id) && ["super_admin","content_admin","operations_admin"].includes(summary?.role ?? "")) ||
    (item.id === "audit" && ["super_admin","operations_admin","finance_admin"].includes(summary?.role ?? ""))
  );

  const money = (minor: number | null | undefined, currency = "KES") =>
    minor == null ? "—" : new Intl.NumberFormat("en-KE", { style: "currency", currency }).format(minor / 100);

  return <main className="section pageSection adminPage">
    <nav className="workspaceNav"><a className="brand" href="/">KFI<span>●</span></a><div><a href="/dashboard">Customer workspace</a><a href="/performance">Performance</a><a href="/admin">Administration</a></div></nav>
    <div className="adminHeading"><div><div className="eyebrow">PLATFORM OPERATIONS</div><h2>Administrator Control Centre</h2><p className="sectionLead">Manage subscriptions, payments, advertising campaigns and KFI services.</p></div><button className="adminRefresh" onClick={() => void load()} disabled={loading}>Refresh data</button></div>
    {error && <div className="error" role="alert">{error}</div>}
    {notice && <div className="adminNotice" role="status">{notice}</div>}
    {loading ? <div className="empty"><h3>Loading administration data…</h3></div> : error && !summary ? <div className="empty"><h3>Administrator access unavailable</h3><p>Your account must be provisioned in the KFI administrator registry. Contact the platform owner if you believe this is an error.</p></div> :
    <>
      <div className="adminIdentity"><span>Signed in with administrator permissions</span><strong>{summary?.role?.replaceAll("_", " ")}</strong></div>
      <div className="adminTabs" role="tablist">{visibleTabs.map(item=><button key={item.id} className={tab===item.id?"active":""} onClick={()=>setTab(item.id)} role="tab" aria-selected={tab===item.id}>{item.label}</button>)}</div>
      {tab==="overview" && <section className="adminMetricGrid">
        {[
          ["Active subscriptions",summary?.metrics.active_subscriptions],["Paid orders",summary?.metrics.paid_orders],
          ["Revenue this month",money(summary?.metrics.paid_revenue_month_minor)],["Pending payments",summary?.metrics.pending_payments],
          ["Active advert campaigns",summary?.metrics.active_campaigns],["Active services",summary?.metrics.active_services],
          ["Fixture catalogue",summary?.metrics.catalogue_fixtures],["Subscription records",summary?.metrics.subscription_records],
        ].map(([label,value])=><article className="adminMetric" key={String(label)}><small>{label}</small><strong>{value==null?"—":value}</strong></article>)}
        <div className="adminInfo"><strong>Operational safeguards</strong><p>Payment status is sourced from verified provider records. Administrators can update subscription entitlements, but this console does not initiate refunds or activate live payment processing.</p></div>
      </section>}
      {tab==="customers" && <section className="adminPanel"><h3>Customer directory</h3><p className="sectionLead">Accounts are identified by Supabase Auth UUID. Email addresses are not exposed because this console does not use a privileged Auth service key.</p><div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Customer account</th><th>Latest plan</th><th>Subscription status</th><th>Paid orders</th><th>Lifetime paid</th><th>First seen</th><th>Last activity</th></tr></thead><tbody>{customers.map(item=><tr key={item.user_id}><td title={item.user_id}>{item.user_id.slice(0,12)}…</td><td>{item.latest_plan??"Free / none"}</td><td>{item.latest_subscription_status??"—"}</td><td>{item.paid_orders}</td><td>{money(item.lifetime_paid_minor,item.currency??"KES")}</td><td>{new Date(item.first_seen_at).toLocaleDateString()}</td><td>{new Date(item.last_seen_at).toLocaleDateString()}</td></tr>)}</tbody></table>{customers.length===0&&<p className="empty">No customer payment or subscription records found.</p>}</div></section>}
      {tab==="subscriptions" && <section className="adminPanel"><h3>Subscription management</h3><p className="sectionLead">Review membership records and update access status. Customer identifiers are shown as account UUIDs.</p>
        <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Account ID</th><th>Plan</th><th>Status</th><th>Provider</th><th>Period ends</th><th>Amount</th><th>Actions</th></tr></thead><tbody>
          {subscriptions.map(item=><tr key={item.id}><td title={item.user_id}>{item.user_id.slice(0,8)}…</td><td><select className="adminInlineSelect" value={item.plan} disabled={saving} onChange={e=>void updateSubscription(item,{plan:e.target.value})}><option value="starter">Starter</option><option value="professional">Professional</option><option value="vip">VIP</option><option value="enterprise">Enterprise</option></select></td><td><span className="adminStatus">{item.status}</span></td><td>{item.provider}</td><td>{item.current_period_end?new Date(item.current_period_end).toLocaleDateString():"—"}</td><td>{money(item.amount_minor,item.currency??"KES")}</td><td><div className="adminActions">{item.status!=="active"&&<button disabled={saving} onClick={()=>void updateSubscription(item,{status:"active"})}>Activate</button>}{item.status!=="cancelled"&&<button disabled={saving} onClick={()=>void updateSubscription(item,{status:"cancelled"})}>Cancel</button>}{item.status!=="inactive"&&<button disabled={saving} onClick={()=>void updateSubscription(item,{status:"inactive"})}>Suspend</button>}<button disabled={saving} onClick={()=>void updateSubscription(item,{current_period_end:new Date(Date.now()+30*86400000).toISOString()})}>Extend 30 days</button></div></td></tr>)}
        </tbody></table>{subscriptions.length===0&&<p className="empty">No subscription records found.</p>}</div>
      </section>}
      {tab==="payments" && <section className="adminPanel"><h3>Payment transactions</h3><p className="sectionLead">Read-only transaction monitoring. Payment verification and settlement remain with the payment provider.</p>
        <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Reference</th><th>Account</th><th>Plan</th><th>Amount</th><th>Provider</th><th>Method</th><th>Status</th><th>Date</th></tr></thead><tbody>
          {payments.map(item=><tr key={item.id}><td>{item.tx_ref}</td><td title={item.user_id}>{item.user_id.slice(0,8)}…</td><td>{item.plan}</td><td>{money(item.amount_minor,item.currency)}</td><td>{item.provider}</td><td>{item.payment_method??"—"}</td><td><span className="adminStatus">{item.status}</span></td><td>{new Date(item.created_at).toLocaleDateString()}</td></tr>)}
        </tbody></table>{payments.length===0&&<p className="empty">No payment transactions found.</p>}</div>
      </section>}
      {tab==="adverts" && <section className="adminPanel"><h3>Advertising campaigns</h3><p className="sectionLead">Create and schedule campaign records. Advert delivery and impression/click tracking are separate integration steps; this console does not claim ads are currently being served.</p>
        <form className="adminCampaignForm" onSubmit={createCampaign}>
          <label>Campaign name<input required value={campaignName} onChange={e=>setCampaignName(e.target.value)} placeholder="e.g. Season launch campaign"/></label>
          <label>Advertiser<input value={advertiser} onChange={e=>setAdvertiser(e.target.value)} placeholder="Advertiser / partner"/></label>
          <label>Headline<input required value={headline} onChange={e=>setHeadline(e.target.value)} placeholder="Sponsored message"/></label>
          <label>Destination URL<input type="url" value={destinationUrl} onChange={e=>setDestinationUrl(e.target.value)} placeholder="https://example.com"/></label>
          <label>Placement<select value={placement} onChange={e=>setPlacement(e.target.value)}><option value="homepage">Homepage</option><option value="dashboard">Dashboard</option><option value="fixtures">Fixtures</option><option value="predictions">Predictions</option><option value="performance">Performance</option><option value="sidebar">Sidebar</option></select></label>
          <label>Initial status<select value={campaignStatus} onChange={e=>setCampaignStatus(e.target.value)}><option value="draft">Draft</option><option value="scheduled">Scheduled</option><option value="active">Active</option><option value="paused">Paused</option></select></label>
          <label>Start date/time<input type="datetime-local" value={campaignStarts} onChange={e=>setCampaignStarts(e.target.value)}/></label>
          <label>End date/time<input type="datetime-local" value={campaignEnds} onChange={e=>setCampaignEnds(e.target.value)}/></label>
          <label>Campaign budget (KES)<input type="number" min="0" step="0.01" value={campaignBudget} onChange={e=>setCampaignBudget(e.target.value)} placeholder="Optional"/></label>
          <button className="checkoutButton" disabled={saving}>{saving?"Saving…":"Create campaign"}</button>
        </form>
        <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Campaign</th><th>Advertiser</th><th>Placement</th><th>Status</th><th>Impressions</th><th>Clicks</th><th>Actions</th></tr></thead><tbody>
          {campaigns.map(item=><tr key={item.id}><td>{item.name}<small>{item.headline}</small></td><td>{item.advertiser??"—"}</td><td>{item.placement}</td><td><span className="adminStatus">{item.status}</span></td><td>{item.impressions.toLocaleString()}</td><td>{item.clicks.toLocaleString()}</td><td><div className="adminActions">{item.status!=="active"&&<button disabled={saving} onClick={()=>void updateCampaign(item,"active")}>Activate</button>}{item.status!=="paused"&&<button disabled={saving} onClick={()=>void updateCampaign(item,"paused")}>Pause</button>}{item.status!=="archived"&&<button disabled={saving} onClick={()=>void updateCampaign(item,"archived")}>Archive</button>}</div></td></tr>)}
        </tbody></table>{campaigns.length===0&&<p className="empty">No campaigns created yet.</p>}</div>
      </section>}
      {tab==="services" && <section className="adminPanel"><h3>Platform services</h3><p className="sectionLead">Control service availability and membership access tiers. These settings are the service catalogue; enforcement must be connected to each service endpoint before commercial launch.</p>
        <div className="adminServiceGrid">{services.map(item=><article className="adminService" key={item.id}><div><span className="adminStatus">{item.status}</span><span className="adminAccess">{item.access_level}</span></div><h4>{item.name}</h4><p>{item.description??item.service_key}</p><small>{item.category} · {item.service_key}</small><label className="adminTierControl">Access tier<select value={item.access_level} disabled={saving} onChange={e=>void updateServiceAccess(item,e.target.value)}><option value="public">Public</option><option value="starter">Starter</option><option value="professional">Professional</option><option value="vip">VIP</option><option value="enterprise">Enterprise</option><option value="admin">Admin</option></select></label><div className="adminActions">{item.status!=="active"&&<button disabled={saving} onClick={()=>void updateService(item,"active")}>Enable</button>}{item.status!=="inactive"&&<button disabled={saving} onClick={()=>void updateService(item,"inactive")}>Disable</button>}{item.status!=="maintenance"&&<button disabled={saving} onClick={()=>void updateService(item,"maintenance")}>Maintenance</button>}</div></article>)}</div>
      </section>}
      {tab==="audit" && <section className="adminPanel"><h3>Administrator audit trail</h3><p className="sectionLead">Records of administrator changes to subscriptions, adverts and services.</p><div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Time</th><th>Administrator</th><th>Action</th><th>Entity</th><th>Reference</th></tr></thead><tbody>{audit.map((item,i)=><tr key={i}><td>{new Date(item.created_at).toLocaleString()}</td><td>{item.actor_user_id.slice(0,8)}…</td><td>{item.action}</td><td>{item.entity_type}</td><td>{item.entity_id??"—"}</td></tr>)}</tbody></table>{audit.length===0&&<p className="empty">No administrator changes recorded yet.</p>}</div></section>}
    </>}
    <AdminCommercialPanels />
    <p className="fine">Administrator actions are permission-checked by the KFI API. Do not share administrator accounts. Use a separate named account for each operator.</p>
  </main>;
}
