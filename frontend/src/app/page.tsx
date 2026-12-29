import { PublicHeader } from "@/components/PublicHeader";
import { SiteFooter } from "@/components/Brand";
import { NavigatorHero } from "@/components/navigator/NavigatorHero";
import { NavigatorChat } from "@/components/navigator/NavigatorChat";
import { Disclosure } from "@/components/Disclosure";

const JOURNEY = [
  { title: "Tìm hiểu", text: "Trò chuyện với trợ lý để biết nên tầm soát gì, khi nào." },
  { title: "Đặt lịch", text: "Đăng ký hoặc đăng nhập rồi chọn ngày. Cuộc trò chuyện chỉ được gắn vào hồ sơ khi bạn chủ động tạo tài khoản." },
  { title: "Khám với bác sĩ hỗ trợ", text: "Bác sĩ xem hồ sơ, gửi kết luận và kế hoạch phù hợp với riêng bạn." },
  { title: "Theo dõi", text: "Nhận lịch tái khám và nhắc tầm soát định kỳ." },
];

/** Trang công khai: lối vào chính là Navigator (không cần đăng nhập). */
export default function HomePage() {
  return (
    <div className="flex min-h-screen flex-col bg-surface">
      <PublicHeader />
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 pt-4 sm:px-6 sm:pt-8">
        <NavigatorChat
          mode="public"
          intro={<NavigatorHero title="Bạn nên tầm soát ung thư gì?" description="Có triệu chứng bất thường? Hãy kể ngay." />}
          outro={<Journey />}
        />
      </main>
      <SiteFooter />
    </div>
  );
}

function Journey() {
  return (
    <Disclosure title="Các bước tiếp theo tại bệnh viện">
      <ol className="space-y-4">
        {JOURNEY.map((step, i) => (
          <li key={step.title} className="flex gap-3 text-sm leading-relaxed">
            <span
              className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-teal-50 font-semibold text-teal-800"
              aria-hidden="true"
            >
              {i + 1}
            </span>
            <div>
              <p className="font-semibold text-slate-900">{step.title}</p>
              <p className="text-slate-600">{step.text}</p>
            </div>
          </li>
        ))}
      </ol>
    </Disclosure>
  );
}
