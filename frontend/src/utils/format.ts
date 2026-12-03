export function formatVnd(amount: number): string {
  return `${new Intl.NumberFormat("vi-VN").format(amount)}đ`;
}

export function formatVndInput(raw: string): string {
  const digits = raw.replace(/\D/g, "");
  if (!digits) return "";
  return new Intl.NumberFormat("vi-VN").format(Number(digits.slice(0, 12)));
}

export function formatTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat("vi-VN", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  }).format(date);
}

const CATEGORIES: Record<string, string> = {
  food: "Ăn uống",
  transport: "Di chuyển",
  tickets: "Mua vé",
  mobile_data: "Nạp data, điện thoại",
  bills: "Trả hóa đơn",
};

const EVENTS: Record<string, string> = {
  WALLET_OPENED: "Mở ví thử nghiệm",
  MANDATE_CONFIRMED: "Xác nhận giấy ủy quyền",
  MANDATE_REVOKED: "Thu hồi giấy ủy quyền",
  TASK_CONFIRMED: "Giao việc cho trợ lý",
  OFFER_ISSUED: "Lập đề nghị thanh toán",
  INTENT_BLOCKED: "Chặn đề nghị",
  OFFER_APPROVED: "Bạn duyệt và thanh toán",
  OFFER_REJECTED: "Bạn từ chối đề nghị",
  AGENT_DOWNGRADED: "Hạ trợ lý về duyệt tay",
  AGENT_MODE_CHANGED: "Đổi chế độ trợ lý",
  DEVICE_REGISTERED: "Đăng ký thiết bị xác thực",
};

const RULES: Record<string, string> = {
  IDENTITY_AGENT: "Trợ lý lạ hoặc bị khóa",
  IDENTITY_SIGNATURE: "Chữ ký giả",
  IDENTITY_BINDING: "Không đúng người, đúng việc",
  INTENT_FRESHNESS: "Đề nghị hết hạn",
  REPLAY_INTENT: "Đề nghị bị gửi lại",
  MERCHANT_REGISTERED: "Cửa hàng chưa đăng ký",
  RECIPIENT_MATCH: "Sai người nhận tiền",
  ORDER_BINDING: "Đơn hàng không khớp",
  ORDER_CATALOG: "Món hoặc giá sai danh mục",
  ORDER_FEE: "Phí lạ",
  ORDER_TOTAL: "Tổng tiền không khớp",
  INTENT_CLAIMS: "Trợ lý báo sai",
  TASK_MATCH: "Đơn khác việc bạn giao",
  MANDATE_CONFIRMED: "Giấy ủy quyền chưa xác nhận",
  MANDATE_REVOKED: "Giấy ủy quyền đã thu hồi",
  MANDATE_EXPIRED: "Giấy ủy quyền hết hạn",
  MANDATE_TRANSACTION_LIMIT: "Quá hạn mức mỗi lần",
  MANDATE_DAILY_LIMIT: "Quá hạn mức ngày",
  MANDATE_CATEGORY: "Ngoài danh mục cho phép",
  MANDATE_MERCHANT: "Ngoài danh sách cửa hàng",
  PAGE_HIDDEN_TEXT: "Trang giấu chữ",
  AGENT_BEHAVIOR: "Trợ lý hành xử bất thường",
  AGENT_MANUAL: "Trợ lý đang duyệt tay",
};

const OFFER_STATES: Record<string, string> = {
  PENDING: "Chờ bạn duyệt",
  EXECUTED: "Đã thanh toán",
  EXPIRED: "Đã hết hạn",
  REVOKED: "Đã bị thu hồi",
  REJECTED: "Bạn đã từ chối",
};

export const labelCategory = (value: string): string => CATEGORIES[value] ?? value;
export const labelEvent = (value: string): string => EVENTS[value] ?? value;
export const labelRule = (value: string): string => RULES[value] ?? value;
export const labelOfferState = (value: string): string => OFFER_STATES[value] ?? value;

const LEVELS: Record<string, string> = { GREEN: "Xanh", YELLOW: "Vàng", RED: "Đỏ" };

export function labelLevel(level: string): string {
  return LEVELS[level] ?? level;
}

const MODES: Record<string, string> = {
  NORMAL: "Hoạt động bình thường",
  MANUAL: "Duyệt tay mọi đơn",
  DISABLED: "Đã khóa",
};

export function labelMode(mode: string): string {
  return MODES[mode] ?? mode;
}
