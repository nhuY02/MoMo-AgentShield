import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Bot,
  Check,
  Eye,
  EyeOff,
  FileCheck2,
  FlaskConical,
  KeyRound,
  Lock,
  LogOut,
  Mail,
  RotateCcw,
  ScrollText,
  Shield,
  ShieldCheck,
  ShieldOff,
  Sparkles,
  User as UserIcon,
  Wallet as WalletIcon,
} from "lucide-react";
import { ApiError, api, messageOf, post, setCsrfToken } from "./api/client";
import { ApprovalView } from "./components/ApprovalView";
import { AssistantView, type ChatMessage } from "./components/AssistantView";
import { AuditView } from "./components/AuditView";
import { ConfirmRevokeDialog } from "./components/ConfirmRevokeDialog";
import { LabView } from "./components/LabView";
import { MandateView } from "./components/MandateView";
import { WalletView } from "./components/WalletView";
import type { Agent, AgentMode, DecisionSummary, Mandate, SessionInfo, Wallet } from "./types/contracts";
import { evaluatePassword } from "./utils/passwordPolicy";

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
  const [checkingSession, setCheckingSession] = useState(true);
  const [starting, setStarting] = useState(false);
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
      .then((info) => enter(info))
      .catch((problem: unknown) => {
        if (!(problem instanceof ApiError) || problem.status !== 401) setError(messageOf(problem));
      })
      .finally(() => setCheckingSession(false));
  }, [enter]);

  const refresh = useCallback(async (preserveError = false) => {
    try {
      setWorld(await loadWorld());
      if (!preserveError) setError("");
    } catch (problem) {
      setError(messageOf(problem));
      if (problem instanceof ApiError && problem.status === 401) {
        setSession(null);
      }
    }
  }, []);

  const openGuest = async () => {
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

  const handleLogin = async (email: string, password: string): Promise<"ok" | "verify" | "error"> => {
    setStarting(true);
    setError("");
    try {
      await enter(await post<SessionInfo>("/auth/login", { email, password }));
      setSelected(null);
      setTab("wallet");
      return "ok";
    } catch (problem) {
      setError(messageOf(problem));
      if (problem instanceof ApiError && problem.status === 403) {
        return "verify";
      }
      return "error";
    } finally {
      setStarting(false);
    }
  };

  const handleRegister = async (
    displayName: string,
    email: string,
    password: string
  ): Promise<string | null> => {
    setStarting(true);
    setError("");
    try {
      const res = await post<{ status: string; email: string; message_vi: string }>(
        "/auth/register",
        { display_name: displayName, email, password }
      );
      return res.message_vi;
    } catch (problem) {
      setError(messageOf(problem));
      return null;
    } finally {
      setStarting(false);
    }
  };

  const handleVerifyEmail = async (email: string, code: string): Promise<string | null> => {
    setStarting(true);
    setError("");
    try {
      const res = await post<{ message_vi: string }>("/auth/verify-email", { email, code });
      await new Promise((resolve) => window.setTimeout(resolve, 1100));
      return res.message_vi;
    } catch (problem) {
      setError(messageOf(problem));
      return null;
    } finally {
      setStarting(false);
    }
  };

  const handleResendVerification = async (email: string): Promise<string | null> => {
    setStarting(true);
    setError("");
    try {
      const res = await post<{ message_vi: string }>("/auth/resend-verification", { email });
      return res.message_vi;
    } catch (problem) {
      setError(messageOf(problem));
      return null;
    } finally {
      setStarting(false);
    }
  };

  const handleForgotPassword = async (email: string): Promise<string | null> => {
    setStarting(true);
    setError("");
    try {
      const res = await post<{ message_vi: string }>("/auth/forgot-password", { email });
      return res.message_vi;
    } catch (problem) {
      setError(messageOf(problem));
      return null;
    } finally {
      setStarting(false);
    }
  };

  const handleResetPassword = async (
    email: string,
    code: string,
    newPassword: string
  ): Promise<string | null> => {
    setStarting(true);
    setError("");
    try {
      const res = await post<{ message_vi: string }>("/auth/reset-password", {
        email,
        code,
        new_password: newPassword,
      });
      return res.message_vi;
    } catch (problem) {
      setError(messageOf(problem));
      return null;
    } finally {
      setStarting(false);
    }
  };

  const handleLogout = async () => {
    try {
      await post("/auth/logout");
    } catch {
      // Ignore logout errors
    }
    setCsrfToken("");
    setSession(null);
    setWorld(null);
    setMessages([]);
    setSelected(null);
    setError("");
  };

  const perform = async (work: () => Promise<unknown>) => {
    setError("");
    let failed = false;
    try {
      await work();
    } catch (problem) {
      failed = true;
      setError(messageOf(problem));
    }
    await refresh(failed);
  };

  const activeMandate = useMemo(() => {
    if (!world) return null;
    const now = world.loadedAt;
    const skewMs = 5 * 60 * 1000;
    return (
      world.mandates.find(
        (item) =>
          item.status === "CONFIRMED" &&
          Date.parse(item.rules.valid_from) <= now + skewMs &&
          Date.parse(item.rules.valid_until) > now - skewMs
      ) ?? null
    );
  }, [world]);

  if (checkingSession) {
    return (
      <main className="start-screen">
        <div className="muted-text">Đang tải phiên làm việc...</div>
      </main>
    );
  }

  if (!session || !world) {
    return (
      <StartScreen
        busy={starting}
        error={error}
        clearError={() => setError("")}
        onLogin={handleLogin}
        onRegister={handleRegister}
        onVerifyEmail={handleVerifyEmail}
        onResendVerification={handleResendVerification}
        onForgotPassword={handleForgotPassword}
        onResetPassword={handleResetPassword}
        onOpenGuest={() => void openGuest()}
      />
    );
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
            <button type="button" className="btn btn-secondary btn-small" onClick={() => void openGuest()}>
              <RotateCcw size={14} aria-hidden="true" /> Ví thử mới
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
            <button type="button" className="btn btn-secondary btn-small" onClick={() => void handleLogout()}>
              <LogOut size={14} aria-hidden="true" /> Đăng xuất
            </button>
          </div>
        </header>

        <main
          className={`content-container ${tab === "assistant" ? "content-container--full" : ""}`}
        >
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
              key={session.user_id}
              userId={session.user_id}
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
  clearError: () => void;
  onLogin: (email: string, password: string) => Promise<"ok" | "verify" | "error">;
  onRegister: (displayName: string, email: string, password: string) => Promise<string | null>;
  onVerifyEmail: (email: string, code: string) => Promise<string | null>;
  onResendVerification: (email: string) => Promise<string | null>;
  onForgotPassword: (email: string) => Promise<string | null>;
  onResetPassword: (email: string, code: string, newPassword: string) => Promise<string | null>;
  onOpenGuest: () => void;
}

type AuthScreenMode = "login" | "register" | "verify" | "forgot" | "reset";

function PasswordChecklist({ value }: { value: string }) {
  const c = evaluatePassword(value);
  const items: Array<[boolean, string]> = [
    [c.length, "≥ 8 ký tự"],
    [c.upper, "Chữ hoa"],
    [c.lower, "Chữ thường"],
    [c.digit, "Số"],
    [c.special, "Ký tự đặc biệt"],
  ];
  return (
    <div className="pw-checklist" aria-label="Yêu cầu mật khẩu">
      {items.map(([ok, label]) => (
        <span key={label} className={`pw-chip ${ok ? "pw-chip--ok" : ""}`}>
          {ok && <Check size={11} aria-hidden="true" />}
          {label}
        </span>
      ))}
    </div>
  );
}

function StartScreen({
  busy,
  error,
  clearError,
  onLogin,
  onRegister,
  onVerifyEmail,
  onResendVerification,
  onForgotPassword,
  onResetPassword,
  onOpenGuest,
}: StartScreenProps) {
  const [mode, setMode] = useState<AuthScreenMode>("login");
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [infoNotice, setInfoNotice] = useState("");
  const [verifyingTransition, setVerifyingTransition] = useState(false);

  const switchMode = (next: AuthScreenMode) => {
    clearError();
    setInfoNotice("");
    setMode(next);
  };

  const pwChecks = evaluatePassword(password);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setInfoNotice("");

    if (mode === "login") {
      const outcome = await onLogin(email, password);
      if (outcome === "verify") {
        setCode("");
        setMode("verify");
      }
      return;
    }

    if (mode === "register") {
      const msg = await onRegister(displayName, email, password);
      if (msg) {
        setInfoNotice(msg);
        setCode("");
        setMode("verify");
      }
      return;
    }

    if (mode === "verify") {
      setVerifyingTransition(true);
      const msg = await onVerifyEmail(email, code);
      setVerifyingTransition(false);
      if (msg) {
        setInfoNotice(msg);
        setCode("");
        setPassword("");
        setMode("login");
      }
      return;
    }

    if (mode === "forgot") {
      const msg = await onForgotPassword(email);
      if (msg) {
        setInfoNotice(msg);
        setCode("");
        setPassword("");
        setMode("reset");
      }
      return;
    }

    if (mode === "reset") {
      const msg = await onResetPassword(email, code, password);
      if (msg) {
        setInfoNotice(msg);
        setCode("");
        setPassword("");
        setMode("login");
      }
    }
  };

  return (
    <main className="start-screen">
      <div className="start-shell">
        <section className="start-hero" aria-label="Giới thiệu MoMo AgentShield">
          <div className="start-brand-pill">
            <Shield size={16} aria-hidden="true" />
            <span>MoMo AgentShield</span>
          </div>

          <h1 className="start-hero-title">
            Trợ lý AI mua hộ.
            <br />
            Bạn luôn giữ quyền chốt tiền.
          </h1>
          <p className="start-hero-subtitle">
            Lớp bảo vệ đặt ngay trước bước xác nhận thanh toán, đảm bảo dù AI bị trang web lừa thì
            tiền trong ví vẫn không đi sai chỗ.
          </p>

          <div className="start-flow-strip" aria-label="Quy trình bảo vệ 3 bước">
            <span className="start-flow-step">1. AI soạn lệnh</span>
            <ArrowRight size={14} aria-hidden="true" />
            <span className="start-flow-step">2. AgentShield kiểm tra</span>
            <ArrowRight size={14} aria-hidden="true" />
            <span className="start-flow-step">3. Bạn duyệt</span>
          </div>

          <div className="start-guarantees">
            <div className="start-guarantee-item">
              <Sparkles size={16} aria-hidden="true" />
              <span>2 lớp độc lập: Luật cứng + AI cách ly</span>
            </div>
            <div className="start-guarantee-item">
              <Lock size={16} aria-hidden="true" />
              <span>Màn hình duyệt dựng từ dữ liệu đã ký xác thực</span>
            </div>
            <div className="start-guarantee-item">
              <ShieldOff size={16} aria-hidden="true" />
              <span>Thu hồi quyền trợ lý ngay lập tức bất kỳ lúc nào</span>
            </div>
          </div>
        </section>

        <section className="start-panel" aria-label="Đăng nhập hoặc đăng ký tài khoản">
          {(mode === "login" || mode === "register") ? (
            <div className="auth-tabs" role="tablist" aria-label="Chọn đăng nhập hoặc đăng ký">
              <button
                type="button"
                role="tab"
                aria-selected={mode === "login"}
                className={`auth-tab ${mode === "login" ? "auth-tab--active" : ""}`}
                onClick={() => switchMode("login")}
              >
                Đăng nhập
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={mode === "register"}
                className={`auth-tab ${mode === "register" ? "auth-tab--active" : ""}`}
                onClick={() => switchMode("register")}
              >
                Đăng ký
              </button>
            </div>
          ) : (
            <button
              type="button"
              className="auth-back-link"
              onClick={() => switchMode("login")}
            >
              <ArrowLeft size={14} aria-hidden="true" /> Quay lại đăng nhập
            </button>
          )}

          <div>
            <h2 className="start-panel-title" style={{ marginTop: 0 }}>
              {mode === "login"
                ? "Chào mừng bạn trở lại"
                : mode === "register"
                  ? "Tạo tài khoản ví thử nghiệm"
                  : mode === "verify"
                    ? "Xác thực địa chỉ email"
                    : mode === "forgot"
                      ? "Quên mật khẩu"
                      : "Đặt lại mật khẩu mới"}
            </h2>
            <p className="start-panel-desc">
              {mode === "login"
                ? "Đăng nhập để tiếp tục sử dụng ví mô phỏng, giấy ủy quyền và lịch sử giao dịch."
                : mode === "register"
                  ? "Mỗi tài khoản có sẵn ví 3.450.000đ và trợ lý AI riêng (cần xác thực email 6 số)."
                  : mode === "verify"
                    ? `Nhập mã xác thực 6 chữ số đã gửi tới ${email || "email của bạn"}.`
                    : mode === "forgot"
                      ? "Nhập email đã đăng ký, hệ thống sẽ gửi mã 6 số để bạn đặt lại mật khẩu."
                      : `Nhập mã 6 số trong email ${email} và mật khẩu mới của bạn.`}
            </p>
          </div>

          {verifyingTransition && (
            <div role="status" className="verify-transition-card">
              <div className="verify-transition-row">
                <Check size={16} aria-hidden="true" />
                <span>Đang xác thực mã &amp; khởi tạo ví của bạn...</span>
              </div>
              <div className="verify-progress-track" aria-hidden="true">
                <div className="verify-progress-fill" />
              </div>
            </div>
          )}

          {infoNotice && !verifyingTransition && (
            <div role="status" className="notice notice--success">
              {infoNotice}
            </div>
          )}

          {error && (
            <div role="alert" className="notice notice--error">
              {error}
            </div>
          )}

          <form className="auth-form" onSubmit={(e) => void handleSubmit(e)}>
            {mode === "register" && (
              <div className="auth-field">
                <label htmlFor="auth-name" className="auth-label">
                  Tên hiển thị<span className="required-star" aria-hidden="true">*</span>
                </label>
                <div className="auth-input-wrap">
                  <UserIcon size={16} className="auth-input-icon" aria-hidden="true" />
                  <input
                    id="auth-name"
                    type="text"
                    className="auth-input"
                    required
                    maxLength={80}
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    placeholder="VD: Nguyễn Minh Anh"
                  />
                </div>
              </div>
            )}

            <div className="auth-field">
              <label htmlFor="auth-email" className="auth-label">
                Email<span className="required-star" aria-hidden="true">*</span>
              </label>
              <div className="auth-input-wrap">
                <Mail size={16} className="auth-input-icon" aria-hidden="true" />
                <input
                  id="auth-email"
                  type="email"
                  className="auth-input"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="ban@example.com"
                />
              </div>
            </div>

            {(mode === "verify" || mode === "reset") && (
              <div className="auth-field">
                <div className="auth-label-row">
                  <label htmlFor="auth-code" className="auth-label">
                    Mã xác thực 6 số (gửi qua email)<span className="required-star" aria-hidden="true">*</span>
                  </label>
                  {mode === "verify" && (
                    <button
                      type="button"
                      className="auth-inline-link"
                      disabled={busy || !email}
                      onClick={() =>
                        void onResendVerification(email).then((msg) => {
                          if (msg) setInfoNotice(msg);
                        })
                      }
                    >
                      Gửi lại mã
                    </button>
                  )}
                </div>
                <div className="auth-input-wrap">
                  <KeyRound size={16} className="auth-input-icon" aria-hidden="true" />
                  <input
                    id="auth-code"
                    type="text"
                    inputMode="numeric"
                    pattern="\d{6}"
                    maxLength={6}
                    className="auth-input mono"
                    required
                    value={code}
                    onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                    placeholder="Nhập 6 chữ số"
                  />
                </div>
              </div>
            )}

            {(mode === "login" || mode === "register" || mode === "reset") && (
              <div className="auth-field">
                <div className="auth-label-row">
                  <label htmlFor="auth-password" className="auth-label">
                    {mode === "reset" ? "Mật khẩu mới" : "Mật khẩu"}
                    <span className="required-star" aria-hidden="true">*</span>
                  </label>
                  {mode === "login" && (
                    <button
                      type="button"
                      className="auth-inline-link"
                      onClick={() => switchMode("forgot")}
                    >
                      Quên mật khẩu?
                    </button>
                  )}
                </div>
                <div className="auth-input-wrap">
                  <Lock size={16} className="auth-input-icon" aria-hidden="true" />
                  <input
                    id="auth-password"
                    type={showPassword ? "text" : "password"}
                    className="auth-input auth-input--pw"
                    required
                    minLength={mode === "login" ? 1 : 8}
                    autoComplete={mode === "login" ? "current-password" : "new-password"}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder={
                      mode === "login" ? "Nhập mật khẩu của bạn" : "VD: AgentShield@2026"
                    }
                  />
                  <button
                    type="button"
                    className="auth-pw-toggle"
                    aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                    onClick={() => setShowPassword((v) => !v)}
                  >
                    {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                </div>
                {(mode === "register" || mode === "reset") && (
                  <PasswordChecklist value={password} />
                )}
              </div>
            )}

            <button
              type="submit"
              className="btn btn-primary start-cta"
              disabled={busy || ((mode === "register" || mode === "reset") && !pwChecks.allValid)}
            >
              <span>
                {busy
                  ? "Đang xử lý..."
                  : mode === "login"
                    ? "Đăng nhập vào ví"
                    : mode === "register"
                      ? "Đăng ký & gửi mã xác thực"
                      : mode === "verify"
                        ? "Xác thực email"
                        : mode === "forgot"
                          ? "Gửi mã đặt lại mật khẩu"
                          : "Cập nhật mật khẩu mới"}
              </span>
              {!busy && <ArrowRight size={17} aria-hidden="true" />}
            </button>
          </form>

          {(mode === "login" || mode === "register") && (
            <>
              <div className="auth-divider">
                <span>hoặc</span>
              </div>

              <button
                type="button"
                className="btn btn-secondary"
                style={{ width: "100%" }}
                disabled={busy}
                onClick={onOpenGuest}
              >
                Dùng nhanh ví thử nghiệm (không cần tài khoản)
              </button>
            </>
          )}

          <p className="start-footnote">
            Môi trường mô phỏng với tiền &amp; cửa hàng giả lập — không dùng mật khẩu ví MoMo thật.
          </p>
        </section>
      </div>
    </main>
  );
}

export default App;
