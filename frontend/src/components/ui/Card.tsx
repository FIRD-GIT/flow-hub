import { ReactNode } from "react";

interface CardProps {
  children: ReactNode;
  className?: string;
}

export function Card({ children, className = "" }: CardProps) {
  return (
    <div className={`bg-flow-surface/80 backdrop-blur-xs border border-flow-border/60 rounded-xl p-[22px] shadow-card ${className}`}>
      {children}
    </div>
  );
}
