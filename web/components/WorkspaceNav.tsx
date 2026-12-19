"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { supabaseBrowser } from "@/lib/supabase";

const links = [
  { href: "/fixtures", label: "Fixtures" },
  { href: "/predictions", label: "Predictions" },
  { href: "/premium/predictions", label: "Advanced" },
  { href: "/performance", label: "Performance" },
  { href: "/coverage", label: "Coverage" },
  { href: "/dashboard", label: "Workspace" },
  { href: "/account", label: "Account" },
  { href: "/account/preferences", label: "My alerts" },
];

const adminRoles = new Set(["super_admin", "operations_admin", "finance_admin", "content_admin", "support_admin"]);

export default function WorkspaceNav() {
  const pathname = usePathname();
  const router = useRouter();
  const [signedIn, setSignedIn] = useState(false);
  const [isAdministrator, setIsAdministrator] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [authError, setAuthError] = useState("");

  useEffect(() => {
    let active = true;
    const client = supabaseBrowser();

    async function syncSession(session: Awaited<ReturnType<typeof client.auth.getSession>>["data"]["session"]) {
      if (!active) return;
      setSignedIn(Boolean(session));
      setIsAdministrator(false);
      if (!session?.access_token) return;
      const base = process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\/$/, "");
      if (!base) return;
      try {
        const response = await fetch(`${base}/v1/admin/summary`, {
          headers: { Authorization: `Bearer ${session.access_token}` },
          cache: "no-store",
        });
        if (!response.ok) return;
        const summary = await response.json();
        if (active) setIsAdministrator(adminRoles.has(String(summary.role ?? "")));
      } catch {
        // Navigation must remain usable when the optional admin role lookup is unavailable.
      }
    }

    client.auth.getSession().then(({ data }) => syncSession(data.session)).catch(() => {
      if (active) { setSignedIn(false); setIsAdministrator(false); }
    });
    const { data: listener } = client.auth.onAuthStateChange((_event, session) => {
      void syncSession(session);
    });
    return () => {
      active = false;
      listener.subscription.unsubscribe();
    };
  }, []);

  async function signOut() {
    if (signingOut) return;
    setSigningOut(true);
    setAuthError("");
    try {
      const { error } = await supabaseBrowser().auth.signOut();
      if (error) throw error;
      setSignedIn(false);
      setIsAdministrator(false);
      router.push("/");
      router.refresh();
    } catch (error) {
      setAuthError(error instanceof Error ? error.message : "Could not sign out. Please try again.");
    } finally {
      setSigningOut(false);
    }
  }

  const visibleLinks = isAdministrator ? [...links, { href: "/admin", label: "Admin" }] : links;

  return (
    <nav className="kfiNav" aria-label="Main navigation">
      <Link className="brand" href="/" aria-label="Kyalo Football Intelligence home">KFI<span>●</span></Link>
      <div className="kfiNavLinks">
        {visibleLinks.map((link) => {
          const active = pathname === link.href || (link.href !== "/" && pathname.startsWith(link.href + "/"));
          return <Link href={link.href} key={link.href} aria-current={active ? "page" : undefined} className={active ? "active" : undefined}>{link.label}</Link>;
        })}
      </div>
      <div className="kfiNavActions">
        {authError && <span role="alert" className="kfiNavAuthError">{authError}</span>}
        {signedIn ? (
          <button type="button" className="kfiNavLogin" onClick={() => void signOut()} disabled={signingOut}>
            {signingOut ? "Signing out…" : "Sign out"}
          </button>
        ) : (
          <Link className="kfiNavLogin" href="/login">Sign in</Link>
        )}
        <Link className="kfiNavCta" href={signedIn ? "/account" : "/subscribe"}>{signedIn ? "My account" : "Go premium"}</Link>
      </div>
    </nav>
  );
}
