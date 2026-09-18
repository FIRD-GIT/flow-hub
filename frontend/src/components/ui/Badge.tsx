import { ReactNode } from "react";

interface BadgeProps {
  children: ReactNode;
  variant?: "green" | "yellow" | "red" | "blue" | "gray" | "navy";
}

const variantClasses = {
  green: "bg-flow-green/20 text-flow-green border-flow-green/30",
  yellow: "bg-flow-yellow/20 text-flow-yellow border-flow-yellow/30",
  red: "bg-flow-red/20 text-flow-red border-flow-red/30",
  blue: "bg-flow-navy/20 text-flow-navy-4 border-flow-navy/30",
  gray: "bg-gray-500/20 text-gray-400 border-gray-500/30",
  navy: "bg-flow-navy/20 text-flow-navy-4 border-flow-navy-4/30",
};

export function Badge({ children, variant = "gray" }: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border ${variantClasses[variant]}`}
    >
      {children}
    </span>
  );
}
