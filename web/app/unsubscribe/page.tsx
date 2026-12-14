"use client";

import { useEffect, useState } from "react";

export default function UnsubscribePage() {
  const [token, setToken] = useState("");
  const [status, setStatus] = useState<"ready" | "loading" | "done" | "error">("ready");
  const [message, setMessage] = useState("Confirm that you want to stop receiving KFI marketing emails.");

  useEffect(() => {
    const value = new URLSearchParams(window.location.search).get("token") ?? "";
    setToken(value);
    if (!value) {
      setStatus("error");
      setMessage("This unsubscribe link is incomplete. You can manage communication preferences from your KFI account.");
    }
  }, []);

  async function unsubscribe() {
    const api = process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\/$/, "");
    if (!api || !token) {
      setStatus("error");
      setMessage("The unsubscribe service is unavailable. Please try again later.");
      return;
    }
    setStatus("loading");
    try {
      const response = await fetch(api + "/v1/marketing/unsubscribe", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token }),
      });
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(body.detail ?? "This unsubscribe link is invalid or has already been used.");
      setStatus("done");
      setMessage(body.message ?? "You have been unsubscribed from KFI marketing emails.");
    } catch (error) {
      setStatus("error");
      setMessage(error instanceof Error ? error.message : "Unsubscribe could not be completed.");
    }
  }

  return (
    <main className="section pageSection">
      <section className="authCard">
        <p className="eyebrow">COMMUNICATION PREFERENCES</p>
        <h1>Email unsubscribe</h1>
        <p>{message}</p>
        {status === "ready" && <button className="checkoutButton" onClick={unsubscribe}>Confirm unsubscribe</button>}
        {status === "loading" && <p>Updating your preferences…</p>}
        {status === "done" && <p><a href="/account">Return to your KFI account</a></p>}
        {status === "error" && <p><a href="/account">Open communication preferences</a></p>}
      </section>
    </main>
  );
}
