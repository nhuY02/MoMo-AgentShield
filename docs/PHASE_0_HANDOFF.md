# Bàn giao Giai đoạn 0 — Codex

Ngày: 30/11/2026. Branch: `codex/core`. Worktree:
`E:/MoMo-AgentShield/.worktrees/codex-core`. Chưa merge main hoặc đóng băng hợp đồng.

Đã dựng nền backend FastAPI, các thư mục Codex sở hữu, bộ model Pydantic dùng chung,
canonical JSON/signing format v1, LLMClient/CheckerPort/OrderSourcePort và StubCheckerPort
fail-safe vàng. OpenAPI bao phủ endpoint trong WORKSPLIT cùng wallet/tasks/WebAuthn.
Endpoint nghiệp vụ giữ 503, không có debit hoặc tự duyệt ở nền Giai đoạn 0.

PostgreSQL có đủ bảng yêu cầu, bảng hỗ trợ task/session/challenge/intent receipt,
khóa ngoại ràng buộc chủ thể, nonce unique và ledger theo giao dịch. Migration dùng
transaction, checksum và advisory lock. Audit có trigger append-only, quyền DB tách
owner/runtime và chuỗi hash có khóa đồng thời; ledger cũng append-only.

Docker Compose chạy PostgreSQL 17 → migration → FastAPI → Caddy TLS. Dependencies
được khóa trong uv.lock. CI chạy lint, kiểm hợp đồng, pytest với PostgreSQL bắt buộc
và kiểm cấu hình Compose. README có lệnh khởi động, test và kiểm certificate TLS.

Kiểm chứng tại máy phát triển:

- `pytest`: **52 passed**, bao gồm **13 test PostgreSQL thật**, không skip. DB test riêng.
- Các test DB bao gồm migration idempotent/checksum, cấm UPDATE/DELETE/TRUNCATE,
  quyền runtime, hash kiểm chứng được, rollback và 12 append đồng thời.
- Ruff và kiểm OpenAPI khớp bản export: pass.
- Compose build và khởi động toàn bộ hạ tầng: pass; migration exit 0, gateway/DB healthy.
- HTTPS xác minh CA/hostname: pass; OpenAPI từ gateway đang chạy khớp file bàn giao.
- Có một deprecation warning từ Starlette TestClient cho httpx; không có test thất bại.

**Chưa triển khai**: policy/offers/registry/risk hoàn chỉnh (mốc 1), approval/WebAuthn
và thu hồi (mốc 2), eval/latency (mốc 3). UI/checker/mandate/LLM fake/shop/seed thuộc
Antigravity. Chưa chạy được 4 kịch bản hoặc chứng minh đầy đủ 9 bất biến của sản phẩm;
độ phủ hiện tại và phần test còn thiếu ở SAFETY_TEST_PLAN.md.

Chị Ý cần duyệt hợp đồng v1 và merge mốc 0 theo WORKSPLIT mục 5. Sau khi chị xác nhận
đóng băng, hai bên fetch/rebase main rồi triển khai mốc 1. Các yêu cầu giao việc đã ghi
trong REQUESTS.md, chưa gửi tin nhắn bên ngoài hoặc tự sửa thư mục Antigravity.
