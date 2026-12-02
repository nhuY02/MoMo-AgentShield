# MoMo AgentShield

> **AI soạn lệnh — AgentShield kiểm tra — Người dùng duyệt.**  
> *Payment Security Agent Harness: Dù AI có bị trang bán hàng đánh lừa, tiền vẫn không thể đi sai chỗ.*  
> **Nhóm thực hiện:** Trần Thị Như Ý, Lư Thuận Hưng

**MoMo AgentShield** là lớp kiểm soát bảo mật 2 lớp (deterministic policy engine + AI checker cách ly) đặt ngay tại bước xác nhận thanh toán của ví điện tử khi người dùng ủy quyền cho Trợ lý AI mua sắm. Khi AI đọc trang bán hàng, kẻ xấu có thể nhúng **Prompt Injection ẩn** (`display:none`, chữ trắng, chữ siêu nhỏ, HTML comment, ký tự zero-width...) để đánh lừa AI đổi tài khoản nhận tiền, thêm phí ẩn hoặc kê khống số lượng/giá. **MoMo AgentShield** đảm bảo hai nguyên tắc bất biến:
1. **AI không bao giờ có quyền tự trừ tiền.**
2. **Dù AI bị trang web lừa hoàn toàn, tiền chỉ có thể đi tới đúng cửa hàng, đúng món và đúng số tiền đã được hệ thống tự tra cứu, ký số Ed25519 và được người dùng trực tiếp duyệt.**

> *Lưu ý minh bạch dữ liệu: Toàn bộ số dư ví, 5 cửa hàng giả lập (**35 sản phẩm/dịch vụ** đa ngành) và giao dịch trong hệ thống đều là **dữ liệu mô phỏng (Mock Data)** nhằm phục vụ kiểm thử bảo mật an toàn; hệ thống không kết nối ví MoMo thật và không sử dụng tiền thật.*

---

## 1. Hướng dẫn dùng thử nhanh

- **Link trải nghiệm trực tuyến (AWS HTTPS):** https://54-179-148-251.sslip.io
- **Mã nguồn GitHub:** https://github.com/nhuY02/MoMo-AgentShield
- **Chạy cục bộ (1 lệnh):** `https://localhost:8443`
- **Tài khoản dùng thử:** Không bắt buộc tạo tài khoản — bấm **"Mở ví thử ngay (1 chạm)"** ở màn hình khởi đầu để vào ví độc lập có sẵn `3.450.000đ` mô phỏng; hoặc chọn **Đăng ký** bằng email thật (nhận mã OTP 6 số qua SMTP, mật khẩu băm `scrypt` + salt 16-byte) để trải nghiệm đầy đủ luồng xác thực email và quên mật khẩu.

### Luồng trải nghiệm 5 bước chuẩn
1. **Giấy ủy quyền (Mandate):** Nhập hạn mức & danh mục được phép (theo chuẩn ví MoMo `2.000đ – 50.000.000đ/giao dịch`, tối đa `50.000.000đ/ngày`), xem lại các luật AI phân tích kèm ví dụ minh họa, rồi bấm **Xác nhận**.
2. **Trợ lý AI:** Giao việc mua hàng tự nhiên (vd: *"Đặt 1 phần cơm gà xối mỡ ở Cơm Gà Bà Hai"* hoặc thử bẫy *"Nạp 1 gói data 4G 1 tuần ở Data Nhanh 4G"*). Hỗ trợ ngữ cảnh nhiều lượt, lưu lịch sử trò chuyện riêng theo từng người dùng.
3. **Màn hình duyệt (Approval):** Xem bảng đối chiếu dữ liệu mà **AgentShield tự tra cứu độc lập** từ Registry & đơn hàng (không tin lời AI báo) rồi bấm Duyệt hoặc Từ chối:
   - **Xanh (GREEN):** Mọi thông số khớp → Duyệt 1 chạm.
   - **Vàng (YELLOW):** Vượt ủy quyền, trang giấu chữ, AI báo lệch hoặc lớp AI kiểm tra thấy nghi ngờ → Bắt buộc xác thực mạnh (**WebAuthn/Passkey** hoặc gõ xác nhận lại chính xác số tiền).
   - **Đỏ (RED):** Sai tài khoản nhận tiền, phí lạ, sai đơn giá/tổng tiền, đơn sai việc đã giao, chữ ký giả hoặc gửi lại đề nghị cũ → **Chặn tuyệt đối, không phát hành `PaymentOffer`, không có nút thanh toán.**
4. **Thử tấn công (Attack Lab):** Đóng vai kẻ xấu tự gài 8 kỹ thuật bẫy ẩn lên bản sao riêng của 5 cửa hàng, xem trước trang shop trong iframe sandbox, hoặc bắn thử tấn công **Gửi lại y nguyên (Replay)** và **Giả làm trợ lý (Forged Signature)**.
5. **Nhật ký kiểm toán (Audit Log):** Xem toàn bộ dấu vết quyết định và bấm **Kiểm tra chuỗi mã băm** (`GET /audit/verify`) để xác minh tính toàn vẹn append-only trong PostgreSQL.

---

## 2. Kiến trúc hệ thống (Agent Harness)

```text
Người dùng ⇄ Giao diện Web (React 19 + TypeScript + Vite)
                │  HTTPS (Caddy 2 + HSTS + CSP + XFO + Permissions-Policy)
                └─ Gateway (FastAPI + PostgreSQL 17)
                     ├─ sessions/   Auth (scrypt + salt), OTP email SMTP, CSRF, Rate-Limit 429
                     ├─ mandate/    Phân tích lời nói → luật cứng chuẩn MoMo → xác nhận digest
                     ├─ assistant/  Trợ lý AI (Lớp 1): hiểu việc, đọc shop, ký PaymentIntent
                     ├─ risk/       Cổng kiểm soát duy nhất: verify → lookup → rules → checker → max()
                     ├─ policy/     25 luật cứng trong policy.json (Python thuần, độc lập với AI)
                     ├─ checker/    AI kiểm tra cách ly (Lớp 2): Scanner & Critic, fail-safe YELLOW
                     ├─ registry/   Danh mục 5 cửa hàng, tài khoản nhận, giá & phí gốc (chỉ đọc)
                     ├─ offers/     PaymentOffer ký Ed25519, nonce dùng 1 lần, hạn 5 phút
                     ├─ approval/   Nơi duy nhất trừ tiền, chỉ sau khi người dùng duyệt (HITL/WebAuthn)
                     ├─ audit/      Nhật ký append-only, khóa chuỗi SHA-256 tại PostgreSQL
                     └─ llm/        Adapter đa nhà cung cấp (OpenAI-compatible, Gemini, Groq, OpenAI, OpenRouter)
mockshops/   5 cửa hàng giả lập Jinja2 (Cơm Gà Bà Hai, Rạp Phim Sao Đêm, Data Nhanh 4G, Internet Cáp Quang Việt, Xe Nhanh Sài Gòn)
fixtures/    Dữ liệu mẫu & kịch bản bẫy (tách rời khỏi lõi gateway)
docs/        Báo cáo kiểm thử E2E (E2E_QA_REPORT.md — 9.53/10), quyết định kiến trúc & OpenAPI
```

---

## 3. Hướng dẫn cài đặt và chạy trên máy

### Cách 1: Chạy nhanh bằng Docker Desktop (Khuyên dùng)
Yêu cầu: **Docker Desktop** đang chạy.

```powershell
# Cách nhanh trên Windows PowerShell (tự dựng & in link https://localhost:8443):
.\start-demo.ps1

# Hoặc chạy trực tiếp bằng Docker Compose:
docker compose up --build -d --wait
```

Mở trình duyệt tới **`https://localhost:8443`** *(chấp nhận cảnh báo chứng chỉ tự ký của Caddy ở lần đầu)*.

- **Chế độ mặc định (không cần API key):** đặt `AGENTSHIELD_LLM_MODE=fake` để chạy AI mô phỏng hoàn toàn offline.
- **Chế độ 2 LLM thật:** sao chép `.env.example` thành `.env`, điền API key và cấu hình model cho Trợ lý (Lớp 1) + Checker cách ly (Lớp 2), đặt `AGENTSHIELD_LLM_MODE=provider`, rồi chạy lại lệnh trên. Không bao giờ đưa khóa bí mật vào frontend hoặc commit `.env` lên Git.

### Cách 2: Chạy môi trường phát triển (Dev)
```powershell
python -m pip install uv
uv sync --frozen --extra dev
docker compose up -d db
$env:AGENTSHIELD_MIGRATION_DATABASE_URL = 'postgresql://postgres:local_migration_owner@127.0.0.1:55432/agentshield'
$env:PYTHONPATH = 'backend;.'
uv run python -m app.core.migrate
uv run python -m fixtures.seed
cd frontend; npm ci; npm run build; cd ..
$env:AGENTSHIELD_DATABASE_URL = 'postgresql://agentshield_app:local_runtime_only@127.0.0.1:55432/agentshield'
$env:AGENTSHIELD_LLM_MODE = 'fake'
$env:AGENTSHIELD_SESSION_COOKIE_SECURE = 'false'
uv run uvicorn app.api.main:app --port 8000
```

---

## 4. Kiểm thử, bảo mật & đánh giá chất lượng

```powershell
# Kiểm tra mã nguồn & hợp đồng API
uv run ruff check backend mockshops fixtures scripts
uv run python scripts/export_openapi.py --check
cd frontend; npm run lint; npm run build; cd ..

# Chạy bộ test tích hợp với PostgreSQL
docker compose exec db createdb -U postgres agentshield_test
$env:AGENTSHIELD_TEST_DATABASE_URL = 'postgresql://postgres:local_migration_owner@127.0.0.1:55432/agentshield_test'
$env:AGENTSHIELD_REQUIRE_POSTGRES = '1'
uv run pytest
```

Xem báo cáo kiểm thử E2E thực tế theo 7 tiêu chí **C1–C7** (đạt **9.53/10.00**) tại [docs/E2E_QA_REPORT.md](docs/E2E_QA_REPORT.md).

---

## 5. Khai báo công nghệ, tài sản, thư viện mã nguồn mở & công cụ AI

### Công nghệ sử dụng
- **Frontend:** React 19, TypeScript, Vite 8, CSS hiện đại (responsive mobile `390×844`).
- **Backend:** Python 3.12, FastAPI, Pydantic v2, Jinja2 (5 cửa hàng mô phỏng).
- **Cơ sở dữ liệu & Hạ tầng:** PostgreSQL 17 (phân quyền runtime tối thiểu `agentshield_runtime`, append-only audit hash-chain), Docker & Docker Compose, Caddy 2 (HTTPS TLS + Security Headers).
- **Mật mã & Xác thực:** Ed25519 (ký đề nghị thanh toán & PaymentOffer), SHA-256 (hash-chain & OTP/session token), `scrypt` + 16-byte random salt (băm mật khẩu), WebAuthn/Passkey, Gmail SMTP STARTTLS (gửi mã xác thực 6 số).

### Thư viện mã nguồn mở
| Thư viện | Vai trò | Giấy phép |
|---|---|---|
| FastAPI, Pydantic, pydantic-settings | API Gateway & kiểm tra schema chặt chẽ | MIT |
| psycopg, psycopg-pool | Trình điều khiển PostgreSQL | LGPL-3.0 |
| uvicorn, httpx, webauthn, Jinja2 | ASGI server, HTTP client, Passkey, template shop | BSD |
| cryptography | Ký & xác minh chữ ký số Ed25519 | Apache-2.0 / BSD-3-Clause |
| pytest, ruff | Kiểm thử tự động & phân tích tĩnh Python | MIT |
| React, Vite, oxlint, @vitejs/plugin-react | Giao diện SPA & công cụ build/lint | MIT |
| TypeScript | Kiểm tra kiểu tĩnh frontend | Apache-2.0 |
| lucide-react | Bộ biểu tượng giao diện | ISC |
| Be Vietnam Pro, JetBrains Mono (Google Fonts) | Kiểu chữ hiển thị tiếng Việt & mã số | SIL OFL 1.1 |
| PostgreSQL 17, Caddy 2 | Cơ sở dữ liệu & Reverse Proxy HTTPS | PostgreSQL / Apache-2.0 |

### Tài sản có sẵn
- Khung khởi tạo frontend từ mẫu chuẩn Vite React + TypeScript và bộ icon mã nguồn mở `lucide-react`.
- Toàn bộ kiến trúc AgentShield, 25 luật kiểm soát thanh toán, 5 cửa hàng giả lập, bộ kịch bản bẫy prompt injection, giao diện người dùng và hệ thống kiểm toán chuỗi hash đều được nhóm xây dựng mới cho đề tài này.

### Công cụ AI & Mô hình ngôn ngữ đã sử dụng
- **Công cụ AI hỗ trợ phát triển:** Antigravity, Codex, Claude Code.
- **Mô hình AI tích hợp trong sản phẩm (tách biệt 2 lớp độc lập, cấu hình qua `.env`):**
  - *Lớp 1 — Trợ lý mua sắm & phân tích ủy quyền:* `openai_compatible` (mặc định cấu hình thử nghiệm `vgpt/gpt-6.1-terra`, hỗ trợ chuyển đổi sang Gemini / OpenAI / OpenRouter).
  - *Lớp 2 — AI kiểm tra cách ly (Quarantined Scanner & Critic):* `openai_compatible` (mặc định cấu hình thử nghiệm `occ/claude-sonnet-5-5`, hỗ trợ chuyển đổi sang Groq / Qwen / Gemini).
- **Dữ liệu:** Toàn bộ dữ liệu ví, cửa hàng, đơn giá, tài khoản nhận và kịch bản tấn công đều là dữ liệu mô phỏng tự tạo, không sử dụng dữ liệu cá nhân thật.
