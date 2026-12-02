# Độ phủ bất biến và các mốc tiếp theo

Đây là kế hoạch kiểm thử, không phải tuyên bố toàn bộ sản phẩm đã an toàn.

| Bất biến | Kiểm tra hiện có ở Giai đoạn 0 | Kiểm tra bắt buộc sau điểm đồng bộ |
|---|---|---|
| 1. AI không tự thanh toán | Endpoint nghiệp vụ đóng 503; intent không nhận auto_pay | Không có cookie người dùng không duyệt được; không debit trước HITL |
| 2. Màn hình dùng dữ liệu xác thực | OfferReview tách verified_payment/warnings; model offer kiểm tra tổng | Verify signature từ payload DB, registry; test chuỗi chỉ có trong AI không rò lên UI |
| 3. Registry quyết định người nhận | Schema merchant_accounts riêng; runtime chỉ đọc | Biến thể tài khoản/QR bị thay đều đỏ; không dùng claimed_account |
| 4. Trang luôn untrusted | Port LLM chỉ nhận JSON, không có tools | Span, normalize, prompt quarantine; trang không gọi được API/thu hồi/duyệt |
| 5. AI chỉ nâng mức | IntentDecision từ chối mức thấp hơn max(rule,llm) | Chạy policy thực tế đỏ + checker xanh vẫn đỏ |
| 6. Fail-safe | StubCheckerPort luôn vàng, degraded | Timeout, exception, schema/JSON lỗi, retry cạn đều vàng |
| 7. Chữ ký + nonce | Canonical vector, base64url, UNIQUE và khóa ngoại nonce | Ed25519 sửa từng field; hết hạn/replay; 2 request duyệt song song đúng 1 debit |
| 8. Thu hồi tức thời | Trạng thái mandate và challenge/user/offer binding trong schema | Race revoke/approve; mọi offer pending bị vô hiệu hóa khi revoke thắng khóa |
| 9. Audit append-only | PostgreSQL trigger/privileges, hash, rollback, concurrent append | Audit đủ mọi bước; kiểm chứng chuỗi sau luồng hoàn chỉnh |

Giai đoạn 1: Codex triển khai registry/offers/policy/audit/risk và test các bất biến lõi.
Giai đoạn 2: approval/WebAuthn/thu hồi, checkout/checker thật, đồng kiểm thử 4 kịch bản.
Giai đoạn 3: eval tổng quát, so sánh tắt/bật AI, agent manual mode, latency p50/p95.
Không tạo báo cáo hiệu năng/recall từ placeholder hoặc đo bằng LLM thật chưa tích hợp.

## Tình trạng 01/12/2026 (nhánh `luthuanhung`)

- Các bất biến đã có test tích hợp chạy trên PostgreSQL thật; số liệu hiệu năng chưa đo bằng mô hình thật.
- Đã kiểm chứng ngược: cố ý phá 31 tính chất an toàn trong một bản sao, bộ test bắt được cả 31.
