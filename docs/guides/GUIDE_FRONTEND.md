# Guide: Module 3 — Frontend UI/UX

**Bạn sở hữu:** `frontend/`. **Bạn tiêu thụ:** REST API theo [`API_CONTRACT.md`](../protocols/API_CONTRACT.md), mirror TS ở
`src/types/api.ts` (contract — sửa phải qua PR `contract/*`). **Không cần chờ backend:** `NEXT_PUBLIC_USE_MOCK_API=true` → `src/lib/api.ts`
trả dữ liệu từ `src/mocks/` (engine mô phỏng đủ 4 giai đoạn).

## 0. Chạy lần đầu

```bash
cd frontend
npm ci
npm run dev                       # http://localhost:3000, gọi backend http://localhost:8000/api/v1
npm run typecheck && npm run lint
```

Next.js **không** đọc `.env` ở gốc repo. Mặc định không cần file env nào; muốn đổi thì tạo `frontend/.env.local`:

```env
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api/v1
NEXT_PUBLIC_USE_MOCK_API=true     # chạy không cần backend
```

## 0.1 E2E (Puppeteer) — 4 kịch bản demo

`npm run e2e` tự dựng backend (SQLite tạm + seed + `USE_MOCK_AGENT=true`, cổng 8100) và frontend (build riêng vào `.next-e2e`, cổng 3100),
chạy 4 kịch bản trong `docs/02_BUSINESS_FLOW.md` qua trình duyệt headless rồi dọn dẹp. Kịch bản nằm ở `e2e/scenarios.mjs`; ngoài luồng
nghiệp vụ còn kiểm tra quy tắc hiển thị an toàn: disclaimer (S6), red-flag không có gợi ý/kế hoạch (S3), bệnh nhân không thấy brief /
ghi chú nội bộ (S4), từ chối diễn giải kết quả (S1). Khi fail: screenshot ở `e2e/artifacts/`.

- Python dùng `.venv` ở gốc repo nếu có (ghi đè: `E2E_PYTHON`). `E2E_SKIP_BUILD=1` dùng lại bản build cũ; `E2E_ONLY=1,3` chạy một phần;
  `E2E_HEADFUL=1` mở trình duyệt; `E2E_BASE_URL=http://localhost:3000` chạy trên hệ thống đang bật sẵn (phải seed + MockAgent).
- Đổi text/nhãn UI mà kịch bản dựa vào (vd. "Đăng ký để đặt lịch", "Duyệt và hoàn tất lượt khám", `#plan-next-due-0`) → sửa kèm `e2e/`.
- CI chạy job `e2e` sau `python` và `frontend`.

## 1. Màn hình hiện có

### Công khai
| Route | Nội dung | API |
|---|---|---|
| `/` | Navigator ẩn danh: chat + bảng hỏi nhanh, gợi ý có nguồn, CTA theo `next_action` (`NavigatorChat`, `QuickCheckForm`, `ResultPanel`) | `POST /navigator/consultations`, `…/messages`, `GET /navigator/questionnaire`, `GET /services` |
| `/register` | Đăng ký, gắn phiên tư vấn đang mở (`?consult=<id>`) | `POST /auth/register`, `POST /auth/login` |
| `/login` | Đăng nhập, claim phiên đang mở, chuyển theo role | `POST /auth/login`, `POST /navigator/consultations/{id}/claim` |

### Bệnh nhân (`/patient/*`, `RoleGuard` role `patient`)
| Route | Nội dung | API |
|---|---|---|
| `/patient` | Tổng quan: lịch hẹn, huỷ lịch | `GET /appointments`, `POST /appointments/{id}/cancel` |
| `/patient/chat` | Navigator khi đã đăng nhập (phiên gắn tài khoản) | như `/` |
| `/patient/book` | Đặt lịch, dịch vụ chọn sẵn theo `booking_hint`, lý do điền sẵn | `GET /services`, `POST /appointments` |
| `/patient/profile` | Hồ sơ nền | `GET/PUT /patients/me/profile` |
| `/patient/record` | Hồ sơ xuyên suốt (timeline) | `GET /patients/me/record` |
| `/patient/visits/[id]` | Kết luận + kế hoạch đã duyệt + hỏi đáp về kế hoạch (`PatientQuestionBox`) | `GET /encounters/{id}`, `POST /encounters/{id}/questions` |
| `/patient/reminders` | Nhắc tái tầm soát, "Đã tầm soát" | `GET /reminders`, `POST /reminders/{id}/complete` |
| `/patient/education` | Nội dung giáo dục theo loại ung thư | `GET /education`, `GET /education/{type}` |

### Bác sĩ hỗ trợ (`/doctor/*`, `RoleGuard` role `doctor`)
| Route | Nội dung | API |
|---|---|---|
| `/doctor` | Hàng chờ (khẩn trước), xác nhận, bắt đầu khám, nhắc đến hạn. Không hiện chỉ số vận hành hay nhật ký agent (xem Langfuse hoặc API) | `GET /doctor/appointments`, `…/confirm`, `…/start`, `GET /doctor/reminders/due` |
| `/doctor/encounters/[id]` | Brief Copilot (`BriefPanel`, dữ kiện trỏ về mốc hồ sơ), `CopilotChat`, sửa kế hoạch (`PlanTable`), lịch tái khám, kết luận, **duyệt** | `GET /doctor/encounters/{id}`, `…/brief`, `…/copilot`, `…/finalize` |
| `/doctor/patients`, `/doctor/patients/[id]` | Tìm bệnh nhân, hồ sơ đầy đủ | `GET /doctor/patients?q=`, `GET /doctor/patients/{id}/record` |

## 2. Kiến trúc FE

- `src/lib/api.ts`: client duy nhất — gắn Bearer / `X-Consult-Token`, chuẩn hoá lỗi `{detail}` thành `ApiRequestError` (`lib/errors.ts`);
  JWT bị từ chối (hết hạn) → xoá phiên + sự kiện `onSessionExpired` (`RoleGuard` chuyển về `/login?next=…`); 401 do mã phiên tư vấn sai
  thì không đăng xuất. `USE_MOCK` → `src/mocks/handlers.ts`.
- `src/lib/auth.ts` (token + user), `src/lib/consult.ts` (phiên Navigator `{id, access_token}`) — đều ở `localStorage`, bọc try/catch.
- `src/types/api.ts`: mirror contract, **không tự thêm trường**.
- Thành phần an toàn: `Disclaimer` (bắt buộc trên mọi màn có nội dung y tế), `RedFlagAlert`, `SourceList`.

## 3. UX & an toàn

- Giọng điệu bình tĩnh; không dùng "chẩn đoán", "bạn bị". Dùng "gợi ý tham khảo", "hãy trao đổi với bác sĩ".
- `urgent_care`: không hiện gợi ý tầm soát nào; CTA đặt lịch ưu tiên; nhắc gọi 115 khi triệu chứng nặng.
- Bệnh nhân chỉ thấy kết quả khi encounter `finalized`; trước đó giải thích "bác sĩ sẽ xem xét".
- Responsive tối thiểu 390px và 1280px.

## 4. Đừng làm

- Đừng gọi `fetch` ngoài `api.ts`. Đừng định nghĩa lại type API.
- Đừng tự tính khuyến nghị ở FE — mọi nội dung y tế đến từ API.
- Đừng hiển thị `trace_events` hay nội dung nội bộ (brief, ghi chú) ở cổng bệnh nhân.
