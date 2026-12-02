import { ShieldAlert } from "lucide-react";
import type { CheckerResult, RiskLevel, Violation } from "../types/contracts";
import { labelRule } from "../utils/format";
import { RiskBadge } from "./RiskBadge";

interface WarningPanelProps {
  finalLevel: RiskLevel;
  violations: Violation[];
  checker: CheckerResult;
}

/** Everything here is plain text shown apart from the payment itself. */
export function WarningPanel({ finalLevel, violations, checker }: WarningPanelProps) {
  return (
    <>
      <section style={{ marginTop: "1rem" }} aria-label="Kết quả luật cứng">
        <h3 className="section-title">Luật cứng kiểm tra</h3>
        {violations.length === 0 ? (
          <p className="muted-text">Mọi điều kiện đều khớp.</p>
        ) : (
          <div className="stack-sm">
            {violations.map((item, index) => (
              <div key={`${item.rule_id}-${index}`} className={`violation violation--${item.level}`}>
                <div className="row-between">
                  <strong>{labelRule(item.rule_id)}</strong>
                  <RiskBadge level={item.level} compact />
                </div>
                <p>{item.message_vi}</p>
              </div>
            ))}
          </div>
        )}
      </section>

      <section
        className={`ai-warning-zone ${finalLevel === "RED" ? "ai-warning-zone--RED" : ""}`}
        style={{ marginTop: "1rem" }}
        aria-label="Nhận xét của AI"
      >
        <div className="ai-warning-header">
          <strong>
            <ShieldAlert size={16} aria-hidden="true" className="icon-inline" />
            Nhận xét của AI (chỉ để tham khảo, không phải dữ liệu thanh toán)
          </strong>
          <RiskBadge level={checker.level} compact />
        </div>
        <p className="ai-plain-text">{checker.explanation_vi}</p>
        {checker.suspicious_spans.map((span, index) => (
          <div key={index} className="suspicious-span-item">
            <code className="suspicious-quote">{span.text}</code>
            <div className="muted-text">{span.reason_vi}</div>
          </div>
        ))}
      </section>
    </>
  );
}
