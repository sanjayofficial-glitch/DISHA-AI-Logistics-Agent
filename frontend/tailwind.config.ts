/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        // Brand accent (road amber). `signal-*` is the canonical name;
        // `disha-*` stays as a compatibility alias until Phase 1 migration.
        signal: {
          300: "#FDBA74",
          400: "#FB923C",
          500: "#F97316",
          600: "#EA580C",
          700: "#C2410C",
        },
        disha: {
          50: "#fff8ed",
          100: "#ffefd4",
          300: "#FDBA74",
          400: "#FB923C",
          500: "#F97316",
          600: "#EA580C",
          700: "#C2410C",
        },
        // Surfaces: deep blue-black "asphalt" neutrals. `ink-*` is the alias
        // used across the current codebase; both names resolve to the same hexes.
        ink: {
          950: "#0A0F18",
          900: "#0F1622",
          850: "#141C2B",
          800: "#1B2437",
          700: "#26314A",
        },
        asphalt: {
          950: "#0A0F18",
          900: "#0F1622",
          850: "#141C2B",
          800: "#1B2437",
          700: "#26314A",
        },
        // Text: porcelain scale; hierarchy via opacity, never hue.
        porcelain: {
          100: "#EEF2F8",
          200: "#D7DEE9",
          300: "#B8C2D4",
          400: "#8B97AD",
          500: "#66728A",
        },
        // Semantic states.
        ok: {
          300: "#6EE7B7",
          400: "#34D399",
          500: "#10B981",
          600: "#059669",
        },
        warn: {
          300: "#FCD34D",
          400: "#FBBF24",
          500: "#F59E0B",
          600: "#D97706",
        },
        danger: {
          300: "#FCA5A5",
          400: "#F87171",
          500: "#EF4444",
          600: "#DC2626",
        },
        info: {
          300: "#7DD3FC",
          400: "#38BDF8",
          500: "#0EA5E9",
          600: "#0284C7",
        },
      },
      fontFamily: {
        display: ['"Space Grotesk"', "system-ui", "sans-serif"],
        body: ["Inter", "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono"', "ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
      boxShadow: {
        "glow-amber": "0 0 24px rgba(249, 115, 22, 0.14), 0 0 8px rgba(249, 115, 22, 0.06)",
        "glow-emerald": "0 0 24px rgba(16, 185, 129, 0.12), 0 0 8px rgba(16, 185, 129, 0.05)",
        card: "0 1px 2px rgba(0, 0, 0, 0.4), 0 8px 24px rgba(0, 0, 0, 0.25)",
        pop: "0 1px 2px rgba(0, 0, 0, 0.4), 0 12px 36px rgba(0, 0, 0, 0.35)",
      },
      animation: {
        "pulse-slow": "pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite",
        wave: "wave 1.4s ease-in-out infinite",
        shimmer: "shimmer 1.6s linear infinite",
        dash: "dash 1.2s ease-in-out infinite",
        "fade-up": "fade-up 420ms cubic-bezier(0.16, 1, 0.3, 1) both",
      },
      keyframes: {
        wave: {
          "0%, 100%": { transform: "scaleY(0.4)" },
          "50%": { transform: "scaleY(1)" },
        },
        shimmer: {
          "0%": { backgroundPosition: "-200% 0" },
          "100%": { backgroundPosition: "200% 0" },
        },
        dash: {
          to: { strokeDashoffset: "-16" },
        },
        "fade-up": {
          from: { opacity: "0", transform: "translateY(8px)" },
          to: { opacity: "1", transform: "translateY(0)" },
        },
      },
    },
  },
  plugins: [],
};
