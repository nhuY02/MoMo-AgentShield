import { Bot, FileCheck2, FlaskConical, KeyRound, ShieldCheck, ShieldOff, Wallet as WalletIcon } from "lucide-react";
import type { Agent, AgentMode, DecisionSummary, Mandate, Wallet } from "../types/contracts";
import { formatTime, formatVnd, labelCategory, labelMode, labelOfferState } from "../utils/format";
import { RiskBadge } from "./RiskBadge";

interface WalletViewProps {
  wallet: Wallet;
  activeMandate: Mandate | null;
  agents: Agent[];
  decisions: DecisionSummary[];
  onGo: (tab: "assistant" | "mandate" | "lab") => void;
  onOpenDecision: (id: string) => void;
  onRequestRevoke: (mandateId: string) => void;
  onSetMode: (agentId: string, mode: AgentMode) => void;
}

export function WalletView(props: WalletViewProps) {
  const { wallet, activeMandate, agents, decisions, onGo, onOpenDecision } = props;
  return (
    <>
      <section className="wallet-hero" aria-label="Tổng quan ví thử nghiệm">
        <div>
          <p className="wallet-balance-label">
            <WalletIcon size={15} aria-hidden="true" className="icon-inline" />
            Số dư ví thử nghiệm của {wallet.display_name}
          </p>
          <p className="wallet-balance-value">{formatVnd(wallet.balance_vnd)}</p>
          <p className="wallet-meta">Tiền giả lập. Trợ lý AI soạn lệnh, AgentShield kiểm tra, bạn duyệt.</p>
        </div>
        <div className="chip-row">
          <button type="button" className="btn btn-secondary" onClick={() => onGo("assistant")}>
            <Bot size={16} aria-hidden="true" /> Giao việc cho trợ lý
          </button>
          <button type="button" className="btn btn-secondary" onClick={() => onGo("lab")}>
            <FlaskConical size={16} aria-hidden="true" /> Thử tấn công
          </button>
        </div>
      </section>

      <div className="grid-2">
        <section className="card">
          <div className="card-header">
            <h2 className="card-title">Giấy ủy quyền</h2>
            <span className={`risk-badge risk-badge--${activeMandate ? "GREEN" : "YELLOW"}`}>
              {activeMandate ? <ShieldCheck size={14} /> : <ShieldOff size={14} />}
              {activeMandate ? "Đang hiệu lực" : "Chưa có"}
            </span>
          </div>
          {activeMandate ? (
            <>
              <p className="field-value">
                {formatVnd(activeMandate.rules.per_transaction_vnd)} mỗi lần,{" "}
                {formatVnd(activeMandate.rules.daily_limit_vnd)} mỗi ngày
              </p>
              <p className="muted-text">
                {activeMandate.rules.allowed_categories.map(labelCategory).join(", ")} · hết hạn{" "}
                {formatTime(activeMandate.rules.valid_until)}
              </p>
              <button
                type="button"
                className="btn btn-danger"
                onClick={() => props.onRequestRevoke(activeMandate.id)}
              >
                <ShieldOff size={15} aria-hidden="true" /> Thu hồi quyền ngay
              </button>
            </>
          ) : (
            <>
              <p className="muted-text">
                Chưa có giấy nào đang hiệu lực nên trợ lý chưa được phép đề nghị gì.
              </p>
              <button type="button" className="btn btn-primary" onClick={() => onGo("mandate")}>
                <FileCheck2 size={15} aria-hidden="true" /> Tạo giấy ủy quyền
              </button>
            </>
          )}
        </section>

        <section className="card">
          <h2 className="card-title">Trợ lý đã kết nối</h2>
          <p className="card-subtitle">
            Mỗi trợ lý có khóa riêng. Bị chặn liên tiếp thì tự chuyển sang duyệt tay.
          </p>
          <div className="stack-sm" style={{ marginTop: "0.75rem" }}>
            {agents.map((agent) => (
              <div key={agent.id} className="review-row">
                <div>
                  <div className="field-value">{agent.display_name}</div>
                  <div className="muted-text mono">
                    <KeyRound size={12} aria-hidden="true" className="icon-inline" />
                    {agent.key_id}
                  </div>
                  <div className="muted-text">{labelMode(agent.mode)}</div>
                </div>
                <button
                  type="button"
                  className={`btn btn-small ${agent.mode === "NORMAL" ? "btn-danger" : "btn-secondary"}`}
                  onClick={() =>
                    props.onSetMode(agent.id, agent.mode === "NORMAL" ? "DISABLED" : "NORMAL")
                  }
                >
                  {agent.mode === "NORMAL" ? "Khóa trợ lý" : "Mở lại bình thường"}
                </button>
              </div>
            ))}
          </div>
        </section>
      </div>

      <section className="card">
        <h2 className="card-title">Đề nghị gần đây</h2>
        <p className="card-subtitle">Kết quả do AgentShield ghi lại, không phải lời trợ lý kể.</p>
        {decisions.length === 0 && <p className="muted-text">Chưa có đề nghị nào.</p>}
        <div className="stack-sm" style={{ marginTop: "0.75rem" }}>
          {decisions.slice(0, 10).map((item) => (
            <div key={item.id} className="review-row">
              <div>
                <div className="field-value">
                  {item.original_text ?? item.merchant_display_name ?? "Đề nghị không rõ nguồn"}
                </div>
                <div className="muted-text">
                  {item.merchant_display_name ?? "Không rõ cửa hàng"}
                  {item.total_vnd !== null ? ` · ${formatVnd(item.total_vnd)}` : ""} ·{" "}
                  {item.offer_status ? labelOfferState(item.offer_status) : "Không tạo đề nghị"}
                </div>
              </div>
              <div className="review-row-actions">
                <RiskBadge level={item.final_level} compact />
                <button
                  type="button"
                  className="btn btn-secondary btn-small"
                  onClick={() => onOpenDecision(item.id)}
                >
                  Xem
                </button>
              </div>
            </div>
          ))}
        </div>
      </section>
    </>
  );
}
