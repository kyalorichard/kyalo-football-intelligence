import Link from "next/link";
import WorkspaceNav from "@/components/WorkspaceNav";

export default function NotFound() {
  return <main className="section pageSection">
    <WorkspaceNav />
    <section className="empty" role="status">
      <div className="eyebrow">KFI NAVIGATION</div>
      <h2>Page not found</h2>
      <p>The page may have moved, the link may be outdated, or the requested feature may not be available in this version of KFI.</p>
      <div className="actions">
        <Link className="primary" href="/dashboard">Open workspace</Link>
        <Link className="secondary" href="/fixtures">Browse fixtures</Link>
        <Link className="secondary" href="/">Return home</Link>
      </div>
    </section>
  </main>;
}
