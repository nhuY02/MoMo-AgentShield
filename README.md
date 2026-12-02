# AgentShield

> **AI soạn lệnh, AgentShield kiểm tra, người dùng duyệt.**

AgentShield là lớp kiểm tra đặt ở bước xác nhận thanh toán của ví điện tử, dùng khi người dùng nhờ trợ lý AI mua hàng. Trợ lý phải đọc trang bán hàng, và trang đó có thể giấu lệnh để đổi người nhận, thêm món, thêm phí. AgentShield bảo đảm hai điều: **AI không tự thanh toán được**, và **dù AI bị lừa, tiền chỉ đi tới đúng nơi người dùng đã thấy và đã duyệt**.

Sản phẩm chạy trên ví thử nghiệm: tiền, cửa hàng và giao dịch đều là giả lập, không kết nối MoMo và không dùng dữ liệu cá nhân thật.

## Dùng thử

- **Link:** _(điền link bản online)_
- Không cần tài khoản. Bấm **Mở ví thử nghiệm** là có ví riêng, người khác không thấy được.

1. **Giấy ủy quyền:** nói bằng lời bạn cho trợ lý chi gì, tối đa bao nhiêu, xem lại luật rồi xác nhận.
2. **Trợ lý AI:** giao việc, ví dụ "Đặt 1 phần cơm gà xối mỡ ở Cơm Gà Bà Hai".
3. **Màn hình duyệt:** xem dữ liệu AgentShield tự tra cứu rồi duyệt hoặc từ chối.
4. **Thử tấn công:** tự dựng shop bẫy, gửi lại đề nghị cũ, giả làm trợ lý.
5. **Nhật ký:** xem mọi bước và bấm kiểm tra chuỗi mã băm.

| Mức | Khi nào | Người dùng làm gì |
|---|---|---|
| Xanh | Mọi thứ khớp | Duyệt một chạm |
| Vàng | Vượt ủy quyền, trang giấu chữ, trợ lý báo sai, AI thấy đáng ngờ | Vân tay, khuôn mặt, hoặc gõ lại số tiền |
| Đỏ | Sai người nhận, phí lạ, sai giá, đơn khác việc đã giao, chữ ký giả, gửi lại | Không có nút thanh toán |

## Kiến trúc

```text
Người dùng ⇄ Giao diện (React)
               │
               └─ Gateway (FastAPI)
                    ├─ mandate/    lời nói → luật → người dùng xác nhận
                    ├─ assistant/  trợ lý: hiểu việc, đọc shop, ký đề nghị (không có quyền trả tiền)
                    ├─ risk/       cửa duy nhất: xác thực → tra cứu → luật cứng → AI → lấy mức cao hơn
                    ├─ policy/     25 luật trong policy.json, viết bằng Python, không phụ thuộc AI
                    ├─ checker/    AI cách ly: một model quét trang, một model so đơn với lời giao
                    ├─ registry/   cửa hàng, tài khoản nhận, giá và phí đã đăng ký (chỉ đọc)
                    ├─ offers/     đề nghị có chữ ký Ed25519, mã dùng một lần, hạn 5 phút
                    ├─ approval/   nơi duy nhất trừ tiền, chỉ sau khi người dùng duyệt
                    ├─ audit/      nhật ký chỉ ghi thêm, khóa chuỗi bằng mã băm ở PostgreSQL
                    └─ llm/        Gemini, Groq, OpenAI, OpenRouter: đổi bằng cấu hình
mockshops/   cửa hàng giả lập và bẫy do người dùng tự gài
fixtures/    dữ liệu 5 cửa hàng mẫu (lõi không được import)
```

Các nguyên tắc an toàn và test tương ứng nằm trong [agent.md](agent.md) và `backend/tests/integration/`. Quyết định thiết kế ở [docs/DECISIONS.md](docs/DECISIONS.md).

## Chạy trên máy

Cần Docker Desktop.

```powershell
docker compose up --build -d --wait
```

Mở `https://localhost:8443`. Chứng chỉ do Caddy tự tạo nên trình duyệt sẽ cảnh báo ở lần đầu. Mặc định dùng **AI mô phỏng**, không cần mạng hay API key.

Để dùng AI thật: chép `.env.example` thành `.env`, điền key, đặt `AGENTSHIELD_LLM_MODE=provider` rồi chạy lại lệnh trên. Key không bao giờ được đưa vào frontend hay commit lên Git.

### Chạy để lập trình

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

Mở `http://localhost:8000`. Sửa giao diện thì chạy thêm `npm run dev` trong `frontend/`.

## Đưa lên mạng

Chỉ cần một container và một PostgreSQL. Image dựng từ `backend/Dockerfile`, đặt các biến:

| Biến | Giá trị |
|---|---|
| `AGENTSHIELD_MIGRATION_DATABASE_URL` | Chuỗi kết nối của chủ database (chạy migration và nạp dữ liệu lúc khởi động) |
| `AGENTSHIELD_DATABASE_URL` | Chuỗi kết nối chạy thật; mỗi giao dịch tự hạ quyền xuống `agentshield_runtime` |
| `AGENTSHIELD_OFFER_SIGNING_SEED` | 32 byte ngẫu nhiên, cách tạo ở `.env.example` |
| `AGENTSHIELD_WEBAUTHN_RP_ID` | Tên miền, ví dụ `agentshield.example.com` |
| `AGENTSHIELD_WEBAUTHN_ORIGIN` | `https://` + tên miền |
| `AGENTSHIELD_TRUST_FORWARDED_FOR` | `true` nếu đứng sau proxy của nhà cung cấp hosting |
| `AGENTSHIELD_LLM_MODE` | `provider` |
| `AGENTSHIELD_GEMINI_API_KEY`, `AGENTSHIELD_GROQ_API_KEY` | Key của nhóm |

## Kiểm thử và đánh giá

```powershell
docker compose exec db createdb -U postgres agentshield_test
$env:AGENTSHIELD_TEST_DATABASE_URL = 'postgresql://postgres:local_migration_owner@127.0.0.1:55432/agentshield_test'
$env:AGENTSHIELD_REQUIRE_POSTGRES = '1'
uv run pytest
uv run ruff check backend mockshops fixtures scripts
uv run python scripts/export_openapi.py --check
uv run python scripts/evaluate.py --mode provider --pause 2
```

`evaluate.py` đo tỉ lệ bắt được trang bẫy và tỉ lệ cảnh báo nhầm trang sạch, so **chỉ luật cứng** với **luật cứng + AI**, kèm độ trễ p50/p95. Bộ câu thử nằm ở `backend/tests/eval/cases.json`. Số đo từ `--mode fake` chỉ để kiểm tra bộ đo, không dùng để báo cáo.

## Khai báo

**Công nghệ:** React, TypeScript, Vite, FastAPI, Pydantic, PostgreSQL 17, Jinja2, Docker, Caddy.

**Thư viện mã nguồn mở**

| Thư viện | Giấy phép |
|---|---|
| FastAPI, Pydantic, pydantic-settings | MIT |
| psycopg, psycopg-pool | LGPL-3.0 |
| uvicorn, httpx, webauthn, Jinja2 | BSD |
| cryptography | Apache-2.0 hoặc BSD-3-Clause |
| pytest, ruff | MIT |
| React, Vite, oxlint, @vitejs/plugin-react | MIT |
| TypeScript | Apache-2.0 |
| lucide-react | ISC |
| Be Vietnam Pro, JetBrains Mono (Google Fonts) | SIL OFL 1.1 |

**Tài sản có sẵn:** khung dự án tạo từ mẫu React + TypeScript của Vite. Không dùng mã nguồn nào nhóm viết trước cuộc thi.

**Công cụ AI dùng khi phát triển:** Codex, Antigravity, Claude Code.

**Model AI trong sản phẩm:** Gemini 3.5 Flash-Lite và 3.1 Flash-Lite (trợ lý, giấy ủy quyền); gpt-oss-120b, gpt-oss-20b và Qwen 3.8 27B qua Groq (lớp kiểm tra). Đổi được bằng cấu hình.

**Dữ liệu:** cửa hàng, giá, tài khoản nhận, ví và câu thử nghiệm đều do nhóm tự tạo. Không thu thập dữ liệu cá nhân. Địa chỉ IP chỉ được lưu dưới dạng mã băm để giới hạn số ví thử mỗi ngày. Bản miễn phí của Gemini có thể dùng nội dung gửi lên để cải thiện sản phẩm của Google, nên người dùng được nhắc không nhập thông tin thật.
