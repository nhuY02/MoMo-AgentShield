# MoMo AgentShield

**AI soạn lệnh → AgentShield kiểm tra → người dùng duyệt.** Tất cả ví, merchant và
thanh toán đều giả lập; không có tích hợp MoMo thật hoặc tiền thật.

Repo hiện ở **Giai đoạn 0 — nền chung chờ chị Ý duyệt và merge**. Đã có FastAPI,
schema PostgreSQL, hợp đồng Pydantic/OpenAPI, interface LLM/checker, checker tạm màu
vàng, Docker Compose với TLS và CI. Các endpoint nghiệp vụ trả `503` đến khi được
triển khai; đây chưa phải bản demo thanh toán hoàn chỉnh. React, shop, seed, checker,
FakeLLMClient và mandate parser do Antigravity thực hiện trong worktree riêng.

Đọc [agent.md](agent.md), [WORKSPLIT.md](WORKSPLIT.md),
[yêu cầu phối hợp](docs/REQUESTS.md) và [trạng thái hợp đồng](docs/CONTRACT_CHANGES.md)
trước khi sửa code. Không chuyển sang mốc tiếp theo trước điểm đồng bộ.

Yêu cầu: Docker Desktop chạy Linux containers. Tại thư mục repo/worktree:

```powershell
docker compose up --build -d --wait
docker compose ps
docker compose logs migrate
```

Compose khởi động PostgreSQL → migration → gateway → TLS tại
`https://localhost:8443`. `/health/live` là process liveness; `/health/ready` kiểm tra
DB/schema. Chưa có UI tại `/`. Gateway không publish HTTP ra máy host. Cấu hình mẫu
trong `.env.example`; Compose hoạt động với mật khẩu demo cục bộ mặc định. Có thể
copy `.env.example` thành `.env` và sửa port/mật khẩu. Khi đổi port HTTPS phải đổi
cả WebAuthn origin tương ứng. Đổi mật khẩu không đổi mật khẩu trong volume DB cũ;
hãy cập nhật bằng tài khoản quản trị, không xóa dữ liệu demo/audit đang dùng.

Caddy tạo CA cục bộ. Để kiểm tra HTTPS có xác thực certificate:

```powershell
New-Item -ItemType Directory -Path reports -Force
docker compose cp tls:/data/caddy/pki/authorities/local/root.crt ./reports/local-ca.crt
curl.exe --ipv4 --ssl-revoke-best-effort --cacert reports/local-ca.crt https://localhost:8443/health/ready
```

Cờ `--ssl-revoke-best-effort` dùng với Schannel trên Windows vì CA cục bộ không có
dịch vụ kiểm tra thu hồi; certificate và hostname vẫn được xác minh.
Khi demo WebAuthn ở Giai đoạn 2, cần cài CA này vào kho tin cậy của máy demo và mở
đúng origin. Không dùng cách bỏ qua xác minh TLS để thay luồng WebAuthn. Dừng dịch
vụ bằng `docker compose down` (giữ volume). Không dùng `down -v` khi cần giữ audit.

Để phát triển backend, cài Python 3.11+ và uv, rồi chạy:

```powershell
uv sync --frozen --extra dev
uv run ruff check backend scripts
uv run python scripts/export_openapi.py --check
uv run pytest
```

DB tests mặc định skip nếu chưa cấu hình DB kiểm thử. Để kiểm thử PostgreSQL thật,
tạo database riêng trong container đang chạy (chạy `createdb` một lần):

```powershell
docker compose exec db createdb -U postgres agentshield_test
$env:AGENTSHIELD_TEST_DATABASE_URL = 'postgresql://postgres:local_migration_owner@127.0.0.1:55432/agentshield_test'
$env:AGENTSHIELD_REQUIRE_POSTGRES = '1'
uv run pytest
```

Dùng mật khẩu/port từ `.env` nếu đã đổi. Tests thêm bản ghi audit và giữ nguyên tính
append-only; không xóa lịch sử sau test. CI luôn chạy PostgreSQL thật và thất bại nếu
thiếu DB thay vì silently skip. Migration chạy bằng tài khoản owner riêng; gateway
chỉ có login `agentshield_app` với quyền hạn chế. Migration runner kiểm tra checksum
và không cho sửa lại file đã áp dụng.

Chỉ trong lúc Giai đoạn 0 chưa đóng băng, xuất lại OpenAPI sau khi sửa schema:

```powershell
uv run python scripts/export_openapi.py
```

Sau khi chị duyệt/đóng băng, mọi thay đổi hợp đồng cần đề xuất và chấp thuận trong
`docs/CONTRACT_CHANGES.md`. Xem [quyết định](docs/DECISIONS.md) về định dạng chữ ký,
trust boundary, hạn mức và audit, cùng [kế hoạch test bất biến](docs/SAFETY_TEST_PLAN.md).
