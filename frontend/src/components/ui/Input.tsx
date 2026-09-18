import { InputHTMLAttributes } from "react";

interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
}

export function Input({ label, className = "", ...props }: InputProps) {
  return (
    <div className="w-full">
      {label && (
        <label className="block text-flow-muted text-sm mb-1">{label}</label>
      )}
      <input
        className={`w-full bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-lg px-4 py-2 text-flow-text placeholder:text-flow-muted focus:outline-none focus:border-flow-navy-3 focus:ring-1 focus:ring-flow-navy-3/30 transition-colors ${className}`}
        {...props}
      />
    </div>
  );
}
