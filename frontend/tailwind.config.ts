import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#0c0e12",
        panel: "#14181f",
        line: "#262d38",
        mute: "#8b95a5",
        paper: "#e7ebf0",
        accent: "#4c8dff",
        pass: "#3cbf7f",
        fail: "#e15d4c",
        warn: "#d4a017",
      },
      fontFamily: {
        sans: ["var(--font-sans)", "ui-sans-serif", "system-ui"],
        mono: ["var(--font-mono)", "ui-monospace", "SFMono-Regular"],
      },
    },
  },
  plugins: [],
};

export default config;
