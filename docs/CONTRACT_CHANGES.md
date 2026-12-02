# Thay đổi hợp đồng

Trạng thái: **Giai đoạn 0 đang đề xuất; chưa được chị Ý duyệt/merge/đóng băng**.

Hợp đồng ban đầu nằm ở backend/app/contracts/ và docs/openapi.yaml. Chưa có thay đổi
sau đóng băng. Endpoint bổ sung trong đề xuất ban đầu: /wallet, /merchants, /tasks,
/offers/{id}/challenge và /webauthn/register/{options,finish} để đủ luồng người dùng.

Sau khi chị đóng băng, mỗi thay đổi phải ghi rõ trường/endpoint, nội dung thay đổi,
hai bên bị ảnh hưởng, tính tương thích và trạng thái phê duyệt. Không chỉnh hợp đồng
trước khi có chấp thuận rõ ràng.

---

## CC-001 — Bổ sung để chạy trọn luồng (01/12/2026, nhánh `luthuanhung`)

Trạng thái: **đề xuất, chờ chị Ý duyệt**. Hợp đồng chưa bị đóng băng ở thời điểm sửa.

**Endpoint mới**

| Endpoint | Vì sao cần |
|---|---|
| `POST /session`, `GET /session` | Ví thử riêng cho từng giám khảo, không cần tài khoản |
| `GET /mandates` | Màn hình giấy ủy quyền |
| `POST /assistant/draft`, `POST /assistant/run` | Trợ lý hiểu việc, rồi đi mua |
| `GET /decisions`, `GET /decisions/{id}` | Người dùng xem trực tiếp vì sao bị chặn, không phải nghe trợ lý kể |
| `POST /offers/{id}/reject` | Nút từ chối |
| `GET /audit/verify`, tham số `newest` của `GET /audit` | Kiểm tra chuỗi mã băm, xem dòng mới nhất |
| `GET/PUT/DELETE /lab/shops...`, `POST /lab/replay`, `POST /lab/forge` | Giám khảo tự gài bẫy và tấn công |

**Trường thay đổi**

- `IntentDecision`: thêm `decision_id`; từ chối khi `rule_level` thấp hơn một vi phạm.
- `CheckerResult`: từ chối mức GREEN khi có cờ injection hoặc lệch ý định.
- `OfferReview`: thêm trạng thái `REJECTED`, thêm `claimed_total_vnd`; từ chối khi mức của đề nghị
  thấp hơn cảnh báo đi kèm.
- `ApprovalRequest`: thêm `typed_total_vnd`.
- `MandateRules`: hạn mức mỗi lần không được lớn hơn hạn mức ngày.
- `ParseResult`: thêm `examples`, `questions_vi`.
- `AuditEvent`: thêm `user_id`.
- `Health.phase`: `"1"`.

**Tương thích ngược:** các endpoint cũ giữ nguyên đường dẫn và kiểu dữ liệu; trường mới đều có giá
trị mặc định. Lỗi khi chưa cấu hình database đổi mã từ `PHASE_NOT_IMPLEMENTED` sang
`SERVICE_UNAVAILABLE`. Frontend cũ chạy dữ liệu giả đã được thay toàn bộ.

**Ảnh hưởng:** migration `0002_application.sql` thêm bảng `decisions`, `shop_pages`, `shop_traps`,
`shop_orders`, `assistant_keys`, `llm_cache`, `usage_counters`, cột `audit_log.user_id` và trạng
thái `REJECTED`. `policy.json` thêm `categories`, `page`, `checker`, luật `PAGE_HIDDEN_TEXT`, và
đổi `INTENT_CLAIMS` sang YELLOW (lý do ở D010).
