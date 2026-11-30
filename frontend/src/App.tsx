import { useState } from "react";
import {
  Bot,
  FileCheck2,
  ScrollText,
  Shield,
  ShieldCheck,
  ShieldOff,
  Wallet,
} from "lucide-react";
import { ApprovalView } from "./components/ApprovalView";
import { AssistantView } from "./components/AssistantView";
import { AuditView } from "./components/AuditView";
import { ConfirmRevokeDialog } from "./components/ConfirmRevokeDialog";
import { MandateView } from "./components/MandateView";
import { WalletView } from "./components/WalletView";
import {
  INITIAL_AGENTS,
  INITIAL_AUDIT_EVENTS,
  INITIAL_BALANCE_VND,
  INITIAL_MANDATES,
  STAGE0_MOCK_REVIEWS,
} from "./data/mockFixtures";
import type { AuditEvent, Mandate, MandateRule, ReviewPayload } from "./types/contracts";

type TabKey = "wallet" | "assistant" | "approval" | "mandate" | "audit";

export function App() {
  const [activeTab, setActiveTab] = useState<TabKey>("wallet");
  const [balanceVnd, setBalanceVnd] = useState(INITIAL_BALANCE_VND);
  const [mandates, setMandates] = useState<Mandate[]>(INITIAL_MANDATES);
  const [reviews, setReviews] = useState<ReviewPayload[]>(STAGE0_MOCK_REVIEWS);
  const [selectedReviewId, setSelectedReviewId] = useState<string>(STAGE0_MOCK_REVIEWS[0].id);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>(INITIAL_AUDIT_EVENTS);
  const [revokeTargetId, setRevokeTargetId] = useState<string | null>(null);

  const activeMandate = mandates.find((m) => m.status === "ACTIVE") ?? null;
  const pendingCount = reviews.filter((r) => r.offer?.status === "PENDING").length;

  const appendAudit = (
    event_type: AuditEvent["event_type"],
    actor: string,
    summary_vi: string,
    risk_level?: AuditEvent["risk_level"]
  ) => {
    setAuditEvents((prev) => {
      const prevHash = prev[0]?.entry_hash ?? "0000000000000000";
      const nextHash = Math.random().toString(16).slice(2, 18).padEnd(16, "0");
      const nextEvent: AuditEvent = {
        id: `aud_${Date.now()}`,
        timestamp: new Date().toISOString(),
        event_type,
        actor,
        risk_level,
        summary_vi,
        prev_hash: prevHash,
        entry_hash: nextHash,
      };
      return [nextEvent, ...prev];
    });
  };

  const handleConfirmMandate = (rawInstruction: string, rules: MandateRule) => {
    const newId = `mnd_${Date.now().toString().slice(-6)}`;
    const now = new Date().toISOString();
    const created: Mandate = {
      id: newId,
      user_id: "user_demo_01",
      raw_instruction: rawInstruction,
      rules,
      status: "ACTIVE",
      created_at: now,
      confirmed_at: now,
      revoked_at: null,
    };
    setMandates((prev) => [
      created,
      ...prev.map((m) => (m.status === "ACTIVE" ? { ...m, status: "REVOKED" as const, revoked_at: now } : m)),
    ]);
    appendAudit(
      "MANDATE_CONFIRMED",
      "user_demo_01",
      `Người dùng xác nhận giấy ủy quyền ${newId} (${rules.max_per_tx_vnd.toLocaleString("vi-VN")}đ/GD).`,
      "GREEN"
    );
  };

  const handleConfirmRevoke = (mandateId: string) => {
    const now = new Date().toISOString();
    setMandates((prev) =>
      prev.map((m) => (m.id === mandateId ? { ...m, status: "REVOKED", revoked_at: now } : m))
    );
    setRevokeTargetId(null);
    appendAudit(
      "MANDATE_REVOKED",
      "user_demo_01",
      `Thu hồi ngay lập tức giấy ủy quyền ${mandateId}. Mọi đề nghị chưa thực thi không còn hiệu lực.`,
      "YELLOW"
    );
  };

  const handleApproveOffer = (reviewId: string, usedWebAuthn: boolean) => {
    const target = reviews.find((r) => r.id === reviewId);
    if (!target || !target.offer || target.final_level === "RED") return;
    if (target.offer.status !== "PENDING") return;

    const amount = target.offer.total_vnd;
    setBalanceVnd((b) => Math.max(0, b - amount));
    setReviews((prev) =>
      prev.map((r) =>
        r.id === reviewId && r.offer
          ? { ...r, offer: { ...r.offer, status: "APPROVED" } }
          : r
      )
    );
    appendAudit(
      "OFFER_APPROVED",
      "user_demo_01",
      `Phê duyệt ${target.offer.offer_id} (${amount.toLocaleString("vi-VN")}đ)${
        usedWebAuthn ? " qua WebAuthn" : " (duyệt nhanh)"
      } và tiêu thụ nonce ${target.offer.nonce}.`,
      target.final_level
    );
  };

  const handleRejectOffer = (reviewId: string) => {
    const target = reviews.find((r) => r.id === reviewId);
    if (!target || !target.offer) return;
    setReviews((prev) =>
      prev.map((r) =>
        r.id === reviewId && r.offer
          ? { ...r, offer: { ...r.offer, status: "REJECTED" } }
          : r
      )
    );
    appendAudit(
      "OFFER_BLOCKED",
      "user_demo_01",
      `Người dùng từ chối đề nghị ${target.offer.offer_id}.`,
      "YELLOW"
    );
  };

  const openReview = (reviewId: string) => {
    setSelectedReviewId(reviewId);
    setActiveTab("approval");
  };

  const navItems: Array<{ key: TabKey; label: string; Icon: typeof Wallet; badge?: number }> = [
    { key: "wallet", label: "Ví MoMo", Icon: Wallet },
    { key: "assistant", label: "Trợ lý AI", Icon: Bot },
    { key: "approval", label: "Màn hình duyệt", Icon: ShieldCheck, badge: pendingCount },
    { key: "mandate", label: "Ủy quyền", Icon: FileCheck2 },
    { key: "audit", label: "Nhật ký", Icon: ScrollText },
  ];

  return (
    <div className="app-shell">
      <aside className="sidebar" aria-label="Điều hướng chính">
        <div className="brand-header">
          <div className="brand-mark" aria-hidden="true">
            <Shield size={22} />
          </div>
          <div>
            <p className="brand-title">MoMo AgentShield</p>
            <p className="brand-subtitle">Giả lập bảo vệ thanh toán AI</p>
          </div>
        </div>

        <nav>
          <ul className="nav-list">
            {navItems.map(({ key, label, Icon, badge }) => (
              <li key={key}>
                <button
                  type="button"
                  className="nav-btn"
                  aria-current={activeTab === key ? "page" : undefined}
                  onClick={() => setActiveTab(key)}
                >
                  <span className="nav-btn-left">
                    <Icon size={18} aria-hidden="true" />
                    <span>{label}</span>
                  </span>
                  {badge ? <span className="nav-count">{badge}</span> : null}
                </button>
              </li>
            ))}
          </ul>
        </nav>

        <div className="sidebar-footer">
          <strong>Nguyên tắc an toàn</strong>
          AI soạn lệnh → AgentShield kiểm tra → Người dùng duyệt. AI không bao giờ tự trừ tiền.
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-slogan">
            <ShieldCheck size={18} color="#15803d" aria-hidden="true" />
            <span>
              <strong>Giai đoạn 0 (UI Preview):</strong> Dữ liệu mô phỏng theo hợp đồng AgentShield
            </span>
          </div>

          <div className="topbar-actions">
            {activeMandate && (
              <button
                type="button"
                className="btn btn-danger"
                onClick={() => setRevokeTargetId(activeMandate.id)}
              >
                <ShieldOff size={15} aria-hidden="true" />
                Thu hồi ủy quyền khẩn cấp
              </button>
            )}
          </div>
        </header>

        <main className="content-container">
          {activeTab === "wallet" && (
            <WalletView
              balanceVnd={balanceVnd}
              activeMandate={activeMandate}
              agents={INITIAL_AGENTS}
              pendingReviews={reviews}
              recentAudit={auditEvents}
              onNavigate={setActiveTab}
              onSelectReview={openReview}
              onRequestRevoke={(id) => setRevokeTargetId(id)}
            />
          )}

          {activeTab === "assistant" && (
            <AssistantView reviews={reviews} onOpenReview={openReview} />
          )}

          {activeTab === "approval" && (
            <ApprovalView
              reviews={reviews}
              selectedReviewId={selectedReviewId}
              onSelectReview={setSelectedReviewId}
              onApproveOffer={handleApproveOffer}
              onRejectOffer={handleRejectOffer}
            />
          )}

          {activeTab === "mandate" && (
            <MandateView
              mandates={mandates}
              onConfirmMandate={handleConfirmMandate}
              onRequestRevoke={(id) => setRevokeTargetId(id)}
            />
          )}

          {activeTab === "audit" && <AuditView events={auditEvents} />}
        </main>
      </div>

      <ConfirmRevokeDialog
        open={revokeTargetId !== null}
        mandateId={revokeTargetId}
        onCancel={() => setRevokeTargetId(null)}
        onConfirm={handleConfirmRevoke}
      />
    </div>
  );
}

export default App;
