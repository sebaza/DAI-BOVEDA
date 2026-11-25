import type { Config } from "tailwindcss";

export default {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      // Radius family 4 / 6 / 8 px.
      borderRadius: {
        sm: "4px", DEFAULT: "4px", md: "6px", lg: "6px",
        xl: "8px", "2xl": "8px", "3xl": "8px", full: "9999px",
      },
      fontFamily: {
        sans: ["Public Sans", "system-ui", "sans-serif"],
      },
      // Floor 13 px; body is 15 px.
      fontSize: {
        xs: ["13px", "18px"],
        sm: ["15px", "22px"],
      },
      colors: {
        // Sober palette: 900 = surface, 950 = ground, 700 = line, 400 = muted, 100 = ink.
        slate: {
          50: "#F5F6F7",
          100: "#E6E8EB",
          200: "#D0D4D9",
          300: "#B9BEC5",
          400: "#A3A9B1",
          500: "#8E949D",
          600: "#6B727B",
          700: "#343A42",
          800: "#2A2F36",
          900: "#20242A",
          950: "#1A1D21",
        },
        ucn: {
          azul: "var(--ucn-azul)",
          "azul-claro": "var(--ucn-azul-claro)",
          tierra: "var(--ucn-tierra)",
          "tierra-clara": "var(--ucn-tierra-clara)",
        },
        dato: {
          favorable: "var(--dato-favorable)",
          neutro: "var(--dato-neutro)",
          adverso: "var(--dato-adverso)",
        },
      },
    },
  },
  plugins: [],
} satisfies Config;
