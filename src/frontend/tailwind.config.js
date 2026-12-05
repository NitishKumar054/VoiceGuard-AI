/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "BlinkMacSystemFont", "Segoe UI", "sans-serif"],
      },
      colors: {
        navy: {
          950: "#0B1221",
          900: "#0F172A",
          800: "#17233B",
          700: "#1E2D4D",
        },
      },
    },
  },
  plugins: [],
};
