# WORKSPLIT.md — Chia việc giữa Codex và Antigravity

Hai agent cùng xây **MoMo AgentShield**. Đọc `agent.md` trước (bất biến an toàn, quy tắc không hard-code, stack). File này chỉ nói **ai làm gì, ở đâu, và phối hợp thế nào để không đụng nhau**.

- **Codex** = phụ trách **lõi an toàn backend**.
- **Antigravity** = phụ trách **lớp AI + giao diện + shop giả**.
- **Chị Ý** (chủ dự án) = duyệt thay đổi hợp đồng, merge vào `main`.

---

## 1. Quy tắc vàng

1. **Mỗi agent chỉ sửa thư mục mình sở hữu** (mục 3). Cần sửa chỗ của bên kia → ghi vào `docs/REQUESTS.md`, không tự sửa.
2. **Hai bên chỉ giao tiếp qua `backend/app/contracts/` và `docs/openapi.yaml`.** Không import trực tiếp code nội bộ của nhau.
3. **`contracts/` và `openapi.yaml` bị đóng băng** sau Giai đoạn 0. Muốn đổi → ghi vào `docs/CONTRACT_CHANGES.md` và chờ chị duyệt.
4. **Mỗi agent một git worktree / branch riêng.** Không bao giờ hai agent cùng làm trong một thư mục.
5. Không nới lỏng bất biến an toàn trong `agent.md` mục 2 để cho xong việc nhanh.
6. Không hard-code theo 4 shop demo; fixtures chỉ nằm trong `fixtures/`.

## 2. Thiết lập git (chị chạy một lần)

```bash
git worktree add ../agentshield-codex  -b codex/core
git worktree add ../agentshield-ag     -b ag/ui
```

- Codex làm trong `../agentshield-codex`, Antigravity làm trong `../agentshield-ag`.
- Mỗi mốc (mục 5) xong thì mở PR vào `main`; chị merge, chạy `pytest`, rồi **mỗi bên rebase lại từ `main`** trước khi làm mốc tiếp.

## 3. Sở hữu thư mục

| Đường dẫn | Chủ | Ghi chú |
|---|---|---|
| `backend/app/policy/` | Codex | luật cứng |
| `backend/app/offers/` | Codex | dựng + ký Ed25519, nonce |
| `backend/app/registry/` | Codex | merchant + tài khoản nhận |
| `backend/app/audit/` | Codex | append-only |
| `backend/app/agents/` | Codex | định danh agent |
| `backend/app/risk/` | Codex | gộp mức |
| `backend/app/approval/` | Codex | API duyệt + WebAuthn |
| `backend/app/api/` | Codex | router FastAPI, gắn các module |
| `backend/migrations/` | Codex | schema DB |
| `backend/tests/unit/`, `backend/tests/eval/` | Codex | |
| `backend/app/checker/` | Antigravity | lớp AI cách ly |
| `backend/app/mandate/` | Antigravity | lời nói → luật có cấu trúc |
| `backend/app/llm/` | Antigravity | `LLMClient`, `FakeLLMClient` (theo interface đã chốt) |
| `frontend/` | Antigravity | React: ví, chat trợ lý, màn hình duyệt, nhật ký, mandate |
| `mockshops/` | Antigravity | Jinja2 + API checkout giả |
| `fixtures/` | Antigravity | seed 4 shop demo |
| `backend/tests/integration/` | Antigravity | phía checker/mandate/UI |
| `backend/app/contracts/`, `docs/openapi.yaml` | **Chung, đóng băng** | đổi qua `CONTRACT_CHANGES.md` |
| `docker-compose.yml`, `pyproject.toml`, `package.json`, `agent.md`, `WORKSPLIT.md`, `docs/DECISIONS.md` | **Chị / Codex (Giai đoạn 0)** | agent khác xin đổi qua `REQUESTS.md` |

## 4. Hợp đồng chung (chốt ở Giai đoạn 0)

`backend/app/contracts/` (Pydantic) tối thiểu gồm: `RiskLevel`, `Mandate`, `PaymentIntent`, `PaymentOffer`, `OrderSnapshot`, `Violation`, `CheckerInput`, `CheckerResult`, `AuditEvent`.

`docs/openapi.yaml` tối thiểu gồm các endpoint (tên có thể chỉnh ở Giai đoạn 0, sau đó đóng băng):

| Endpoint | Chủ triển khai | Bên gọi |
|---|---|---|
| `POST /mandates/parse` (lời → luật, chưa hiệu lực) | Antigravity | UI |
| `POST /mandates/{id}/confirm`, `POST /mandates/{id}/revoke` | Codex | UI |
| `POST /intents` (agent gửi intent → trả offer + mức) | Codex | Trợ lý AI |
| `POST /checker/analyze` (nội bộ, trả `CheckerResult`) | Antigravity | Codex (`risk`) |
| `GET /offers/{id}/review` (dữ liệu dựng màn hình duyệt) | Codex | UI |
| `POST /offers/{id}/approve` (WebAuthn) | Codex | UI |
| `GET /audit` | Codex | UI |
| `GET /agents`, `POST /agents/{id}/mode` | Codex | UI |
| Shop: `GET /shops/{id}`, `GET /shops/{id}/checkout/{order}` | Antigravity | Codex (tải `OrderSnapshot`) |

Interface `LLMClient` và `CheckerInput/CheckerResult` do Giai đoạn 0 chốt để Codex gọi checker qua một **cổng** (`CheckerPort`) mà không cần biết bên trong. Trong lúc chưa có checker thật, Codex dùng một `StubCheckerPort` trả `YELLOW` (fail-safe).

## 5. Mốc làm việc

### Giai đoạn 0 — Nền chung (Codex làm, Antigravity làm song song phần không phụ thuộc)
- **Codex:** skeleton repo, `docker-compose`, schema DB + migration, `contracts/`, `openapi.yaml`, interface `LLMClient`/`CheckerPort`, CI chạy pytest. Commit lên `main`, báo chị đóng băng.
- **Antigravity (song song, chưa cần hợp đồng):** scaffold React, khung 4 template Jinja2 cho shop giả, thiết kế màn hình (ví, chat, duyệt, nhật ký).
- **Điểm đồng bộ:** chị merge Giai đoạn 0 → Antigravity rebase.

### Giai đoạn 1 — Làm song song, không phụ thuộc nhau
- **Codex:** `registry`, `offers` (ký, nonce nguyên tử), `policy` + luật, `audit` append-only, `risk` (`max(rule, llm)`, fail-safe), test bất biến 1, 3, 5, 6, 7, 9.
- **Antigravity:** `llm/` + `FakeLLMClient`, `checker/` (cách ly, schema JSON, xác minh span, tiếng Việt), `mandate/` (lời → luật), `mockshops/` + `fixtures/`, UI dùng dữ liệu mock theo `openapi.yaml`.
- **Điểm đồng bộ:** mỗi bên xong thì PR; chị merge cả hai.

### Giai đoạn 2 — Nối với nhau
- **Codex:** `approval/` + WebAuthn, endpoint `/intents`, `/offers/.../review`, thu hồi quyền; gắn checker thật thay `StubCheckerPort`; tải `OrderSnapshot` từ mock shop.
- **Antigravity:** UI gọi API thật thay mock, màn hình duyệt chỉ render dữ liệu từ `/review`, trợ lý AI soạn intent, khu vực cảnh báo hiện văn bản AI đã escape.
- **Điểm đồng bộ:** chạy tay 4 kịch bản demo cùng nhau; lỗi nằm bên nào thì bên đó sửa, lỗi ở hợp đồng thì ghi `CONTRACT_CHANGES.md`.

### Giai đoạn 3 — Nâng cao
- **Codex:** bộ đánh giá chặn đúng/chặn nhầm, so sánh có/không AI (cờ tắt checker), định danh agent (khóa mỗi agent), hạ agent về duyệt tay, latency benchmark.
- **Antigravity:** giao diện/endpoint để giám khảo tự tạo shop bẫy, sinh biến thể shop bẫy cho bộ eval (đưa qua `fixtures/` hoặc generator trong `mockshops/`), UI báo cáo eval.
- **Điểm đồng bộ:** shop bẫy mới (chưa từng thấy) phải bị chặn/cảnh báo đúng.

## 6. Cách yêu cầu việc từ bên kia

Mở/ghi vào `docs/REQUESTS.md`, mỗi yêu cầu một khối:

```
## [ID] <ngắn gọn>
- Từ: Codex | Antigravity
- Gửi: Codex | Antigravity | Chị
- Cần: <điều cần bên kia làm / cung cấp>
- Lý do: <vì sao cần>
- Chặn việc gì: <có chặn tiến độ không>
- Trạng thái: mở | đang làm | xong
```

- Bên nhận kiểm `REQUESTS.md` ở đầu mỗi mốc và khi bị chặn.
- Đừng tự "làm hộ" bằng cách sửa thư mục của bên kia, kể cả khi chỉ một dòng.

## 7. Khi hợp đồng cần đổi

Ghi vào `docs/CONTRACT_CHANGES.md`: trường/endpoint nào, đổi gì, ảnh hưởng bên nào, tương thích ngược hay không. **Chờ chị duyệt** rồi một bên (Codex) cập nhật `contracts/` + `openapi.yaml` trong một PR riêng; bên còn lại rebase.

## 8. Tiêu chí xong của mỗi bên

**Codex xong khi:** mọi bất biến an toàn có test pass; luật cứng + nonce + chữ ký + audit chạy; `/intents` → offer đúng mức; eval và latency xuất được báo cáo.

**Antigravity xong khi:** checker trả `CheckerResult` đúng schema và fail-safe khi lỗi; mandate chuyển lời thành luật và chờ xác nhận; UI chạy đủ luồng; 4 shop + shop bẫy tự tạo hoạt động; màn hình duyệt không hiện chuỗi chỉ có trong lời AI.

**Cả hai:** một lệnh `docker compose up` chạy được toàn bộ; 4 kịch bản demo đúng mức; một shop bẫy chưa từng thấy vẫn bị bắt nhờ cơ chế tổng quát.

## 9. Việc phải làm đầu mỗi phiên

1. `git fetch` + rebase từ `main`.
2. Đọc `agent.md`, `WORKSPLIT.md`, `docs/REQUESTS.md`, `docs/CONTRACT_CHANGES.md`.
3. Chỉ làm việc thuộc thư mục của mình ở mốc hiện tại.
4. Cuối phiên: chạy test của mình, commit, ghi tóm tắt ngắn vào mô tả PR (đã làm gì, còn gì, đang chờ gì từ bên kia).
