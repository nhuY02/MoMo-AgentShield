import { useState } from "react";
import { CheckCircle2, FileCheck2, ShieldOff, Sparkles } from "lucide-react";
import type { Mandate, MandateRule } from "../types/contracts";
import { formatTimeVi, formatVnd, labelCategory } from "../utils/format";

interface MandateViewProps {
  mandates: Mandate[];
  onConfirmMandate: (rawInstruction: string, rules: MandateRule) => void;
  onRequestRevoke: (mandateId: string) => void;
}

/**
 * Simple client-side Stage-0 preview parser (will be replaced by POST /mandates/parse in Stage 2).
 */
function parseDraftRulePreview(text: string): MandateRule {
  const normalized = text.toLowerCase();
  const categories: string[] = [];
  if (normalized.includes("ăn") || normalized.includes("cơm") || normalized.includes("food")) {
    categories.push("food");
  }
  if (normalized.includes("xe") || normalized.includes("ride")) {
    categories.push("ride");
  }
  if (normalized.includes("vé") || normalized.includes("ticket")) {
    categories.push("tickets");
  }
  if (normalized.includes("data") || normalized.includes("điện thoại") || normalized.includes("nạp")) {
    categories.push("telecom");
  }
  if (normalized.includes("hóa đơn") || normalized.includes("điện") || normalized.includes("internet")) {
    categories.push("bills");
  }

  const numbers = Array.from(text.matchAll(/(\d[\d.,]*)\s*(k|nghìn|ngàn|đ|vnd)?/gi))
    .map((m) => {
      const raw = Number(m[1].replace(/[.,]/g, ""));
      const unit = (m[2] ?? "").toLowerCase();
      if (Number.isNaN(raw)) return 0;
      if (unit === "k" || unit === "nghìn" || unit === "ngàn") return raw * 1000;
      return raw;
    })
    .filter((n) => n >= 10_000);

  const maxPerTx = numbers[0] ?? 150_000;
  const maxPerDay = numbers[1] ?? Math.max(maxPerTx * 2, 400_000);
  const expiresAt = new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString();

  return {
    max_per_tx_vnd: maxPerTx,
    max_per_day_vnd: maxPerDay,
    allowed_categories: categories.length > 0 ? categories : ["food"],
    expires_at: expiresAt,
  };
}

export function MandateView({
  mandates,
  onConfirmMandate,
  onRequestRevoke,
}: MandateViewProps) {
  const [instruction, setInstruction] = useState(
    "Cho phép trợ lý đặt đồ ăn và nạp data tối đa 150.000đ mỗi giao dịch, tối đa 400.000đ mỗi ngày trong 24 giờ."
  );
  const [draftRules, setDraftRules] = useState<MandateRule | null>(null);

  const handleParse = (e: React.FormEvent) => {
    e.preventDefault();
    if (!instruction.trim()) return;
    setDraftRules(parseDraftRulePreview(instruction));
  };

  const handleConfirm = () => {
    if (!draftRules) return;
    onConfirmMandate(instruction.trim(), draftRules);
    setDraftRules(null);
  };

  return (
    <>
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Tạo giấy ủy quyền bằng lời nói tự nhiên</h2>
            <p className="card-subtitle">
              AI chuyển câu lệnh thành luật có cấu trúc — bạn luôn kiểm tra dạng bảng và bấm xác
              nhận trước khi luật có hiệu lực.
            </p>
          </div>
        </div>

        <form onSubmit={handleParse} style={{ display: "flex", flexDirection: "column", gap: "0.85rem" }}>
          <label htmlFor="mandate-input" style={{ fontWeight: 600, fontSize: "0.88rem" }}>
            Mô tả phạm vi bạn muốn ủy quyền cho trợ lý AI
          </label>
          <textarea
            id="mandate-input"
            className="textarea-field"
            value={instruction}
            onChange={(e) => setInstruction(e.target.value)}
            placeholder="Ví dụ: Chỉ được đặt đồ ăn tối đa 100.000đ/lần, tối đa 300.000đ/ngày trong 24 giờ..."
          />
          <div>
            <button type="submit" className="btn btn-primary">
              <Sparkles size={15} aria-hidden="true" />
              Phân tích thành luật có cấu trúc
            </button>
          </div>
        </form>

        {draftRules && (
          <div
            style={{
              marginTop: "1.25rem",
              padding: "1rem",
              borderRadius: "var(--radius-md)",
              border: "2px solid var(--momo-border)",
              background: "var(--momo-soft)",
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.5rem", marginBottom: "0.75rem", flexWrap: "wrap" }}>
              <strong style={{ color: "var(--momo-primary)" }}>
                Bản nháp luật (CHƯA có hiệu lực — cần bạn xác nhận)
              </strong>
              <span className="risk-badge risk-badge--YELLOW">Chờ xác nhận</span>
            </div>

            <div
              tabIndex={0}
              role="region"
              aria-labelledby="draft-mandate-table-caption"
              className="table-wrapper"
            >
              <table className="data-table">
                <caption id="draft-mandate-table-caption">
                  Bảng luật cấu trúc trích xuất từ lời ủy quyền
                </caption>
                <thead>
                  <tr>
                    <th>Tham số luật</th>
                    <th>Giá trị áp dụng</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <th>Hạn mức mỗi giao dịch</th>
                    <td data-label="Giá trị áp dụng" className="mono">
                      {formatVnd(draftRules.max_per_tx_vnd)}
                    </td>
                  </tr>
                  <tr>
                    <th>Hạn mức lũy kế mỗi ngày</th>
                    <td data-label="Giá trị áp dụng" className="mono">
                      {formatVnd(draftRules.max_per_day_vnd)}
                    </td>
                  </tr>
                  <tr>
                    <th>Danh mục cho phép</th>
                    <td data-label="Giá trị áp dụng">
                      {draftRules.allowed_categories.map(labelCategory).join(", ")}
                    </td>
                  </tr>
                  <tr>
                    <th>Thời hạn hiệu lực</th>
                    <td data-label="Giá trị áp dụng" className="mono">
                      {formatTimeVi(draftRules.expires_at)}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div style={{ display: "flex", gap: "0.65rem", marginTop: "1rem", flexWrap: "wrap" }}>
              <button type="button" className="btn btn-success" onClick={handleConfirm}>
                <CheckCircle2 size={15} aria-hidden="true" />
                Xác nhận kích hoạt giấy ủy quyền
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setDraftRules(null)}
              >
                Hủy bản nháp
              </button>
            </div>
          </div>
        )}
      </section>

      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">
              <FileCheck2 size={18} aria-hidden="true" style={{ verticalAlign: "text-bottom", marginRight: "0.4rem" }} />
              Danh sách giấy ủy quyền
            </h2>
            <p className="card-subtitle">
              Bạn có quyền thu hồi bất kỳ lúc nào; thu hồi có hiệu lực ngay lập tức.
            </p>
          </div>
        </div>

        <div
          tabIndex={0}
          role="region"
          aria-labelledby="mandates-list-caption"
          className="table-wrapper"
        >
          <table className="data-table">
            <caption id="mandates-list-caption">Lịch sử và trạng thái giấy ủy quyền</caption>
            <thead>
              <tr>
                <th>Mã ủy quyền</th>
                <th>Hạn mức / GD</th>
                <th>Hạn mức / Ngày</th>
                <th>Danh mục</th>
                <th>Trạng thái</th>
                <th>Hành động</th>
              </tr>
            </thead>
            <tbody>
              {mandates.map((m) => (
                <tr key={m.id}>
                  <th className="mono">{m.id}</th>
                  <td data-label="Hạn mức / GD" className="mono">
                    {formatVnd(m.rules.max_per_tx_vnd)}
                  </td>
                  <td data-label="Hạn mức / Ngày" className="mono">
                    {formatVnd(m.rules.max_per_day_vnd)}
                  </td>
                  <td data-label="Danh mục">
                    {m.rules.allowed_categories.map(labelCategory).join(", ")}
                  </td>
                  <td data-label="Trạng thái">
                    <span
                      className={`risk-badge ${
                        m.status === "ACTIVE"
                          ? "risk-badge--GREEN"
                          : m.status === "REVOKED"
                            ? "risk-badge--RED"
                            : "risk-badge--YELLOW"
                      }`}
                    >
                      {m.status === "ACTIVE"
                        ? "Đang hiệu lực"
                        : m.status === "REVOKED"
                          ? "Đã thu hồi"
                          : m.status}
                    </span>
                  </td>
                  <td data-label="Hành động">
                    {m.status === "ACTIVE" ? (
                      <button
                        type="button"
                        className="btn btn-danger"
                        onClick={() => onRequestRevoke(m.id)}
                      >
                        <ShieldOff size={14} aria-hidden="true" />
                        Thu hồi ngay
                      </button>
                    ) : (
                      <span style={{ color: "var(--text-muted)", fontSize: "0.82rem" }}>
                        {m.revoked_at ? `Thu hồi lúc ${formatTimeVi(m.revoked_at)}` : "Không hoạt động"}
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
