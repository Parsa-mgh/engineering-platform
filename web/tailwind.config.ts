import type { Config } from "tailwindcss";
const config: Config = {
  content: ["./app/**/*.{js,ts,jsx,tsx}", "./lib/**/*.{js,ts,jsx,tsx}"],
  theme: { extend: {
    colors: { ink: "#17212b", muted: "#667482", canvas: "#f4f7f9", accent: "#087e8b", line: "#dce4e9" },
    boxShadow: { panel: "0 12px 32px rgba(20, 42, 55, 0.07)" }
  } },
  plugins: []
};
export default config;
