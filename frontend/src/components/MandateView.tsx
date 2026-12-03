import { useEffect, useState } from "react";
import { CheckCircle2, FileCheck2, Loader2, ShieldOff, Sparkles, XCircle } from "lucide-react";
import { messageOf, post } from "../api/client";
import type { Mandate, ParseResult } from "../types/contracts";
import { formatTime, formatVnd, labelCategory } from "../utils/format";

interface MandateViewProps {
  mandates: Mandate[];
  activeId: string | null;
  onChanged: () => Promise<void>;
  onRequestRevoke: (mandateId: string) => void;
  onGoToAssistant: () => void;
}

const EXAMPLE = "Cho trợ lý chi cho ăn uống, data và hóa đơn, tối đa 150k mỗi lần, 400k mỗi ngày";

const PARSE_STEPS = [
  "Đang gửi yêu cầu tới Trợ lý AI...",
  "AI đang phân tích hạn mức, danh mục và thời hạn...",
  "Đang kiểm tra ràng buộc & đối chiếu cửa hàng mẫu...",
];

export function MandateView(props: MandateViewProps) {
  const { mandates, activeId, onChanged, onRequestRevoke, onGoToAssistant } = props;
  const [text, setText] = useState(EXAMPLE);
  const [draft, setDraft] = useState<ParseResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [busyAction, setBusyAction] = useState<"parse" | "confirm" | null>(null);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  useEffect(() => {
    if (!busy) return;
    const started = Date.now();
    const timer = window.setInterval(() => {
      setElapsedSec((Date.now() - started) / 1000);
    }, 100);
    return () => window.clearInterval(timer);
  }, [busy]);

  const run = async (action: "parse" | "confirm", work: () => Promise<void>) => {
    setElapsedSec(0);
    setBusy(true);
    setBusyAction(action);
    setError("");
    try {
      await work();
    } catch (problem) {
      setError(messageOf(problem));
    } finally {
      setBusy(false);
      setBusyAction(null);
    }
  };

  const parse = () =>
    run("parse", async () => {
      setDone(false);
      setDraft(null);
      setDraft(await post<ParseResult>("/mandates/parse", { text: text.trim() }));
    });

  const confirm = (result: ParseResult) =>
    run("confirm", async () => {
      await post(`/mandates/${result.mandate.id}/confirm`, { rules_digest: result.rules_digest });
      setDraft(null);
      setDone(true);
      await onChanged();
    });

  const stepIndex = elapsedSec < 0.9 ? 0 : elapsedSec < 2.2 ? 1 : 2;

  return (
    <>
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Tạo giấy ủy quyền</h2>
            <p className="card-subtitle">
              Nhập giới hạn bằng tiếng Việt tự nhiên. AI sẽ chuyển thành bảng luật để bạn kiểm tra
              và xác nhận trước khi có hiệu lực.
            </p>
          </div>
        </div>

        <div className="mandate-hints" aria-label="4 thông tin nên ghi trong giấy ủy quyền">
          <div className="mandate-hint-item">
            <strong>Tối đa mỗi giao dịch</strong>
            <span>Từ 2.000đ đến 50.000.000đ / lần (VD: 150.000đ)</span>
          </div>
          <div className="mandate-hint-item">
            <strong>Tối đa mỗi ngày</strong>
            <span>Từ 2.000đ đến 50.000.000đ / ngày (≥ mỗi lần)</span>
          </div>
          <div className="mandate-hint-item">
            <strong>Danh mục được phép</strong>
            <span>VD: Đặt đồ ăn, Nạp data, Gọi xe, Mua vé, Hóa đơn</span>
          </div>
          <div className="mandate-hint-item">
            <strong>Thời hạn hiệu lực</strong>
            <span>VD: trong 24 giờ (hoặc 7 ngày)</span>
          </div>
        </div>

        <form
          className="stack-md"
          onSubmit={(event) => {
            event.preventDefault();
            void parse();
          }}
        >
          <label htmlFor="mandate-input" className="field-label">
            Nhập nội dung ủy quyền cho trợ lý AI
            <span className="required-star" aria-hidden="true">*</span>
          </label>
          <textarea
            id="mandate-input"
            className="textarea-field"
            value={text}
            maxLength={2000}
            onChange={(event) => setText(event.target.value)}
          />
          <div>
            <button type="submit" className="btn btn-primary" disabled={busy || !text.trim()}>
              {busyAction === "parse" ? (
                <Loader2 size={15} className="spin" aria-hidden="true" />
              ) : (
                <Sparkles size={15} aria-hidden="true" />
              )}{" "}
              {busyAction === "parse" ? "AI đang phân tích..." : "Chuyển thành luật"}
            </button>
          </div>
        </form>

        {busyAction === "parse" && (
          <div className="ai-thinking-card" role="status" aria-live="polite">
            <div className="ai-thinking-header">
              <div className="ai-thinking-title">
                <Loader2 size={16} className="spin" aria-hidden="true" />
                <span>{PARSE_STEPS[stepIndex]}</span>
              </div>
              <span className="ai-thinking-timer mono">{elapsedSec.toFixed(1)}s</span>
            </div>
            <div className="ai-thinking-steps">
              {PARSE_STEPS.map((label, idx) => (
                <div
                  key={label}
                  className={`ai-step-pill ${
                    idx < stepIndex
                      ? "ai-step-pill--done"
                      : idx === stepIndex
                        ? "ai-step-pill--active"
                        : ""
                  }`}
                >
                  {idx + 1}. {label.replace("...", "")}
                </div>
              ))}
            </div>
            <div className="ai-skeleton-row" aria-hidden="true">
              <div className="ai-skeleton-box" />
              <div className="ai-skeleton-box" />
              <div className="ai-skeleton-box" />
              <div className="ai-skeleton-box" />
            </div>
          </div>
        )}

        {error && (
          <div role="alert" className="notice notice--error" style={{ marginTop: "1rem" }}>
            {error}
          </div>
        )}
        {done && (
          <div className="notice notice--success row-between" style={{ marginTop: "1rem" }}>
            <span>Giấy ủy quyền đã có hiệu lực.</span>
            <button type="button" className="btn btn-primary btn-small" onClick={onGoToAssistant}>
              Giao việc cho trợ lý
            </button>
          </div>
        )}

        {draft && (
          <div className="draft-mandate">
            <strong>Bản nháp, chưa có hiệu lực</strong>
            <p className="muted-text">{draft.explanation_vi}</p>
            <dl className="rule-list">
              <div>
                <dt>Mỗi lần tối đa</dt>
                <dd>{formatVnd(draft.mandate.rules.per_transaction_vnd)}</dd>
              </div>
              <div>
                <dt>Mỗi ngày tối đa</dt>
                <dd>{formatVnd(draft.mandate.rules.daily_limit_vnd)}</dd>
              </div>
              <div>
                <dt>Được chi cho</dt>
                <dd>{draft.mandate.rules.allowed_categories.map(labelCategory).join(", ")}</dd>
              </div>
              <div>
                <dt>Hết hạn</dt>
                <dd>{formatTime(draft.mandate.rules.valid_until)}</dd>
              </div>
            </dl>
            {draft.questions_vi.map((question) => (
              <p key={question} className="notice">
                {question}
              </p>
            ))}
            {draft.examples.length > 0 && (
              <>
                <div className="muted-text" style={{ marginTop: "0.75rem", fontWeight: 600 }}>
                  Ví dụ minh họa theo luật bạn vừa đặt (tự đối chiếu danh mục đối tác):
                </div>
                <ul className="example-list">
                {draft.examples.map((example) => (
                  <li key={example.text_vi}>
                    {example.allowed ? (
                      <CheckCircle2 size={15} aria-label="Trong giới hạn" color="#15803d" />
                    ) : (
                      <XCircle size={15} aria-label="Ngoài giới hạn" color="#b45309" />
                    )}
                    <span>{example.text_vi}</span>
                  </li>
                ))}
              </ul>
              </>
            )}
            <div className="row-end">
              <button type="button" className="btn btn-secondary" onClick={() => setDraft(null)}>
                Sửa lại
              </button>
              <button
                type="button"
                className="btn btn-success"
                disabled={busy}
                onClick={() => confirm(draft)}
              >
                <CheckCircle2 size={15} aria-hidden="true" /> Đúng ý tôi, cho có hiệu lực
              </button>
            </div>
          </div>
        )}
      </section>

      <section className="card">
        <h2 className="card-title">
          <FileCheck2 size={18} aria-hidden="true" className="icon-inline" /> Giấy ủy quyền của bạn
        </h2>
        <p className="card-subtitle">Thu hồi có hiệu lực ngay với mọi đề nghị chưa thanh toán.</p>
        {mandates.length === 0 && <p className="muted-text">Chưa có giấy nào.</p>}
        <div className="stack-sm" style={{ marginTop: "0.75rem" }}>
          {mandates.map((item) => (
            <div key={item.id} className="review-row">
              <div>
                <div className="field-value">
                  {formatVnd(item.rules.per_transaction_vnd)} mỗi lần,{" "}
                  {formatVnd(item.rules.daily_limit_vnd)} mỗi ngày
                </div>
                <div className="muted-text">
                  {item.rules.allowed_categories.map(labelCategory).join(", ")} · hết hạn{" "}
                  {formatTime(item.rules.valid_until)}
                </div>
              </div>
              {item.id === activeId ? (
                <button
                  type="button"
                  className="btn btn-danger btn-small"
                  onClick={() => onRequestRevoke(item.id)}
                >
                  <ShieldOff size={14} aria-hidden="true" /> Thu hồi ngay
                </button>
              ) : (
                <span className="pill-tag">
                  {item.status === "REVOKED" ? "Đã thu hồi" : "Đã hết hạn"}
                </span>
              )}
            </div>
          ))}
        </div>
      </section>
    </>
  );
}
