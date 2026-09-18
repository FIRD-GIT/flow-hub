/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        // Luxury Navy Palette (Global Fabric adapted)
        "flow-bg": "#070b16",
        "flow-surface": "#0f1626",
        "flow-surface-2": "#151f35",
        "flow-surface-3": "#1b2740",
        "flow-border": "#1e2d4a",
        // Navy accent (replacing purple)
        "flow-navy": "#1d4ed8",
        "flow-navy-2": "#2563eb",
        "flow-navy-3": "#3b82f6",
        "flow-navy-4": "#60a5fa",
        "flow-navy-5": "#93c5fd",
        // Status colors
        "flow-blue": "#3b82f6",
        "flow-green": "#22c55e",
        "flow-red": "#ef4444",
        "flow-yellow": "#f59e0b",
        "flow-text": "#f1f5f9",
        "flow-muted": "#64748b",
        "flow-text-dim": "#94a3b8",
      },
      backgroundImage: {
        "gradient-navy": "linear-gradient(135deg, #1e3a8a 0%, #1d4ed8 50%, #3b82f6 100%)",
        "gradient-glow": "radial-gradient(ellipse at top, rgba(59,130,246,0.15) 0%, transparent 60%)",
        "gradient-surface": "linear-gradient(180deg, #0f1626 0%, #0a0f1c 100%)",
        "gradient-border-shell": "linear-gradient(140deg, rgba(59,130,246,0.55), rgba(255,255,255,0.05) 46%, rgba(96,165,250,0.4))",
      },
      boxShadow: {
        "navy-glow": "0 0 40px -10px rgba(59,130,246,0.4)",
        "navy-glow-sm": "0 0 20px -8px rgba(59,130,246,0.3)",
        "card": "0 8px 32px -12px rgba(0,0,0,0.5)",
        "card-hover": "0 12px 40px -12px rgba(0,0,0,0.6), 0 0 30px -10px rgba(59,130,246,0.2)",
        "glass": "rgba(196, 160, 255, 0.03) 0px 0px 0.394781px 0px, rgba(255, 255, 255, 0.6) 0px 1px 0px 0px inset, rgba(0, 0, 0, 0.5) 0px 2px 6px 0px, rgba(167, 139, 250, 0.8) 0px 18px 42px -16px",
      },
      backdropBlur: {
        xs: "8px",
      },
      // Typography
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
      },
      fontSize: {
        "display-lg": ["60px", { lineHeight: "60px", fontWeight: "600", letterSpacing: "-0.025em" }],
        "body-md": ["16px", { lineHeight: "26px", fontWeight: "400" }],
        "label-md": ["12px", { lineHeight: "16px", fontWeight: "600", letterSpacing: "1.68px", textTransform: "uppercase" }],
      },
      // Spacing (4px base)
      spacing: {
        "section": "32px",
        "card": "22px",
        "xs": "1px",
        "gap-sm": "4px",
        "gap-md": "8px",
        "gap-lg": "12px",
        "gap-xl": "16px",
        "gap-2xl": "24px",
        "gap-3xl": "32px",
        "gap-4xl": "64px",
      },
      // Border radius
      borderRadius: {
        "sm": "4px",
        "md": "8px",
        "lg": "10px",
        "xl": "12px",
        "9": "9px",
        "full-9999": "9999px",
      },
      // Animation keyframes
      keyframes: {
        "typing-cursor": {
          "0%, 100%": { opacity: "1" },
          "50%": { opacity: "0" },
        },
        "pulse-glow": {
          "0%, 100%": { opacity: "0.3" },
          "50%": { opacity: "1" },
        },
        "packet-move": {
          "0%": { transform: "translateX(-100%)", opacity: "0" },
          "10%": { opacity: "1" },
          "90%": { opacity: "1" },
          "100%": { transform: "translateX(200%)", opacity: "0" },
        },
        "globe-rotate": {
          "0%": { transform: "rotateY(0deg)" },
          "100%": { transform: "rotateY(360deg)" },
        },
        "fade-in-up": {
          "0%": { opacity: "0", transform: "translateY(20px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        "shimmer": {
          "0%": { backgroundPosition: "-200% 0" },
          "100%": { backgroundPosition: "200% 0" },
        },
      },
      animation: {
        "typing-cursor": "typing-cursor 1s ease-in-out infinite",
        "pulse-glow": "pulse-glow 2s ease-in-out infinite",
        "packet-move": "packet-move 3s ease-in-out infinite",
        "globe-rotate": "globe-rotate 20s linear infinite",
        "fade-in-up": "fade-in-up 0.5s ease-out forwards",
        "shimmer": "shimmer 2s linear infinite",
      },
    },
  },
  plugins: [],
};