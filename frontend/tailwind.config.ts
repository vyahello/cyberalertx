import type { Config } from "tailwindcss";

/**
 * CyberAlertX design tokens — Product UI v2, "intelligence desk".
 *
 * Full rationale: docs/design/DESIGN_SYSTEM.md. Short version:
 *
 *   ground  — graphite page and its tone steps. Panels are a tone step up
 *             with a 1px hairline (`line`), so they read on any screen.
 *   ink     — text. Running text is `ink`; `muted` for standfirsts and
 *             summaries; `faint` is the floor for metadata (≥ 4.5:1 on
 *             every ground step).
 *   signal  — the brand cyan: primary actions, links, focus, the brand ping.
 *   sev     — severity. Always the word plus a 1–4 segment mark, never
 *             colour alone; `*-tint` fills sit behind severity badges.
 *   topic   — one quiet hue per topic family, paired with its icon and name.
 *
 * Type: Literata for editorial headlines (`font-serif`), Inter for every
 * other word (`font-sans`), Space Grotesk for the logotype only.
 *
 * Every value here has a CSS custom property twin in app/globals.css for
 * contexts Tailwind doesn't reach (SVG, inline styles, third-party widgets).
 */
const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  // `hover:` only where a real pointer can hover. On touch screens a tapped
  // control otherwise keeps its hover colour.
  future: { hoverOnlyWhenSupported: true },
  theme: {
    extend: {
      colors: {
        ground: {
          DEFAULT: "#0B0E13",
          raised: "#12161D",
          high: "#1A2029",
          sunk: "#07090C",
        },
        ink: {
          DEFAULT: "#ECEEF1",
          muted: "#A9B1BD",
          faint: "#8C95A3",
        },
        signal: {
          DEFAULT: "#06B6D4",
          hover: "#22D3EE",
          // Text on the cyan fill.
          ink: "#071318",
          deep: "#0B3A44",
          // Cyan as a quiet fill behind cyan text (chips, the active nav item).
          tint: "rgba(6, 182, 212, 0.12)",
        },
        sev: {
          critical: "#FF5C6C",
          high: "#FF9F43",
          medium: "#EDE58A",
          low: "#8C95A3",
          "critical-tint": "rgba(255, 92, 108, 0.12)",
          "high-tint": "rgba(255, 159, 67, 0.12)",
          "medium-tint": "rgba(237, 229, 138, 0.10)",
          "low-tint": "rgba(140, 149, 163, 0.12)",
        },
        topic: {
          vulnerabilities: "#7DD3FC",
          malware: "#C4B5FD",
          breaches: "#6EE7B7",
          phishing: "#F0ABFC",
        },
        line: {
          DEFAULT: "#232A34",
          strong: "#323B48",
        },
      },
      fontFamily: {
        // Literata (variable, optical size): editorial headlines only.
        serif: ["var(--font-serif)", "Georgia", "Cambria", "serif"],
        // Inter (variable, optical size): reading text, cards and interface.
        sans: ["var(--font-sans)", "system-ui", "-apple-system", "Segoe UI", "sans-serif"],
        // The logotype only ("cyberalertx" in the header and footer lockup).
        logo: ["var(--font-logo)", "var(--font-sans)", "sans-serif"],
        // CVE identifiers, code, commands, hashes and indicators.
        mono: ["var(--font-mono)", "ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
      fontSize: {
        // Nothing meant to be read goes below `micro` (12px, labels only)
        // and running text never below `small` (14px).
        micro: ["0.75rem", { lineHeight: "1rem", letterSpacing: "0.06em" }],
        small: ["0.875rem", { lineHeight: "1.35rem" }],
        body: ["clamp(1rem, 0.96rem + 0.15vw, 1.0625rem)", { lineHeight: "1.6" }],
        read: ["clamp(1.0625rem, 1rem + 0.25vw, 1.1875rem)", { lineHeight: "1.7" }],
        lead: ["clamp(1.125rem, 1.02rem + 0.4vw, 1.3125rem)", { lineHeight: "1.5" }],
        card: ["clamp(1.0625rem, 1rem + 0.3vw, 1.25rem)", { lineHeight: "1.3", letterSpacing: "-0.012em" }],
        title: ["clamp(1.375rem, 1.1rem + 1vw, 1.875rem)", { lineHeight: "1.2", letterSpacing: "-0.015em" }],
        head: ["clamp(2rem, 1.35rem + 2.5vw, 3.25rem)", { lineHeight: "1.1", letterSpacing: "-0.018em" }],
        display: ["clamp(2.25rem, 1.5rem + 3vw, 4rem)", { lineHeight: "1.06", letterSpacing: "-0.022em" }],
      },
      spacing: {
        // Section rhythm: one value for the gap between page sections.
        section: "clamp(3.5rem, 2.4rem + 4vw, 6.5rem)",
        gutter: "var(--gutter)",
        margin: "var(--margin)",
        header: "var(--header-h)",
      },
      maxWidth: {
        page: "86rem",
        measure: "68ch",
        prose: "42rem",
      },
      borderRadius: {
        none: "0",
        sm: "4px",
        DEFAULT: "6px",
        md: "8px",
        lg: "12px",
        xl: "16px",
        full: "9999px",
      },
      boxShadow: {
        // One elevation, for floating layers only (menu, sheet, sticky bars).
        float: "0 12px 32px -12px rgba(0, 0, 0, 0.6)",
      },
      keyframes: {
        // The clip box extends past the line boxes (negative insets) so
        // descenders and accents are never cut, and the animation does not
        // persist (`backwards`, below): once it ends, nothing is clipped.
        reveal: {
          from: { clipPath: "inset(-0.3em -0.15em 100% -0.15em)", transform: "translateY(0.35em)" },
          to: { clipPath: "inset(-0.3em -0.15em -0.45em -0.15em)", transform: "translateY(0)" },
        },
        rise: {
          from: { opacity: "0", transform: "translateY(14px)" },
          to: { opacity: "1", transform: "translateY(0)" },
        },
        "sheet-in": {
          from: { transform: "translateY(100%)" },
          to: { transform: "translateY(0)" },
        },
        "drop-in": {
          from: { opacity: "0", transform: "translateY(-8px)" },
          to: { opacity: "1", transform: "translateY(0)" },
        },
      },
      animation: {
        reveal: "reveal 0.8s cubic-bezier(0.16, 1, 0.3, 1) backwards",
        rise: "rise 0.6s cubic-bezier(0.16, 1, 0.3, 1) both",
        "sheet-in": "sheet-in 0.32s cubic-bezier(0.16, 1, 0.3, 1) both",
        "drop-in": "drop-in 0.22s cubic-bezier(0.16, 1, 0.3, 1) both",
      },
      transitionTimingFunction: {
        out: "cubic-bezier(0.16, 1, 0.3, 1)",
      },
    },
  },
  plugins: [],
};

export default config;
