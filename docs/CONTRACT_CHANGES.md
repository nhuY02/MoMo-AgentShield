# Thay đổi hợp đồng

Trạng thái: **Giai đoạn 0 đang đề xuất; chưa được chị Ý duyệt/merge/đóng băng**.

Hợp đồng ban đầu nằm ở backend/app/contracts/ và docs/openapi.yaml. Chưa có thay đổi
sau đóng băng. Endpoint bổ sung trong đề xuất ban đầu: /wallet, /merchants, /tasks,
/offers/{id}/challenge và /webauthn/register/{options,finish} để đủ luồng người dùng.

Sau khi chị đóng băng, mỗi thay đổi phải ghi rõ trường/endpoint, nội dung thay đổi,
hai bên bị ảnh hưởng, tính tương thích và trạng thái phê duyệt. Không chỉnh hợp đồng
trước khi có chấp thuận rõ ràng.
