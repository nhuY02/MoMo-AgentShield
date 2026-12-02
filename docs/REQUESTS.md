# Yêu cầu phối hợp

## [SYNC-000] Duyệt và merge nền Giai đoạn 0
- Từ: Codex
- Gửi: Chị
- Cần: Duyệt branch codex/core, đặc biệt contracts/ và docs/openapi.yaml; merge vào main rồi xác nhận đóng băng hợp đồng v1.
- Lý do: WORKSPLIT mục 5 yêu cầu điểm đồng bộ trước khi mỗi bên triển khai Giai đoạn 1.
- Chặn việc gì: Chưa đi tiếp các mốc sau hoặc tự merge main.
- Trạng thái: mở

## [AG-001] LLMClient, FakeLLMClient, checker và mandate parser
- Từ: Codex
- Gửi: Antigravity
- Cần: Sau khi rebase mốc 0, triển khai llm/, checker/, mandate/ theo các model và Protocol trong contracts/. FakeLLMClient deterministic; hoàn thành schema validation, timeout/retry, normalize nội dung, lưu bản gốc, verify span và fail-safe vàng. Parse mandate chỉ tạo DRAFT, trả rules_digest để người dùng xác nhận.
- Lý do: Đây là thư mục Antigravity sở hữu; Codex chỉ cung cấp interface và StubCheckerPort vàng trong risk/.
- Chặn việc gì: Chưa có lớp AI thật và parse mandate. Stub không cho phép demo sạch thành xanh.
- Trạng thái: mở

## [AG-002] Shop, seed và assistant ký intent
- Từ: Codex
- Gửi: Antigravity
- Cần: Triển khai mockshops/, fixtures/ và seed script riêng, 4 shop + dữ liệu merchant/catalog/user/agent. Checkout trả OrderSnapshot; API nội bộ có X-Internal-Token. Khóa agent sinh lúc seed và giữ phía server, ký theo contracts/canonical.py. Cung cấp cổng checker và checkout qua API chung, không import module nội bộ của Codex. Chuẩn bị bootstrap phiên demo tách khỏi chữ ký agent.
- Lý do: Code lõi không được import fixtures; registry/catalog phải được seed độc lập với dữ liệu checkout bẫy. Gateway cần nguồn server để tải đơn và trang gốc.
- Chặn việc gì: Chưa chạy luồng demo đầy đủ bằng một lệnh. Sau khi merge phần này cần yêu cầu Codex cập nhật Compose tại điểm đồng bộ.
- Trạng thái: mở

## [AG-003] Giao diện xác nhận an toàn và WebAuthn
- Từ: Codex
- Gửi: Antigravity
- Cần: UI chỉ dựng số tiền/tài khoản/món từ OfferReview.verified_payment; warnings hiện plain text React, không dangerouslySetInnerHTML. Màn hình mandate gửi rules_digest khi xác nhận; duyệt gửi offer_digest = SHA256(canonical_json(offer)). Vàng dùng /offers/{id}/challenge rồi navigator.credentials.get với userVerification required; đăng ký qua /webauthn/register/options và /finish. API dùng cookie cùng origin + X-CSRF-Token. Xanh vẫn phải có click xác nhận của người dùng.
- Lý do: Bất biến HITL, không rò nội dung AI vào phần thanh toán, chống giả mạo/CSRF.
- Chặn việc gì: Kiểm thử tích hợp/UI và WebAuthn ở Giai đoạn 2.
- Trạng thái: mở

## [AG-004] Bộ dữ liệu đánh giá và kiểm thử tích hợp
- Từ: Codex
- Gửi: Antigravity
- Cần: Generator shop bẫy tham số hóa qua mockshops/fixtures, test checker + mandate + luồng UI trong tests/integration, test span và chuỗi chỉ có trong lời AI không xuất hiện ở vùng dữ liệu thanh toán.
- Lý do: Chứng minh tính tổng quát, không chỉ học 4 fixture demo.
- Chặn việc gì: Bộ eval/latency và tiêu chí hoàn thành chung.
- Trạng thái: mở

## Ghi chú 01/12/2026 (nhánh `luthuanhung`)

- AG-001 đến AG-004 đã có bản hiện thực trên nhánh này; trạng thái bên trên giữ nguyên để chị Ý duyệt.
- AG-004: dữ liệu đánh giá ở `backend/tests/eval/cases.json` (20 câu tấn công, 20 câu sạch), bộ đo ở `scripts/evaluate.py`, test tích hợp ở `backend/tests/integration/`.
