import * as React from "react";
import { cn } from "../../lib/utils";

export interface GlassCardProps extends React.HTMLAttributes<HTMLDivElement> {
  /** Optional ambient glow tint for elevated/prominent surfaces. */
  glow?: "amber" | "emerald";
}

/** Standard elevated surface container used across portals & Command Center. */
export function GlassCard({ className, glow, children, ...props }: GlassCardProps) {
  return (
    <div
      className={cn(
        "rounded-2xl border border-white/10 bg-ink-900/80 backdrop-blur-md",
        glow === "amber" && "border-disha-600/20 shadow-glow-amber",
        glow === "emerald" && "border-emerald-500/20 shadow-glow-emerald",
        className,
      )}
      {...props}
    >
      {children}
    </div>
  );
}
