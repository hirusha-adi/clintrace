import type { ReactNode } from "react";

type BadgeVariant = "default" | "tier" | "jurisdiction" | "hazard" | "muted";

interface BadgeProps {
  children: ReactNode;
  variant?: BadgeVariant;
  title?: string;
}

const variantClass: Record<BadgeVariant, string> = {
  default: "badge",
  tier: "badge badge-tier",
  jurisdiction: "badge badge-jurisdiction",
  hazard: "badge badge-hazard",
  muted: "badge border-border-muted text-ink/60",
};

export function Badge({ children, variant = "default", title }: BadgeProps) {
  return (
    <span className={variantClass[variant]} title={title}>
      {children}
    </span>
  );
}
