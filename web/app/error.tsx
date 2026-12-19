"use client";

import { useEffect } from "react";
import Link from "next/link";

export default function GlobalError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    // Keep diagnostic details in the browser console; do not expose internals to visitors.
    console.error("KFI page rendering error", error);
  }, [error]);

  return <main className="section pageSection">
    <section className="empty" role="alert">
      <div className="eyebrow">KFI TEMPORARY ISSUE</div>
      <h2>This page could not be loaded</h2>
      <p>Your account and platform data have not been changed by this display error. Try loading the page again.</p>
      <div className="actions">
        <button className="primary" type="button" onClick={() => reset()}>Try again</button>
        <Link className="secondary" href="/dashboard">Open workspace</Link>
        <Link className="secondary" href="/">Return home</Link>
      </div>
      {error.digest && <p className="fine">Reference: {error.digest}</p>}
    </section>
  </main>;
}
