/**
 * DISHA design tokens — LoadSaathi Master Brand Guidelines V1.0.
 * This file is the ONLY place raw brand values may appear.
 * Screens must use these classes, never hex codes.
 */
/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        // ---- Official palette -------------------------------------------------
        brand: {
          orange: "#F15A24", // primary action
          blue: "#2E6FB5", // intelligence / information
          navy: "#0D2340", // ink
          slate: "#64748B", // secondary
          light: "#E2E8F0", // borders
          soft: "#F1F5F9", // secondary surface
          warm: "#FFF7E6", // canvas
        },
        // ---- Derived tints (tints of the official colours only) ---------------
        or: {
          50: "#FEF2ED",
          100: "#FDE0D3",
          200: "#FBC4AE",
          300: "#F9A882",
          400: "#F5804F",
          500: "#F15A24",
          600: "#D94A18",
          700: "#B03B12",
        },
        bl: {
          50: "#EEF4FB",
          100: "#D6E5F5",
          200: "#AECBEA",
          500: "#2E6FB5",
          600: "#265C97",
          700: "#1D4876",
        },
        nv: {
          50: "#F4F6F9",
          100: "#E6EBF2",
          200: "#C5D0DF",
          300: "#93A5BD",
          500: "#3C5474",
          700: "#1D3557",
          800: "#142B49",
          900: "#0A1B33",
          950: "#0D2340",
        },
        // ---- Semantic ---------------------------------------------------------
        ink: {
          DEFAULT: "#0D2340",
          2: "#334155",
          3: "#64748B",
          4: "#94A3B8",
        },
        surface: {
          DEFAULT: "#FFFFFF",
          warm: "#FFFDF8",
          inset: "#F8FAFC",
        },
        line: {
          DEFAULT: "#E2E8F0",
          strong: "#CBD5E1",
        },
        state: {
          success: "#1F8A5F",
          "success-soft": "#E8F5EF",
          warning: "#B7791F",
          "warning-soft": "#FDF4E3",
          danger: "#C0392B",
          "danger-soft": "#FBEBE9",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "Segoe UI", "sans-serif"],
        display: ["Manrope", "Inter", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      fontSize: {
        display: ["2.25rem", { lineHeight: "2.5rem", letterSpacing: "-0.02em" }],
        h1: ["1.75rem", { lineHeight: "2.125rem", letterSpacing: "-0.02em" }],
        h2: ["1.375rem", { lineHeight: "1.75rem", letterSpacing: "-0.01em" }],
        h3: ["1.0625rem", { lineHeight: "1.5rem" }],
        body: ["0.9375rem", { lineHeight: "1.4375rem" }],
        "body-sm": ["0.875rem", { lineHeight: "1.3125rem" }],
        label: ["0.8125rem", { lineHeight: "1.125rem" }],
        caption: ["0.75rem", { lineHeight: "1rem" }],
        overline: ["0.6875rem", { lineHeight: "0.875rem", letterSpacing: "0.08em" }],
        metric: ["1.875rem", { lineHeight: "2rem", letterSpacing: "-0.02em" }],
      },
      borderRadius: {
        sm: "0.5rem",
        md: "0.75rem",
        lg: "1rem",
        xl: "1.25rem",
        "2xl": "1.5rem",
      },
      boxShadow: {
        e0: "0 1px 2px rgba(13,35,64,0.04)",
        e1: "0 1px 3px rgba(13,35,64,0.06), 0 1px 2px rgba(13,35,64,0.04)",
        e2: "0 4px 16px rgba(13,35,64,0.08)",
        e3: "0 12px 32px rgba(13,35,64,0.14)",
        focus: "0 0 0 2px #FFFFFF, 0 0 0 4px #2E6FB5",
      },
      spacing: {
        18: "4.5rem",
        22: "5.5rem",
        30: "7.5rem",
      },
      maxWidth: {
        content: "90rem", // 1440
        reading: "68ch",
      },
      keyframes: {
        "fade-up": {
          "0%": { opacity: "0", transform: "translateY(6px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        "fade-in": {
          "0%": { opacity: "0" },
          "100%": { opacity: "1" },
        },
        "scale-in": {
          "0%": { opacity: "0", transform: "scale(0.97)" },
          "100%": { opacity: "1", transform: "scale(1)" },
        },
        "slide-up": {
          "0%": { transform: "translateY(100%)" },
          "100%": { transform: "translateY(0)" },
        },
        "slide-in-right": {
          "0%": { transform: "translateX(100%)" },
          "100%": { transform: "translateX(0)" },
        },
        "live-pulse": {
          "0%, 100%": { opacity: "1", transform: "scale(1)" },
          "50%": { opacity: "0.45", transform: "scale(0.88)" },
        },
        shimmer: {
          "100%": { transform: "translateX(100%)" },
        },
        bob: {
          "0%, 100%": { transform: "translateY(0)" },
          "50%": { transform: "translateY(-3px)" },
        },
        dash: {
          "0%": { strokeDashoffset: "24" },
          "100%": { strokeDashoffset: "0" },
        },
      },
      animation: {
        "fade-up": "fade-up 200ms cubic-bezier(0.4,0,0.2,1) both",
        "fade-in": "fade-in 160ms cubic-bezier(0.4,0,0.2,1) both",
        "scale-in": "scale-in 160ms cubic-bezier(0.4,0,0.2,1) both",
        "slide-up": "slide-up 240ms cubic-bezier(0.4,0,0.2,1) both",
        "slide-in-right": "slide-in-right 240ms cubic-bezier(0.4,0,0.2,1) both",
        "live-pulse": "live-pulse 1.8s ease-in-out infinite",
        shimmer: "shimmer 1.4s ease-in-out infinite",
        bob: "bob 2.6s ease-in-out infinite",
        dash: "dash 700ms ease-out both",
      },
    },
  },
  plugins: [],
};
