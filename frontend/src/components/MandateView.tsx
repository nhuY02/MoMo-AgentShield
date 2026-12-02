import { useState } from "react";
import { CheckCircle2, FileCheck2, ShieldOff, Sparkles, XCircle } from "lucide-react";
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

export function MandateView(props: MandateViewProps) {
  const { mandates, activeId, onChanged, onRequestRevoke, onGoToAssistant } = props;
  const [text, setText] = useState(EXAMPLE);
  const [draft, setDraft] = useState<ParseResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  const run = async (work: () => Promise<void>) => {
    setBusy(true);
    setError("");
    try {
      await work();
    } catch (problem) {
      setError(messageOf(problem));
    } finally {
      setBusy(false);
    }
  };

  const parse = () =>
    run(async () => {
      setDone(false);
      setDraft(null);
      setDraft(await post<ParseResult>("/mandates/parse", { text: text.trim() }));
    });

  const confirm = (result: ParseResult) =>
    run(async () => {
      await post(`/mandates/${result.mandate.id}/confirm`, { rules_digest: result.rules_digest });
      setDraft(null);
      setDone(true);
      await onChanged();
    });

  return (
    <>
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Tạo giấy ủy quyền bằng lời</h2>
            <p className="card-subtitle">
              Nói như bình thường. AI chuyển thành luật, bạn xem lại và xác nhận thì luật mới có hiệu lực.
            </p>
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
            Bạn muốn cho trợ lý chi những gì, tối đa bao nhiêu?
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
              <Sparkles size={15} aria-hidden="true" /> {busy ? "Đang đọc…" : "Chuyển thành luật"}
            </button>
          </div>
        </form>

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
