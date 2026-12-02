import { useCallback, useEffect, useMemo, useState } from "react";
import { Bot, FileCheck2, FlaskConical, RotateCcw, ScrollText, Shield, ShieldCheck, ShieldOff, Wallet as WalletIcon } from "lucide-react";
import { ApiError, api, messageOf, post, setCsrfToken } from "./api/client";
import { ApprovalView } from "./components/ApprovalView";
import { AssistantView, type ChatMessage } from "./components/AssistantView";
import { AuditView } from "./components/AuditView";
import { ConfirmRevokeDialog } from "./components/ConfirmRevokeDialog";
import { LabView } from "./components/LabView";
import { MandateView } from "./components/MandateView";
import { WalletView } from "./components/WalletView";
import type { Agent, AgentMode, DecisionSummary, Mandate, SessionInfo, Wallet } from "./types/contracts";

type Tab = "wallet" | "assistant" | "approval" | "mandate" | "lab" | "audit";

interface World {
  wallet: Wallet;
  mandates: Mandate[];
  agents: Agent[];
  decisions: DecisionSummary[];
  loadedAt: number;
}

async function loadWorld(): Promise<World> {
  const [wallet, mandates, agents, decisions] = await Promise.all([
    api<Wallet>("/wallet"),
    api<{ mandates: Mandate[] }>("/mandates"),
    api<{ agents: Agent[] }>("/agents"),
    api<{ decisions: DecisionSummary[] }>("/decisions?limit=30"),
  ]);
  return {
    wallet,
    mandates: mandates.mandates,
    agents: agents.agents,
    decisions: decisions.decisions,
    loadedAt: Date.now(),
  };
}

const NAV: Array<{ key: Tab; label: string; Icon: typeof WalletIcon }> = [
  { key: "wallet", label: "Ví thử nghiệm", Icon: WalletIcon },
  { key: "mandate", label: "Giấy ủy quyền", Icon: FileCheck2 },
  { key: "assistant", label: "Trợ lý AI", Icon: Bot },
  { key: "approval", label: "Màn hình duyệt", Icon: ShieldCheck },
  { key: "lab", label: "Thử tấn công", Icon: FlaskConical },
  { key: "audit", label: "Nhật ký", Icon: ScrollText },
];

export function App() {
  const [session, setSession] = useState<SessionInfo | null>(null);
  const [world, setWorld] = useState<World | null>(null);
  const [starting, setStarting] = useState(true);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<Tab>("wallet");
  const [selected, setSelected] = useState<string | null>(null);
  const [revokeId, setRevokeId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);

  const enter = useCallback(async (info: SessionInfo) => {
    setCsrfToken(info.csrf_token);
    setWorld(await loadWorld());
    setSession(info);
  }, []);

  useEffect(() => {
    api<SessionInfo>("/session")
      .then(enter)
      .catch((problem: unknown) => {
        if (!(problem instanceof ApiError) || problem.status !== 401) setError(messageOf(problem));
      })
      .finally(() => setStarting(false));
  }, [enter]);

  const refresh = useCallback(async () => {
    try {
      setWorld(await loadWorld());
      setError("");
    } catch (problem) {
      setError(messageOf(problem));
      if (problem instanceof ApiError && problem.status === 401) setSession(null);
    }
  }, []);

  const open = async () => {
    setStarting(true);
    setError("");
    try {
      await enter(await post<SessionInfo>("/session"));
      setMessages([]);
      setSelected(null);
      setTab("mandate");
    } catch (problem) {
      setError(messageOf(problem));
    } finally {
      setStarting(false);
    }
  };

  const perform = async (work: () => Promise<unknown>) => {
    setError("");
    try {
      await work();
    } catch (problem) {
      setError(messageOf(problem));
    }
    await refresh();
  };

  const activeMandate = useMemo(() => {
    const now = world?.loadedAt ?? 0;
    return (
      world?.mandates.find(
        (item) =>
          item.status === "CONFIRMED" &&
          Date.parse(item.rules.valid_from) <= now &&
          Date.parse(item.rules.valid_until) > now
      ) ?? null
    );
  }, [world]);

  if (!session || !world) {
    return <StartScreen busy={starting} error={error} onOpen={() => void open()} />;
  }

  const pending = world.decisions.filter((item) => item.offer_status === "PENDING").length;
  const openDecision = (id: string) => {
    setSelected(id);
    setTab("approval");
  };

  return (
    <div className="app-shell">
      <aside className="sidebar" aria-label="Điều hướng chính">
        <div className="brand-header">
          <div className="brand-mark" aria-hidden="true">
            <Shield size={22} />
          </div>
          <div>
            <p className="brand-title">AgentShield</p>
            <p className="brand-subtitle">Ví thử nghiệm, không phải ví thật</p>
          </div>
        </div>
        <nav>
          <ul className="nav-list">
            {NAV.map(({ key, label, Icon }) => (
              <li key={key}>
                <button
                  type="button"
                  className="nav-btn"
                  aria-current={tab === key ? "page" : undefined}
                  onClick={() => {
                    setTab(key);
                    void refresh();
                  }}
                >
                  <span className="nav-btn-left">
                    <Icon size={18} aria-hidden="true" />
                    <span>{label}</span>
                  </span>
                  {key === "approval" && pending > 0 ? <span className="nav-count">{pending}</span> : null}
                </button>
              </li>
            ))}
          </ul>
        </nav>
        <div className="sidebar-footer">
          <strong>AI soạn lệnh, AgentShield kiểm tra, bạn duyệt</strong>
          Tiền, cửa hàng và giao dịch ở đây đều là giả lập. Đừng nhập mật khẩu hay thông tin thật.
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-slogan">
            <ShieldCheck size={18} color="#15803d" aria-hidden="true" />
            <span>
              {session.display_name}
              {session.llm_mode === "fake" ? " · đang dùng AI mô phỏng" : ""}
              {session.llm_enabled ? "" : " · lớp AI đang tắt"}
            </span>
          </div>
          <div className="topbar-actions">
            <button type="button" className="btn btn-secondary btn-small" onClick={() => void open()}>
              <RotateCcw size={14} aria-hidden="true" /> Làm lại từ đầu
            </button>
            {activeMandate && (
              <button
                type="button"
                className="btn btn-danger btn-small"
                onClick={() => setRevokeId(activeMandate.id)}
              >
                <ShieldOff size={14} aria-hidden="true" /> Thu hồi quyền
              </button>
            )}
          </div>
        </header>

        <main className="content-container">
          {error && (
            <div role="alert" className="notice notice--error">
              {error}
            </div>
          )}
          {tab === "wallet" && (
            <WalletView
              wallet={world.wallet}
              activeMandate={activeMandate}
              agents={world.agents}
              decisions={world.decisions}
              onGo={setTab}
              onOpenDecision={openDecision}
              onRequestRevoke={setRevokeId}
              onSetMode={(id: string, mode: AgentMode) =>
                void perform(() => post(`/agents/${id}/mode`, { mode }))
              }
            />
          )}
          {tab === "mandate" && (
            <MandateView
              mandates={world.mandates}
              activeId={activeMandate?.id ?? null}
              onChanged={refresh}
              onRequestRevoke={setRevokeId}
              onGoToAssistant={() => setTab("assistant")}
            />
          )}
          {tab === "assistant" && (
            <AssistantView
              messages={messages}
              setMessages={setMessages}
              hasMandate={activeMandate !== null}
              onNeedMandate={() => setTab("mandate")}
              onOpenDecision={openDecision}
              onChanged={refresh}
            />
          )}
          {tab === "approval" && (
            <ApprovalView
              decisions={world.decisions}
              selectedId={selected}
              webauthnRegistered={session.webauthn_registered}
              onSelect={setSelected}
              onChanged={refresh}
            />
          )}
          {tab === "lab" && (
            <LabView
              decisions={world.decisions}
              onChanged={refresh}
              onOpenDecision={openDecision}
              onGoToAssistant={() => setTab("assistant")}
            />
          )}
          {tab === "audit" && <AuditView />}
        </main>
      </div>

      <ConfirmRevokeDialog
        open={revokeId !== null}
        mandateId={revokeId}
        onCancel={() => setRevokeId(null)}
        onConfirm={(id) => {
          setRevokeId(null);
          void perform(() => post(`/mandates/${id}/revoke`));
        }}
      />
    </div>
  );
}

interface StartScreenProps {
  busy: boolean;
  error: string;
  onOpen: () => void;
}

function StartScreen({ busy, error, onOpen }: StartScreenProps) {
  return (
    <main className="start-screen">
      <div className="start-card">
        <div className="brand-mark" aria-hidden="true">
          <Shield size={22} />
        </div>
        <h1>AgentShield</h1>
        <p className="start-lead">AI soạn lệnh, AgentShield kiểm tra, bạn duyệt.</p>
        <ol className="start-steps">
          <li>Nói bằng lời bạn cho trợ lý AI chi những gì, tối đa bao nhiêu.</li>
          <li>Giao việc cho trợ lý. Trợ lý đọc trang bán hàng và soạn đề nghị thanh toán.</li>
          <li>AgentShield tự tra cứu người nhận, món và giá rồi mới đưa bạn duyệt.</li>
          <li>Thử tự dựng shop bẫy xem có lừa được ví không.</li>
        </ol>
        {error && (
          <div role="alert" className="notice notice--error">
            {error}
          </div>
        )}
        <button type="button" className="btn btn-primary btn-large" disabled={busy} onClick={onOpen}>
          {busy ? "Đang mở…" : "Mở ví thử nghiệm"}
        </button>
        <p className="footnote">
          Đây là bản thử nghiệm với tiền giả lập, không phải ví MoMo và không kết nối MoMo. Bạn không cần
          tài khoản, không nhập mật khẩu hay thông tin thật.
        </p>
      </div>
    </main>
  );
}

export default App;
