import { cn } from "../../lib/utils";

export interface SkeletonProps extends React.HTMLAttributes<HTMLDivElement> {}

/** Animated shimmer placeholder for loading states. */
export function Skeleton({ className, ...props }: SkeletonProps) {
  return (
    <div
      className={cn("animate-pulse rounded-xl bg-ink-800/70", className)}
      aria-hidden
      {...props}
    />
  );
}
