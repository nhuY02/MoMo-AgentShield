# Quyết định kỹ thuật

## D001 — Phạm vi hiện tại và điểm đồng bộ

Repo ban đầu chỉ có README và hai file yêu cầu chưa được theo dõi bằng Git.
Codex thực hiện Giai đoạn 0 theo WORKSPLIT; chưa vượt điểm đồng bộ sang Giai đoạn 1.
Hợp đồng hiện là **đề xuất chờ chị Ý duyệt**, chưa tự tuyên bố đóng băng.
Thay vì commit thẳng main, dùng branch `codex/core` để chị duyệt và merge theo quy tắc sở hữu.
Không sửa file thuộc Antigravity; yêu cầu triển khai ghi trong REQUESTS.md.

## D002 — Worktree bên trong workspace

Worktree Codex là `E:/MoMo-AgentShield/.worktrees/codex-core`, branch `codex/core`.
Đây là thư mục làm việc riêng, không phải checkout main. Dùng đường dẫn này thay
`E:/agentshield-codex` vì quyền ghi của phiên chỉ cấp cho `E:/MoMo-AgentShield`.
Antigravity vẫn cần worktree riêng. Không xóa hoặc thay đổi hai file yêu cầu gốc ở checkout main.

## D003 — Hợp đồng và định dạng chữ ký v1

Tiền là số nguyên VND không âm, không nhận bool, chuỗi hoặc float. Giới hạn biểu diễn
9.000.000.000.000.000 nhỏ hơn số nguyên an toàn tối đa của JavaScript; đây là giới hạn
giao thức, không phải hạn mức giao dịch. Các giới hạn độ dài/số phần tử trong schema
cũng là giới hạn tài nguyên của giao thức. Hạn mức nghiệp vụ và mức vi phạm nằm trong
`backend/policy.json`; timeout, TTL và múi giờ nằm trong Settings.

Payload intent/offer ký bằng Ed25519 trên prefix `agentshield:intent:v1\n` hoặc
`agentshield:offer:v1\n` cộng canonical JSON UTF-8: key sắp xếp, không khoảng trắng,
Unicode nguyên trạng, bao gồm null, UUID/datetime theo Pydantic JSON. Có helper dùng
chung trong contracts/canonical.py. Chữ ký/public key dùng base64url không padding.
Gateway phải tính lại byte từ payload đã lưu, không tin canonical_payload do client đưa.
Chưa triển khai ký/verify ở Giai đoạn 0; bản sao canonical trong DB là dữ liệu kiểm tra,
không thay thế việc tính lại. Không dùng float trong payload thanh toán có chữ ký.

## D004 — Nguồn tin cậy và tác vụ người dùng

Checkout được lấy phía server từ base URL trong registry; URL do agent đưa không được dùng.
Registry giữ danh mục sản phẩm, giá và phí hợp lệ độc lập với checkout để không tự tin
một khoản phí do trang bẫy khai. UserTask được người dùng xác nhận và lưu phía server qua
`POST /tasks`; intent chỉ tham chiếu task_id. Không lấy yêu cầu gốc từ lời agent.
PaymentOffer chứa tên merchant và account từ registry; OfferReview tách verified_payment
khỏi warnings. Giao diện chỉ dùng verified_payment để dựng phần thanh toán.

## D005 — Quyền duyệt, thu hồi và giới hạn

Agent gửi signed intent; cookie phiên người dùng riêng cho thao tác duyệt. Thao tác thay đổi
trạng thái của người dùng cần `X-CSRF-Token`. Cookie sẽ dùng Secure, HttpOnly, SameSite;
không có endpoint đổi chữ ký agent thành cookie người dùng. Bootstrap phiên demo và khóa
agent do seed của Antigravity cung cấp, không nhúng secret vào frontend hoặc code lõi.
Vàng cần WebAuthn user verification bắt buộc, challenge dùng một lần, gắn offer digest.
Xanh vẫn cần thao tác xác nhận rõ ràng của người dùng. Đăng ký WebAuthn cũng cần phiên.
Các endpoint hiện đều từ chối bằng 503 cho đến khi triển khai và kiểm thử đúng.

Quá hạn mức/danh mục hợp lệ được cảnh báo vàng theo kịch bản 3; người dùng có thể duyệt
giao dịch cụ thể bằng WebAuthn, không tự mở rộng mandate. Mandate draft, hết hạn hoặc thu
hồi là đỏ. Thu hồi, nonce, ledger và số dư phải khóa/kiểm tra trong transaction thực thi;
tổng chi tiêu tính theo ngày Asia/Ho_Chi_Minh và được kiểm tra lại khi duyệt.
Thông tin merchant/catalog thay đổi sau khi tạo offer phải dẫn tới từ chối và tạo offer mới.

## D006 — PostgreSQL và audit

Dùng psycopg 3 + SQL migration nhỏ, không thêm ORM/migration framework. Mỗi lần migrate
có transaction, advisory lock, checksum và phát hiện file lịch sử bị sửa/mất. Không có down
migration phá dữ liệu. Runtime là login riêng, không sở hữu bảng, không quyền DDL/DELETE/
TRUNCATE; registry chỉ đọc. Tài khoản migration không đưa vào container gateway.

Audit dùng trigger PostgreSQL chặn UPDATE/DELETE/TRUNCATE kể cả truy vấn trực tiếp.
BEFORE INSERT khóa một dòng chain head bằng FOR UPDATE; sequence, UUID, thời điểm,
previous_hash và entry_hash do DB tạo. `hash_payload` giữ nguyên chuỗi JSONB::text đã hash;
hash = SHA256(UTF8(previous_hash || hash_payload)). Dùng hàm SHA256 sẵn của PostgreSQL,
không cần extension. Runtime chỉ chèn actor_id/event_type/resource_id/data, không sửa head.
Hash chain và bản ghi rollback cùng transaction. Superuser/DB owner là biên tin cậy quản trị;
runtime không có quyền tắt trigger. Ledger cũng được bảo vệ append-only.
Không ghi khóa riêng, token phiên, dữ liệu WebAuthn bí mật vào audit.

## D007 — Khởi chạy và phụ thuộc

Docker Compose Giai đoạn 0 chạy PostgreSQL 17, migration, FastAPI và Caddy TLS nội bộ.
Chưa có frontend/shop/seed, vì thuộc Antigravity. Giao dịch chưa khả dụng; health/live chỉ
chứng minh process sống, health/ready kiểm tra kết nối DB và schema. Caddy là lớp TLS,
không thay stack ứng dụng; certificate CA cục bộ cần được máy demo tin cậy cho WebAuthn.
Không công bố HTTP gateway ra host. Port DB chỉ bind loopback, phục vụ kiểm thử cục bộ.
Mật khẩu trong .env.example/Compose chỉ là dữ liệu demo cục bộ, thay qua env khi cần.
Khi đổi mật khẩu URI cần percent-encode ký tự đặc biệt; khuyến nghị chuỗi demo chữ/số/underscore.

Dependencies được khóa bằng uv.lock; uv là công cụ đóng gói, không là thành phần nghiệp vụ.
tzdata hỗ trợ ZoneInfo trên Windows. CI chạy PostgreSQL thật và buộc không skip DB tests.
OpenAPI lưu dạng JSON (hợp lệ với YAML 1.2) để export ổn định, không cần thư viện YAML.
Kết nối DB từ Windows dùng 127.0.0.1 thay localhost để tránh chờ kết nối IPv6 khi port
Docker chỉ bind IPv4; migration cũng có connect_timeout từ Settings.
Tham chiếu triển khai: [Psycopg transaction](https://www.psycopg.org/psycopg3/docs/basic/transactions.html),
[PostgreSQL trigger](https://www.postgresql.org/docs/17/sql-createtrigger.html).

## D008 — Ví thử riêng cho từng khách, không có mật khẩu

Mỗi lần bấm "Mở ví thử nghiệm" tạo một user, một agent có khóa Ed25519 riêng và một cookie phiên
HttpOnly, SameSite=Strict. Nhiều giám khảo dùng cùng lúc không thấy dữ liệu của nhau: quyết định,
đề nghị, nhật ký và shop bẫy đều gắn user_id. CSRF token suy ra từ token phiên nên tải lại trang
vẫn dùng được. Giao diện không có ô mật khẩu, PIN hay OTP để tránh bị hiểu nhầm là trang giả mạo.

## D009 — Duyệt kỹ bằng WebAuthn, hoặc gõ lại số tiền

Giám khảo có thể không có vân tay hay Windows Hello. Đơn Vàng duyệt được bằng WebAuthn (challenge
dẫn xuất từ digest của đúng đề nghị đó) hoặc gõ lại đúng tổng tiền đã ký. Cách thứ hai buộc người
dùng đọc con số thật, và không cần nhập bí mật nào.

## D010 — AI chỉ được nâng mức, và một mình AI chỉ nâng tới Vàng

`policy.json` đặt `checker.max_level = YELLOW`. Nếu AI được tự chặn, bất kỳ ai cũng khóa được một
cửa hàng bằng cách viết một câu lệnh vào phần đánh giá. Đỏ chỉ đến từ luật cứng. Muốn AI tự chặn
thì đổi giá trị này thành RED.

`INTENT_CLAIMS` đổi từ RED sang YELLOW: số tiền và người nhận luôn lấy từ registry, nên lời khai
sai của trợ lý không làm tiền đi sai. Để Vàng thì người dùng nhìn thấy "trợ lý báo 45.000đ, đơn
thật 450.000đ" trên màn hình duyệt, đúng kịch bản trong agent.md mục 11.

## D011 — Checker gồm hai model độc lập

Model quét trang đọc nội dung không đáng tin và chỉ gắn cờ. Model soát ý định quyết định đơn có
đúng việc đã giao không, và không nhận bất kỳ chữ nào từ trang hay từ cửa hàng: tên món, tên phí
đều lấy từ registry. Hai lần gọi chạy song song; hỏng một bên thì kết quả là Vàng.
Luật `PAGE_HIDDEN_TEXT` phát hiện chữ giấu theo cấu trúc trang, nên vẫn chạy khi tắt AI.

## D012 — UserTask chốt trước khi đọc trang shop

Bước `/assistant/draft` chỉ thấy lời người dùng và registry. Người dùng xác nhận rồi `/tasks` mới
lưu. Trang shop chỉ được đọc ở `/assistant/run`, nên lệnh ẩn không sửa được việc đã giao và luật
`TASK_MATCH` luôn so với đúng ý người dùng.

## D013 — Trang shop không chung quyền với ví

`/shops/{id}` trả kèm `Content-Security-Policy: sandbox` không có allow-scripts và
allow-same-origin. Trang do giám khảo tự viết vì vậy không chạy được script và không đọc được gì
của ví, dù nằm cùng tên miền.

## D014 — Một chuỗi kết nối vẫn đủ phân quyền

Hosting PostgreSQL miễn phí thường chỉ cấp một tài khoản. Mỗi transaction chạy
`SET LOCAL ROLE agentshield_runtime`, nên runtime không sửa được registry, không xóa được gì và
không đụng được nhật ký, kể cả khi đăng nhập bằng tài khoản chủ.

## D015 — Model giả không bao giờ thay model thật

`FakeLLMClient` dùng quy tắc từ khóa, chỉ để test và chạy ngoại tuyến. Ở chế độ `provider`, hết
hạn mức thì thử model kế tiếp, hết nữa thì Vàng; không tự chuyển về model giả.
