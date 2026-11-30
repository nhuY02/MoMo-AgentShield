# MoMo AgentShield

> **AI soạn lệnh → AgentShield kiểm tra → Người dùng duyệt.**

**MoMo AgentShield** là bản giả lập demo lớp bảo vệ đặt tại bước xác nhận thanh toán của ví điện tử khi người dùng nhờ trợ lý AI mua hàng/thanh toán. Vì trợ lý AI phải đọc nội dung trang bán hàng (vốn là dữ liệu không đáng tin, có thể chứa *prompt injection* để đổi người nhận, thêm món, hoặc thêm phí), AgentShield đảm bảo: **AI không bao giờ tự thanh toán, và dù AI bị lừa thì tiền vẫn không đi sai chỗ.**

> **Lưu ý phạm vi:** Toàn bộ ví MoMo, nhà bán hàng, trợ lý AI và giao dịch trong repo này đều là **giả lập** phục vụ demo; không tích hợp MoMo thật hoặc tiền thật.

---

## Kiến trúc tổng quan

```text
User ⇄ Wallet UI (React)
         │
         ├─ Assistant (LLM agent — KHÔNG có quyền thanh toán)
         │     đọc trang shop (untrusted) → soạn PaymentIntent (ký Ed25519)
         │
         └─ AgentShield Gateway (FastAPI)
               ├─ mandate/     giấy ủy quyền: lời nói → luật cấu trúc → người dùng xác nhận
               ├─ registry/    merchant đã đăng ký + tài khoản nhận chính thức
               ├─ offers/      dựng & ký PaymentOffer (Ed25519), nonce dùng 1 lần, hạn ngắn
               ├─ policy/      luật cứng deterministic bằng Python
               ├─ checker/     lớp AI cách ly (chỉ nâng mức cảnh báo, không bao giờ hạ)
               ├─ risk/        gộp mức: final_level = max(rule_level, llm_level)
               ├─ approval/    màn hình duyệt dựng từ dữ liệu xác thực + WebAuthn
               ├─ audit/       nhật ký kiểm toán append-only (DB trigger + chuỗi hash)
               └─ agents/      định danh agent (khóa Ed25519 riêng mỗi agent)
Mock Shops (Jinja2) — trang HTML + API checkout giả lập
PostgreSQL 17 (lưu dữ liệu, nonce và audit log — không dùng Redis)
```

### Ba mức xử lý rủi ro

| Mức | Ý nghĩa | Hành vi hệ thống |
|---|---|---|
| **Xanh (`GREEN`)** | Duyệt nhanh | Màn hình gọn, một chạm xác nhận từ dữ liệu đã ký |
| **Vàng (`YELLOW`)** | Xem kỹ | Màn hình chi tiết, hiện cảnh báo + đoạn nghi ngờ, bắt buộc xác thực **WebAuthn** |
| **Đỏ (`RED`)** | Chặn | Không tạo `PaymentOffer`, không có nút thanh toán; giải thích rõ bằng tiếng Việt |

---

## 9 Bất biến an toàn (Không bao giờ vi phạm)

1. **AI không tự thanh toán:** Không có đường code nào từ đầu ra LLM đến việc trừ tiền mà không qua bước duyệt của người dùng (HITL).
2. **Màn hình duyệt dựng từ dữ liệu đã xác thực:** Số tiền, người nhận, danh sách món lấy từ `PaymentOffer` đã ký + Merchant Registry; văn bản AI chỉ hiện ở khu vực cảnh báo tách biệt và được escape thành văn bản thuần.
3. **Người nhận do hệ thống tra cứu:** Chỉ tin tài khoản nhận trong Merchant Registry, không tin tài khoản do agent hay trang web tự khai.
4. **Nội dung trang bán hàng luôn là dữ liệu không đáng tin:** Chỉ phân tích, không bao giờ thực thi như mệnh lệnh.
5. **Luật cứng deterministic & AI chỉ nâng mức:** `final_level = max(rule_level, llm_level)`.
6. **Fail-safe:** LLM lỗi, timeout hoặc trả JSON sai schema → coi như `llm_level = YELLOW`; luật cứng vẫn chạy bình thường.
7. **Đề nghị có chữ ký Ed25519, nonce dùng một lần, hạn ngắn:** Nonce đã dùng hoặc hết hạn → từ chối nguyên tử.
8. **Người dùng giữ quyền duyệt & thu hồi bất cứ lúc nào:** Thu hồi có hiệu lực ngay với mọi đề nghị chưa thực thi.
9. **Nhật ký kiểm toán chỉ-thêm (append-only):** Ép ở mức PostgreSQL bằng trigger chặn `UPDATE`/`DELETE` + chuỗi hash liên kết.

---

## Tech Stack

| Thành phần | Công nghệ |
|---|---|
| Frontend | React + TypeScript + Vite |
| Backend | FastAPI (Python 3.11+, quản lý bằng `uv`) |
| Validation & Schema | Pydantic (Structured JSON) |
| Policy Engine | Luật cứng deterministic bằng Python |
| Chữ ký số | Ed25519 (canonical JSON) |
| Cơ sở dữ liệu | PostgreSQL 17 |
| Xác thực người dùng | WebAuthn |
| Mock Shops | Jinja2 |
| Vận chuyển | TLS (Caddy) |
| Đóng gói | Docker Compose |
| Kiểm thử & Đánh giá | `pytest`, `ruff`, `oxlint` |

---

## Cấu trúc thư mục & Phân chia công việc

Dự án sử dụng 2 git worktree song song theo [WORKSPLIT.md](WORKSPLIT.md) và thiết kế chi tiết trong [agent.md](agent.md):

- **`.worktrees/codex-core` (nhánh `codex/core` — Codex):** Lõi an toàn backend (`policy/`, `offers/`, `registry/`, `audit/`, `agents/`, `risk/`, `approval/`, `api/`, `migrations/`, `contracts/`, `docs/openapi.yaml`, `docker-compose.yml`, `backend/tests/unit/` & `eval/`).
- **`.worktrees/ag-ui` (nhánh `ag/ui` — Antigravity):** Lớp AI & giao diện (`frontend/`, `mockshops/`, `fixtures/`, `backend/app/llm/`, `backend/app/checker/`, `backend/app/mandate/`, `backend/tests/integration/`).

> **Trạng thái hiện tại (Giai đoạn 0):** Cả hai worktree đã hoàn thành nền Giai đoạn 0 và đang chờ duyệt hợp đồng (`contracts/`, `docs/openapi.yaml`) để merge vào `main` trước khi sang Giai đoạn 1. Hiện tại BE và FE chạy độc lập để kiểm tra từng phần (các endpoint nghiệp vụ BE trả `503`, FE chạy với dữ liệu mô phỏng).

---

## Hướng dẫn chạy dự án

### 1. Chạy Backend (Docker Compose + PostgreSQL + Caddy TLS)

**Yêu cầu:** Docker Desktop đang chạy (Linux containers).

```powershell
cd .worktrees\codex-core
docker compose up --build -d --wait
docker compose ps
```

Stack sẽ khởi động theo thứ tự `db` (PostgreSQL 17) → `migrate` → `gateway` (FastAPI) → `tls` (Caddy tại `https://localhost:8443`).

**Kiểm tra sức khỏe & HTTPS với local CA của Caddy:**

```powershell
New-Item -ItemType Directory -Path reports -Force
docker compose cp tls:/data/caddy/pki/authorities/local/root.crt ./reports/local-ca.crt
curl.exe --ipv4 --ssl-revoke-best-effort --cacert reports/local-ca.crt https://localhost:8443/health/ready
```

- Tài liệu Swagger / OpenAPI: `https://localhost:8443/docs`
- Dừng dịch vụ (giữ nguyên dữ liệu DB & audit log):
  ```powershell
  docker compose down
  ```
  *(Tránh dùng `down -v` nếu muốn giữ lại lịch sử audit trong volume DB.)*

---

### 2. Chạy Frontend (React + Vite)

**Yêu cầu:** Node.js 20+ và npm.

Mở cửa sổ PowerShell thứ 2:

```powershell
cd .worktrees\ag-ui\frontend
npm install
npm run dev
```

Mở trình duyệt tại `http://localhost:5173` để xem đầy đủ 5 màn hình:
- **Ví MoMo:** Số dư giả lập, giấy ủy quyền đang hiệu lực, nút thu hồi khẩn cấp, định danh trợ lý AI.
- **Trợ lý AI:** Khung chat soạn lệnh `PaymentIntent` (không có quyền trừ tiền).
- **Màn hình duyệt:** Trình diễn đủ 3 mức Xanh / Vàng (WebAuthn) / Đỏ (chặn, không có nút thanh toán) và cảnh báo lệch số tiền AI (45k vs 450k).
- **Ủy quyền (Mandate):** Nhập lời nói tự nhiên → xem bảng luật cấu trúc → xác nhận kích hoạt / thu hồi ngay.
- **Nhật ký kiểm toán:** Bảng append-only có lọc mức rủi ro và chuỗi hash.

---

## Kiểm thử & Kiểm tra chất lượng

### Backend (`codex-core`)

```powershell
cd .worktrees\codex-core
uv sync --frozen --extra dev
uv run ruff check backend scripts
uv run python scripts/export_openapi.py --check
uv run pytest
```

Để chạy luôn bộ test với **PostgreSQL thật** (khi Docker Compose đang bật):

```powershell
docker compose exec db createdb -U postgres agentshield_test
$env:AGENTSHIELD_TEST_DATABASE_URL = 'postgresql://postgres:local_migration_owner@127.0.0.1:55432/agentshield_test'
$env:AGENTSHIELD_REQUIRE_POSTGRES = '1'
uv run pytest
```

### Frontend (`ag-ui`)

```powershell
cd .worktrees\ag-ui\frontend
npm run build
npm run lint
```

---

## Tài liệu tham khảo trong repo

- [agent.md](agent.md) — Đặc tả kiến trúc, 9 bất biến an toàn, quy tắc code và lộ trình triển khai.
- [WORKSPLIT.md](WORKSPLIT.md) — Phân chia thư mục, hợp đồng giao tiếp và các mốc đồng bộ giữa Codex & Antigravity.
- `.worktrees/codex-core/docs/openapi.yaml` — Hợp đồng OpenAPI v1.
- `.worktrees/codex-core/docs/DECISIONS.md` — Các quyết định thiết kế an toàn.
- `.worktrees/codex-core/docs/REQUESTS.md` — Danh sách yêu cầu phối hợp giữa các bên.
