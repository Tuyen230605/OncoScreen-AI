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
        rest: "0 1px 2px rgb(15 23 42 / 0.05)",
        lift: "0 8px 20px -6px rgb(14 116 144 / 0.28)",
        featured: "0 10px 28px -8px rgb(14 116 144 / 0.28), 0 2px 6px rgb(15 23 42 / 0.05)",
        header: "0 4px 16px -8px rgb(14 116 144 / 0.25)",
      },
      backgroundImage: {
        // Đầu trang Navigator; chữ trắng đạt AA ở cả hai đầu dải màu
        hero: "linear-gradient(120deg, #0F766E, #0E7490)",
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
        surface: "#F4FAFB",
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
          50: "#F0FDFA",
          100: "#CCFBF1",
          200: "#99F6E4",
          300: "#5EEAD4",
          400: "#2DD4BF",
          500: "#14B8A6",
          600: "#0D9488",
          700: "#0F766E",
          800: "#115E59",
          900: "#134E4A",
        },
        doctor: {
          50: "#EEF2FF",
          100: "#E0E7FF",
          500: "#6366F1",
          600: "#4F46E5",
          700: "#4338CA",
          800: "#3730A3",
        },
      },
    },
  },
  plugins: [],
};
export default config;
