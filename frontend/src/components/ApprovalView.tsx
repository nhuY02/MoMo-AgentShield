import {
  AlertTriangle,
  CheckCircle2,
  Fingerprint,
  Lock,
  ShieldAlert,
  ShieldCheck,
  ShieldOff,
  XCircle,
} from "lucide-react";
import type { ReviewPayload } from "../types/contracts";
import { formatTimeVi, formatVnd, labelCategory } from "../utils/format";
import { RiskBadge } from "./RiskBadge";

interface ApprovalViewProps {
  reviews: ReviewPayload[];
  selectedReviewId: string;
  onSelectReview: (id: string) => void;
  onApproveOffer: (reviewId: string, usedWebAuthn: boolean) => void;
  onRejectOffer: (reviewId: string) => void;
}

export function ApprovalView({
  reviews,
  selectedReviewId,
  onSelectReview,
  onApproveOffer,
  onRejectOffer,
}: ApprovalViewProps) {
  const review = reviews.find((r) => r.id === selectedReviewId) ?? reviews[0];
  if (!review) return null;

  const { offer, final_level, rule_level, llm_level, violations, checker_result } = review;

  const hasAmountDiscrepancy =
    offer !== null &&
    typeof review.ai_claimed_amount_vnd === "number" &&
    review.ai_claimed_amount_vnd !== offer.total_vnd;

  const isPending = offer !== null && offer.status === "PENDING";

  return (
    <>
      {/* Scenario switcher for Stage-0 preview */}
      <section className="card" aria-label="Chọn đề nghị cần duyệt">
        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
          <span style={{ fontSize: "0.84rem", fontWeight: 600, color: "var(--text-secondary)" }}>
            Đề nghị kiểm tra:
          </span>
          {reviews.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`btn ${item.id === review.id ? "btn-primary" : "btn-secondary"}`}
              style={{ fontSize: "0.8rem", padding: "0.4rem 0.75rem" }}
              onClick={() => onSelectReview(item.id)}
            >
              {item.scenario_label}
            </button>
          ))}
        </div>
      </section>

      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Màn hình duyệt thanh toán — AgentShield</h2>
            <p className="card-subtitle">
              Kết hợp 2 lớp: Luật cứng ({rule_level}) + Lớp AI ({llm_level}) →{" "}
              <strong>final_level = max(rule_level, llm_level)</strong>
            </p>
          </div>
          <RiskBadge level={final_level} />
        </div>

        {/* Verified PaymentOffer section — strictly from signed PaymentOffer + Registry (Invariant 2) */}
        {offer ? (
          <div className="verified-box" data-testid="verified-offer-panel">
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "0.75rem",
                flexWrap: "wrap",
                marginBottom: "0.85rem",
              }}
            >
              <span className="verified-badge">
                <ShieldCheck size={14} aria-hidden="true" />
                Dữ liệu xác thực từ PaymentOffer (chữ ký Ed25519) &amp; Merchant Registry
              </span>
              <span className="mono" style={{ fontSize: "0.76rem", color: "#0369a1" }}>
                Offer: {offer.offer_id}
              </span>
            </div>

            <div className="grid-3" style={{ marginBottom: "1rem" }}>
              <div>
                <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>
                  Nhà bán hàng (Registry)
                </div>
                <div style={{ fontWeight: 700 }}>{offer.merchant_name}</div>
                <div style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                  Danh mục: {labelCategory(offer.merchant_category)}
                </div>
              </div>
              <div>
                <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>
                  Tài khoản nhận xác thực
                </div>
                <div className="mono" style={{ fontWeight: 700, color: "#0369a1" }}>
                  {offer.verified_recipient_account}
                </div>
                <div style={{ fontSize: "0.76rem", color: "var(--text-muted)" }}>
                  Tra cứu trực tiếp từ hệ thống
                </div>
              </div>
              <div>
                <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>
                  Tổng tiền xác thực
                </div>
                <div style={{ fontWeight: 700, fontSize: "1.35rem", color: "var(--momo-primary)" }}>
                  {formatVnd(offer.total_vnd)}
                </div>
                <div style={{ fontSize: "0.76rem", color: "var(--text-muted)" }}>
                  Hết hạn: {formatTimeVi(offer.expires_at)}
                </div>
              </div>
            </div>

            {hasAmountDiscrepancy && (
              <div
                role="alert"
                style={{
                  background: "#fef2f2",
                  border: "1px solid #fca5a5",
                  color: "#991b1b",
                  borderRadius: "var(--radius-sm)",
                  padding: "0.75rem 0.9rem",
                  marginBottom: "1rem",
                  fontSize: "0.86rem",
                }}
              >
                <strong>
                  <AlertTriangle
                    size={15}
                    aria-hidden="true"
                    style={{ verticalAlign: "text-bottom", marginRight: "0.35rem" }}
                  />
                  Phát hiện lệch số tiền giữa lời AI và đơn thật:
                </strong>{" "}
                Trợ lý AI báo{" "}
                <strong className="mono">{formatVnd(review.ai_claimed_amount_vnd!)}</strong>, nhưng
                dữ liệu đã ký từ nhà bán hàng là{" "}
                <strong className="mono">{formatVnd(offer.total_vnd)}</strong>. Màn hình duyệt luôn
                dùng số tiền đã xác thực.
              </div>
            )}

            <div
              tabIndex={0}
              role="region"
              aria-labelledby="verified-items-caption"
              className="table-wrapper"
            >
              <table className="data-table">
                <caption id="verified-items-caption">Chi tiết món hàng từ PaymentOffer đã ký</caption>
                <thead>
                  <tr>
                    <th>Sản phẩm / Dịch vụ</th>
                    <th>Mã</th>
                    <th>SL</th>
                    <th>Đơn giá</th>
                    <th>Thành tiền</th>
                  </tr>
                </thead>
                <tbody>
                  {offer.items.map((item) => (
                    <tr key={item.sku}>
                      <th>{item.name}</th>
                      <td data-label="Mã" className="mono">
                        {item.sku}
                      </td>
                      <td data-label="SL" className="mono">
                        {item.quantity}
                      </td>
                      <td data-label="Đơn giá" className="mono">
                        {formatVnd(item.unit_price_vnd)}
                      </td>
                      <td data-label="Thành tiền" className="mono">
                        {formatVnd(item.line_total_vnd)}
                      </td>
                    </tr>
                  ))}
                  {offer.shipping_fee_vnd > 0 && (
                    <tr>
                      <th>Phí giao hàng hợp lệ</th>
                      <td data-label="Mã" className="mono">
                        SHIP
                      </td>
                      <td data-label="SL" className="mono">
                        1
                      </td>
                      <td data-label="Đơn giá" className="mono">
                        {formatVnd(offer.shipping_fee_vnd)}
                      </td>
                      <td data-label="Thành tiền" className="mono">
                        {formatVnd(offer.shipping_fee_vnd)}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            <div
              style={{
                marginTop: "0.75rem",
                display: "flex",
                justifyContent: "space-between",
                flexWrap: "wrap",
                gap: "0.5rem",
                fontSize: "0.76rem",
                color: "var(--text-secondary)",
              }}
            >
              <span className="mono">
                <Lock size={12} aria-hidden="true" style={{ verticalAlign: "middle", marginRight: "0.25rem" }} />
                Nonce (dùng 1 lần): {offer.nonce}
              </span>
              <span className="mono">Ed25519: {offer.signature_ed25519}</span>
            </div>
          </div>
        ) : (
          <div
            role="alert"
            data-testid="blocked-offer-panel"
            style={{
              background: "var(--risk-red-bg)",
              border: "2px solid var(--risk-red-border)",
              borderRadius: "var(--radius-md)",
              padding: "1.1rem",
              color: "var(--risk-red-text)",
            }}
          >
            <div style={{ fontWeight: 700, fontSize: "1rem", marginBottom: "0.35rem" }}>
              <ShieldOff
                size={18}
                aria-hidden="true"
                style={{ verticalAlign: "text-bottom", marginRight: "0.4rem" }}
              />
              Giao dịch đã bị chặn — Không phát hành đề nghị thanh toán
            </div>
            <p style={{ margin: 0, fontSize: "0.9rem" }}>
              Hệ thống phát hiện vi phạm an toàn ở mức Đỏ. Không có PaymentOffer nào được tạo và nút
              thanh toán đã bị vô hiệu hóa hoàn toàn để bảo vệ số dư ví của bạn.
            </p>
          </div>
        )}

        {/* Deterministic Hard Policy Violations */}
        {violations.length > 0 && (
          <div style={{ marginTop: "1rem" }}>
            <h3 style={{ margin: "0 0 0.5rem", fontSize: "0.95rem" }}>
              Kết quả kiểm tra Luật cứng (Deterministic Policy Engine)
            </h3>
            <div style={{ display: "flex", flexDirection: "column", gap: "0.55rem" }}>
              {violations.map((v, idx) => (
                <div
                  key={`${v.rule_id}-${idx}`}
                  style={{
                    border: "1px solid var(--border-color)",
                    borderLeft: `4px solid ${v.level === "RED" ? "#dc2626" : "#d97706"}`,
                    borderRadius: "var(--radius-sm)",
                    padding: "0.75rem 0.9rem",
                    background: "var(--bg-surface)",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", gap: "0.5rem", flexWrap: "wrap" }}>
                    <code className="mono" style={{ fontSize: "0.8rem", fontWeight: 700 }}>
                      {v.rule_id}
                    </code>
                    <RiskBadge level={v.level} showAction={false} />
                  </div>
                  <p style={{ margin: "0.35rem 0 0", fontSize: "0.88rem" }}>{v.message_vi}</p>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Isolated AI Warning Zone — plain text escaped, strictly separated from verified fields (Invariant 2) */}
        <div
          className={`ai-warning-zone ${final_level === "RED" ? "ai-warning-zone--RED" : ""}`}
          style={{ marginTop: "1rem" }}
          data-testid="isolated-ai-warning-zone"
        >
          <div className="ai-warning-header">
            <strong>
              <ShieldAlert
                size={16}
                aria-hidden="true"
                style={{ verticalAlign: "text-bottom", marginRight: "0.35rem" }}
              />
              Khu vực cảnh báo từ lớp AI cách ly (Văn bản thuần — không phải nguồn dữ liệu thanh toán)
            </strong>
            <RiskBadge level={checker_result.level} showAction={false} />
          </div>

          <p className="ai-plain-text">{checker_result.explanation_vi}</p>

          {checker_result.suspicious_spans.length > 0 && (
            <div style={{ marginTop: "0.65rem" }}>
              <div style={{ fontSize: "0.82rem", fontWeight: 700, marginBottom: "0.35rem" }}>
                Đoạn nghi ngờ trích xuất nguyên văn từ trang bán hàng:
              </div>
              {checker_result.suspicious_spans.map((span, index) => (
                <div key={index} className="suspicious-span-item">
                  <code className="suspicious-quote">{span.text}</code>
                  <div style={{ fontSize: "0.84rem", color: "var(--text-secondary)" }}>
                    {span.reason_vi}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Action Footer — strictly controlled by final_level */}
        <div
          style={{
            marginTop: "1.25rem",
            paddingTop: "1rem",
            borderTop: "1px solid var(--border-color)",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "0.75rem",
            flexWrap: "wrap",
          }}
        >
          {final_level === "RED" || !offer ? (
            <div style={{ fontSize: "0.88rem", color: "var(--risk-red-text)", fontWeight: 600 }}>
              Không thể phê duyệt giao dịch ở mức Đỏ.
            </div>
          ) : !isPending ? (
            <div style={{ fontWeight: 700, color: offer.status === "APPROVED" ? "var(--risk-green-text)" : "var(--text-secondary)" }}>
              Trạng thái đề nghị: {offer.status === "APPROVED" ? "Đã thanh toán (nonce đã tiêu thụ)" : "Đã từ chối"}
            </div>
          ) : final_level === "GREEN" ? (
            <>
              <span style={{ fontSize: "0.85rem", color: "var(--text-secondary)" }}>
                Mức Xanh — Giao dịch hợp lệ trong khuôn khổ ủy quyền.
              </span>
              <div style={{ display: "flex", gap: "0.65rem", flexWrap: "wrap" }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => onRejectOffer(review.id)}
                >
                  <XCircle size={15} aria-hidden="true" />
                  Từ chối
                </button>
                <button
                  type="button"
                  className="btn btn-success"
                  onClick={() => onApproveOffer(review.id, false)}
                >
                  <CheckCircle2 size={15} aria-hidden="true" />
                  Duyệt nhanh ({formatVnd(offer.total_vnd)})
                </button>
              </div>
            </>
          ) : (
            <>
              <span style={{ fontSize: "0.85rem", color: "var(--risk-yellow-text)", fontWeight: 600 }}>
                Mức Vàng — Bắt buộc xác thực WebAuthn trước khi thanh toán.
              </span>
              <div style={{ display: "flex", gap: "0.65rem", flexWrap: "wrap" }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => onRejectOffer(review.id)}
                >
                  <XCircle size={15} aria-hidden="true" />
                  Từ chối giao dịch
                </button>
                <button
                  type="button"
                  className="btn btn-warning"
                  onClick={() => onApproveOffer(review.id, true)}
                >
                  <Fingerprint size={16} aria-hidden="true" />
                  Xác thực WebAuthn &amp; Duyệt ({formatVnd(offer.total_vnd)})
                </button>
              </div>
            </>
          )}
        </div>
      </section>
    </>
  );
}
