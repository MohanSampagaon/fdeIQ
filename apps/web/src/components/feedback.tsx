import type { ReactNode } from "react";

export function Toast({ children, status = "status" }: { children: ReactNode; status?: "status" | "alert" }) {
  return <div role={status} className="toast">{children}</div>;
}

export function EmptyState({ title, children }: { title: string; children: ReactNode }) {
  return <section className="card empty-state"><h2>{title}</h2><p>{children}</p></section>;
}

export function Skeleton({ label = "Loading" }: { label?: string }) {
  return <div className="skeleton" role="status" aria-label={label} />;
}
