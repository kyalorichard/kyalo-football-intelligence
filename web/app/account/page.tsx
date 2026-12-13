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

const API = process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\/$/, "");

export default function AccountPage() {
  const [email, setEmail] = useState("");
  const [token, setToken] = useState("");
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

  useEffect(() => {
    let active = true;
    async function initialise() {
      try {
        const { data } = await supabaseBrowser().auth.getSession();
        if (!data.session) { window.location.href = "/login"; return; }
        if (!active) return;
        setToken(data.session.access_token);
        setEmail(data.session.user.email || "");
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
  }, [token, loadTickets]);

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

      <section className="accountMembership">
        <div><div className="eyebrow">MEMBERSHIP</div><h3>Subscription management</h3><p>Review available plans and continue to the secure checkout when you are ready.</p></div>
        <a className="checkoutButton" href="/subscribe">View membership plans</a>
      </section>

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
