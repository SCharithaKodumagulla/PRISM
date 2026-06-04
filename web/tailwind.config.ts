import type { Config } from "tailwindcss";
const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "#0b1120", panel: "#111a2e", line: "#1e2a44",
        accent: "#38bdf8", danger: "#f43f5e", warn: "#fbbf24", ok: "#34d399",
      },
    },
  },
  plugins: [],
};
export default config;
