"use client";

import { useEffect, useState } from "react";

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

export default function AdSlot({ placement }: { placement: "homepage" | "dashboard" | "fixtures" | "predictions" | "performance" }) {
  const [items, setItems] = useState<Campaign[]>([]);
  useEffect(() => {
    let active = true;
    const base = process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\/$/, "");
    if (!base) return;
    fetch(`${base}/v1/ad-campaigns?placement=${placement}&limit=2`)
      .then(response => response.ok ? response.json() : null)
      .then(body => { if (active && Array.isArray(body?.items)) setItems(body.items); })
      .catch(() => undefined);
    return () => { active = false; };
  }, [placement]);

  if (!items.length) return null;
  return <aside className="kfiAdSlot" aria-label="Sponsored content">
    {items.map(item => {
      const href = safeUrl(item.destination_url);
      const creative = safeUrl(item.creative_url);
      const content = <><div className="kfiAdLabel">Sponsored{item.advertiser ? ` · ${item.advertiser}` : ""}</div>
        {creative && <img src={creative} alt="" loading="lazy"/>}
        <strong>{item.headline}</strong>{item.body && <p>{item.body}</p>}</>;
      return <article className="kfiAdCard" key={item.id}>
        {href ? <a href={href} target="_blank" rel="noopener noreferrer" onClick={() => {
          const base = process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\/$/, "");
          if (base) void fetch(`${base}/v1/ad-campaigns/${item.id}/click`, { method: "POST", keepalive: true }).catch(() => undefined);
        }}>{content}</a> : content}
      </article>;
    })}
  </aside>;
}
