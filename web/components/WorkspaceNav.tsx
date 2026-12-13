"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const links = [
  { href: "/fixtures", label: "Fixtures" },
  { href: "/predictions", label: "Predictions" },
  { href: "/premium/predictions", label: "Advanced" },
  { href: "/performance", label: "Performance" },
  { href: "/coverage", label: "Coverage" },
  { href: "/dashboard", label: "Workspace" },
  { href: "/account", label: "Account" },
];

export default function WorkspaceNav() {
  const pathname = usePathname();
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
        <Link className="kfiNavLogin" href="/login">Sign in</Link>
        <Link className="kfiNavCta" href="/subscribe">Go premium</Link>
      </div>
    </nav>
  );
}
