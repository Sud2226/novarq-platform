import type { Config } from "tailwindcss";

export default {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: { 950: "#050B1F", 900: "#0A1530", 800: "#0F1F45", 700: "#172A5A", 600: "#22397A" },
        electric: { 50: "#EEF4FF", 100: "#DCE8FF", 200: "#B5CDFF", 400: "#5B8CFF", 500: "#2F6BFF", 600: "#1F55E6", 700: "#1A45BA" },
      },
      fontFamily: { sans: ["Inter", "ui-sans-serif", "system-ui", "Segoe UI", "Roboto", "sans-serif"] },
      boxShadow: { card: "0 1px 2px rgba(10,21,48,0.04), 0 4px 16px rgba(10,21,48,0.06)" },
    },
  },
  plugins: [],
} satisfies Config;
