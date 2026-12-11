import type { Config } from "tailwindcss";
import tailwindcssAnimate from "tailwindcss-animate";

const config: Config = {
  darkMode: ["class"],
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    container: {
      center: true,
      padding: "1rem",
      screens: {
        "2xl": "1200px",
      },
    },
    extend: {
      colors: {
        background: "var(--color-bg)",
        foreground: "var(--color-text)",
        surface: {
          DEFAULT: "var(--color-surface)",
          elevated: "var(--color-surface-elevated)",
          muted: "var(--color-surface-muted)",
        },
        border: "var(--color-border)",
        input: "var(--color-border-strong)",
        ring: "var(--color-focus-ring)",
        primary: {
          DEFAULT: "var(--color-primary)",
          foreground: "var(--color-primary-foreground)",
          hover: "var(--color-primary-hover)",
          soft: "var(--color-primary-soft)",
        },
        secondary: {
          DEFAULT: "var(--color-surface-muted)",
          foreground: "var(--color-text)",
        },
        muted: {
          DEFAULT: "var(--color-surface-muted)",
          foreground: "var(--color-text-muted)",
        },
        accent: {
          DEFAULT: "var(--color-surface-muted)",
          foreground: "var(--color-text)",
        },
        evidence: {
          DEFAULT: "var(--color-evidence)",
          foreground: "var(--color-evidence-foreground)",
          bg: "var(--color-evidence-bg)",
          border: "var(--color-evidence-border)",
        },
        success: {
          DEFAULT: "var(--color-success)",
          bg: "var(--color-success-bg)",
          border: "var(--color-success-border)",
        },
        warning: {
          DEFAULT: "var(--color-warning)",
          bg: "var(--color-warning-bg)",
          border: "var(--color-warning-border)",
        },
        destructive: {
          DEFAULT: "var(--color-danger)",
          foreground: "var(--color-danger-foreground)",
          bg: "var(--color-danger-bg)",
          border: "var(--color-danger-border)",
        },
      },
      fontFamily: {
        sans: ["var(--font-sans)"],
        mono: ["var(--font-mono)"],
        serif: ["var(--font-serif)"],
      },
      borderRadius: {
        card: "var(--radius-card)",
        control: "var(--radius-control)",
        lg: "var(--radius-card)",
        md: "var(--radius-control)",
        sm: "6px",
      },
      boxShadow: {
        card: "var(--shadow-card)",
        elevated: "var(--shadow-elevated)",
      },
      maxWidth: {
        reading: "70ch",
        content: "1200px",
      },
      transitionDuration: {
        ui: "175ms",
      },
    },
  },
  plugins: [tailwindcssAnimate],
};

export default config;
