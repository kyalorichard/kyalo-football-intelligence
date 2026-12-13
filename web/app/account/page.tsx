"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { supabaseBrowser } from "@/lib/supabase";

type Ticket = {
  id: string;
  ticket_number: string;
  subject: string;
  category: string;
  priority: string;
  status: string;
  created_at: string;
  updated_at: string;
};
type Message = { author_role: string; message: string; created_at: string };
type Payment = { id: string; tx_ref: string; plan: string; amount_minor: number; currency: string; status: string; provider: string; payment_method?: string | null; created_at: string; paid_at?: string | null };
type Subscription = { plan: string; status: string; currency?: string | null; amount_minor?: number | null; current_period_start?: string | null; current_period_end?: string | null; created_at: string };
type Billing = { subscription: Subscription; subscriptions: Subscription[]; payments: Payment[] };
type Notification = { id: string; notification_type: string; title: string; message: string; href: string; is_read: boolean; created_at: string };
type MarketingPreferences = { email_marketing_opt_in: boolean; push_marketing_opt_in: boolean; in_app_marketing_opt_in: boolean };
type ReferralInfo = { code: { code: string; redemption_count: number; reward_type: string }; share_url: string; redemptions: { status: string; created_at: string }[] };

const API = process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\/$/, "");

export default function AccountPage() {
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [token, setToken] = useState("");
  const [billing, setBilling] = useState<Billing | null>(null);
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [requestHistory, setRequestHistory] = useState<{ cancellations: any[]; refunds: any[] }>({ cancellations: [], refunds: [] });
  const [unreadCount, setUnreadCount] = useState(0);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [selected, setSelected] = useState<Ticket | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [subject, setSubject] = useState("");
  const [category, setCategory] = useState("general");
  const [message, setMessage] = useState("");
  const [reply, setReply] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [cancellationReason, setCancellationReason] = useState("");
  const [refundPaymentId, setRefundPaymentId] = useState("");
  const [refundReason, setRefundReason] = useState("");
  const [marketingPreferences, setMarketingPreferences] = useState<MarketingPreferences>({ email_marketing_opt_in: false, push_marketing_opt_in: false, in_app_marketing_opt_in: false });
  const [referralInfo, setReferralInfo] = useState<ReferralInfo | null>(null);

  const request = useCallback(async (path: string, init: RequestInit = {}) => {
    if (!API || !token) throw new Error("Your account service is not configured. Please try again later.");
    const response = await fetch(`${API}${path}`, {
      ...init,
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json", ...(init.headers || {}) },
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body.detail || "The request could not be completed.");
    return body;
  }, [token]);

  const loadTickets = useCallback(async () => {
    const body = await request("/v1/support/tickets");
    setTickets(body.items || []);
  }, [request]);

  const loadBilling = useCallback(async () => {
    const body = await request("/v1/account");
    setBilling({ subscription: body.subscription, subscriptions: body.subscriptions || [], payments: body.payments || [] });
  }, [request]);

  const loadNotifications = useCallback(async () => {
    const body = await request("/v1/notifications?limit=50");
    setNotifications(body.items || []);
    setUnreadCount(body.unread_count || 0);
  }, [request]);

  const loadRequestHistory = useCallback(async () => {
    const body = await request("/v1/account/requests");
    setRequestHistory({ cancellations: body.cancellations || [], refunds: body.refunds || [] });
  }, [request]);

  const loadMarketingPreferences = useCallback(async () => {
    const body = await request("/v1/account/marketing-preferences");
    setMarketingPreferences({ email_marketing_opt_in: Boolean(body.email_marketing_opt_in), push_marketing_opt_in: Boolean(body.push_marketing_opt_in), in_app_marketing_opt_in: Boolean(body.in_app_marketing_opt_in) });
  }, [request]);

  const loadReferralInfo = useCallback(async () => {
    const body = await request("/v1/referrals/me");
    setReferralInfo(body);
  }, [request]);

  async function saveMarketingPreferences(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      const body = await request("/v1/account/marketing-preferences", { method: "PATCH", body: JSON.stringify(marketingPreferences) });
      setMarketingPreferences({ email_marketing_opt_in: Boolean(body.email_marketing_opt_in), push_marketing_opt_in: Boolean(body.push_marketing_opt_in), in_app_marketing_opt_in: Boolean(body.in_app_marketing_opt_in) });
      setNotice("Your marketing communication preferences have been saved.");
    } catch (e) { setError(e instanceof Error ? e.message : "Could not save marketing preferences."); }
    finally { setBusy(false); }
  }

  async function markNotificationRead(id: string) {
    try {
      await request(`/v1/notifications/${id}/read`, { method: "PATCH" });
      setNotifications(items => items.map(item => item.id === id ? { ...item, is_read: true } : item));
      setUnreadCount(count => Math.max(0, count - 1));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not update notification.");
    }
  }

  async function markAllNotificationsRead() {
    try {
      await request("/v1/notifications/read-all", { method: "POST" });
      setNotifications(items => items.map(item => ({ ...item, is_read: true })));
      setUnreadCount(0);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not update notifications.");
    }
  }

  async function saveProfile(event: FormEvent) {
    event.preventDefault();
    setBusy(true); setError(""); setNotice("");
    try {
      const { error: updateError } = await supabaseBrowser().auth.updateUser({
        data: { full_name: fullName.trim() },
      });
      if (updateError) throw updateError;
      setNotice("Your account profile has been updated.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not update your profile.");
    } finally { setBusy(false); }
  }

  async function requestCancellation(event: FormEvent) {
    event.preventDefault();
    setBusy(true); setError(""); setNotice("");
    try {
      await request("/v1/account/cancellation-requests", {
        method: "POST", body: JSON.stringify({ reason: cancellationReason }),
      });
      setCancellationReason("");
      setNotice("Your cancellation request has been submitted. Your current access remains active while it is reviewed.");
      await loadNotifications();
      await loadRequestHistory();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not submit the cancellation request.");
    } finally { setBusy(false); }
  }

  async function requestRefund(event: FormEvent) {
    event.preventDefault();
    if (!refundPaymentId) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await request("/v1/account/refund-requests", {
        method: "POST", body: JSON.stringify({ payment_order_id: refundPaymentId, reason: refundReason }),
      });
      setRefundPaymentId(""); setRefundReason("");
      setNotice("Your refund request has been submitted for review. No refund is issued automatically.");
      await loadRequestHistory();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not submit the refund request.");
    } finally { setBusy(false); }
  }

  const money = (minor: number, currency: string) => new Intl.NumberFormat(undefined, { style: "currency", currency }).format((minor || 0) / 100);
  const dateLabel = (value?: string | null) => value ? new Date(value).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" }) : "—";

  useEffect(() => {
    let active = true;
    async function initialise() {
      try {
        const { data } = await supabaseBrowser().auth.getSession();
        if (!data.session) { window.location.href = "/login"; return; }
        if (!active) return;
        setToken(data.session.access_token);
        setEmail(data.session.user.email || "");
        setFullName(String(data.session.user.user_metadata?.full_name || ""));
      } catch (e) {
        if (active) setError(e instanceof Error ? e.message : "Could not load your account.");
      }
    }
    initialise();
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!token) return;
    loadTickets().catch(e => setError(e instanceof Error ? e.message : "Could not load support tickets."));
    loadBilling().catch(e => setError(e instanceof Error ? e.message : "Could not load membership history."));
    loadNotifications().catch(e => setError(e instanceof Error ? e.message : "Could not load notifications."));
    loadRequestHistory().catch(e => setError(e instanceof Error ? e.message : "Could not load request history."));
    loadMarketingPreferences().catch(e => setError(e instanceof Error ? e.message : "Could not load marketing preferences."));
    loadReferralInfo().catch(e => setError(e instanceof Error ? e.message : "Could not load your referral code."));
  }, [token, loadTickets, loadBilling, loadNotifications, loadRequestHistory, loadMarketingPreferences, loadReferralInfo]);

  async function openTicket(ticket: Ticket) {
    setSelected(ticket);
    setError("");
    try {
      const body = await request(`/v1/support/tickets/${ticket.id}`);
      setMessages(body.messages || []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load this ticket.");
    }
  }

  async function createTicket(event: FormEvent) {
    event.preventDefault();
    setBusy(true); setError(""); setNotice("");
    try {
      await request("/v1/support/tickets", { method: "POST", body: JSON.stringify({ subject, category, message }) });
      setSubject(""); setMessage("");
      await loadTickets();
      setNotice("Your support request has been submitted.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not submit your request.");
    } finally { setBusy(false); }
  }

  async function sendReply(event: FormEvent) {
    event.preventDefault();
    if (!selected) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await request(`/v1/support/tickets/${selected.id}/messages`, { method: "POST", body: JSON.stringify({ message: reply }) });
      setReply("");
      await openTicket(selected);
      await loadTickets();
      setNotice("Your reply has been sent.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not send your reply.");
    } finally { setBusy(false); }
  }

  return (
    <main className="section pageSection">
      <nav className="workspaceNav">
        <a className="brand" href="/">KFI<span>●</span></a>
        <div><a href="/dashboard">Dashboard</a><a href="/fixtures">Fixtures</a><a href="/predictions">Predictions</a><a href="/subscribe">Membership</a></div>
      </nav>
      <div className="eyebrow">MEMBER ACCOUNT</div>
      <h2>Your KFI account</h2>
      <p className="sectionLead">{email || "Signed-in member"} · Manage your membership and contact the KFI support team.</p>
      {error && <div className="error" role="alert">{error}</div>}
      {notice && <div className="success" role="status">{notice}</div>}

      <section className="accountPanel">
        <div className="eyebrow">ACCOUNT PROFILE</div><h3>Personal details</h3>
        <form className="accountForm" onSubmit={saveProfile}>
          <label>Full name<input maxLength={120} value={fullName} onChange={e => setFullName(e.target.value)} placeholder="Your name" /></label>
          <label>Email address<input value={email} readOnly aria-readonly="true" /></label>
          <button className="checkoutButton" disabled={busy}>Save profile</button>
          <small className="accountMuted">Email address changes require a separate verified email-change process.</small>
        </form>
      </section>

      <section className="accountPanel">
        <div className="eyebrow">COMMUNICATION PREFERENCES</div><h3>Marketing updates</h3>
        <p className="accountMuted">Choose which optional KFI promotional communications you want to receive. Email marketing is off unless you explicitly opt in. Essential account, payment and support messages are separate.</p>
        <form className="accountForm" onSubmit={saveMarketingPreferences}>
          <label><input type="checkbox" checked={marketingPreferences.email_marketing_opt_in} onChange={e => setMarketingPreferences(p => ({ ...p, email_marketing_opt_in: e.target.checked }))} /> Email offers, product updates and football insights</label>
          <label><input type="checkbox" checked={marketingPreferences.push_marketing_opt_in} onChange={e => setMarketingPreferences(p => ({ ...p, push_marketing_opt_in: e.target.checked }))} /> Promotional push notifications (when enabled)</label>
          <label><input type="checkbox" checked={marketingPreferences.in_app_marketing_opt_in} onChange={e => setMarketingPreferences(p => ({ ...p, in_app_marketing_opt_in: e.target.checked }))} /> Promotional messages inside KFI</label>
          <button className="checkoutButton" disabled={busy || !token}>Save communication preferences</button>
        </form>
      </section>
      <section className="accountPanel">
        <div className="eyebrow">MEMBER REFERRALS</div><h3>Invite friends to KFI</h3>
        <p className="accountMuted">Share your personal code. A referral is counted only after a new member completes a confirmed membership payment. No automatic rewards are issued at this stage.</p>
        {referralInfo && <div className="accountReferral">
          <strong>{referralInfo.code.code}</strong>
          <button type="button" className="accountPrintButton" onClick={() => { void navigator.clipboard.writeText(referralInfo.share_url); setNotice("Your referral link has been copied."); }}>Copy invite link</button>
          <span>{referralInfo.code.redemption_count} confirmed referrals</span>
          <small>{referralInfo.share_url}</small>
        </div>}
        {referralInfo?.redemptions?.length ? <div className="accountSubscriptionList">{referralInfo.redemptions.map((item,index)=><div key={index}><strong>Referral</strong><span>{item.status}</span><small>{dateLabel(item.created_at)}</small></div>)}</div> : <p className="accountMuted">No referral activity yet.</p>}
      </section>
      <section className="accountPanel notificationCentre" aria-label="Notifications">
        <div className="accountHistoryHead">
          <div><div className="eyebrow">ACCOUNT UPDATES</div><h3>Notifications {unreadCount > 0 && <span className="notificationCount">{unreadCount} unread</span>}</h3><p className="accountMuted">Payment confirmations and replies from KFI Support appear here.</p></div>
          {unreadCount > 0 && <button type="button" className="accountPrintButton" onClick={markAllNotificationsRead}>Mark all as read</button>}
        </div>
        {notifications.length === 0 ? <p className="accountMuted">You have no notifications yet.</p> : <div className="notificationList">{notifications.map(item => <article className={item.is_read ? "notificationItem isRead" : "notificationItem isUnread"} key={item.id}>
          <div className="notificationCopy"><strong>{item.title}</strong><p>{item.message}</p><small>{new Date(item.created_at).toLocaleString()}</small></div>
          <div className="notificationActions">{!item.is_read && <button type="button" onClick={() => markNotificationRead(item.id)}>Mark read</button>}<a href={item.href?.startsWith("/") ? item.href : "/account"}>Open</a></div>
        </article>)}</div>}
      </section>

      <section className="accountMembership">
        <div>
          <div className="eyebrow">CURRENT MEMBERSHIP</div>
          <h3>{billing?.subscription?.plan ? `${billing.subscription.plan.charAt(0).toUpperCase()}${billing.subscription.plan.slice(1)} plan` : "Free plan"}</h3>
          <p>Status: <strong className="accountStatus">{billing?.subscription?.status || "inactive"}</strong></p>
          <p>Renewal / expiry: <strong>{dateLabel(billing?.subscription?.current_period_end)}</strong></p>
        </div>
        <div className="accountMembershipActions">
          <a className="checkoutButton" href="/subscribe">View membership plans / renew</a>
          {billing?.subscription?.status === "active" && <form className="accountForm" onSubmit={requestCancellation}>
            <label>Request cancellation<textarea required maxLength={2000} rows={2} value={cancellationReason} onChange={e => setCancellationReason(e.target.value)} placeholder="Tell us why you want to cancel..." /></label>
            <button type="submit" className="accountPrintButton" disabled={busy || !cancellationReason.trim()}>Submit cancellation request</button>
            <small className="accountMuted">Your membership remains active until KFI reviews and completes the request.</small>
          </form>}
        </div>
      </section>

      <section className="accountPanel paymentHistory">
        <div className="accountHistoryHead">
          <div><div className="eyebrow">BILLING</div><h3>Payment history and receipts</h3><p className="accountMuted">Your latest 50 payment transactions. Amounts are shown in the original transaction currency.</p></div>
          <button type="button" className="accountPrintButton" onClick={() => window.print()}>Print history</button>
        </div>
        {billing?.payments.length ? <div className="accountPaymentList">
          {billing.payments.map(payment => <article className="accountPayment" key={payment.tx_ref}>
            <div className="accountPaymentMain">
              <strong>{payment.plan.charAt(0).toUpperCase() + payment.plan.slice(1)} membership</strong>
              <small>{payment.tx_ref} · {dateLabel(payment.created_at)}</small>
              <small>{payment.provider}{payment.payment_method ? ` · ${payment.payment_method}` : ""}</small>
            </div>
            <div className="accountPaymentAmount"><strong>{money(payment.amount_minor, payment.currency)}</strong><span className={`paymentStatus paymentStatus-${payment.status}`}>{payment.status.replaceAll("_", " ")}</span></div>
            <div className="accountPaymentReceipt">
              <span>Paid date: {dateLabel(payment.paid_at)}</span>
              {payment.status === "paid" && <div className="accountPaymentActions">
                <button type="button" onClick={() => window.print()}>Print receipt</button>
                <button type="button" onClick={() => { setRefundPaymentId(payment.id); setRefundReason(""); }}>Request refund review</button>
              </div>}
              {refundPaymentId === payment.id && <form className="accountForm" onSubmit={requestRefund}>
                <label>Reason for refund request<textarea required maxLength={2000} rows={2} value={refundReason} onChange={e => setRefundReason(e.target.value)} /></label>
                <button type="submit" className="accountPrintButton" disabled={busy || !refundReason.trim()}>Submit refund request</button>
                <button type="button" className="accountPrintButton" onClick={() => setRefundPaymentId("")}>Close</button>
              </form>}
            </div>
          </article>)}
        </div> : <p className="accountMuted">No payment transactions are recorded for this account yet.</p>}
      </section>

      {billing?.subscriptions && billing.subscriptions.length > 0 && <section className="accountPanel accountSubscriptionHistory">
        <div className="eyebrow">MEMBERSHIP RECORDS</div><h3>Subscription history</h3>
        <div className="accountSubscriptionList">{billing.subscriptions.map((sub, index) => <div key={`${sub.created_at}-${index}`}>
          <strong>{sub.plan.charAt(0).toUpperCase() + sub.plan.slice(1)}</strong>
          <span>{sub.status.replaceAll("_", " ")}</span>
          <small>{dateLabel(sub.current_period_start || sub.created_at)} – {dateLabel(sub.current_period_end)}</small>
        </div>)}</div>
      </section>}

      {(requestHistory.cancellations.length > 0 || requestHistory.refunds.length > 0) && <section className="accountPanel">
        <div className="eyebrow">REQUEST TRACKING</div><h3>Cancellation and refund requests</h3>
        {requestHistory.cancellations.map(item => <article className="accountPayment" key={item.id}>
          <div className="accountPaymentMain"><strong>Membership cancellation</strong><small>{new Date(item.created_at).toLocaleDateString()} · {item.reason}</small></div>
          <span className="paymentStatus">{item.status.replaceAll("_"," ")}</span>
          {item.review_note && <small>{item.review_note}</small>}
        </article>)}
        {requestHistory.refunds.map(item => <article className="accountPayment" key={item.id}>
          <div className="accountPaymentMain"><strong>Refund request · {item.tx_ref}</strong><small>{new Date(item.created_at).toLocaleDateString()} · {item.reason}</small></div>
          <span className="paymentStatus">{item.status.replaceAll("_"," ")}</span>
          {item.provider_refund_reference && <small>Provider reference: {item.provider_refund_reference}</small>}
          {item.review_note && <small>{item.review_note}</small>}
        </article>)}
      </section>}

      <div className="accountGrid">
        <section className="accountPanel">
          <div className="eyebrow">CONTACT SUPPORT</div><h3>Submit a request</h3>
          <form className="accountForm" onSubmit={createTicket}>
            <label>Subject<input required maxLength={180} value={subject} onChange={e => setSubject(e.target.value)} placeholder="How can we help?" /></label>
            <label>Category<select value={category} onChange={e => setCategory(e.target.value)}><option value="general">General enquiry</option><option value="account">Account</option><option value="subscription">Subscription</option><option value="payment">Payment</option><option value="technical">Technical issue</option><option value="prediction">Predictions</option></select></label>
            <label>Message<textarea required maxLength={10000} rows={5} value={message} onChange={e => setMessage(e.target.value)} placeholder="Describe the issue or question..." /></label>
            <button className="checkoutButton" disabled={busy || !token}>{busy ? "Submitting..." : "Submit support request"}</button>
          </form>
        </section>

        <section className="accountPanel">
          <div className="eyebrow">SUPPORT HISTORY</div><h3>Your requests</h3>
          {tickets.length === 0 ? <p className="accountMuted">No support requests yet. Submit a request and it will appear here.</p> :
            <div className="accountTicketList">{tickets.map(ticket => (
              <button type="button" className={selected?.id === ticket.id ? "accountTicket selected" : "accountTicket"} key={ticket.id} onClick={() => openTicket(ticket)}>
                <span><strong>{ticket.subject}</strong><small>{ticket.ticket_number} · {ticket.category}</small></span>
                <span className="accountTicketStatus">{ticket.status.replaceAll("_", " ")}</span>
              </button>
            ))}</div>}
        </section>
      </div>

      {selected && <section className="accountPanel accountConversation">
        <div className="eyebrow">TICKET CONVERSATION</div>
        <div className="accountConversationHead"><h3>{selected.subject}</h3><span>{selected.ticket_number} · {selected.status.replaceAll("_", " ")}</span></div>
        <div className="accountMessages">{messages.map((item, index) => <article className="accountMessage" key={`${item.created_at}-${index}`}><small>{item.author_role === "admin" ? "KFI Support" : "You"} · {new Date(item.created_at).toLocaleString()}</small><p>{item.message}</p></article>)}</div>
        {selected.status !== "closed" && <form className="accountForm" onSubmit={sendReply}>
          <label>Reply<textarea required maxLength={10000} rows={3} value={reply} onChange={e => setReply(e.target.value)} placeholder="Write a reply..." /></label>
          <button className="checkoutButton" disabled={busy || !reply.trim()}>{busy ? "Sending..." : "Send reply"}</button>
        </form>}
        {selected.status === "closed" && <p className="accountMuted">This ticket is closed. Submit a new request if you need further assistance.</p>}
      </section>}
      <p className="accountDisclaimer">Your support requests are private to your signed-in account. Payment credentials and card details are never requested in support messages.</p>
    </main>
  );
}
