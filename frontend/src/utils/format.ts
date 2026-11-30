export function formatVnd(amount: number): string {
  return new Intl.NumberFormat("vi-VN", {
    style: "currency",
    currency: "VND",
    maximumFractionDigits: 0,
  }).format(amount);
}

export function formatTimeVi(isoString: string): string {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) {
    return isoString;
  }
  return new Intl.DateTimeFormat("vi-VN", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  }).format(date);
}

export const CATEGORY_LABELS_VI: Record<string, string> = {
  food: "Đặt đồ ăn",
  ride: "Gọi xe",
  tickets: "Mua vé",
  telecom: "Nạp data / điện thoại",
  bills: "Thanh toán hóa đơn",
};

export function labelCategory(category: string): string {
  return CATEGORY_LABELS_VI[category] ?? category;
}
