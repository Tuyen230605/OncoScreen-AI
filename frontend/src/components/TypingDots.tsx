/** Ba chấm chờ trả lời. Dùng cho mọi khung hỏi đáp (Navigator, hỏi về kế hoạch, Copilot). */
export function TypingDots({ label, tone = "patient" }: { label: string; tone?: "patient" | "doctor" }) {
  return (
    <span role="img" aria-label={label} className="flex animate-rise items-center gap-1.5 py-3">
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          className={`h-2 w-2 animate-typing-dot rounded-full ${tone === "doctor" ? "bg-doctor-600" : "bg-brand-700"}`}
          style={{ animationDelay: `${i * 160}ms` }}
        />
      ))}
    </span>
  );
}
