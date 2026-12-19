"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { supabaseBrowser } from "@/lib/supabase";
import AdminCommercialPanels from "@/components/AdminCommercialPanels";
import WorkspaceNav from "@/components/WorkspaceNav";

type Tab = "overview" | "models" | "operations" | "analytics" | "customers" | "users" | "subscriptions" | "payments" | "requests" | "reconciliation" | "adverts" | "marketing" | "services" | "audit";
type Summary = { role: string; currency: string; metrics: Record<string, number> };
type Subscription = { id: string; user_id: string; plan: string; status: string; provider: string; amount_minor: number | null; currency: string | null; current_period_end: string | null; created_at: string };
type Payment = { id: string; user_id: string; tx_ref: string; plan: string; provider: string; amount_minor: number; currency: string; status: string; payment_method: string | null; created_at: string; paid_at: string | null };
type Campaign = { id: string; name: string; advertiser: string | null; placement: string; format: string; headline: string; body?: string | null; creative_url?: string | null; destination_url?: string | null; status: string; starts_at: string | null; ends_at: string | null; impressions: number; clicks: number; budget_minor: number | null; currency: string };
type Service = { id: string; service_key: string; name: string; description: string | null; access_level: string; status: string; category: string };
type Customer = { user_id: string; subscription_records: number; paid_orders: number; lifetime_paid_minor: number; currency: string | null; latest_plan: string | null; latest_subscription_status: string | null; first_seen_at: string; last_seen_at: string };
type Audit = { actor_user_id: string; action: string; entity_type: string; entity_id: string | null; created_at: string; details: Record<string, unknown> };
type AdminUser = { user_id: string; role: string; status: string; created_at: string; created_by: string | null };

const tabs: { id: Tab; label: string }[] = [
  { id: "overview", label: "Overview" }, { id: "models", label: "Model governance" }, { id: "operations", label: "Platform operations" }, { id: "analytics", label: "Analytics" }, { id: "customers", label: "Customers" }, { id: "users", label: "Admin users" }, { id: "subscriptions", label: "Subscriptions" },
  { id: "payments", label: "Payments" }, { id: "requests", label: "Requests" }, { id: "reconciliation", label: "Reconciliation" }, { id: "adverts", label: "Adverts" },
  { id: "marketing", label: "Marketing" }, { id: "services", label: "Services" }, { id: "audit", label: "Audit log" },
];

export default function AdminPage() {
  const [tab, setTab] = useState<Tab>("overview");
  const [directorySearch, setDirectorySearch] = useState("");
  const [token, setToken] = useState("");
  const [summary, setSummary] = useState<Summary | null>(null);
  const [operations, setOperations] = useState<any>(null);
  const [identityReview, setIdentityReview] = useState<any>(null);
  const [fixtureAdjudications, setFixtureAdjudications] = useState<any[]>([]);
  const [adjudicationDrafts, setAdjudicationDrafts] = useState<Record<string, any>>({});
  const [aiIntelligence, setAiIntelligence] = useState<any>(null);
  const [aiEntityReview, setAiEntityReview] = useState<any[]>([]);
  const [aiEntityReviewCanonicalTeams, setAiEntityReviewCanonicalTeams] = useState<any[]>([]);
  const [aiAliasSelections, setAiAliasSelections] = useState<Record<string, string>>({});
  const [aiEntityReviewConfigured, setAiEntityReviewConfigured] = useState(false);
  const [modelIntelligence, setModelIntelligence] = useState<any>(null);
  const [registeredModels, setRegisteredModels] = useState<any[]>([]);
  const [modelComparisons, setModelComparisons] = useState<any[]>([]);
  const [modelMonitoring, setModelMonitoring] = useState<any>(null);
  const [modelHistory, setModelHistory] = useState<Record<string, any[]>>({});
  const [modelArtifacts, setModelArtifacts] = useState<Record<string, any[]>>({});
  const [artifactFiles, setArtifactFiles] = useState<Record<string, File | null>>({});
  const [championExperimentId, setChampionExperimentId] = useState("");
  const [challengerExperimentId, setChallengerExperimentId] = useState("");
  const [registryName, setRegistryName] = useState("kfi-market-model");
  const [registryVersion, setRegistryVersion] = useState("");
  const [registryMarket, setRegistryMarket] = useState("1x2");
  const [registryExperiment, setRegistryExperiment] = useState("");
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [adminUsers, setAdminUsers] = useState<AdminUser[]>([]);
  const [newAdminUserId, setNewAdminUserId] = useState("");
  const [newAdminRole, setNewAdminRole] = useState("operations_admin");
  const [subscriptions, setSubscriptions] = useState<Subscription[]>([]);
  const [payments, setPayments] = useState<Payment[]>([]);
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [services, setServices] = useState<Service[]>([]);
  const [audit, setAudit] = useState<Audit[]>([]);
  const [analytics, setAnalytics] = useState<any>(null);
  const [cancellations, setCancellations] = useState<any[]>([]);
  const [refunds, setRefunds] = useState<any[]>([]);
  const [reconciliation, setReconciliation] = useState<any[]>([]);
  const [unmatchedOrders, setUnmatchedOrders] = useState(0);
  const [error, setError] = useState("");
  const [panelFailures, setPanelFailures] = useState<string[]>([]);
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const hasLoadedSummary = useRef(false);
  const summaryCache = useRef<{ token: string; value: Summary } | null>(null);
  const summaryRequestCache = useRef<{ token: string; promise: Promise<Summary> } | null>(null);
  const [saving, setSaving] = useState(false);
  const [campaignName, setCampaignName] = useState("");
  const [advertiser, setAdvertiser] = useState("");
  const [placement, setPlacement] = useState("homepage");
  const [headline, setHeadline] = useState("");
  const [campaignBody, setCampaignBody] = useState("");
  const [creativeUrl, setCreativeUrl] = useState("");
  const [campaignFormat, setCampaignFormat] = useState("banner");
  const [destinationUrl, setDestinationUrl] = useState("");
  const [campaignStatus, setCampaignStatus] = useState("draft");
  const [campaignStarts, setCampaignStarts] = useState("");
  const [campaignEnds, setCampaignEnds] = useState("");
  const [campaignBudget, setCampaignBudget] = useState("");
  const [marketingCampaigns, setMarketingCampaigns] = useState<any[]>([]);
  const [referralCodes, setReferralCodes] = useState<any[]>([]);
  const [referralRedemptions, setReferralRedemptions] = useState<any[]>([]);
  const [marketingAnalytics, setMarketingAnalytics] = useState<any>(null);
  const [marketingName, setMarketingName] = useState("");
  const [marketingObjective, setMarketingObjective] = useState("conversion");
  const [marketingChannel, setMarketingChannel] = useState("email");
  const [marketingAudience, setMarketingAudience] = useState("all_opted_in");
  const [marketingMessage, setMarketingMessage] = useState("");
  const [marketingLandingUrl, setMarketingLandingUrl] = useState("");

  const api = process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\/$/, "");

  const request = useCallback(async (path: string, options: RequestInit = {}) => {
    if (!api) throw new Error("The KFI API URL is not configured.");
    const response = await fetch(`${api}${path}`, {
      ...options,
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json", ...(options.headers ?? {}) },
      signal: options.signal ?? AbortSignal.timeout(15000),
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = typeof body.detail === "string"
        ? body.detail
        : JSON.stringify(body.detail ?? "Administrator request failed.");
      throw new Error(`${response.status} ${path}: ${detail}`);
    }
    return body;
  }, [api, token]);

  const load = useCallback(async () => {
    if (!token) return;
    if (!hasLoadedSummary.current) setLoading(true);
    setError("");
    setPanelFailures([]);
    try {
      const cachedSummary = summaryCache.current?.token === token ? summaryCache.current.value : null;
      let summaryResponse: Summary;
      if (cachedSummary) {
        summaryResponse = cachedSummary;
      } else {
        let pending = summaryRequestCache.current?.token === token
          ? summaryRequestCache.current.promise : null;
        if (!pending) {
          pending = request("/v1/admin/summary").then(value => value as Summary);
          summaryRequestCache.current = { token, promise: pending };
        }
        try {
          summaryResponse = await pending;
          summaryCache.current = { token, value: summaryResponse };
        } catch (summaryError) {
          if (summaryRequestCache.current?.promise === pending) summaryRequestCache.current = null;
          throw summaryError;
        }
      }
      const role = summaryResponse.role as string;
      setSummary(summaryResponse);
      hasLoadedSummary.current = true;
      // Render the administration shell as soon as the role and summary are known.
      // Secondary workspaces continue loading independently in the background.
      setLoading(false);

      const jobs: { key: string; promise: Promise<any> }[] = [];
      const add = (key: string, path: string) => {
        jobs.push({ key, promise: request(path) });
      };
      // Fetch only the active workspace. The summary endpoint above remains the
      // fast access gate; expensive workspace data is loaded on demand per tab.
      if (tab === "operations" && ["super_admin", "operations_admin"].includes(role)) {
        add("operations", "/v1/admin/operations");
        add("footballIntegrity", "/v1/admin/football-integrity");
        add("identityReview", "/v1/admin/identity-review");
        add("fixtureAdjudications", "/v1/admin/fixture-adjudications");
        add("aiIntelligence", "/v1/admin/ai-intelligence");
        add("aiEntityReview", "/v1/admin/ai-intelligence/entities?limit=100");
      }
      if (tab === "models" && ["super_admin", "operations_admin"].includes(role)) {
        add("modelIntelligence", "/v1/admin/model-intelligence");
        add("registeredModels", "/v1/admin/models");
        add("modelComparisons", "/v1/admin/model-comparisons");
        add("modelMonitoring", "/v1/admin/model-monitoring?window_days=30&minimum_sample=30");
      }
      if (tab === "customers" && ["super_admin", "operations_admin", "support_admin"].includes(role)) add("customers", "/v1/admin/customers");
      if (tab === "users" && role === "super_admin") add("adminUsers", "/v1/admin/users");
      if (tab === "subscriptions" && ["super_admin", "finance_admin", "operations_admin", "support_admin"].includes(role)) add("subscriptions", "/v1/admin/subscriptions");
      if (tab === "payments" && ["super_admin", "finance_admin", "support_admin"].includes(role)) add("payments", "/v1/admin/payments");
      if (tab === "adverts" && ["super_admin", "content_admin", "operations_admin"].includes(role)) add("campaigns", "/v1/admin/ad-campaigns");
      if (tab === "services" && ["super_admin", "content_admin", "operations_admin"].includes(role)) add("services", "/v1/admin/services");
      if (tab === "marketing") {
        if (["super_admin", "content_admin", "operations_admin"].includes(role)) {
          add("marketingCampaigns", "/v1/admin/marketing/campaigns");
          add("referralCodes", "/v1/admin/referrals");
        }
        if (["super_admin", "operations_admin", "finance_admin"].includes(role)) add("referralRedemptions", "/v1/admin/referral-redemptions");
        if (["super_admin", "content_admin", "operations_admin", "finance_admin"].includes(role)) add("marketingAnalytics", "/v1/admin/marketing/analytics");
      }
      if (tab === "audit" && ["super_admin", "operations_admin", "finance_admin"].includes(role)) add("audit", "/v1/admin/audit-log");
      if ((tab === "analytics" || tab === "overview") && ["super_admin", "operations_admin", "finance_admin"].includes(role)) add("analytics", "/v1/admin/analytics");
      if (tab === "overview" && ["super_admin", "operations_admin"].includes(role)) add("modelMonitoring", "/v1/admin/model-monitoring?window_days=30&minimum_sample=30");
      if (tab === "requests") {
        if (["super_admin", "operations_admin", "finance_admin", "support_admin"].includes(role)) add("cancellations", "/v1/admin/cancellation-requests");
        if (["super_admin", "operations_admin", "finance_admin"].includes(role)) add("refunds", "/v1/admin/refund-requests");
      }
      if (tab === "reconciliation" && ["super_admin", "finance_admin"].includes(role)) add("reconciliation", "/v1/admin/reconciliation");

      const applyPanel = (key: string, value: any) => {
        switch (key) {
          case "operations": setOperations((current: any) => value ? { ...value, football_integrity: current?.football_integrity ?? null } : current); break;
          case "footballIntegrity": setOperations((current: any) => ({ ...(current ?? {}), football_integrity: value })); break;
          case "identityReview": setIdentityReview(value); break;
          case "fixtureAdjudications": setFixtureAdjudications(value.items ?? []); break;
          case "aiIntelligence": setAiIntelligence(value); break;
          case "aiEntityReview":
            setAiEntityReview(value.items ?? []);
            setAiEntityReviewCanonicalTeams(value.canonical_teams ?? []);
            setAiEntityReviewConfigured(Boolean(value.configured));
            break;
          case "modelIntelligence": setModelIntelligence(value); break;
          case "registeredModels": setRegisteredModels(value.items ?? []); break;
          case "modelComparisons": setModelComparisons(value.items ?? []); break;
          case "modelMonitoring": setModelMonitoring(value); break;
          case "customers": setCustomers(value.items ?? []); break;
          case "adminUsers": setAdminUsers(value.items ?? []); break;
          case "subscriptions": setSubscriptions(value.items ?? []); break;
          case "payments": setPayments(value.items ?? []); break;
          case "campaigns": setCampaigns(value.items ?? []); break;
          case "services": setServices(value.items ?? []); break;
          case "audit": setAudit(value.items ?? []); break;
          case "marketingCampaigns": setMarketingCampaigns(value.items ?? []); break;
          case "referralCodes": setReferralCodes(value.items ?? []); break;
          case "referralRedemptions": setReferralRedemptions(value.items ?? []); break;
          case "marketingAnalytics": setMarketingAnalytics(value); break;
          case "analytics": setAnalytics(value); break;
          case "cancellations": setCancellations(value.items ?? []); break;
          case "refunds": setRefunds(value.items ?? []); break;
          case "reconciliation":
            setReconciliation(value.items ?? []);
            setUnmatchedOrders(value.unmatched_orders ?? 0);
            break;
        }
      };
      const settled = await Promise.allSettled(jobs.map(async job => {
        const value = await job.promise;
        applyPanel(job.key, value);
        return job.key;
      }));
      const failed = jobs.flatMap((job, index) => {
        const result = settled[index];
        return result.status === "rejected"
          ? [`${job.key}: ${result.reason instanceof Error ? result.reason.message : String(result.reason)}`]
          : [];
      });
      setPanelFailures(failed);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load the administration centre.");
    } finally {
      setLoading(false);
    }
  }, [request, token, tab]);

  const updateAdjudicationDraft = (fixtureId: string, field: string, value: string) => {
    setAdjudicationDrafts(current => ({
      ...current,
      [fixtureId]: { result_status: "FT", home_goals: "", away_goals: "", rationale: "", withdrawal_rationale: "", ...current[fixtureId], [field]: value },
    }));
  };

  const submitAdjudication = async (fixtureId: string) => {
    const draft = adjudicationDrafts[fixtureId] ?? {};
    if (draft.home_goals === "" || draft.away_goals === "" || !String(draft.rationale ?? "").trim()) {
      setError("Enter both scores and a documented adjudication rationale.");
      return;
    }
    setSaving(true); setError(""); setNotice("");
    try {
      await request("/v1/admin/fixture-adjudications", {
        method: "POST",
        body: JSON.stringify({
          fixture_id: fixtureId, result_status: draft.result_status ?? "FT",
          home_goals: Number(draft.home_goals), away_goals: Number(draft.away_goals),
          rationale: draft.rationale,
        }),
      });
      setNotice("Adjudication recorded. The original provider fixture and prediction ledger were not changed.");
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Could not record adjudication."); }
    finally { setSaving(false); }
  };

  const withdrawAdjudication = async (adjudicationId: string, fixtureId: string) => {
    const rationale = String(adjudicationDrafts[fixtureId]?.withdrawal_rationale ?? "").trim();
    if (!rationale) { setError("Enter a reason before withdrawing this adjudication."); return; }
    setSaving(true); setError(""); setNotice("");
    try {
      await request("/v1/admin/fixture-adjudications/" + adjudicationId + "/withdraw", {
        method: "POST", body: JSON.stringify({ rationale }),
      });
      setNotice("Adjudication withdrawn. Its history remains in the audit ledger.");
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Could not withdraw adjudication."); }
    finally { setSaving(false); }
  };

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

  useEffect(() => {
    if (!token || tab !== "operations") return;
    let active = true;
    const refreshOperations = async () => {
      try {
        const [snapshot, intelligence, identity, decisions] = await Promise.all([request("/v1/admin/operations"), request("/v1/admin/model-intelligence"), request("/v1/admin/identity-review"), request("/v1/admin/fixture-adjudications")]);
        if (active) { setOperations(snapshot); setModelIntelligence(intelligence); setIdentityReview(identity); setFixtureAdjudications(decisions.items ?? []); }
      } catch {
        // Keep the last known snapshot visible; manual refresh surfaces errors.
      }
    };
    const interval = window.setInterval(() => void refreshOperations(), 60_000);
    return () => { active = false; window.clearInterval(interval); };
  }, [request, token, tab]);

  useEffect(() => {
    if (!token || tab !== "overview" || !summary?.role) return;
    const role = summary.role;
    if (!["super_admin", "operations_admin", "finance_admin"].includes(role)) return;
    let active = true;
    const refreshOverview = async () => {
      try {
        const analyticsResult = await request("/v1/admin/analytics");
        if (active) setAnalytics(analyticsResult);
        if (["super_admin", "operations_admin"].includes(role)) {
          const monitoringResult = await request("/v1/admin/model-monitoring?window_days=30&minimum_sample=30");
          if (active) setModelMonitoring(monitoringResult);
        }
      } catch {
        // Preserve the last successful overview snapshot; manual refresh surfaces errors.
      }
    };
    const interval = window.setInterval(() => void refreshOverview(), 300_000);
    return () => { active = false; window.clearInterval(interval); };
  }, [request, token, tab, summary?.role]);

  async function provisionAdminUser(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setSaving(true); setError(""); setNotice("");
    try {
      await request("/v1/admin/users", { method: "POST", body: JSON.stringify({
        user_id: newAdminUserId.trim(), role: newAdminRole, status: "active",
      }) });
      setNewAdminUserId(""); setNotice("Administrator role provisioned."); await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Could not provision administrator."); }
    finally { setSaving(false); }
  }

  async function updateAdminUser(item: AdminUser, changes: { role?: string; status?: string }) {
    setSaving(true); setError(""); setNotice("");
    try {
      await request(`/v1/admin/users/${item.user_id}`, { method: "PATCH", body: JSON.stringify(changes) });
      setNotice(`Administrator ${item.user_id.slice(0, 8)} updated.`); await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Could not update administrator."); }
    finally { setSaving(false); }
  }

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
        name: campaignName, advertiser: advertiser || null, placement, format: campaignFormat,
        headline, body: campaignBody || null, creative_url: creativeUrl || null, destination_url: destinationUrl || null, status: campaignStatus, currency: "KES",
        starts_at: campaignStarts ? new Date(campaignStarts).toISOString() : null,
        ends_at: campaignEnds ? new Date(campaignEnds).toISOString() : null,
        budget_minor: campaignBudget ? Math.round(Number(campaignBudget) * 100) : null,
      }) });
      setCampaignName(""); setAdvertiser(""); setHeadline(""); setCampaignBody(""); setCreativeUrl(""); setCampaignFormat("banner"); setDestinationUrl(""); setCampaignStarts(""); setCampaignEnds(""); setCampaignBudget("");
      setNotice("Advert campaign created."); await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Campaign could not be created."); }
    finally { setSaving(false); }
  }

  async function createMarketingCampaign(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault(); setSaving(true); setNotice(""); setError("");
    try {
      await request("/v1/admin/marketing/campaigns", { method: "POST", body: JSON.stringify({
        name: marketingName, objective: marketingObjective, channel: marketingChannel,
        audience_segment: marketingAudience, message: marketingMessage || null,
        landing_url: marketingLandingUrl || null, currency: "KES",
      }) });
      setMarketingName(""); setMarketingMessage(""); setMarketingLandingUrl("");
      setNotice("Marketing campaign saved as a draft. No messages have been sent."); await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Marketing campaign could not be saved."); }
    finally { setSaving(false); }
  }

  async function publishMarketingCampaign(item: any) {
    if (!window.confirm("Publish this email campaign to users who have explicitly opted in?")) return;
    setSaving(true); setNotice(""); setError("");
    try {
      const result = await request("/v1/admin/marketing/campaigns/" + item.id + "/publish", { method: "POST" });
      setNotice("Campaign queued for " + result.queued_recipients + " opted-in recipients. Delivery will run through the email worker.");
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Campaign could not be published."); }
    finally { setSaving(false); }
  }

  async function updateReferralCode(item: any, changes: Record<string, unknown>) {
    setSaving(true); setNotice(""); setError("");
    try {
      await request("/v1/admin/referrals/" + item.id, { method: "PATCH", body: JSON.stringify(changes) });
      setNotice("Referral code settings updated and recorded in the administrator audit log."); await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Referral code update failed."); }
    finally { setSaving(false); }
  }

  async function decideReferralReward(item: any, status: "rewarded" | "rejected") {
    const reference = status === "rewarded" ? window.prompt("Enter the external reward fulfilment reference (required):") : null;
    if (status === "rewarded" && !reference?.trim()) return;
    if (!window.confirm(status === "rewarded" ? "Confirm the reward was actually fulfilled outside KFI?" : "Reject this referral reward?")) return;
    setSaving(true); setNotice(""); setError("");
    try {
      await request("/v1/admin/referral-redemptions/" + item.id, {
        method: "PATCH",
        body: JSON.stringify({ status, fulfillment_reference: reference?.trim() || null }),
      });
      setNotice(status === "rewarded" ? "Reward fulfilment recorded." : "Referral reward rejected."); await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Referral reward decision failed."); }
    finally { setSaving(false); }
  }

  async function updateMarketingCampaign(item: any, status: string) {
    setSaving(true); setNotice(""); setError("");
    try {
      await request("/v1/admin/marketing/campaigns/" + item.id, { method: "PATCH", body: JSON.stringify({ status }) });
      setNotice("Marketing campaign status updated. No messages have been sent."); await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Marketing campaign update failed."); }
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
    (item.id === "models" && ["super_admin","operations_admin"].includes(summary?.role ?? "")) ||
    (item.id === "operations" && ["super_admin","operations_admin"].includes(summary?.role ?? "")) ||
    (item.id === "analytics" && ["super_admin","finance_admin","operations_admin"].includes(summary?.role ?? "")) ||
    (item.id === "requests" && ["super_admin","finance_admin","operations_admin","support_admin"].includes(summary?.role ?? "")) ||
    (item.id === "reconciliation" && ["super_admin","finance_admin"].includes(summary?.role ?? "")) ||
    (item.id === "customers" && ["super_admin","operations_admin","support_admin"].includes(summary?.role ?? "")) ||
    (item.id === "users" && summary?.role === "super_admin") ||
    (item.id === "subscriptions" && ["super_admin","finance_admin","operations_admin","support_admin"].includes(summary?.role ?? "")) ||
    (item.id === "payments" && ["super_admin","finance_admin","support_admin"].includes(summary?.role ?? "")) ||
    (["adverts","services"].includes(item.id) && ["super_admin","content_admin","operations_admin"].includes(summary?.role ?? "")) ||
    (item.id === "marketing" && ["super_admin","content_admin","operations_admin","finance_admin"].includes(summary?.role ?? "")) ||
    (item.id === "audit" && ["super_admin","operations_admin","finance_admin"].includes(summary?.role ?? ""))
  );


  async function compareModelExperiments(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setSaving(true); setError(""); setNotice("");
    try {
      const result = await request("/v1/admin/models/compare", { method: "POST", body: JSON.stringify({
        champion_experiment_id: championExperimentId.trim(),
        challenger_experiment_id: challengerExperimentId.trim(),
        minimum_test_n: 100, minimum_brier_improvement: 0, maximum_log_loss_regression: 0,
      }) });
      setNotice(`Comparison completed: ${result.status}. This is evidence only; it does not promote a model.`);
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Model comparison failed."); }
    finally { setSaving(false); }
  }

  async function rollbackModelVersion(item: any) {
    const incumbent = registeredModels.find(x=>x.market===item.market && x.state==="production");
    if (!incumbent) { setError("No current production registry entry exists for this market."); return; }
    const comparison = modelComparisons.find(x=>
      x.market===item.market && x.champion_experiment_id===incumbent.experiment_id &&
      x.challenger_experiment_id===item.experiment_id && x.status==="evidence_passed" &&
      x.evidence?.cohort_match===true && Number(x.evidence?.n_test)>=100
    );
    if (!comparison) { setError("A passing matched-cohort comparison against the current production model is required."); return; }
    const reason = window.prompt(`Document rollback to ${item.model_name} ${item.model_version}:`)?.trim();
    if (!reason) return;
    setSaving(true); setError(""); setNotice("");
    try {
      const result = await request(`/v1/admin/models/${encodeURIComponent(item.market)}/rollback`, {
        method: "POST", body: JSON.stringify({
          target_model_name: item.model_name, target_model_version: item.model_version,
          comparison_id: comparison.comparison_id, reason,
        }),
      });
      setNotice(`Registry rollback recorded: ${result.target}. Serving traffic was not changed.`);
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Model registry rollback failed."); }
    finally { setSaving(false); }
  }

  async function loadModelHistory(item: any) {
    const key = `${item.model_name}:${item.model_version}:${item.market}`;
    try {
      const result = await request(`/v1/admin/models/${encodeURIComponent(item.model_name)}/${encodeURIComponent(item.model_version)}/${encodeURIComponent(item.market)}/history`);
      setModelHistory(current=>({...current,[key]:result.items ?? []}));
    } catch (e) { setError(e instanceof Error ? e.message : "Model history could not be loaded."); }
  }

  async function loadModelArtifacts(item: any) {
    const key = `${item.model_name}:${item.model_version}:${item.market}`;
    try {
      const result = await request(`/v1/admin/models/${encodeURIComponent(item.model_name)}/${encodeURIComponent(item.model_version)}/${encodeURIComponent(item.market)}/artifacts`);
      setModelArtifacts(current=>({...current,[key]:result.items ?? []}));
    } catch (e) { setError(e instanceof Error ? e.message : "Model artifacts could not be loaded."); }
  }

  async function activateShadowPointer(item: any) {
    const key = `${item.model_name}:${item.model_version}:${item.market}`;
    const artifacts = modelArtifacts[key] ?? [];
    const artifact = [...artifacts]
      .filter((entry:any)=>entry.validation_status==="validated")
      .sort((a:any,b:any)=>new Date(b.created_at).getTime()-new Date(a.created_at).getTime())[0];
    if (!artifact) { setError("Load artifacts and ensure this model has a validated ONNX artifact first."); return; }
    const reason = window.prompt("Reason for selecting this artifact for shadow inference:")?.trim();
    if (!reason) return;
    setSaving(true); setError(""); setNotice("");
    try {
      await request(`/v1/admin/model-serving/${encodeURIComponent(item.market)}/activate`, {
        method: "POST",
        body: JSON.stringify({ artifact_id: artifact.artifact_id, reason }),
      });
      setNotice(`${item.market} ONNX artifact selected for shadow inference. Production traffic remains off.`);
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Shadow serving pointer activation failed."); }
    finally { setSaving(false); }
  }

  async function setProductionTraffic(item: any, enabled: boolean) {
    const reason = window.prompt(enabled
      ? "Reason for enabling production ONNX traffic:"
      : "Reason for disabling production ONNX traffic and returning to baseline:")?.trim();
    if (!reason) return;
    const payload: any = { enabled, reason };
    if (enabled) {
      const comparison = modelComparisons.find((entry:any)=>
        entry.challenger_experiment_id===item.experiment_id &&
        entry.status==="evidence_passed" && entry.evidence?.cohort_match===true
      );
      if (!comparison) { setError("A passing matched-cohort comparison is required."); return; }
      const stagingReleaseId = window.prompt("Verified staging release/workflow run ID:")?.trim();
      if (!stagingReleaseId) return;
      const evidenceHash = window.prompt("SHA-256 of the signed staging acceptance report:")?.trim().toLowerCase();
      if (!evidenceHash || !/^[0-9a-f]{64}$/.test(evidenceHash)) {
        setError("Enter a valid 64-character SHA-256 evidence digest."); return;
      }
      if (!window.confirm("Confirm runtime parity tests passed against the baseline?")) return;
      if (!window.confirm("Confirm fallback tests passed and preserve baseline fallback?")) return;
      if (!window.confirm("Confirm rollback tests passed and the rollback procedure was rehearsed?")) return;
      payload.comparison_id = comparison.comparison_id;
      payload.staging_release_id = stagingReleaseId;
      payload.evidence_report_sha256 = evidenceHash;
      payload.runtime_parity_passed = true;
      payload.fallback_test_passed = true;
      payload.rollback_test_passed = true;
    }
    setSaving(true); setError(""); setNotice("");
    try {
      await request(
        `/v1/admin/model-serving/${encodeURIComponent(item.market)}/production-traffic`,
        { method: "POST", body: JSON.stringify(payload) },
      );
      setNotice(enabled
        ? `${item.market} production traffic enabled. It takes effect on the next forecast generation.`
        : `${item.market} production traffic disabled. Baseline forecasts resume on the next generation.`);
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Production traffic control failed."); }
    finally { setSaving(false); }
  }

  async function uploadModelArtifact(item: any) {
    const key = `${item.model_name}:${item.model_version}:${item.market}`;
    const file = artifactFiles[key];
    if (!file) { setError("Choose an ONNX file before staging the artifact."); return; }
    if (!file.name.toLowerCase().endsWith(".onnx") || file.size < 1 || file.size > 20 * 1024 * 1024) {
      setError("Choose a valid .onnx file no larger than 20 MiB."); return;
    }
    if (!item.experiment_id) { setError("This registry version has no linked experiment."); return; }
    setSaving(true); setError(""); setNotice("");
    try {
      const bytes = await file.arrayBuffer();
      const digest = await crypto.subtle.digest("SHA-256", bytes);
      const sha256 = Array.from(new Uint8Array(digest)).map(value=>value.toString(16).padStart(2,"0")).join("");
      const binary = new Uint8Array(bytes);
      let binaryString = "";
      for (let offset=0; offset<binary.length; offset+=0x8000) {
        binaryString += String.fromCharCode(...binary.subarray(offset,offset+0x8000));
      }
      const artifact_base64 = btoa(binaryString);
      const result = await request(`/v1/admin/models/${encodeURIComponent(item.model_name)}/${encodeURIComponent(item.model_version)}/${encodeURIComponent(item.market)}/artifacts`, {
        method: "POST",
        body: JSON.stringify({experiment_id:item.experiment_id,artifact_format:"onnx",artifact_base64,sha256}),
      });
      setArtifactFiles(current=>({...current,[key]:null}));
      setNotice(`Artifact ${result.artifact_id} passed integrity and ONNX checks. It is staged, not serving.`);
      await loadModelArtifacts(item);
    } catch (e) { setError(e instanceof Error ? e.message : "Artifact staging failed."); }
    finally { setSaving(false); }
  }

  async function registerModelCandidate(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setSaving(true); setError(""); setNotice("");
    try {
      await request("/v1/admin/models", { method: "POST", body: JSON.stringify({
        model_name: registryName.trim(), model_version: registryVersion.trim(),
        market: registryMarket, experiment_id: registryExperiment.trim() || null,
      }) });
      setRegistryVersion(""); setRegistryExperiment("");
      setNotice("Candidate model registered. It is not active in prediction serving.");
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Candidate registration failed."); }
    finally { setSaving(false); }
  }

  async function transitionModel(item: any, nextState: string) {
    const reason = window.prompt(`Reason for ${nextState.replaceAll("_", " ")} transition:`)?.trim();
    if (!reason) return;
    const calibrationStatus = ["approved", "production"].includes(nextState)
      ? window.prompt("Calibration status: enter passed or waived_with_audit. An audited waiver requires a documented reason.", item.calibration_status || "pending")?.trim()
      : item.calibration_status;
    if (["approved", "production"].includes(nextState) && !["passed", "waived_with_audit"].includes(calibrationStatus || "")) {
      setError("Model approval requires passed calibration or an audited waiver before shadow activation.");
      return;
    }
    setSaving(true); setError(""); setNotice("");
    try {
      await request(`/v1/admin/models/${encodeURIComponent(item.model_name)}/${encodeURIComponent(item.model_version)}/${encodeURIComponent(item.market)}/transition`, {
        method: "POST", body: JSON.stringify({
          next_state: nextState, reason,
          evidence_experiment_id: item.experiment_id || null,
          comparison_id: modelComparisons.find(x=>x.challenger_experiment_id===item.experiment_id && x.status==="evidence_passed" && x.evidence?.cohort_match===true)?.comparison_id || null,
          calibration_status: calibrationStatus,
        }),
      });
      setNotice(`Model ${item.model_name} ${item.model_version} moved to ${nextState}.`);
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Model transition failed."); }
    finally { setSaving(false); }
  }

  async function publishAnnouncement() {
    const title = window.prompt("Announcement title (max 160 characters):")?.trim();
    if (!title) return;
    const message = window.prompt("Announcement message (max 1,000 characters):")?.trim();
    if (!message) return;
    setSaving(true); setError(""); setNotice("");
    try {
      const result = await request("/v1/admin/announcements", {
        method: "POST", body: JSON.stringify({ title, message }),
      });
      setNotice(`Announcement queued for ${result.recipient_count} active members.`);
    } catch (e) { setError(e instanceof Error ? e.message : "Announcement could not be published."); }
    finally { setSaving(false); }
  }

  async function decideCancellation(item: any, status: string) {
    setSaving(true); setError(""); setNotice("");
    try {
      await request(`/v1/admin/cancellation-requests/${item.id}`, {
        method: "PATCH", body: JSON.stringify({ status, review_note: status === "completed" ? "Cancellation completed by administrator." : "" }),
      });
      setNotice(`Cancellation request ${status.replaceAll("_"," ")}.`); await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Cancellation decision failed."); }
    finally { setSaving(false); }
  }

  async function decideRefund(item: any, status: string) {
    let provider_refund_reference: string | undefined;
    if (status === "completed") {
      provider_refund_reference = window.prompt("Enter the provider refund reference after completing the refund:")?.trim();
      if (!provider_refund_reference) return;
    }
    setSaving(true); setError(""); setNotice("");
    try {
      await request(`/v1/admin/refund-requests/${item.id}`, {
        method: "PATCH", body: JSON.stringify({ status, provider_refund_reference }),
      });
      setNotice(status === "completed" ? "Refund marked completed with provider reference." : `Refund request ${status.replaceAll("_"," ")}.`);
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Refund decision failed."); }
    finally { setSaving(false); }
  }

  async function reconcile(item: Payment) {
    const amount = window.prompt(`Enter statement amount in ${item.currency} (major units):`);
    if (amount === null || !amount.trim() || !Number.isFinite(Number(amount)) || Number(amount) < 0) return;
    const reference = window.prompt("Enter provider settlement/statement reference (optional):") || "";
    setSaving(true); setError(""); setNotice("");
    try {
      await request("/v1/admin/reconciliation", { method: "POST", body: JSON.stringify({
        payment_order_id: item.id, statement_amount_minor: Math.round(Number(amount) * 100),
        statement_currency: item.currency, provider_statement_reference: reference || null,
      }) });
      setNotice(`Payment ${item.tx_ref} reconciled against the supplied statement values.`); await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Reconciliation failed."); }
    finally { setSaving(false); }
  }

  const money = (minor: number | null | undefined, currency = "KES") =>
    minor == null ? "—" : new Intl.NumberFormat("en-KE", { style: "currency", currency }).format(minor / 100);

  async function resolveAiAlias(aliasName: string) {
    const identityKey = aiAliasSelections[aliasName];
    if (!identityKey) {
      setError("Select the canonical KFI team before resolving this alias.");
      return;
    }
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const result = await request("/v1/admin/ai-intelligence/team-aliases", {
        method: "POST",
        body: JSON.stringify({ alias_name: aliasName, team_identity_key: identityKey }),
      });
      setNotice(`Alias “${aliasName}” mapped to ${result.canonical_team_name}; ${Number(result.events_resolved ?? 0)} existing evidence events resolved.`);
      setAiAliasSelections((current) => ({ ...current, [aliasName]: "" }));
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not resolve the AI team alias.");
    } finally {
      setSaving(false);
    }
  }

  return <main className="section pageSection adminPage">
    <WorkspaceNav />
    <div className="adminHeading"><div><div className="eyebrow">PLATFORM OPERATIONS</div><h2>Administrator Control Centre</h2><p className="sectionLead">Manage subscriptions, payments, advertising campaigns and KFI services.</p></div><button className="adminRefresh" onClick={() => void load()} disabled={loading}>Refresh data</button></div>
    {error && <div className="error" role="alert">{error}</div>}
    {panelFailures.length > 0 && <div className="error adminPanelFailures" role="status" aria-live="polite">
      <div><strong>Some administrator panels are unavailable.</strong> Other panels remain usable. Review the affected requests below and retry after checking API permissions, deployment version and database schema.</div>
      <ul>{panelFailures.map((failure, index) => <li key={String(index) + failure}>{failure}</li>)}</ul>
      <button className="adminRefresh" onClick={() => void load()} disabled={loading}>Retry unavailable panels</button>
    </div>}
    {notice && <div className="adminNotice" role="status">{notice}</div>}
    {loading ? <div className="empty"><h3>Verifying administrator access…</h3></div> : error && !summary ? <div className="empty"><h3>Administrator access unavailable</h3><p>Your account must be provisioned in the KFI administrator registry. Contact the platform owner if you believe this is an error.</p></div> :
    <>
      <div className="adminIdentity"><span>Signed in with administrator permissions</span><strong>{summary?.role?.replaceAll("_", " ")}</strong></div>
      <div className="adminTabs" role="tablist">{visibleTabs.map(item=><button key={item.id} className={tab===item.id?"active":""} onClick={()=>setTab(item.id)} role="tab" aria-selected={tab===item.id}>{item.label}</button>)}</div>
      {tab==="overview" && <section className="adminPanel">
        {summary?.role && ["super_admin","operations_admin"].includes(summary.role) && <div className="adminInfo"><strong>Member announcements</strong><p>Publish an in-app and email announcement to currently active members.</p><button disabled={saving} onClick={()=>void publishAnnouncement()}>Create announcement</button></div>}
        {[
          ["Active subscriptions",summary?.metrics.active_subscriptions],["Paid orders",summary?.metrics.paid_orders],
          ["Revenue this month (KES)",money(summary?.metrics.paid_revenue_month_minor)],["Pending payments",summary?.metrics.pending_payments],
          ["Active advert campaigns",summary?.metrics.active_campaigns],["Active services",summary?.metrics.active_services],
          ["Fixture catalogue",summary?.metrics.catalogue_fixtures],["Subscription records",summary?.metrics.subscription_records],
        ].map(([label,value])=><article className="adminMetric" key={String(label)}><small>{label}</small><strong>{value==null?"—":value}</strong></article>)}
        <div className="adminInfo"><strong>Operational safeguards</strong><p>Payment status is sourced from verified provider records. This console does not initiate refunds or activate live payment processing. Revenue remains separated by currency.</p></div>
        <h3>Revenue activity</h3><p className="sectionLead">Daily paid subscription receipts from the reporting API. Values remain grouped by currency.</p>
        <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Date</th><th>Currency</th><th>Paid orders</th><th>Collected</th></tr></thead><tbody>{(analytics?.revenue??[]).slice(0,8).map((r:any,i:number)=><tr key={i}><td>{new Date(r.day).toLocaleDateString()}</td><td>{r.currency}</td><td>{r.paid_orders}</td><td>{money(r.revenue_minor,r.currency)}</td></tr>)}</tbody></table>{!(analytics?.revenue??[]).length&&<p className="empty">Revenue trend data is not available yet. Open Analytics or refresh to retry.</p>}</div>

        <h3>Revenue trends</h3>
        <p className="sectionLead">Daily receipts for the selected reporting window and monthly receipts over the last 12 months. Each currency is charted independently; currencies are never combined.</p>
        <div className="adminAnalyticsGrid">
          <article className="adminAnalyticsCard"><h4>Daily revenue</h4>
            {Object.entries((analytics?.revenue??[]).reduce((groups:any,row:any)=>{(groups[row.currency]??=[]).push(row);return groups;},{})).map(([currency,rows]:[string,any])=>{
              const max=Math.max(1,...rows.map((row:any)=>Number(row.revenue_minor??0)));
              return <div className="adminBarGroup" key={currency}><strong>{currency}</strong>{rows.slice(-14).map((row:any,index:number)=><div className="adminBarRow" key={index}><small>{new Date(row.day).toLocaleDateString(undefined,{day:"2-digit",month:"short"})}</small><div className="adminBarTrack"><span style={{width:`${Math.max(0,Math.min(100,Number(row.revenue_minor??0)/max*100))}%`}}/></div><b>{money(row.revenue_minor,currency)}</b></div>)}</div>;
            })}
            {!(analytics?.revenue??[]).length&&<p className="empty">No paid receipts in this reporting window.</p>}
          </article>
          <article className="adminAnalyticsCard"><h4>Monthly revenue · 12 months</h4>
            {Object.entries((analytics?.monthly_revenue??[]).reduce((groups:any,row:any)=>{(groups[row.currency]??=[]).push(row);return groups;},{})).map(([currency,rows]:[string,any])=>{
              const max=Math.max(1,...rows.map((row:any)=>Number(row.revenue_minor??0)));
              return <div className="adminBarGroup" key={currency}><strong>{currency}</strong>{rows.map((row:any,index:number)=><div className="adminBarRow" key={index}><small>{new Date(row.month).toLocaleDateString(undefined,{month:"short",year:"2-digit"})}</small><div className="adminBarTrack"><span style={{width:`${Math.max(0,Math.min(100,Number(row.revenue_minor??0)/max*100))}%`}}/></div><b>{money(row.revenue_minor,currency)}</b></div>)}</div>;
            })}
            {!(analytics?.monthly_revenue??[]).length&&<p className="empty">No monthly paid receipts recorded.</p>}
          </article>
        </div>

        <h3>Membership and account health</h3>
        <div className="adminMetricGrid">
          <article className="adminMetric"><small>Total registered members</small><strong>{analytics?.members?.available?Number(analytics.members.total).toLocaleString():"—"}</strong><small>{analytics?.members?.note ?? "Auth metrics unavailable"}</small></article>
          <article className="adminMetric"><small>New registrations · 30 days</small><strong>{analytics?.members?.available?Number(analytics.members.new_last_30_days).toLocaleString():"—"}</strong></article>
          <article className="adminMetric"><small>Active accounts</small><strong>{analytics?.members?.available?Number(analytics.members.active).toLocaleString():"—"}</strong></article>
          <article className="adminMetric"><small>Suspended accounts</small><strong>{analytics?.members?.available?Number(analytics.members.suspended).toLocaleString():"—"}</strong></article>
        </div>
        <div className="adminAnalyticsGrid">
          <article className="adminAnalyticsCard"><h4>Monthly member registrations</h4>
            {(analytics?.members?.registrations_monthly??[]).length ? <div className="adminBarGroup">{(() => {const rows=analytics.members.registrations_monthly;const max=Math.max(1,...rows.map((row:any)=>Number(row.registrations??0)));return rows.map((row:any,index:number)=><div className="adminBarRow" key={index}><small>{new Date(row.month).toLocaleDateString(undefined,{month:"short",year:"2-digit"})}</small><div className="adminBarTrack"><span style={{width:`${Math.max(0,Math.min(100,Number(row.registrations??0)/max*100))}%`}}/></div><b>{Number(row.registrations??0).toLocaleString()}</b></div>);})()}</div> : <p className="empty">{analytics?.members?.note ?? "Registration history is unavailable."}</p>}
          </article>
          <article className="adminAnalyticsCard"><h4>Daily member registrations</h4>
            {(analytics?.members?.registrations_daily??[]).length ? <div className="adminBarGroup">{(() => {const rows=analytics.members.registrations_daily.slice(-14);const max=Math.max(1,...rows.map((row:any)=>Number(row.registrations??0)));return rows.map((row:any,index:number)=><div className="adminBarRow" key={index}><small>{new Date(row.day).toLocaleDateString(undefined,{day:"2-digit",month:"short"})}</small><div className="adminBarTrack"><span style={{width:`${Math.max(0,Math.min(100,Number(row.registrations??0)/max*100))}%`}}/></div><b>{Number(row.registrations??0).toLocaleString()}</b></div>);})()}</div> : <p className="empty">No registrations in this reporting window.</p>}
          </article>
        </div>

        <h3>Payment performance · last 30 days</h3>
        <div className="adminMetricGrid">
          <article className="adminMetric"><small>Payment attempts</small><strong>{Number(analytics?.payments?.total_orders??0).toLocaleString()}</strong></article>
          <article className="adminMetric"><small>Successful payments</small><strong>{Number(analytics?.payments?.successful??0).toLocaleString()}</strong><small>{analytics?.payments?.success_rate_pct==null?"—":`${analytics.payments.success_rate_pct}% of resolved`}</small></article>
          <article className="adminMetric"><small>Failed payments</small><strong>{Number(analytics?.payments?.failed??0).toLocaleString()}</strong><small>{analytics?.payments?.failure_rate_pct==null?"—":`${analytics.payments.failure_rate_pct}% of resolved`}</small></article>
          <article className="adminMetric"><small>Pending payments</small><strong>{Number(analytics?.payments?.pending??0).toLocaleString()}</strong><small>Excluded from success/failure denominator</small></article>
        </div>

        <h3>Football data and prediction operations</h3>
        <div className="adminMetricGrid">
          <article className="adminMetric"><small>Fixture freshness</small><strong>{analytics?.fixture_freshness?.status??"Unknown"}</strong><small>{analytics?.fixture_freshness?.age_hours==null?"No timestamp":`${analytics.fixture_freshness.age_hours} hours since update · ${analytics.fixture_freshness.threshold_hours}h target`}</small></article>
          <article className="adminMetric"><small>Prediction generation</small><strong>{analytics?.prediction_generation?.latest_runs?.[0]?.status??"No run recorded"}</strong><small>{analytics?.prediction_generation?.latest_runs?.[0]?.operation??"Prediction worker not yet observed"}</small><small>Latest ledger: {analytics?.prediction_generation?.latest_prediction_at?new Date(analytics.prediction_generation.latest_prediction_at).toLocaleString():"No ledger timestamp"}</small></article>
          <article className="adminMetric"><small>Provider telemetry</small><strong>{analytics?.provider_ingestion?.available?"Available":"Not recorded"}</strong><small>{(analytics?.provider_ingestion?.providers??[]).length} provider records</small></article>
          <article className="adminMetric"><small>Outstanding support tickets</small><strong>{Number(analytics?.support?.outstanding??0).toLocaleString()}</strong><small>{Number(analytics?.support?.high_priority??0).toLocaleString()} high / urgent</small></article>
        </div>
        <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Provider</th><th>Latest status</th><th>Last attempt</th><th>Fixtures returned</th><th>Duration</th><th>Issue</th></tr></thead><tbody>
          {(analytics?.provider_ingestion?.providers??[]).map((provider:any)=><tr key={provider.provider}><td>{provider.provider}</td><td><span className={`adminStatus adminStatus-${String(provider.status??"unknown").toLowerCase()}`}>{provider.status}</span></td><td>{provider.finished_at?new Date(provider.finished_at).toLocaleString():"—"}</td><td>{Number(provider.fixtures_returned??0).toLocaleString()}</td><td>{Number(provider.duration_ms??0).toLocaleString()} ms</td><td>{provider.error_summary||"—"}</td></tr>)}
        </tbody></table>{analytics?.provider_ingestion?.available&&!(analytics?.provider_ingestion?.providers??[]).length&&<p className="empty">No provider ingestion attempts have been recorded yet.</p>}{!analytics?.provider_ingestion?.available&&<p className="empty">Provider telemetry is not available; ingestion health cannot be assumed.</p>}</div>

        <h3>Prediction model performance and calibration</h3>
        <div className="adminMetricGrid">
          <article className="adminMetric"><small>Settled 1X2 sample</small><strong>{Number(analytics?.model_performance?.sample_size??0).toLocaleString()}</strong></article>
          <article className="adminMetric"><small>Observed accuracy</small><strong>{analytics?.model_performance?.accuracy==null?"—":`${(Number(analytics.model_performance.accuracy)*100).toFixed(1)}%`}</strong><small>Settled 1X2 outcomes</small></article>
          <article className="adminMetric"><small>Multiclass Brier score</small><strong>{analytics?.model_performance?.brier_score==null?"—":Number(analytics.model_performance.brier_score).toFixed(4)}</strong><small>Lower is better; sample size shown separately</small></article>
          <article className="adminMetric"><small>Calibration metadata</small><strong>{(analytics?.model_performance?.calibration_status_counts??[]).length}</strong><small>Distinct status labels in prediction ledger</small></article>
        </div>
        <p className="fine">{analytics?.model_performance?.note ?? "Model performance is unavailable."}</p>
        {modelMonitoring && <div className="adminInfo"><strong>Rolling model drift review</strong><p>{Number(modelMonitoring.drift_alerts??0).toLocaleString()} competition/model combinations flagged for review across the last {modelMonitoring.window_days} days. {modelMonitoring.note}</p></div>}
        <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Calibration status</th><th>Prediction records</th><th>Settled, scoreable</th></tr></thead><tbody>
          {(analytics?.model_performance?.calibration_status_counts??[]).map((row:any,index:number)=><tr key={index}><td>{row.calibration_status||"Not labelled"}</td><td>{Number(row.total??0).toLocaleString()}</td><td>{Number(row.scored??0).toLocaleString()}</td></tr>)}
        </tbody></table></div>

        <div className="adminActions">{visibleTabs.filter(x=>x.id!=="overview").slice(0,8).map(x=><button key={x.id} onClick={()=>{setDirectorySearch("");setTab(x.id);}}>{x.label}</button>)}</div>
      </section>}
      {tab==="operations" && <section className="adminPanel">
        <div className="adminPanelHead"><div><h3>Platform Operations Centre</h3><p className="sectionLead">Live read-only snapshot of the KFI API database, fixture catalogue, prediction ledger and configured integrations.</p></div><button className="adminRefresh" disabled={loading} onClick={()=>void load()}>Refresh checks</button></div>
        {!operations ? <div className="empty"><h3>Operational snapshot unavailable</h3><p>Refresh the administrator data and verify the API deployment.</p></div> : <>
          {operations.system_health && <><h4>System health diagnostics</h4>
          <p className="fine">Checked {operations.checked_at ? new Date(operations.checked_at).toLocaleString() : "timestamp unavailable"}. Unknown checks indicate missing evidence, not a healthy service. Disabled payment processing is informational.</p>
          <div className="adminMetricGrid">
            <article className="adminMetric"><small>Overall operational status</small><strong>{String(operations.system_health.status ?? "unknown").toUpperCase()}</strong></article>
            {Object.entries(operations.system_health.counts ?? {}).map(([key,value])=><article className="adminMetric" key={key}><small>{key.replaceAll("_"," ")}</small><strong>{Number(value ?? 0).toLocaleString()}</strong></article>)}
          </div>
          <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Component</th><th>Status</th><th>Diagnostic</th></tr></thead><tbody>
            {(operations.system_health.checks ?? []).map((check:any)=><tr key={check.key}><td>{check.label}</td><td><strong>{String(check.status).replaceAll("_"," ")}</strong></td><td>{check.detail}</td></tr>)}
          </tbody></table></div>
          <p className="fine">{operations.system_health.note}</p></>}
          <div className="adminMetricGrid">
            <article className="adminMetric"><small>Database</small><strong>{operations.database?.status === "ok" ? "Connected" : "Unavailable"}</strong><small>{operations.database?.postgres_version ?? "Version unavailable"}</small></article>
            <article className="adminMetric"><small>Fixture catalogue</small><strong>{Number(operations.fixtures?.total ?? 0).toLocaleString()}</strong><small>{Number(operations.fixtures?.upcoming ?? 0).toLocaleString()} upcoming</small></article>
            <article className="adminMetric"><small>Stored forecasts</small><strong>{Number(operations.predictions?.total ?? 0).toLocaleString()}</strong><small>Prediction ledger records</small></article>
            <article className="adminMetric"><small>Authentication</small><strong>{operations.integrations?.authentication ?? "Unknown"}</strong><small>Supabase Auth configuration</small></article>
            <article className="adminMetric"><small>Payments</small><strong>{operations.integrations?.payments ?? "Unknown"}</strong><small>Live payment processing switch</small></article>
            <article className="adminMetric"><small>Pesapal credentials</small><strong>{operations.integrations?.pesapal_credentials ?? "Unknown"}</strong><small>Credential presence only; secrets are never shown</small></article>
          </div>
          {operations.football_integrity && <><h4>Fixture and prediction ledger integrity</h4>
          <div className="adminMetricGrid">
            <article className="adminMetric"><small>Upcoming fixtures</small><strong>{Number(operations.football_integrity.upcoming_fixtures ?? 0).toLocaleString()}</strong></article>
            <article className="adminMetric"><small>Without predictions</small><strong>{Number(operations.football_integrity.upcoming_without_prediction ?? 0).toLocaleString()}</strong></article>
            <article className="adminMetric"><small>Completed, unsettled</small><strong>{Number(operations.football_integrity.completed_not_settled ?? 0).toLocaleString()}</strong></article>
            <article className="adminMetric"><small>Orphan predictions</small><strong>{Number(operations.football_integrity.orphan_predictions ?? 0).toLocaleString()}</strong></article>
            <article className="adminMetric"><small>Duplicate fixture/model forecasts</small><strong>{Number(operations.football_integrity.duplicate_prediction_fixtures ?? 0).toLocaleString()}</strong></article>
          </div>
          <p className="fine">Ledger check: {operations.football_integrity.status}. Latest forecast: {operations.football_integrity.latest_prediction_at ? new Date(operations.football_integrity.latest_prediction_at).toLocaleString() : "No forecast timestamp recorded"}. {operations.football_integrity.note}</p></>}
          <h4>Data Integrity &amp; Identity Review Centre</h4>
          {!identityReview ? <p className="empty">Identity review diagnostics are unavailable. Refresh checks and verify the operations administrator role.</p> : <>
            <div className="adminMetricGrid">
              <article className="adminMetric"><small>Duplicate fixture groups</small><strong>{Number(identityReview.duplicate_group_count ?? 0).toLocaleString()}</strong></article>
              <article className="adminMetric"><small>Provider conflicts</small><strong>{Number(identityReview.provider_conflict_count ?? 0).toLocaleString()}</strong></article>
              <article className="adminMetric"><small>Unresolved identity records</small><strong>{Number(identityReview.unresolved_record_count ?? 0).toLocaleString()}</strong></article>
              <article className="adminMetric"><small>Unresolved team identities</small><strong>{Number(identityReview.unresolved_team_count ?? 0).toLocaleString()}</strong></article>
              <article className="adminMetric"><small>Unresolved competitions</small><strong>{Number(identityReview.unresolved_competition_count ?? 0).toLocaleString()}</strong></article>
            </div>
            <p className="fine">Review status: {identityReview.status}. {identityReview.note}</p>
            <h5>Potential duplicate fixtures</h5>
            <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Date</th><th>Competition</th><th>Fixture</th><th>Records</th><th>Providers</th></tr></thead><tbody>
              {(identityReview.duplicate_groups ?? []).map((item:any,index:number)=><tr key={index}><td>{item.fixture_date}</td><td>{item.competition || "Unspecified"}</td><td>{item.home_team} vs {item.away_team}</td><td>{item.record_count}</td><td>{(item.providers ?? []).join(", ")}</td></tr>)}
            </tbody></table>{(identityReview.duplicate_groups ?? []).length===0&&<p className="empty">No duplicate candidate groups detected.</p>}</div>
            <h5>Provider result conflicts</h5>
            <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Identity key</th><th>Observed results</th></tr></thead><tbody>
              {(identityReview.provider_conflicts ?? []).map((item:any,index:number)=><tr key={index}><td>{String(item.identity_key ?? "").slice(0,18)}…</td><td>{(item.observed_results ?? []).join(" · ")}</td></tr>)}
            </tbody></table>{(identityReview.provider_conflicts ?? []).length===0&&<p className="empty">No conflicting status or score groups detected.</p>}</div>
            <h5>Completed-score conflict review queue</h5>
            <p className="fine">Read-only evidence from the merged fixture payload. Source URLs and raw provider payloads are not exposed; no result is automatically adjudicated.</p>
            <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Date</th><th>Competition</th><th>Fixture</th><th>Observed scores</th><th>Provider evidence</th><th>Governed decision</th></tr></thead><tbody>
              {(identityReview.score_conflict_samples ?? []).map((item:any,index:number)=>{
                const currentDecision = fixtureAdjudications.find((decision:any)=>decision.fixture_id===item.fixture_id && decision.is_current);
                const draft = adjudicationDrafts[item.fixture_id] ?? {};
                return <tr key={item.fixture_id ?? index}>
                  <td>{item.date || "—"}</td><td>{item.competition || "Unspecified"}</td>
                  <td>{item.home_team} vs {item.away_team}<small>Fixture {item.fixture_id}</small></td>
                  <td>{(item.conflicts ?? []).flatMap((conflict:any)=>conflict.observed_scores ?? []).map((score:any)=>String(score.home_goals) + "-" + String(score.away_goals)).join(" · ") || "Conflicting result evidence"}</td>
                  <td>{(item.evidence ?? []).map((e:any)=>String(e.provider ?? "unknown") + " (" + String(e.source_id ?? "no source ID") + ")").join(" · ")}</td>
                  <td>{currentDecision ? <>
                    <strong>Adjudicated: {currentDecision.home_goals}-{currentDecision.away_goals} ({currentDecision.result_status})</strong>
                    <small>{currentDecision.rationale}</small>
                    <label>Withdrawal reason<input value={draft.withdrawal_rationale ?? ""} onChange={e=>updateAdjudicationDraft(item.fixture_id,"withdrawal_rationale",e.target.value)} maxLength={2000}/></label>
                    <button disabled={saving} onClick={()=>void withdrawAdjudication(currentDecision.id,item.fixture_id)}>Withdraw decision</button>
                  </> : <>
                    <div className="adminActions">
                      <select value={draft.result_status ?? "FT"} onChange={e=>updateAdjudicationDraft(item.fixture_id,"result_status",e.target.value)}>
                        <option value="FT">Full time</option><option value="AET">After extra time</option><option value="PEN">Penalties</option>
                      </select>
                      <input aria-label="Home goals" type="number" min="0" max="30" placeholder="Home" value={draft.home_goals ?? ""} onChange={e=>updateAdjudicationDraft(item.fixture_id,"home_goals",e.target.value)}/>
                      <input aria-label="Away goals" type="number" min="0" max="30" placeholder="Away" value={draft.away_goals ?? ""} onChange={e=>updateAdjudicationDraft(item.fixture_id,"away_goals",e.target.value)}/>
                    </div>
                    <textarea aria-label="Adjudication rationale" placeholder="Evidence and reason for the decision (required)" value={draft.rationale ?? ""} onChange={e=>updateAdjudicationDraft(item.fixture_id,"rationale",e.target.value)} maxLength={2000}/>
                    <button disabled={saving} onClick={()=>void submitAdjudication(item.fixture_id)}>Record adjudication</button>
                  </>}</td>
                </tr>;
              })}
            </tbody></table>{(identityReview.score_conflict_samples ?? []).length===0&&<p className="empty">No retained completed-score conflicts found.</p>}</div>
            <h5>Unresolved identity samples</h5>
            <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Fixture</th><th>Date</th><th>Competition</th><th>Reason</th></tr></thead><tbody>
              {(identityReview.unresolved_samples ?? []).map((item:any,index:number)=><tr key={index}><td>{item.home_team || "Unknown"} vs {item.away_team || "Unknown"}</td><td>{item.date || "—"}</td><td>{item.competition || "Unspecified"}</td><td>{item.reason}</td></tr>)}
            </tbody></table>{(identityReview.unresolved_samples ?? []).length===0&&<p className="empty">No unresolved identity samples detected.</p>}</div>
            <p className="fine">The review centre preserves source evidence. Adjudications are separate, audited operator decisions; they do not rewrite provider payloads or past predictions. Candidate lists are capped at {identityReview.sample_limit ?? 40} rows per category.</p>
          </>}
          <h4>AI &amp; Machine Learning Intelligence</h4>
          {!aiIntelligence ? <p className="empty">AI configuration diagnostics are unavailable. Confirm the API is updated and the operations administrator role is active.</p> : <>
            <div className="adminMetricGrid">
              <article className="adminMetric"><small>OpenAI enrichment</small><strong>{aiIntelligence.openai?.configured ? "Configured" : "Not configured"}</strong><small>{aiIntelligence.openai?.model || "gpt-4.1-mini"} · {aiIntelligence.openai?.prompt_version || "Prompt version not recorded"}</small></article>
              <article className="adminMetric"><small>Experimental 1X2 model</small><strong>Research only</strong><small>HistGradientBoosting</small></article>
              <article className="adminMetric"><small>Production fallback</small><strong>Active baseline</strong><small>{aiIntelligence.production_fallback}</small></article>
              <article className="adminMetric"><small>News evidence stored</small><strong>{Number(aiIntelligence.persistence?.news_evidence_records ?? 0).toLocaleString()}</strong><small>Source-linked records</small></article>
              <article className="adminMetric"><small>Extracted news events</small><strong>{Number(aiIntelligence.persistence?.news_event_records ?? 0).toLocaleString()}</strong><small>Evidence-backed events</small></article>
              <article className="adminMetric"><small>Research runs</small><strong>{Number(aiIntelligence.persistence?.model_experiment_runs ?? 0).toLocaleString()}</strong><small>Historical evaluations</small></article>
            </div>
            <h5>GPT extraction observability</h5>
            <div className="adminMetricGrid">
              <article className="adminMetric"><small>Input tokens</small><strong>{Number(aiIntelligence.news_observability?.input_tokens ?? 0).toLocaleString()}</strong><small>Recorded across persisted feed evidence</small></article>
              <article className="adminMetric"><small>Output tokens</small><strong>{Number(aiIntelligence.news_observability?.output_tokens ?? 0).toLocaleString()}</strong><small>Recorded model output usage</small></article>
              <article className="adminMetric"><small>Total tokens</small><strong>{Number(aiIntelligence.news_observability?.total_tokens ?? 0).toLocaleString()}</strong><small>Usage telemetry, not monetary billing</small></article>
              <article className="adminMetric"><small>Average extraction latency</small><strong>{aiIntelligence.news_observability?.average_latency_ms == null ? "—" : `${Number(aiIntelligence.news_observability.average_latency_ms).toFixed(0)} ms`}</strong><small>Successful and failed measured requests</small></article>
              <article className="adminMetric"><small>Source-linked events</small><strong>{aiIntelligence.news_observability?.source_link_coverage_pct == null ? "—" : `${Number(aiIntelligence.news_observability.source_link_coverage_pct).toFixed(1)}%`}</strong><small>{Number(aiIntelligence.news_observability?.events_with_source_evidence ?? 0).toLocaleString()} / {Number(aiIntelligence.news_observability?.events_total ?? 0).toLocaleString()} extracted events</small></article>
              <article className="adminMetric"><small>Entity review queue</small><strong>{(Number(aiIntelligence.news_observability?.ambiguous_entities ?? 0) + Number(aiIntelligence.news_observability?.entities_needing_review ?? 0)).toLocaleString()}</strong><small>{Number(aiIntelligence.news_observability?.ambiguous_entities ?? 0).toLocaleString()} ambiguous · {Number(aiIntelligence.news_observability?.entities_needing_review ?? 0).toLocaleString()} unresolved</small></article>
              <article className="adminMetric"><small>Extraction outcomes</small><strong>{Number(aiIntelligence.news_observability?.extraction_succeeded ?? 0).toLocaleString()} successful</strong><small>{Number(aiIntelligence.news_observability?.extraction_failed ?? 0).toLocaleString()} failed</small></article>
              <article className="adminMetric"><small>GPT extraction cap</small><strong>{Number(aiIntelligence.automation?.max_extractions_per_run ?? 10).toLocaleString()} / run</strong><small>Operator-configured hard request limit</small></article>
            </div>
            <h5>Data-source registry</h5>
            <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Source</th><th>Data domain</th><th>Access / license</th><th>Configured</th><th>Enabled</th><th>Freshness SLA</th><th>Quota limits</th></tr></thead><tbody>
              {(aiIntelligence.sources ?? []).map((source:any)=><tr key={source.key}><td>{source.key}<small>{source.connector_status}</small></td><td>{source.category}</td><td>{source.access} · {source.license}</td><td>{source.configured ? "Yes" : "No"}</td><td>{source.enabled ? "Yes" : "No"}</td><td>{source.freshness_sla_hours == null ? "Not configured" : `${source.freshness_sla_hours} h`}</td><td>{source.quota?.configured ? JSON.stringify(source.quota.limits) : "Not configured"}</td></tr>)}
            </tbody></table></div>
            <h5>AI team identity review queue</h5>
            {!aiEntityReviewConfigured ? <p className="fine">The AI event store is not configured yet. The review queue will appear after the first permitted enrichment run.</p> :
              aiEntityReview.length === 0 ? <p className="fine">No ambiguous or unresolved team entities are currently awaiting review.</p> :
              <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Team mention</th><th>Resolution</th><th>Event</th><th>Person</th><th>Publisher evidence</th><th>Published</th><th>Canonical mapping</th><th>Action</th></tr></thead><tbody>
                {aiEntityReview.map((item:any,index:number)=><tr key={item.evidence_key ?? index}>
                  <td>{item.team ?? "Unknown"}</td><td>{item.entity_resolution_status}</td><td>{item.event_type ?? "—"}</td><td>{item.person ?? "—"}</td>
                  <td>{item.source_url ? <a href={item.source_url} target="_blank" rel="noreferrer">Open source ↗</a> : "No safe source link"}</td>
                  <td>{item.published_at_utc ? new Date(item.published_at_utc).toLocaleString() : "Not supplied"}</td>
                  <td><select aria-label={`Canonical team for ${item.team ?? "unresolved mention"}`} value={aiAliasSelections[item.team] ?? ""} onChange={(event) => setAiAliasSelections((current) => ({ ...current, [item.team]: event.target.value }))}>
                    <option value="">Select canonical team…</option>
                    {aiEntityReviewCanonicalTeams.map((team:any)=><option key={team.team_identity_key} value={team.team_identity_key}>{team.team_name} · {String(team.team_identity_key).slice(0, 10)}</option>)}
                  </select></td>
                  <td><button type="button" className="adminActionButton" disabled={!item.team || !aiAliasSelections[item.team] || saving} onClick={() => void resolveAiAlias(item.team)}>Resolve alias</button></td>
                </tr>)}
              </tbody></table></div>}
            {aiIntelligence.latest_model_run && <>
            <h5>Latest market-model research</h5>
            <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Market</th><th>Sample</th><th>Accuracy</th><th>Log loss</th><th>Brier score</th><th>Status</th></tr></thead><tbody>
              {Object.entries(aiIntelligence.latest_model_run.markets ?? {}).map(([key,value]:[string,any])=><tr key={key}><td>{value.label || key}</td><td>{Number(value.holdout_rows ?? 0).toLocaleString()}</td><td>{value.accuracy == null ? "—" : Number(value.accuracy).toFixed(3)}</td><td>{value.log_loss == null ? "—" : Number(value.log_loss).toFixed(3)}</td><td>{value.brier_score == null ? "—" : Number(value.brier_score).toFixed(3)}</td><td>{value.status}</td></tr>)}
            </tbody></table></div>
            <p className="fine">Latest experiment: {aiIntelligence.latest_model_run.model_version || "Unversioned"} · {aiIntelligence.latest_model_run.status}. Results are research diagnostics, not calibrated production probabilities.</p>
            </>}
          <p className="fine">News enrichment automation: {aiIntelligence.automation?.news_enrichment_enabled ? "Enabled" : "Disabled"} · ML research automation: {aiIntelligence.automation?.ml_research_enabled ? "Enabled" : "Disabled"}. {aiIntelligence.openai?.role}. {aiIntelligence.note}</p>
          </>}
          <h4>Recent automated executions</h4>
          <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Operation</th><th>Result</th><th>Started</th><th>Duration</th><th>Records</th><th>Diagnostic</th></tr></thead><tbody>
            {(operations.automation?.latest_runs ?? []).map((run:any,index:number)=><tr key={index}><td>{run.operation}</td><td>{run.status}</td><td>{run.started_at ? new Date(run.started_at).toLocaleString() : "—"}</td><td>{Number(run.duration_ms ?? 0).toLocaleString()} ms</td><td>{run.records_processed ?? "—"}</td><td>{run.error_summary ?? "—"}</td></tr>)}
          </tbody></table>{(operations.automation?.latest_runs ?? []).length===0&&<p className="empty">No persisted job executions yet. They will appear after the next scheduled run.</p>}</div>
          <p className="fine">Scheduler telemetry: {operations.automation?.scheduler ?? "unknown"} · Worker telemetry: {operations.automation?.worker ?? "unknown"}</p>
          <h4>Data freshness</h4>
          <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Data stream</th><th>Last successful data update</th><th>Records</th></tr></thead><tbody>
            <tr><td>Fixture catalogue</td><td>{operations.fixtures?.last_updated ? new Date(operations.fixtures.last_updated).toLocaleString() : "No update recorded"}</td><td>{Number(operations.fixtures?.total ?? 0).toLocaleString()}</td></tr>
            <tr><td>Prediction ledger</td><td>{operations.predictions?.last_updated ? new Date(operations.predictions.last_updated).toLocaleString() : "No forecast recorded"}</td><td>{Number(operations.predictions?.total ?? 0).toLocaleString()}</td></tr>
          </tbody></table></div>
          <div className="adminMetricGrid">
            <article className="adminMetric"><small>Fixture freshness</small><strong>{operations.freshness?.fixtures?.status ?? "Unknown"}</strong><small>{operations.freshness?.fixtures?.age_hours == null ? "No timestamp" : `${operations.freshness.fixtures.age_hours} hours old`}</small></article>
            <article className="adminMetric"><small>Prediction freshness</small><strong>{operations.freshness?.predictions?.status ?? "Unknown"}</strong><small>{operations.freshness?.predictions?.age_hours == null ? "No timestamp" : `${operations.freshness.predictions.age_hours} hours old`}</small></article>
          </div>
          <p className="fine">Freshness threshold: {operations.freshness?.threshold_hours ?? 8} hours. This panel refreshes automatically every 60 seconds while open.</p>
          <h4>Live provider connection and ingestion health</h4>
          <p className="sectionLead">Latest recorded request per configured provider. Status is based on actual ingestion attempts, not historical fixture counts.</p>
          <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Provider</th><th>Operation</th><th>Latest result</th><th>Last attempt</th><th>Response time</th><th>Fixtures returned</th><th>Catalogue rows</th><th>Seasons requested</th><th>Datasets requested</th><th>Datasets loaded</th><th>Datasets missing</th><th>Diagnostic</th></tr></thead><tbody>
            {(operations.provider_health?.latest_runs ?? []).map((run:any,index:number)=><tr key={index}><td>{run.provider}</td><td>{run.operation}</td><td>{run.status}</td><td>{run.finished_at ? new Date(run.finished_at).toLocaleString() : "—"}</td><td>{Number(run.duration_ms ?? 0).toLocaleString()} ms</td><td>{Number(run.fixtures_returned ?? 0).toLocaleString()}</td><td>{run.catalogue_fixture_rows == null ? "—" : Number(run.catalogue_fixture_rows).toLocaleString()}</td><td>{(run.seasons_requested ?? []).join(", ") || "—"}</td><td>{run.datasets_requested ?? "—"}</td><td>{run.datasets_loaded ?? "—"}</td><td>{run.datasets_missing ?? "—"}</td><td>{run.error_summary ?? "—"}</td></tr>)}
          </tbody></table>{(operations.provider_health?.latest_runs ?? []).length===0&&<p className="empty">No provider ingestion attempts have been recorded yet. The table will populate after the next fixture refresh.</p>}</div>
          <p className="fine">Provider telemetry: {operations.provider_health?.telemetry ?? "unknown"}. {operations.provider_health?.note}</p>
          <h4>Provider and data-quality alerts</h4>
          <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Severity</th><th>Source</th><th>Alert</th><th>Details</th></tr></thead><tbody>
            {[...(operations.provider_alerts ?? []).map((alert:any)=>({...alert,source:alert.provider})),...(operations.data_quality?.alerts ?? []).map((alert:any)=>({...alert,source:"Fixture catalogue"})),...(operations.freshness?.alerts ?? [])].map((alert:any,index:number)=><tr key={index}><td><span className="adminStatus">{alert.severity}</span></td><td>{alert.source}</td><td>{alert.message}</td><td>{alert.detail ?? alert.field ?? "—"}</td></tr>)}
          </tbody></table>{(operations.provider_alerts ?? []).length===0&&(operations.data_quality?.alerts ?? []).length===0&&(operations.freshness?.alerts ?? []).length===0&&<p className="empty">No provider, freshness or fixture metadata alerts are currently recorded.</p>}</div>
          <h4>Persistent coverage operations queue</h4>
          <p className="sectionLead">Durable provider and historical dataset alerts generated by the coverage operations worker. Repeated unchanged issues are deduplicated; resolved issues remain visible for audit.</p>
          {!operations.coverage_operations?.available ? <p className="empty">Persistent coverage alerts are not configured yet. Apply database migration 026 and run the coverage operations worker in the local environment.</p> : <>
            <div className="adminMetricGrid">
              <article className="adminMetric"><small>Active coverage alerts</small><strong>{Number(operations.coverage_operations.active_alerts ?? 0).toLocaleString()}</strong></article>
              <article className="adminMetric"><small>Alert history displayed</small><strong>{(operations.coverage_operations.items ?? []).length}</strong></article>
            </div>
            <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Severity</th><th>Alert</th><th>State</th><th>First seen</th><th>Last seen</th><th>Admin notice queued</th></tr></thead><tbody>
              {(operations.coverage_operations.items ?? []).map((item:any)=><tr key={item.alert_key}><td><span className="adminStatus">{item.severity}</span></td><td>{item.title}<small>{item.message}</small></td><td>{item.resolved_at ? "Recovered" : "Active"}</td><td>{item.first_seen_at ? new Date(item.first_seen_at).toLocaleString() : "—"}</td><td>{item.last_seen_at ? new Date(item.last_seen_at).toLocaleString() : "—"}</td><td>{item.last_notified_at ? new Date(item.last_notified_at).toLocaleString() : "Pending channel / no admin opt-in"}</td></tr>)}
            </tbody></table>{(operations.coverage_operations.items ?? []).length===0&&<p className="empty">No persistent coverage alerts have been recorded.</p>}</div>
            <p className="fine">{operations.coverage_operations.note}</p>
          </>}
          <h4>Historical season coverage and model intelligence</h4>
          {!modelIntelligence ? <p className="empty">Historical coverage is not available yet.</p> : <>
            <div className="adminMetrics">
              <article className="adminMetric"><small>Distinct seasons in dataset</small><strong>{Number(modelIntelligence.summary?.seasons ?? 0).toLocaleString()}</strong><small>Across stored fixture records</small></article>
              <article className="adminMetric"><small>Competitions covered</small><strong>{Number(modelIntelligence.summary?.competitions ?? 0).toLocaleString()}</strong></article>
              <article className="adminMetric"><small>Single-season competitions</small><strong>{Number(modelIntelligence.summary?.single_season_competitions ?? 0).toLocaleString()}</strong><small>Limited historical depth</small></article>
              <article className="adminMetric"><small>Multi-season competitions</small><strong>{Number(modelIntelligence.summary?.multi_season_competitions ?? 0).toLocaleString()}</strong></article>
              <article className="adminMetric"><small>Missing season metadata</small><strong>{Number(modelIntelligence.summary?.missing_season_competitions ?? 0).toLocaleString()}</strong></article>
            </div>
            <p className="fine">Season counts are based on distinct season labels stored in the fixture catalogue. A season label does not guarantee complete coverage of every match in that season.</p>
            {Number(modelIntelligence.summary?.seasons ?? 0) <= 1 && <div className="adminInfo"><strong>Historical data is currently too shallow for robust model training</strong><p>The stored catalogue currently contains {Number(modelIntelligence.summary?.seasons ?? 0)} distinct season(s). Configured OpenFootball seasons: {(modelIntelligence.ingestion_configuration?.openfootball_seasons ?? []).join(", ") || "None"}. Full catalogue refresh: {modelIntelligence.ingestion_configuration?.full_catalogue_refresh_enabled ? "enabled" : "disabled"}. Verify OPENFOOTBALL_SEASONS and the database target. Historical backfills require both REFRESH_FULL_CATALOGUE=true and KFI_ALLOW_HISTORICAL_BACKFILL=true, and should only be authorized for a verified staging database. Confirm the season counts here after ingestion completes.</p></div>}
            <div className="adminTableWrap"><table><thead><tr><th>Competition</th><th>Country</th><th>Seasons</th><th>Season labels</th><th>Fixtures</th><th>Missing season</th><th>Coverage status</th></tr></thead><tbody>
              {(modelIntelligence.competition_coverage ?? []).map((item:any,index:number)=><tr key={index}><td>{item.competition}</td><td>{item.country}</td><td>{Number(item.season_count ?? 0)}</td><td>{(item.seasons ?? []).join(", ") || "Not recorded"}</td><td>{Number(item.fixture_count ?? 0).toLocaleString()}</td><td>{Number(item.missing_season ?? 0).toLocaleString()}</td><td><span className="adminStatus">{item.coverage_status === "single_season" ? "Limited — one season" : item.coverage_status === "multi_season" ? "Multi-season" : "Season metadata missing"}</span></td></tr>)}
            </tbody></table>{(modelIntelligence.competition_coverage ?? []).length === 0 && <p className="empty">No competition season records are available.</p>}</div>
            <h4>Competition-level model diagnostics</h4>
            <p className="fine">Chronological walk-forward evaluation; metrics are reported only where sufficient completed history and identifiers are available. No automatic model promotion is performed.</p>
            {modelIntelligence.model_diagnostics_status !== "available" && <p className="empty">{modelIntelligence.model_diagnostics_status === "insufficient_history" ? "Insufficient completed historical fixtures to produce reliable competition-level diagnostics." : "Model diagnostics are temporarily unavailable. Historical season coverage remains available."}</p>}
            {(modelIntelligence.model_diagnostics ?? []).length > 0 && <div className="adminTableWrap"><table><thead><tr><th>Competition</th><th>Model</th><th>Seasons</th><th>Test fixtures</th><th>Accuracy</th><th>Brier</th><th>Log loss</th><th>Sample status</th></tr></thead><tbody>
              {modelIntelligence.model_diagnostics.map((item:any,index:number)=><tr key={index}><td>{item.competition}</td><td>{item.model}</td><td>{Number(item.seasons_in_dataset ?? 0)}</td><td>{Number(item.n_test ?? 0)}</td><td>{typeof item.accuracy === "number" ? (item.accuracy * 100).toFixed(1) + "%" : "—"}</td><td>{typeof item.brier === "number" ? item.brier.toFixed(4) : "—"}</td><td>{typeof item.log_loss === "number" ? item.log_loss.toFixed(4) : "—"}</td><td>{item.sample_status}</td></tr>)}
            </tbody></table></div>}
          </>}
          <h4>Competition and country coverage by provider</h4>
          <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Provider</th><th>Fixtures</th><th>Countries</th><th>Competitions</th><th>Seasons</th><th>Missing country</th><th>Missing competition</th><th>Missing season</th></tr></thead><tbody>
            {(operations.provider_coverage ?? []).map((item:any,index:number)=><tr key={index}><td>{item.provider}</td><td>{Number(item.fixtures ?? 0).toLocaleString()}</td><td>{item.countries}</td><td>{item.competitions}</td><td>{item.seasons}</td><td>{Number(item.missing_country ?? 0).toLocaleString()}</td><td>{Number(item.missing_competition ?? 0).toLocaleString()}</td><td>{Number(item.missing_season ?? 0).toLocaleString()}</td></tr>)}
          </tbody></table>{(operations.provider_coverage ?? []).length===0&&<p className="empty">No provider-attributed fixture coverage is available yet.</p>}</div>
          <p className="fine">Coverage counts reflect fixture records stored in KFI, not the full global catalogue offered by a provider. Missing metadata is flagged; it is not automatically filled or discarded.</p>
          <h4>Provider footprint in stored fixtures</h4>
          <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Recorded source</th><th>Fixture records</th><th>Latest update</th></tr></thead><tbody>
            {(operations.providers ?? []).map((item:any,index:number)=><tr key={index}><td>{item.source}</td><td>{Number(item.fixture_count ?? 0).toLocaleString()}</td><td>{item.last_updated ? new Date(item.last_updated).toLocaleString() : "—"}</td></tr>)}
          </tbody></table>{(!operations.providers || operations.providers.length===0)&&<p className="empty">No provider provenance is recorded in the fixture catalogue.</p>}</div>
          <h4>Automation status</h4>
          <div className="adminMetricGrid">
            <article className="adminMetric"><small>Fixture scheduler</small><strong>{operations.automation?.scheduler ?? "Unknown"}</strong></article>
            <article className="adminMetric"><small>Commercial workers</small><strong>{operations.automation?.worker ?? "Unknown"}</strong></article>
          </div>
          <p className="fine">{operations.automation?.note} Last API check: {operations.checked_at ? new Date(operations.checked_at).toLocaleString() : "—"}.</p>
          <p className="fine">Provider footprint is inferred from source provenance stored on fixture records. It does not confirm that each provider is currently reachable. Scheduler and worker heartbeats require a separate instrumentation update.</p>
        </>}
      </section>}
      {tab==="analytics" && <section className="adminPanel"><h3>Commercial performance analytics</h3><p className="sectionLead">Revenue is grouped by transaction currency; do not sum different currencies without conversion.</p>
        <div className="adminMetricGrid">
          <article className="adminMetric"><small>Revenue data points</small><strong>{analytics?.revenue?.length ?? 0}</strong></article>
          <article className="adminMetric"><small>Subscription segments</small><strong>{analytics?.subscriptions?.length ?? 0}</strong></article>
          <article className="adminMetric"><small>Campaigns reported</small><strong>{analytics?.campaigns?.length ?? 0}</strong></article>
        </div>
        <h4>Daily paid revenue (last {analytics?.days ?? 30} days)</h4>
        <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Date</th><th>Currency</th><th>Paid orders</th><th>Revenue</th></tr></thead><tbody>{(analytics?.revenue ?? []).map((r:any,i:number)=><tr key={i}><td>{new Date(r.day).toLocaleDateString()}</td><td>{r.currency}</td><td>{r.paid_orders}</td><td>{money(r.revenue_minor,r.currency)}</td></tr>)}</tbody></table></div>
        <h4>Subscription mix</h4><div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Plan</th><th>Status</th><th>Accounts</th></tr></thead><tbody>{(analytics?.subscriptions ?? []).map((r:any,i:number)=><tr key={i}><td>{r.plan}</td><td>{r.status}</td><td>{r.total}</td></tr>)}</tbody></table></div>
      </section>}
      {tab==="requests" && <section className="adminPanel"><h3>Customer cancellation and refund requests</h3><p className="sectionLead">Approvals are recorded and audited. Refund completion requires an actual provider refund and its reference.</p>
        <h4>Cancellation requests</h4><div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Account</th><th>Plan</th><th>Reason</th><th>Status</th><th>Actions</th></tr></thead><tbody>{cancellations.map(item=><tr key={item.id}><td>{item.user_id.slice(0,8)}…</td><td>{item.plan}</td><td>{item.reason}</td><td>{item.status}</td><td><div className="adminActions">{item.status==="requested"&&<><button disabled={saving} onClick={()=>void decideCancellation(item,"approved")}>Approve</button><button disabled={saving} onClick={()=>void decideCancellation(item,"rejected")}>Reject</button></>}{item.status==="approved"&&<button disabled={saving} onClick={()=>void decideCancellation(item,"completed")}>Complete cancellation</button>}</div></td></tr>)}</tbody></table>{cancellations.length===0&&<p className="empty">No cancellation requests.</p>}</div>
        <h4>Refund requests</h4><div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Payment</th><th>Account</th><th>Amount</th><th>Reason</th><th>Status</th><th>Actions</th></tr></thead><tbody>{refunds.map(item=><tr key={item.id}><td>{item.tx_ref}</td><td>{item.user_id.slice(0,8)}…</td><td>{money(item.amount_minor,item.currency)}</td><td>{item.reason}</td><td>{item.status}</td><td><div className="adminActions">{item.status==="requested"&&<><button disabled={saving || !["super_admin","finance_admin"].includes(summary?.role ?? "")} onClick={()=>void decideRefund(item,"approved_pending_provider")}>Approve</button><button disabled={saving || !["super_admin","finance_admin"].includes(summary?.role ?? "")} onClick={()=>void decideRefund(item,"rejected")}>Reject</button></>}{item.status==="approved_pending_provider"&&<button disabled={saving || !["super_admin","finance_admin"].includes(summary?.role ?? "")} onClick={()=>void decideRefund(item,"completed")}>Mark refunded</button>}</div></td></tr>)}</tbody></table>{refunds.length===0&&<p className="empty">No refund requests.</p>}</div>
      </section>}
      {tab==="reconciliation" && <section className="adminPanel"><h3>Payment settlement reconciliation</h3><p className="sectionLead">Enter amounts from the provider settlement statement. KFI compares each amount and currency with the stored paid order.</p><p className="adminStatus">Unmatched / not yet matched orders: {unmatchedOrders}</p>
        <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Reference</th><th>Provider</th><th>Account</th><th>Amount</th><th>Status</th><th>Action</th></tr></thead><tbody>{payments.map(item=><tr key={item.id}><td>{item.tx_ref}</td><td>{item.provider}</td><td>{item.user_id.slice(0,8)}…</td><td>{money(item.amount_minor,item.currency)}</td><td>{item.status}</td><td><button disabled={saving || item.status!=="paid"} onClick={()=>void reconcile(item)}>Record statement match</button></td></tr>)}</tbody></table>{payments.length===0&&<p className="empty">No payment records available.</p>}</div>
        <h4>Recent reconciliation records</h4><div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Payment</th><th>Result</th><th>Statement amount</th><th>Reference</th><th>Recorded</th></tr></thead><tbody>{reconciliation.map(item=><tr key={item.id}><td>{item.tx_ref}</td><td>{item.result}</td><td>{money(item.statement_amount_minor,item.statement_currency)}</td><td>{item.provider_statement_reference??"—"}</td><td>{new Date(item.created_at).toLocaleString()}</td></tr>)}</tbody></table></div>
      </section>}
      {tab==="customers" && <section className="adminPanel"><h3>Customer directory</h3><p className="sectionLead">Accounts are identified by Supabase Auth UUID. Email addresses are not exposed because this console does not use a privileged Auth service key.</p><label>Search customers<input value={directorySearch} onChange={e=>setDirectorySearch(e.target.value)} placeholder="Search account UUID, plan or status"/></label><div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Customer account</th><th>Latest plan</th><th>Subscription status</th><th>Paid orders</th><th>Lifetime paid</th><th>First seen</th><th>Last activity</th></tr></thead><tbody>{customers.filter(item=>[item.user_id,item.latest_plan,item.latest_subscription_status].some(v=>String(v??"").toLowerCase().includes(directorySearch.toLowerCase()))).map(item=><tr key={item.user_id}><td title={item.user_id}>{item.user_id.slice(0,12)}…</td><td>{item.latest_plan??"Free / none"}</td><td>{item.latest_subscription_status??"—"}</td><td>{item.paid_orders}</td><td>{money(item.lifetime_paid_minor,item.currency??"KES")}</td><td>{new Date(item.first_seen_at).toLocaleDateString()}</td><td>{new Date(item.last_seen_at).toLocaleDateString()}</td></tr>)}</tbody></table>{customers.length===0&&<p className="empty">No customer payment or subscription records found.</p>}</div></section>}
      {tab==="users" && <section className="adminPanel">
        <h3>Administrator access management</h3><label>Search administrators<input value={directorySearch} onChange={e=>setDirectorySearch(e.target.value)} placeholder="Search UUID, role or status"/></label>
        <p className="sectionLead">Provision and manage scoped administrator roles. Use the authenticated Supabase user UUID; super-admin bootstrap remains manual.</p>
        <form className="adminCampaignForm" onSubmit={provisionAdminUser}>
          <label>Supabase user UUID<input required minLength={36} maxLength={36} value={newAdminUserId} onChange={e=>setNewAdminUserId(e.target.value)} placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"/></label>
          <label>Administrator role<select value={newAdminRole} onChange={e=>setNewAdminRole(e.target.value)}>
            <option value="operations_admin">Operations administrator</option>
            <option value="finance_admin">Finance administrator</option>
            <option value="content_admin">Content administrator</option>
            <option value="support_admin">Support administrator</option>
          </select></label>
          <button className="checkoutButton" disabled={saving}>Provision administrator</button>
        </form>
        <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>User UUID</th><th>Role</th><th>Status</th><th>Created</th><th>Actions</th></tr></thead><tbody>
          {adminUsers.filter(item=>[item.user_id,item.role,item.status].some(v=>String(v??"").toLowerCase().includes(directorySearch.toLowerCase()))).map(item=><tr key={item.user_id}>
            <td title={item.user_id}>{item.user_id}</td>
            <td><select className="adminInlineSelect" value={item.role} disabled={saving || item.role==="super_admin"} onChange={e=>void updateAdminUser(item,{role:e.target.value})}>
              <option value="super_admin">Super administrator</option><option value="operations_admin">Operations</option><option value="finance_admin">Finance</option><option value="content_admin">Content</option><option value="support_admin">Support</option>
            </select></td>
            <td>{item.status}</td>
            <td>{new Date(item.created_at).toLocaleDateString()}</td>
            <td><div className="adminActions">{item.status==="active"
              ? <button disabled={saving || false} onClick={()=>void updateAdminUser(item,{status:"suspended"})}>Suspend</button>
              : <button disabled={saving} onClick={()=>void updateAdminUser(item,{status:"active"})}>Reactivate</button>}</div></td>
          </tr>)}
        </tbody></table>{adminUsers.length===0&&<p className="empty">No scoped administrator accounts are provisioned.</p>}</div>
      </section>}
      {tab==="subscriptions" && <section className="adminPanel"><h3>Subscription management</h3><p className="sectionLead">Review membership records and update access status. Customer identifiers are shown as account UUIDs.</p><label>Search subscriptions<input value={directorySearch} onChange={e=>setDirectorySearch(e.target.value)} placeholder="Search account, plan, provider or status"/></label>
        <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Account ID</th><th>Plan</th><th>Status</th><th>Provider</th><th>Period ends</th><th>Amount</th><th>Actions</th></tr></thead><tbody>
          {subscriptions.filter(item=>[item.user_id,item.plan,item.status,item.provider,item.id].some(v=>String(v??"").toLowerCase().includes(directorySearch.toLowerCase()))).map(item=><tr key={item.id}><td title={item.user_id}>{item.user_id.slice(0,8)}…</td><td><select className="adminInlineSelect" value={item.plan} disabled={saving} onChange={e=>void updateSubscription(item,{plan:e.target.value})}><option value="starter">Starter</option><option value="professional">Professional</option><option value="vip">VIP</option><option value="enterprise">Enterprise</option></select></td><td><span className="adminStatus">{item.status}</span></td><td>{item.provider}</td><td>{item.current_period_end?new Date(item.current_period_end).toLocaleDateString():"—"}</td><td>{money(item.amount_minor,item.currency??"KES")}</td><td><div className="adminActions">{item.status!=="active"&&<button disabled={saving} onClick={()=>void updateSubscription(item,{status:"active"})}>Activate</button>}{item.status!=="cancelled"&&<button disabled={saving} onClick={()=>void updateSubscription(item,{status:"cancelled"})}>Cancel</button>}{item.status!=="inactive"&&<button disabled={saving} onClick={()=>void updateSubscription(item,{status:"inactive"})}>Suspend</button>}<button disabled={saving} onClick={()=>void updateSubscription(item,{current_period_end:new Date(Date.now()+30*86400000).toISOString()})}>Extend 30 days</button></div></td></tr>)}
        </tbody></table>{subscriptions.length===0&&<p className="empty">No subscription records found.</p>}</div>
      </section>}
      {tab==="payments" && <section className="adminPanel"><h3>Payment transactions</h3><p className="sectionLead">Read-only transaction monitoring. Payment verification and settlement remain with the payment provider.</p>
        <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Reference</th><th>Account</th><th>Plan</th><th>Amount</th><th>Provider</th><th>Method</th><th>Status</th><th>Date</th></tr></thead><tbody>
          {payments.map(item=><tr key={item.id}><td>{item.tx_ref}</td><td title={item.user_id}>{item.user_id.slice(0,8)}…</td><td>{item.plan}</td><td>{money(item.amount_minor,item.currency)}</td><td>{item.provider}</td><td>{item.payment_method??"—"}</td><td><span className="adminStatus">{item.status}</span></td><td>{new Date(item.created_at).toLocaleDateString()}</td></tr>)}
        </tbody></table>{payments.length===0&&<p className="empty">No payment transactions found.</p>}</div>
      </section>}
      {tab==="adverts" && <section className="adminPanel adminAdverts">
        <div className="adminAdvertsIntro"><div><div className="eyebrow">MONETISATION</div><h3>Advertising inventory & campaigns</h3><label>Search campaigns<input value={directorySearch} onChange={e=>setDirectorySearch(e.target.value)} placeholder="Search campaign, advertiser or placement"/></label><p className="sectionLead">Create sponsor campaigns, allocate placements, schedule delivery and monitor recorded engagement across KFI.</p></div><span className="adminAdInventoryCount">{campaigns.length} campaigns</span></div>
        <div className="adminMetricGrid">
          <article className="adminMetric"><small>Total campaigns</small><strong>{campaigns.length}</strong></article>
          <article className="adminMetric"><small>Active campaigns</small><strong>{campaigns.filter(x=>x.status==="active").length}</strong></article>
          <article className="adminMetric"><small>Recorded impressions</small><strong>{campaigns.reduce((n,x)=>n+(x.impressions||0),0).toLocaleString()}</strong></article>
          <article className="adminMetric"><small>Recorded clicks</small><strong>{campaigns.reduce((n,x)=>n+(x.clicks||0),0).toLocaleString()}</strong></article>
        </div>
        <form className="adminCampaignForm adminAdCampaignForm" onSubmit={createCampaign}>
          <h4>Create advertising campaign</h4>
          <label>Campaign name<input required maxLength={160} value={campaignName} onChange={e=>setCampaignName(e.target.value)} placeholder="e.g. Season launch campaign"/></label>
          <label>Advertiser / brand<input value={advertiser} onChange={e=>setAdvertiser(e.target.value)} placeholder="Advertiser / partner"/></label>
          <label>Creative headline<input required maxLength={180} value={headline} onChange={e=>setHeadline(e.target.value)} placeholder="Sponsored message"/></label>
          <label>Ad description<textarea maxLength={1000} value={campaignBody} onChange={e=>setCampaignBody(e.target.value)} placeholder="Short supporting message for the advert"/></label>
          <label>Creative image URL<input type="url" value={creativeUrl} onChange={e=>setCreativeUrl(e.target.value)} placeholder="https://.../creative.jpg"/></label>
          <label>Destination URL<input type="url" value={destinationUrl} onChange={e=>setDestinationUrl(e.target.value)} placeholder="https://advertiser.example"/></label>
          <label>Placement<select value={placement} onChange={e=>setPlacement(e.target.value)}><option value="homepage">Homepage</option><option value="dashboard">Dashboard</option><option value="fixtures">Fixtures</option><option value="predictions">Predictions</option><option value="performance">Performance</option><option value="coverage">Coverage</option><option value="premium">Premium workspace</option><option value="sidebar">Sidebar</option></select></label>
          <label>Creative format<select value={campaignFormat} onChange={e=>setCampaignFormat(e.target.value)}><option value="banner">Banner</option><option value="card">Native card</option><option value="sponsored_listing">Sponsored listing</option><option value="text">Text advert</option></select></label>
          <label>Initial status<select value={campaignStatus} onChange={e=>setCampaignStatus(e.target.value)}><option value="draft">Draft</option><option value="scheduled">Scheduled</option><option value="active">Active</option><option value="paused">Paused</option></select></label>
          <label>Start date/time<input type="datetime-local" value={campaignStarts} onChange={e=>setCampaignStarts(e.target.value)}/></label>
          <label>End date/time<input type="datetime-local" value={campaignEnds} onChange={e=>setCampaignEnds(e.target.value)}/></label>
          <label>Campaign budget (KES)<input type="number" min="0" step="0.01" value={campaignBudget} onChange={e=>setCampaignBudget(e.target.value)} placeholder="Optional"/></label>
          <button className="checkoutButton" disabled={saving}>{saving?"Saving…":"Create campaign"}</button>
        </form>
        <h4>Campaign delivery & engagement</h4>
        <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Campaign / creative</th><th>Advertiser</th><th>Placement / format</th><th>Schedule</th><th>Status</th><th>Impressions</th><th>Clicks</th><th>CTR</th><th>Actions</th></tr></thead><tbody>
          {campaigns.filter(item=>[item.name,item.advertiser,item.placement,item.status].some(v=>String(v??"").toLowerCase().includes(directorySearch.toLowerCase()))).map(item=><tr key={item.id}><td>{item.name}<small>{item.headline}</small></td><td>{item.advertiser??"—"}</td><td>{item.placement}<small>{item.format}</small></td><td>{item.starts_at?new Date(item.starts_at).toLocaleDateString():"—"}<small>{item.ends_at?"to "+new Date(item.ends_at).toLocaleDateString():"No end date"}</small></td><td><span className="adminStatus">{item.status}</span></td><td>{(item.impressions||0).toLocaleString()}</td><td>{(item.clicks||0).toLocaleString()}</td><td>{item.impressions ? (item.clicks / item.impressions * 100).toFixed(2) + "%" : "—"}</td><td><div className="adminActions">{item.status!=="active"&&<button disabled={saving} onClick={()=>void updateCampaign(item,"active")}>Activate</button>}{item.status!=="paused"&&<button disabled={saving} onClick={()=>void updateCampaign(item,"paused")}>Pause</button>}{item.status!=="archived"&&<button disabled={saving} onClick={()=>void updateCampaign(item,"archived")}>Archive</button>}</div></td></tr>)}
        </tbody></table>{campaigns.length===0&&<p className="empty">No campaigns created yet.</p>}</div>
        <h4>Advertiser performance summary</h4>
        <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Advertiser</th><th>Campaigns</th><th>Impressions</th><th>Clicks</th><th>Average CTR</th></tr></thead><tbody>
          {Array.from(campaigns.reduce((map,item)=>{const key=item.advertiser||"Unassigned advertiser";const row=map.get(key)||{name:key,count:0,impressions:0,clicks:0};row.count++;row.impressions+=item.impressions||0;row.clicks+=item.clicks||0;map.set(key,row);return map;},new Map<string,{name:string;count:number;impressions:number;clicks:number}>()).values()).map(row=><tr key={row.name}><td>{row.name}</td><td>{row.count}</td><td>{row.impressions.toLocaleString()}</td><td>{row.clicks.toLocaleString()}</td><td>{row.impressions?(row.clicks/row.impressions*100).toFixed(2)+"%":"—"}</td></tr>)}
        </tbody></table>{campaigns.length===0&&<p className="empty">Advertiser summaries will appear when campaigns are recorded.</p>}</div>
        <p className="fine">Impressions, clicks and CTR reflect events recorded by the advertising service. The frontend does not estimate unreported delivery or billing totals.</p>
      </section>}
      {tab==="marketing" && <section className="adminPanel">
        <h3>Marketing growth centre</h3>
        <p className="sectionLead">Plan acquisition, conversion, retention and referral campaigns. Publishing is currently enabled for email only; recipients must have opted in, and consent is checked again immediately before delivery. Other channels remain planning-only.</p>
        <div className="adminMetricGrid">
          <article className="adminMetric"><small>Campaigns</small><strong>{marketingAnalytics?.campaigns?.total ?? 0}</strong></article>
          <article className="adminMetric"><small>Drafts</small><strong>{marketingAnalytics?.campaigns?.drafts ?? 0}</strong></article>
          <article className="adminMetric"><small>Scheduled / active</small><strong>{marketingAnalytics?.campaigns?.planned_or_active ?? 0}</strong></article>
          <article className="adminMetric"><small>Email opt-ins</small><strong>{marketingAnalytics?.consented_audiences?.email_opted_in ?? 0}</strong></article>
          <article className="adminMetric"><small>In-app opt-ins</small><strong>{marketingAnalytics?.consented_audiences?.in_app_opted_in ?? 0}</strong></article>
        </div>
        <form className="adminCampaignForm" onSubmit={createMarketingCampaign}>
          <h4>Campaign planner</h4>
          <label>Campaign name<input required maxLength={160} value={marketingName} onChange={e=>setMarketingName(e.target.value)} placeholder="e.g. New season subscriber offer"/></label>
          <label>Objective<select value={marketingObjective} onChange={e=>setMarketingObjective(e.target.value)}><option value="acquisition">Acquisition</option><option value="activation">Activation</option><option value="conversion">Paid conversion</option><option value="retention">Retention</option><option value="referral">Referral</option><option value="brand_awareness">Brand awareness</option></select></label>
          <label>Channel<select value={marketingChannel} onChange={e=>setMarketingChannel(e.target.value)}><option value="email">Email</option><option value="in_app">In-app</option><option value="push">Push notification</option><option value="social">Social media</option><option value="search">Search</option><option value="affiliate">Affiliate</option><option value="content">Content marketing</option><option value="cross_channel">Cross-channel</option></select></label>
          <label>Audience segment<select value={marketingAudience} onChange={e=>setMarketingAudience(e.target.value)}><option value="all_opted_in">All opted-in contacts</option><option value="free_users">Free users</option><option value="active_subscribers">Active subscribers</option><option value="expired_subscribers">Expired subscribers</option><option value="referral_participants">Referral participants</option></select></label>
          <label>Campaign message<textarea maxLength={5000} value={marketingMessage} onChange={e=>setMarketingMessage(e.target.value)} placeholder="Campaign concept or message (max 5,000 characters)"/></label>
          <label>Landing page URL<input type="url" value={marketingLandingUrl} onChange={e=>setMarketingLandingUrl(e.target.value)} placeholder="https://..."/></label>
          <button className="checkoutButton" disabled={saving || !marketingName.trim()}>{saving?"Saving…":"Save marketing draft"}</button>
        </form>
        <h4>Campaign performance (recorded events)</h4>
        <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Channel</th><th>Event</th><th>Count</th><th>Attributed value</th><th>Currency</th></tr></thead><tbody>
          {(marketingAnalytics?.events ?? []).map((event:any,i:number)=><tr key={i}><td>{event.channel}</td><td>{event.event_type}</td><td>{event.total}</td><td>{event.value_minor ? money(event.value_minor,event.currency ?? "KES") : "—"}</td><td>{event.currency ?? "—"}</td></tr>)}
        </tbody></table>{(marketingAnalytics?.events ?? []).length===0&&<p className="empty">No marketing events recorded yet. Performance metrics will populate as campaign tracking is integrated.</p>}</div>
        <h4>Email delivery queue</h4>
        <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Queue status</th><th>Messages</th><th>Repeated failures (3+ attempts)</th><th>Oldest pending</th></tr></thead><tbody>
          {(marketingAnalytics?.delivery ?? []).map((item:any)=><tr key={item.status}><td>{item.status}</td><td>{item.total}</td><td>{item.repeated_failures}</td><td>{item.oldest_pending ? new Date(item.oldest_pending).toLocaleString() : "—"}</td></tr>)}
        </tbody></table>{(marketingAnalytics?.delivery ?? []).length===0&&<p className="empty">No marketing email delivery records yet.</p>}</div>
        <h4>Campaign register</h4>
        <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Campaign</th><th>Objective</th><th>Channel / audience</th><th>Status</th><th>Sent</th><th>Opens</th><th>Clicks</th><th>Signups</th><th>Purchases</th><th>Actions</th></tr></thead><tbody>
          {marketingCampaigns.map(item=><tr key={item.id}><td>{item.name}</td><td>{item.objective}</td><td>{item.channel}<small>{item.audience_segment}</small></td><td>{item.status}</td><td>{item.sent}</td><td>{item.opened}</td><td>{item.clicked}</td><td>{item.signups}</td><td>{item.purchases}</td><td><div className="adminActions">{["super_admin","operations_admin"].includes(summary?.role ?? "")&&(item.status==="draft"||item.status==="paused")&&item.channel==="email"&&<button disabled={saving} onClick={()=>void publishMarketingCampaign(item)}>Publish email</button>}{item.status!=="paused"&&item.status!=="completed"&&item.status!=="cancelled"&&<button disabled={saving} onClick={()=>void updateMarketingCampaign(item,"paused")}>Pause</button>}{item.status==="paused"&&<button disabled={saving} onClick={()=>void updateMarketingCampaign(item,"draft")}>Return to draft</button>}{item.status!=="completed"&&item.status!=="cancelled"&&<button disabled={saving} onClick={()=>void updateMarketingCampaign(item,"completed")}>Complete</button>}</div></td></tr>)}
        </tbody></table>{marketingCampaigns.length===0&&<p className="empty">No marketing campaigns created yet.</p>}</div>
        <h4>Referral programme</h4>
        <p className="sectionLead">Member referral codes are attributed to checkout orders. A referral is qualified only after verified payment; rewards are not automatically issued.</p>
        <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Code</th><th>Owner user ID</th><th>Status</th><th>Reward type</th><th>Reward value</th><th>Qualified</th><th>Pending</th><th>Limit</th></tr></thead><tbody>
          {referralCodes.map(item=><tr key={item.id}><td>{item.code}</td><td>{String(item.owner_user_id).slice(0,8)}…</td><td><select disabled={saving || !["super_admin","operations_admin"].includes(summary?.role ?? "")} value={item.status} onChange={e=>void updateReferralCode(item,{status:e.target.value})}><option value="active">Active</option><option value="paused">Paused</option><option value="expired">Expired</option></select></td><td><select disabled={saving || !["super_admin","operations_admin"].includes(summary?.role ?? "")} value={item.reward_type} onChange={e=>void updateReferralCode(item,{reward_type:e.target.value,reward_value:e.target.value==="none"?0:Math.max(1,item.reward_value||1)})}><option value="none">None</option><option value="discount">Discount</option><option value="membership_days">Membership days</option><option value="credit">Credit</option></select></td><td>{item.reward_value}</td><td>{item.qualified}</td><td>{item.pending}</td><td>{item.max_redemptions ?? "Unlimited"}</td></tr>)}
        </tbody></table>{referralCodes.length===0&&<p className="empty">No referral codes have been created yet.</p>}</div>
        <h4>Qualified rewards awaiting review</h4>
        <p className="sectionLead">Complete the reward through the approved billing or membership process first. Then record its external fulfilment reference here. KFI does not issue credit or extend memberships automatically.</p>
        <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Referral code</th><th>Referred account</th><th>Reward</th><th>Qualified date</th><th>Review</th></tr></thead><tbody>
          {referralRedemptions.map(item=><tr key={item.id}><td>{item.code}</td><td>{String(item.referred_user_id).slice(0,8)}…</td><td>{item.reward_type} · {item.reward_value}</td><td>{new Date(item.created_at).toLocaleDateString()}</td><td><div className="adminActions"><button disabled={saving || !["super_admin","operations_admin","finance_admin"].includes(summary?.role ?? "")} onClick={()=>void decideReferralReward(item,"rewarded")}>Record fulfilled</button><button disabled={saving || !["super_admin","operations_admin","finance_admin"].includes(summary?.role ?? "")} onClick={()=>void decideReferralReward(item,"rejected")}>Reject</button></div></td></tr>)}
        </tbody></table>{referralRedemptions.length===0&&<p className="empty">No qualified referral rewards are awaiting review.</p>}</div>
      </section>}
      {tab==="services" && <section className="adminPanel"><h3>Platform services</h3><label>Search services<input value={directorySearch} onChange={e=>setDirectorySearch(e.target.value)} placeholder="Search service, category, access tier or status"/></label><p className="sectionLead">Control service availability and membership access tiers. These settings are the service catalogue; enforcement must be connected to each service endpoint before commercial launch.</p>
        <div className="adminServiceGrid">{services.filter(item=>[item.name,item.service_key,item.category,item.access_level,item.status].some(v=>String(v??"").toLowerCase().includes(directorySearch.toLowerCase()))).map(item=><article className="adminService" key={item.id}><div><span className="adminStatus">{item.status}</span><span className="adminAccess">{item.access_level}</span></div><h4>{item.name}</h4><p>{item.description??item.service_key}</p><small>{item.category} · {item.service_key}</small><label className="adminTierControl">Access tier<select value={item.access_level} disabled={saving} onChange={e=>void updateServiceAccess(item,e.target.value)}><option value="public">Public</option><option value="starter">Starter</option><option value="professional">Professional</option><option value="vip">VIP</option><option value="enterprise">Enterprise</option><option value="admin">Admin</option></select></label><div className="adminActions">{item.status!=="active"&&<button disabled={saving} onClick={()=>void updateService(item,"active")}>Enable</button>}{item.status!=="inactive"&&<button disabled={saving} onClick={()=>void updateService(item,"inactive")}>Disable</button>}{item.status!=="maintenance"&&<button disabled={saving} onClick={()=>void updateService(item,"maintenance")}>Maintenance</button>}</div></article>)}</div>
      </section>}

      {tab==="models" && <section className="adminPanel">
        <div className="adminPanelHead"><div><h3>Model registry &amp; governance</h3><p className="sectionLead">Register research candidates, inspect linked evaluation evidence and manage lifecycle decisions. Registry state does not automatically change the live prediction engine.</p></div><button className="adminRefresh" disabled={saving || loading} onClick={()=>void load()}>Refresh registry</button></div>
        <div className="adminMetricGrid">
          <article className="adminMetric"><small>Registered versions</small><strong>{registeredModels.length}</strong></article>
          <article className="adminMetric"><small>Candidates</small><strong>{registeredModels.filter(x=>x.state==="candidate").length}</strong></article>
          <article className="adminMetric"><small>Approved</small><strong>{registeredModels.filter(x=>x.state==="approved").length}</strong></article>
          <article className="adminMetric"><small>Production registry entries</small><strong>{registeredModels.filter(x=>x.state==="production").length}</strong></article>
        </div>
        <form className="adminCampaignForm" onSubmit={registerModelCandidate}>
          <h4>Register research candidate</h4>
          <label>Model name<input required maxLength={120} value={registryName} onChange={e=>setRegistryName(e.target.value)} /></label>
          <label>Version<input required maxLength={80} value={registryVersion} onChange={e=>setRegistryVersion(e.target.value)} placeholder="e.g. 1.2.0-exp" /></label>
          <label>Market<select value={registryMarket} onChange={e=>setRegistryMarket(e.target.value)}><option value="1x2">1X2</option><option value="over_2_5">Over 2.5</option><option value="btts">BTTS</option><option value="double_chance">Double chance</option><option value="correct_score">Correct score</option><option value="corners">Corners</option><option value="cards">Cards</option></select></label>
          <label>Completed experiment ID (optional)<input maxLength={120} value={registryExperiment} onChange={e=>setRegistryExperiment(e.target.value)} placeholder="Persisted experiment identifier" /></label>
          <button className="checkoutButton" disabled={saving || !registryName.trim() || !registryVersion.trim()}>{saving?"Saving…":"Register candidate"}</button>
        </form>
        <form className="adminCampaignForm" onSubmit={compareModelExperiments}>
          <h4>Matched-cohort champion / challenger comparison</h4>
          <p className="sectionLead">Use completed experiment IDs. The API verifies market, holdout dates, sample size, data snapshot and feature snapshot before comparing.</p>
          <label>Champion experiment ID<input required value={championExperimentId} onChange={e=>setChampionExperimentId(e.target.value)} placeholder="Persisted baseline experiment ID" /></label>
          <label>Challenger experiment ID<input required value={challengerExperimentId} onChange={e=>setChallengerExperimentId(e.target.value)} placeholder="Persisted candidate experiment ID" /></label>
          <button className="checkoutButton" disabled={saving || !championExperimentId.trim() || !challengerExperimentId.trim()}>Compare matched experiments</button>
        </form>
        <h4>Comparison evidence history</h4>
        <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Date</th><th>Market</th><th>Champion / challenger</th><th>Common sample</th><th>Brier improvement</th><th>Log-loss change</th><th>Decision</th></tr></thead><tbody>
          {modelComparisons.map((item:any)=><tr key={item.comparison_id}><td>{new Date(item.created_at).toLocaleString()}</td><td>{item.market}</td><td>{item.champion_experiment_id}<small>vs {item.challenger_experiment_id}</small></td><td>{item.evidence?.n_test ?? "—"}</td><td>{item.evidence?.brier_improvement==null?"—":Number(item.evidence.brier_improvement).toFixed(4)}</td><td>{item.evidence?.log_loss_regression==null?"—":Number(item.evidence.log_loss_regression).toFixed(4)}</td><td><span className="adminStatus">{item.status}</span></td></tr>)}
        </tbody></table>{modelComparisons.length===0&&<p className="empty">No persisted comparison evidence yet.</p>}</div>
        <h4>Rolling model health and drift monitoring</h4>
        <div className="adminMetricGrid">
          <article className="adminMetric"><small>Competition / model cohorts</small><strong>{modelMonitoring?.items?.length ?? "—"}</strong></article>
          <article className="adminMetric"><small>Drift review signals</small><strong>{modelMonitoring?.drift_alerts ?? "—"}</strong></article>
          <article className="adminMetric"><small>Monitoring window</small><strong>{modelMonitoring?.window_days ? `${modelMonitoring.window_days} days` : "Unavailable"}</strong></article>
        </div>
        <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Model version</th><th>Competition</th><th>Current / previous n</th><th>Accuracy change</th><th>Brier change</th><th>Confidence shift</th><th>Health status</th></tr></thead><tbody>
          {(modelMonitoring?.items ?? []).map((item:any,index:number)=><tr key={`${item.model_version}:${item.competition}:${index}`}><td>{item.model_version}</td><td>{item.competition}</td><td>{item.current?.n ?? "—"} / {item.previous?.n ?? "—"}</td><td>{item.deltas?.accuracy==null?"—":(item.deltas.accuracy*100).toFixed(1)+" pp"}</td><td>{item.deltas?.brier==null?"—":item.deltas.brier.toFixed(4)}</td><td>{item.deltas?.confidence==null?"—":(item.deltas.confidence*100).toFixed(1)+" pp"}</td><td><span className="adminStatus">{item.status}</span>{item.alerts?.length>0&&<small>{item.alerts.join(", ")}</small>}</td></tr>)}
        </tbody></table>{!modelMonitoring&&<p className="empty">Model monitoring is unavailable. Refresh the administrator data.</p>}{modelMonitoring?.items?.length===0&&<p className="empty">No settled 1X2 forecasts are available in the rolling monitoring windows.</p>}</div>
        <p className="fine">Current 30-day results are compared with the preceding 30 days. Cohorts below 30 settled forecasts per window are not assigned drift status. Signals are descriptive and do not trigger retraining, model promotion or production changes.</p>
        <h4>ONNX shadow inference telemetry</h4>
        <p className="fine">Eligible approved pointers run in shadow mode by default. User-facing ONNX traffic remains disabled until a separate super-admin approval passes calibration, matched-cohort, shadow-volume, latency, parity, fallback and rollback gates. Disabled or failed models fall back to the baseline.</p>
        <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Market</th><th>Inference attempts</th><th>Successful</th><th>Unavailable</th><th>p95 latency</th><th>Routed forecasts</th><th>Latest forecast</th><th>Traffic routing</th></tr></thead><tbody>
          {Object.entries(modelMonitoring?.shadow_inference ?? {}).map(([market,metrics]:any)=><tr key={market}><td>{market}</td><td>{Number(metrics.attempts??0).toLocaleString()}</td><td>{Number(metrics.successful??0).toLocaleString()}</td><td>{Number(metrics.unavailable??0).toLocaleString()}</td><td>{metrics.p95_latency_ms==null?"—":Number(metrics.p95_latency_ms).toFixed(1)+" ms"}</td><td>{Number(metrics.routed_attempts??0).toLocaleString()}</td><td>{metrics.latest_forecast_at?new Date(metrics.latest_forecast_at).toLocaleString():"—"}</td><td>{metrics.traffic_routed?"Production":metrics.traffic_enabled?"Armed":"Shadow only"}</td></tr>)}
        </tbody></table>{Object.keys(modelMonitoring?.shadow_inference ?? {}).length===0&&<p className="empty">No ONNX shadow inference results recorded yet. A governed serving pointer and compatible runtime are required.</p>}</div>
        <h4>Model versions and evaluation evidence</h4>
        <div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Model / version</th><th>Market</th><th>Lifecycle</th><th>Calibration</th><th>Experiment / holdout</th><th>Evidence metrics</th><th>Governance actions</th></tr></thead><tbody>
          {registeredModels.map((item:any,index:number)=><tr key={`${item.model_name}:${item.model_version}:${item.market}:${index}`}>
            <td><strong>{item.model_name}</strong><small>{item.model_version}</small></td><td>{item.market}</td><td><span className="adminStatus">{item.state}</span></td><td>{item.calibration_status}</td>
            <td>{item.experiment_id||"—"}<small>{item.holdout_n!=null?`n=${item.holdout_n}`:"No linked sample"}</small></td>
            <td>{item.experiment_metrics?Object.entries(item.experiment_metrics).filter(([k,v])=>typeof v==="number" && ["brier_score","log_loss","accuracy","ece"].includes(k)).map(([k,v])=><small key={k}>{k}: {Number(v).toFixed(4)} </small>):"No persisted metrics"}</td>
            <td><div className="adminActions">
              {summary?.role==="super_admin" && item.state==="candidate" && <><button disabled={saving || !modelComparisons.some(x=>x.challenger_experiment_id===item.experiment_id && x.status==="evidence_passed" && x.evidence?.cohort_match===true)} onClick={()=>void transitionModel(item,"approved")}>Approve</button><button disabled={saving} onClick={()=>void transitionModel(item,"rejected")}>Reject</button></>}
              {summary?.role==="super_admin" && item.state==="approved" && <><button disabled={saving || !modelComparisons.some(x=>x.challenger_experiment_id===item.experiment_id && x.status==="evidence_passed" && x.evidence?.cohort_match===true)} onClick={()=>void transitionModel(item,"production")}>Set production</button>{registeredModels.some(x=>x.market===item.market && x.state==="production")&&<button disabled={saving} onClick={()=>void rollbackModelVersion(item)}>Rollback to this version</button>}</>}
              {summary?.role==="super_admin" && ["candidate","approved","production"].includes(item.state) && <button disabled={saving} onClick={()=>void transitionModel(item,"retired")}>Retire</button>}
              <button disabled={saving} onClick={()=>void loadModelHistory(item)}>View history</button>
              <button disabled={saving} onClick={()=>void loadModelArtifacts(item)}>View artifacts</button>
              {summary?.role==="super_admin" && item.state==="approved" && <button disabled={saving || !["passed","waived_with_audit"].includes(item.calibration_status) || !(modelArtifacts[`${item.model_name}:${item.model_version}:${item.market}`] ?? []).some((artifact:any)=>artifact.validation_status==="validated")} onClick={()=>void activateShadowPointer(item)}>Select shadow artifact</button>}
              {summary?.role==="super_admin" && item.state==="production" && <button disabled={saving} onClick={()=>void setProductionTraffic(item, !modelMonitoring?.shadow_inference?.[item.market]?.traffic_enabled)}>{modelMonitoring?.shadow_inference?.[item.market]?.traffic_enabled?"Disable production traffic":"Enable production traffic"}</button>}
              {summary?.role==="super_admin" && ["candidate","approved"].includes(item.state) && <div className="adminActions">
                <input type="file" accept=".onnx,application/octet-stream" aria-label={`ONNX artifact for ${item.model_name} ${item.model_version}`} onChange={event=>setArtifactFiles(current=>({...current,[`${item.model_name}:${item.model_version}:${item.market}`]:event.target.files?.[0]??null}))} />
                <button disabled={saving || !artifactFiles[`${item.model_name}:${item.model_version}:${item.market}`] || !item.experiment_id} onClick={()=>void uploadModelArtifact(item)}>Validate and stage ONNX</button>
              </div>}
              {(modelArtifacts[`${item.model_name}:${item.model_version}:${item.market}`] ?? []).map((artifact:any)=><small key={artifact.artifact_id}>Artifact {artifact.artifact_id} · {artifact.artifact_format} · {artifact.artifact_size_bytes} bytes · {artifact.validation_status} · SHA-256 {artifact.artifact_sha256} · not serving</small>)}
            </div>
            {(modelHistory[`${item.model_name}:${item.model_version}:${item.market}`] ?? []).length>0 && <details><summary>Audit history ({modelHistory[`${item.model_name}:${item.model_version}:${item.market}`].length})</summary>{modelHistory[`${item.model_name}:${item.model_version}:${item.market}`].map((event:any)=><small key={event.audit_id}>{new Date(event.created_at).toLocaleString()} · {event.prior_state??"new"} → {event.new_state} · {event.actor} · {event.reason}</small>)}</details>}</td>
          </tr>)}
        </tbody></table>{registeredModels.length===0&&<p className="empty">No model versions are registered. Register a candidate above after persisting its experiment evidence.</p>}</div>
        <p className="fine">Approval and production actions are super-admin-only and revalidated by the API. Production requires a completed same-cohort champion/challenger evidence record and passed calibration or an audited waiver. The registry does not load model artifacts or switch serving traffic. Rollback and automated serving integration remain separate controlled operations.</p>
      </section>}
      {tab==="audit" && <section className="adminPanel"><h3>Administrator audit trail</h3><p className="sectionLead">Records of administrator changes to subscriptions, adverts and services.</p><div className="adminTableWrap"><table className="adminTable"><thead><tr><th>Time</th><th>Administrator</th><th>Action</th><th>Entity</th><th>Reference</th></tr></thead><tbody>{audit.map((item,i)=><tr key={i}><td>{new Date(item.created_at).toLocaleString()}</td><td>{item.actor_user_id.slice(0,8)}…</td><td>{item.action}</td><td>{item.entity_type}</td><td>{item.entity_id??"—"}</td></tr>)}</tbody></table>{audit.length===0&&<p className="empty">No administrator changes recorded yet.</p>}</div></section>}
    </>}
    <AdminCommercialPanels role={summary?.role ?? ""} token={token} />
    <p className="fine">Administrator actions are permission-checked by the KFI API. Do not share administrator accounts. Use a separate named account for each operator.</p>
  </main>;
}
