"use client";

import { useEffect, useRef, useState } from "react";

type Placement = "homepage" | "dashboard" | "fixtures" | "predictions" | "performance" | "coverage" | "premium";
type Campaign = {
  id: string;
  name: string;
  advertiser: string | null;
  format: string;
  creative_url: string | null;
  destination_url: string | null;
  headline: string;
  body: string | null;
};

function safeUrl(value: string | null) {
  if (!value) return null;
  try {
    const parsed = new URL(value);
    return parsed.protocol === "https:" || parsed.protocol === "http:" ? parsed.toString() : null;
  } catch { return null; }
}

export default function AdSlot({ placement }: { placement: Placement }) {
  const [items, setItems] = useState<Campaign[]>([]);
  const slotRef = useRef<HTMLElement | null>(null);
  useEffect(() => {
    let active = true;
    const base = process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\/$/, "");
    if (!base) return;
    fetch(`${base}/v1/ad-campaigns?placement=${encodeURIComponent(placement)}&limit=2`)
      .then(response => response.ok ? response.json() : null)
      .then(body => { if (active && Array.isArray(body?.items)) setItems(body.items); })
      .catch(() => undefined);
    return () => { active = false; };
  }, [placement]);

  useEffect(() => {
    const base = process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\/$/, "");
    if (!base || items.length === 0 || typeof IntersectionObserver === "undefined") return;
    const sent = new Set<string>();
    const observer = new IntersectionObserver(entries => {
      for (const entry of entries) {
        if (!entry.isIntersecting || entry.intersectionRatio < 0.5) continue;
        const element = entry.target as HTMLElement;
        const campaignId = element.dataset.adId;
        if (!campaignId || sent.has(campaignId)) continue;
        sent.add(campaignId);
        observer.unobserve(element);
        void fetch(`${base}/v1/ad-campaigns/${encodeURIComponent(campaignId)}/impression`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ event_key: `impression:${crypto.randomUUID()}` }),
          keepalive: true,
        }).catch(() => undefined);
      }
    }, { threshold: [0.5] });
    slotRef.current?.querySelectorAll<HTMLElement>(".kfiAdCard[data-ad-id]").forEach(element => observer.observe(element));
    return () => observer.disconnect();
  }, [items]);

  return <aside ref={slotRef} className={`kfiAdSlot ${items.length ? "hasCampaigns" : "isAvailable"}`} data-ad-placement={placement} aria-label="Advertising">
    {items.length ? items.map(item => {
      const href = safeUrl(item.destination_url);
      const creative = safeUrl(item.creative_url);
      const format = (item.format || "standard").toLowerCase().replace(/[^a-z0-9_-]/g, "");
      const content = <><div className="kfiAdLabel">Sponsored{item.advertiser ? ` · ${item.advertiser}` : ""}</div>
        {creative && <img src={creative} alt={item.headline} loading="lazy"/>}
        <strong>{item.headline}</strong>{item.body && <p>{item.body}</p>}</>;
      return <article className={`kfiAdCard adFormat-${format}`} key={item.id} data-ad-id={item.id}>
        {href ? <a href={href} target="_blank" rel="noopener noreferrer" onClick={() => {
          const base = process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\/$/, "");
          if (base) void fetch(`${base}/v1/ad-campaigns/${encodeURIComponent(item.id)}/click`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ event_key: `click:${crypto.randomUUID()}` }),
            keepalive: true,
          }).catch(() => undefined);
        }}>{content}</a> : <div className="kfiAdContent">{content}</div>}
      </article>;
    }) : <div className="kfiAdPlaceholder"><span className="kfiAdLabel">ADVERTISEMENT</span><strong>Advertising space available</strong><span>Reach football fans across the KFI platform.</span></div>}
  </aside>;
}
