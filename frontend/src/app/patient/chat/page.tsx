import { NavigatorChat } from "@/components/navigator/NavigatorChat";
import { NavigatorHero } from "@/components/navigator/NavigatorHero";

/** Navigator khi đã đăng nhập: phiên gắn tài khoản (Bearer), CTA dẫn thẳng tới đặt lịch. */
export default function PatientChatPage() {
  return (
    <NavigatorChat
      mode="patient"
      intro={<NavigatorHero title="Trợ lý tầm soát" description="Gợi ý dựa trên hồ sơ của bạn." />}
    />
  );
}
