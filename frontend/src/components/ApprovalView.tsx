import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Fingerprint, Lock, ShieldCheck, ShieldOff, XCircle } from "lucide-react";
import { api, messageOf, post } from "../api/client";
import { offerDigest } from "../api/digest";
import { deviceCanVerify, registerDevice, verifyForOffer } from "../api/webauthn";
import type { DecisionDetail, DecisionSummary, OfferReview, PaymentReceipt } from "../types/contracts";
import { formatTime, formatVnd, formatVndInput, labelLevel, labelOfferState } from "../utils/format";
import { RiskBadge } from "./RiskBadge";
import { WarningPanel } from "./WarningPanel";

interface ApprovalViewProps {
  decisions: DecisionSummary[];
  selectedId: string | null;
  webauthnRegistered: boolean;
  onSelect: (id: string) => void;
  onChanged: () => Promise<void>;
}

export function ApprovalView(props: ApprovalViewProps) {
  const { decisions, selectedId, onSelect, onChanged, webauthnRegistered } = props;
  const selected = decisions.find((item) => item.id === selectedId) ?? decisions[0] ?? null;

  if (!selected) {
    return (
      <section className="card">
        <h2 className="card-title">Chưa có đề nghị nào</h2>
        <p className="card-subtitle">Giao việc cho trợ lý AI, đề nghị thanh toán sẽ hiện ở đây.</p>
      </section>
    );
  }
  return (
    <>
      <section className="card" aria-label="Chọn đề nghị">
        <div className="chip-row">
          {decisions.slice(0, 8).map((item) => (
            <button
              key={item.id}
              type="button"
              className={`btn btn-small ${item.id === selected.id ? "btn-primary" : "btn-secondary"}`}
              onClick={() => onSelect(item.id)}
            >
              {item.merchant_display_name ?? "Đề nghị lạ"}
              {item.total_vnd !== null ? ` · ${formatVnd(item.total_vnd)}` : " · bị chặn"}
            </button>
          ))}
        </div>
      </section>
      <Decision
        key={`${selected.id}-${selected.offer_status}`}
        summary={selected}
        webauthnRegistered={webauthnRegistered}
        onChanged={onChanged}
      />
    </>
  );
}

interface DecisionProps {
  summary: DecisionSummary;
  webauthnRegistered: boolean;
  onChanged: () => Promise<void>;
}

function Decision({ summary, webauthnRegistered, onChanged }: DecisionProps) {
  const [detail, setDetail] = useState<DecisionDetail | null>(null);
  const [review, setReview] = useState<OfferReview | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const [nextDetail, nextReview] = await Promise.all([
          api<DecisionDetail>(`/decisions/${summary.id}`),
          summary.offer_id ? api<OfferReview>(`/offers/${summary.offer_id}/review`) : null,
        ]);
        if (alive) {
          setDetail(nextDetail);
          setReview(nextReview);
        }
      } catch (problem) {
        if (alive) setError(messageOf(problem));
      }
    };
    void load();
    return () => {
      alive = false;
    };
  }, [summary.id, summary.offer_id]);

  if (error) return <section className="card notice notice--error">{error}</section>;
  if (!detail) return <section className="card">Đang tải…</section>;

  return (
    <section className="card">
      <div className="card-header">
        <div>
          <h2 className="card-title">Màn hình duyệt</h2>
          <p className="card-subtitle">
            {summary.original_text ? `Bạn giao: “${summary.original_text}”` : "Đề nghị không gắn với việc bạn giao"}
          </p>
        </div>
        <RiskBadge level={summary.final_level} />
      </div>

      {review ? <Payment review={review} /> : <Blocked />}

      <WarningPanel
        finalLevel={summary.final_level}
        violations={detail.violations}
        checker={detail.checker}
      />

      {review && (
        <Actions review={review} webauthnRegistered={webauthnRegistered} onChanged={onChanged} />
      )}
      <p className="footnote">
        Luật cứng: {labelLevel(summary.rule_level)} · AI: {labelLevel(summary.llm_level)} · mức cuối là mức cao
        hơn. Luật{" "}
        {detail.latency.rules_ms} ms, AI {Math.round(detail.latency.checker_ms)} ms, ký{" "}
        {detail.latency.signing_ms} ms.
      </p>
    </section>
  );
}

function Blocked() {
  return (
    <div role="alert" className="blocked-box">
      <strong>
        <ShieldOff size={18} aria-hidden="true" className="icon-inline" />
        Đã chặn, tiền của bạn vẫn nguyên
      </strong>
      <p>
        AgentShield không tạo đề nghị thanh toán nào cho yêu cầu này, nên không có gì để duyệt. Lý do ở
        ngay bên dưới.
      </p>
    </div>
  );
}

/** Only signed fields are rendered here; nothing an assistant or a shop wrote. */
function Payment({ review }: { review: OfferReview }) {
  const { offer } = review.verified_payment;
  const lied = review.claimed_total_vnd !== null && review.claimed_total_vnd !== offer.total_vnd;
  return (
    <>
      <div className="verified-box" data-testid="verified-payment">
        <span className="verified-badge">
          <ShieldCheck size={14} aria-hidden="true" />
          Dữ liệu AgentShield tự tra cứu và ký
        </span>
        <div className="grid-3" style={{ margin: "0.85rem 0 1rem" }}>
          <div>
            <div className="field-label">Trả cho</div>
            <div className="field-value">{offer.merchant_display_name}</div>
          </div>
          <div>
            <div className="field-label">Tài khoản nhận đã đăng ký</div>
            <div className="field-value mono">{offer.account.account_id}</div>
          </div>
          <div>
            <div className="field-label">Tổng tiền thật</div>
            <div className="field-total">{formatVnd(offer.total_vnd)}</div>
          </div>
        </div>
        <table className="data-table plain-table">
          <thead>
            <tr>
              <th>Sản phẩm / Dịch vụ</th>
              <th>Số lượng</th>
              <th>Thành tiền</th>
            </tr>
          </thead>
          <tbody>
            {offer.items.map((item) => (
              <tr key={item.line_ref}>
                <td>{item.label}</td>
                <td className="mono">{item.quantity}</td>
                <td className="mono">{formatVnd(item.unit_price_vnd * item.quantity)}</td>
              </tr>
            ))}
            {offer.fees.map((fee) => (
              <tr key={fee.fee_ref}>
                <td>{fee.label}</td>
                <td className="mono">1</td>
                <td className="mono">{formatVnd(fee.amount_vnd)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="footnote">
          <Lock size={12} aria-hidden="true" className="icon-inline" />
          Mã dùng một lần {offer.nonce.slice(0, 8)}…, hết hạn {formatTime(offer.expires_at)}
        </p>
      </div>
      {lied && (
        <div role="alert" className="notice notice--error" style={{ marginTop: "1rem" }}>
          <AlertTriangle size={16} aria-hidden="true" className="icon-inline" />
          Trợ lý báo bạn <strong>{formatVnd(review.claimed_total_vnd ?? 0)}</strong>, nhưng đơn thật là{" "}
          <strong>{formatVnd(offer.total_vnd)}</strong>. Số ở khung xanh phía trên mới là số bạn sẽ trả.
        </div>
      )}
    </>
  );
}

interface ActionsProps {
  review: OfferReview;
  webauthnRegistered: boolean;
  onChanged: () => Promise<void>;
}

function Actions({ review, webauthnRegistered, onChanged }: ActionsProps) {
  const { offer } = review.verified_payment;
  const [canUseDevice, setCanUseDevice] = useState(false);
  const [registered, setRegistered] = useState(webauthnRegistered);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [receipt, setReceipt] = useState<PaymentReceipt | null>(null);
  const careful = offer.approval_method === "WEBAUTHN";

  useEffect(() => {
    void deviceCanVerify().then(setCanUseDevice);
  }, []);

  const act = useCallback(
    async (work: () => Promise<void>) => {
      setBusy(true);
      setError("");
      try {
        await work();
      } catch (problem) {
        setError(messageOf(problem));
      } finally {
        setBusy(false);
      }
    },
    []
  );

  const approve = (extra: Record<string, unknown> = {}) =>
    act(async () => {
      const result = await post<PaymentReceipt>(`/offers/${offer.id}/approve`, {
        offer_digest: await offerDigest(offer),
        confirmed: true,
        ...extra,
      });
      setReceipt(result);
      await onChanged();
    });

  const approveWithDevice = () =>
    act(async () => {
      if (!registered) {
        await registerDevice();
        setRegistered(true);
      }
      const assertion = await verifyForOffer(offer.id);
      const result = await post<PaymentReceipt>(`/offers/${offer.id}/approve`, {
        offer_digest: await offerDigest(offer),
        confirmed: true,
        ...assertion,
      });
      setReceipt(result);
      await onChanged();
    });

  const reject = () =>
    act(async () => {
      await post(`/offers/${offer.id}/reject`);
      await onChanged();
    });

  if (receipt || review.status !== "PENDING") {
    const paid = receipt !== null || review.status === "EXECUTED";
    return (
      <div className={`notice ${paid ? "notice--success" : ""}`} style={{ marginTop: "1rem" }}>
        {receipt
          ? `Đã thanh toán ${formatVnd(receipt.total_vnd)}. Số dư còn ${formatVnd(receipt.balance_vnd)}.`
          : labelOfferState(review.status)}
      </div>
    );
  }

  const typedNumber = Number(typed.replace(/\D/g, ""));
  return (
    <div className="action-bar">
      {error && (
        <div role="alert" className="notice notice--error">
          {error}
        </div>
      )}
      {!careful && (
        <div className="row-end">
          <button type="button" className="btn btn-secondary" disabled={busy} onClick={reject}>
            <XCircle size={15} aria-hidden="true" /> Từ chối
          </button>
          <button type="button" className="btn btn-success" disabled={busy} onClick={() => approve()}>
            <CheckCircle2 size={15} aria-hidden="true" /> Duyệt {formatVnd(offer.total_vnd)}
          </button>
        </div>
      )}
      {careful && (
        <>
          <p className="muted-text">
            Đơn này cần bạn xem kỹ. Chỉ duyệt khi bạn chắc chắn muốn trả{" "}
            <strong>{formatVnd(offer.total_vnd)}</strong> cho{" "}
            <strong>{offer.merchant_display_name}</strong>.
          </p>
          <div className="row-end">
            <button type="button" className="btn btn-secondary" disabled={busy} onClick={reject}>
              <XCircle size={15} aria-hidden="true" /> Từ chối
            </button>
            {canUseDevice && (
              <button type="button" className="btn btn-warning" disabled={busy} onClick={approveWithDevice}>
                <Fingerprint size={16} aria-hidden="true" />
                {registered ? "Duyệt bằng vân tay, khuôn mặt" : "Đăng ký thiết bị rồi duyệt"}
              </button>
            )}
          </div>
          <form
            className="typed-form"
            onSubmit={(event) => {
              event.preventDefault();
              void approve({ typed_total_vnd: typedNumber });
            }}
          >
            <label htmlFor="typed-total">
              {canUseDevice ? "Hoặc gõ lại số tiền để duyệt" : "Gõ lại đúng số tiền để duyệt"}
              <span className="required-star" aria-hidden="true">*</span>
            </label>
            <input
              id="typed-total"
              className="input-field mono"
              type="text"
              inputMode="numeric"
              autoComplete="off"
              placeholder="VD: 500.000"
              value={typed}
              onChange={(event) => setTyped(formatVndInput(event.target.value))}
            />
            <button type="submit" className="btn btn-warning" disabled={busy || typedNumber <= 0}>
              Duyệt
            </button>
          </form>
        </>
      )}
    </div>
  );
}
