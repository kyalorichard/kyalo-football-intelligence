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

export default function WorkspaceNav() {
  const pathname = usePathname();
  const router = useRouter();
  const [signedIn, setSignedIn] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [authError, setAuthError] = useState("");

  useEffect(() => {
    let active = true;
    let client: ReturnType<typeof supabaseBrowser> | null = null;
    try {
      client = supabaseBrowser();
      client.auth.getSession().then(({ data }) => {
        if (active) setSignedIn(Boolean(data.session));
      }).catch(() => {
        if (active) setSignedIn(false);
      });
      const { data: listener } = client.auth.onAuthStateChange((_event, session) => {
        if (active) setSignedIn(Boolean(session));
      });
      return () => {
        active = false;
        listener.subscription.unsubscribe();
      };
    } catch {
      setSignedIn(false);
    }
    return () => { active = false; };
  }, []);

  async function signOut() {
    if (signingOut) return;
    setSigningOut(true);
    setAuthError("");
    try {
      const { error } = await supabaseBrowser().auth.signOut();
      if (error) throw error;
      setSignedIn(false);
      router.push("/");
      router.refresh();
    } catch (error) {
      setAuthError(error instanceof Error ? error.message : "Could not sign out. Please try again.");
    } finally {
      setSigningOut(false);
    }
  }

  return (
    <nav className="kfiNav" aria-label="Main navigation">
      <Link className="brand" href="/">KFI<span>●</span></Link>
      <div className="kfiNavLinks">
        {links.map((link) => {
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
