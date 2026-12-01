/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      fontFamily: { sans: ["Inter", "ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "Roboto", "sans-serif"], mono: ["ui-monospace", "SFMono-Regular", "Menlo", "Consolas", "monospace"] },
      colors: { brand: { 50: "#eaf4ff", 100: "#d9ebff", 200: "#b7d9ff", 300: "#8cc3ff", 400: "#56a7f5", 500: "#167dd5", 600: "#0668be", 700: "#075aaa", 800: "#084782", 900: "#103962" } },
    },
  },
  plugins: [],
};
