import {
  Bot,
  FileCheck2,
  KeyRound,
  ScrollText,
  ShieldCheck,
  ShieldOff,
  Wallet,
} from "lucide-react";
import type { AgentInfo, AuditEvent, Mandate, ReviewPayload } from "../types/contracts";
import { formatTimeVi, formatVnd, labelCategory } from "../utils/format";
import { RiskBadge } from "./RiskBadge";

interface WalletViewProps {
  balanceVnd: number;
  activeMandate: Mandate | null;
  agents: AgentInfo[];
  pendingReviews: ReviewPayload[];
  recentAudit: AuditEvent[];
  onNavigate: (tab: "wallet" | "assistant" | "approval" | "mandate" | "audit") => void;
  onSelectReview: (reviewId: string) => void;
  onRequestRevoke: (mandateId: string) => void;
}

export function WalletView({
  balanceVnd,
  activeMandate,
  agents,
  pendingReviews,
  recentAudit,
  onNavigate,
  onSelectReview,
  onRequestRevoke,
}: WalletViewProps) {
  return (
    <>
      <section className="wallet-hero" aria-label="Tổng quan ví MoMo giả lập">
        <div>
          <p className="wallet-balance-label">
            <Wallet size={15} aria-hidden="true" style={{ verticalAlign: "text-bottom", marginRight: "0.35rem" }} />
            Số dư ví MoMo (Giả lập)
          </p>
          <p className="wallet-balance-value">{formatVnd(balanceVnd)}</p>
          <p className="wallet-meta">
            AgentShield đang bật · AI không bao giờ tự trừ tiền · Mọi giao dịch đều qua bạn duyệt
          </p>
        </div>

        <div style={{ display: "flex", gap: "0.65rem", flexWrap: "wrap" }}>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => onNavigate("assistant")}
          >
            <Bot size={16} aria-hidden="true" />
            Nhờ trợ lý AI mua hàng
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => onNavigate("mandate")}
          >
            <FileCheck2 size={16} aria-hidden="true" />
            Quản lý ủy quyền
          </button>
        </div>
      </section>

      <div className="grid-2">
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Giấy ủy quyền đang hiệu lực</h2>
              <p className="card-subtitle">
                Chỉ luật bạn đã xác nhận mới được áp dụng cho trợ lý AI
              </p>
            </div>
            {activeMandate ? (
              <span className="risk-badge risk-badge--GREEN">
                <ShieldCheck size={14} aria-hidden="true" />
                Đang hiệu lực
              </span>
            ) : (
              <span className="risk-badge risk-badge--RED">
                <ShieldOff size={14} aria-hidden="true" />
                Đã thu hồi / Chưa có
              </span>
            )}
          </div>

          {activeMandate ? (
            <>
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
                  gap: "0.75rem",
                  marginBottom: "1rem",
                }}
              >
                <div style={{ background: "var(--bg-subtle)", padding: "0.75rem", borderRadius: "var(--radius-sm)" }}>
                  <div style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>Hạn mức / giao dịch</div>
                  <div style={{ fontWeight: 700, fontSize: "1.05rem" }}>
                    {formatVnd(activeMandate.rules.max_per_tx_vnd)}
                  </div>
                </div>
                <div style={{ background: "var(--bg-subtle)", padding: "0.75rem", borderRadius: "var(--radius-sm)" }}>
                  <div style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>Hạn mức / ngày</div>
                  <div style={{ fontWeight: 700, fontSize: "1.05rem" }}>
                    {formatVnd(activeMandate.rules.max_per_day_vnd)}
                  </div>
                </div>
              </div>

              <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap", marginBottom: "1rem" }}>
                {activeMandate.rules.allowed_categories.map((cat) => (
                  <span key={cat} className="pill-tag">
                    {labelCategory(cat)}
                  </span>
                ))}
              </div>

              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.75rem", flexWrap: "wrap" }}>
                <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                  Hết hạn: {formatTimeVi(activeMandate.rules.expires_at)}
                </span>
                <button
                  type="button"
                  className="btn btn-danger"
                  onClick={() => onRequestRevoke(activeMandate.id)}
                >
                  <ShieldOff size={15} aria-hidden="true" />
                  Thu hồi quyền ngay
                </button>
              </div>
            </>
          ) : (
            <div>
              <p style={{ margin: "0 0 0.85rem", fontSize: "0.9rem", color: "var(--text-secondary)" }}>
                Hiện chưa có giấy ủy quyền nào đang bật. Mọi đề nghị từ trợ lý AI sẽ bị giữ lại hoặc
                từ chối cho đến khi bạn tạo và xác nhận ủy quyền mới.
              </p>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => onNavigate("mandate")}
              >
                Tạo giấy ủy quyền mới
              </button>
            </div>
          )}
        </section>

        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Định danh Trợ lý AI (Ed25519)</h2>
              <p className="card-subtitle">
                Mỗi trợ lý có cặp khóa riêng; bất thường liên tiếp sẽ hạ về duyệt tay
              </p>
            </div>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
            {agents.map((agent) => (
              <div
                key={agent.agent_id}
                style={{
                  border: "1px solid var(--border-color)",
                  borderRadius: "var(--radius-sm)",
                  padding: "0.85rem",
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  gap: "0.75rem",
                  flexWrap: "wrap",
                }}
              >
                <div>
                  <div style={{ fontWeight: 600 }}>{agent.display_name}</div>
                  <div className="mono" style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                    <KeyRound size={12} aria-hidden="true" style={{ marginRight: "0.25rem", verticalAlign: "middle" }} />
                    {agent.public_key_fingerprint}
                  </div>
                </div>
                <span
                  className={`risk-badge ${
                    agent.mode === "STANDARD" ? "risk-badge--GREEN" : "risk-badge--YELLOW"
                  }`}
                >
                  {agent.mode === "STANDARD" ? "Chế độ chuẩn" : "Hạ về duyệt tay"}
                </span>
              </div>
            ))}
          </div>
        </section>
      </div>

      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Đề nghị thanh toán chờ xử lý & đã kiểm tra</h2>
            <p className="card-subtitle">
              Chọn một đề nghị để mở màn hình duyệt dựng từ dữ liệu đã xác thực
            </p>
          </div>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: "0.65rem" }}>
          {pendingReviews.map((review) => (
            <div
              key={review.id}
              style={{
                border: "1px solid var(--border-color)",
                borderRadius: "var(--radius-md)",
                padding: "0.9rem 1rem",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "1rem",
                flexWrap: "wrap",
              }}
            >
              <div>
                <div style={{ fontWeight: 600 }}>{review.scenario_label}</div>
                <div style={{ fontSize: "0.84rem", color: "var(--text-secondary)" }}>
                  {review.offer
                    ? `${review.offer.merchant_name} · ${formatVnd(review.offer.total_vnd)}`
                    : "Không phát hành PaymentOffer (đã bị luật cứng chặn)"}
                </div>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: "0.65rem" }}>
                <RiskBadge level={review.final_level} />
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => onSelectReview(review.id)}
                >
                  Mở màn hình duyệt
                </button>
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Nhật ký kiểm toán gần nhất</h2>
            <p className="card-subtitle">Ghi nhận chỉ-thêm (append-only) có chuỗi hash liên kết</p>
          </div>
          <button type="button" className="btn btn-secondary" onClick={() => onNavigate("audit")}>
            <ScrollText size={15} aria-hidden="true" />
            Xem toàn bộ nhật ký
          </button>
        </div>

        <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: "0.5rem" }}>
          {recentAudit.slice(0, 3).map((ev) => (
            <li
              key={ev.id}
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "0.75rem",
                padding: "0.65rem 0.75rem",
                borderRadius: "var(--radius-sm)",
                background: "var(--bg-subtle)",
                fontSize: "0.86rem",
                flexWrap: "wrap",
              }}
            >
              <span>{ev.summary_vi}</span>
              <span className="mono" style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>
                {formatTimeVi(ev.timestamp)}
              </span>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
