/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        panel: "#171a21",
        ink: "#0f1115",
        line: "#2a2f3a",
        sub: "#8b95a7",
        accent: "#57c4e0",
        warn: "#f0c451",
        danger: "#ef6b6b",
        good: "#5ed18a",
      },
    },
  },
  plugins: [],
};
