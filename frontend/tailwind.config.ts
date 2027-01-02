import type { Config } from "tailwindcss";
import defaultTheme from "tailwindcss/defaultTheme";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Be Vietnam Pro", ...defaultTheme.fontFamily.sans],
      },
      boxShadow: {
        rest: "0 1px 2px rgb(15 44 49 / 0.04)",
        lift: "0 7px 20px -8px rgb(15 44 49 / 0.18)",
        featured: "0 12px 32px -16px rgb(15 44 49 / 0.2), 0 1px 3px rgb(15 44 49 / 0.05)",
      },
      backgroundImage: {
        hero: "linear-gradient(125deg, #F0F8F5, #E1EFEB)",
      },
      keyframes: {
        rise: { from: { opacity: "0", transform: "translateY(8px)" } },
        "typing-dot": {
          "0%, 60%, 100%": { opacity: "0.35", transform: "translateY(0)" },
          "30%": { opacity: "1", transform: "translateY(-3px)" },
        },
      },
      animation: {
        rise: "rise 280ms ease-out backwards",
        "typing-dot": "typing-dot 1.2s ease-in-out infinite",
      },
      colors: {
        // Nền trang: xanh xám rất nhạt; thẻ và bảng để nền trắng
        surface: "#F5F8F7",
        line: "#DCE5E3",
        ink: "#142B2E",
        "muted-ink": "#4E6366",
        // Màu nhận diện loại ung thư: chỉ cho ô icon và viền trái của thẻ (components/CancerIcon.tsx)
        cancer: {
          breast: { DEFAULT: "#DB2777", soft: "#FCE7F3" },
          cervical: { DEFAULT: "#9333EA", soft: "#F3E8FF" },
          colorectal: { DEFAULT: "#2563EB", soft: "#DBEAFE" },
          liver: { DEFAULT: "#9A3412", soft: "#FFEDD5" },
          lung: { DEFAULT: "#0284C7", soft: "#E0F2FE" },
          prostate: { DEFAULT: "#4F46E5", soft: "#E0E7FF" },
        },
        brand: {
          50: "#EAF5F1",
          100: "#D6EAE3",
          200: "#99F6E4",
          300: "#5EEAD4",
          400: "#2DD4BF",
          500: "#14B8A6",
          600: "#0D9488",
          700: "#116354",
          800: "#0A4F43",
          900: "#113F37",
        },
        doctor: {
          50: "#EFF1F8",
          100: "#E2E7F4",
          500: "#6366F1",
          600: "#444F88",
          700: "#3D477C",
          800: "#313962",
        },
      },
    },
  },
  plugins: [],
};
export default config;
