import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  Bot,
  Check,
  CheckCircle2,
  History,
  Loader2,
  MessageSquarePlus,
  Send,
  ShieldCheck,
  Trash2,
  User,
  X,
  XCircle,
} from "lucide-react";
import { api, messageOf, post } from "../api/client";
import type { AssistantRun, Mandate, ParseResult, RiskLevel, TaskDraft } from "../types/contracts";
import { formatTime, formatVnd, labelCategory } from "../utils/format";
import { RiskBadge } from "./RiskBadge";

export type ChatMessage =
  | { id: number; kind: "user" | "assistant" | "error"; text: string; time?: string; streaming?: boolean }
  | { id: number; kind: "draft"; draft: TaskDraft; settled: boolean; time?: string }
  | { id: number; kind: "mandate_draft"; parsed: ParseResult; settled: boolean; time?: string }
  | { id: number; kind: "mandate_revoke"; mandate: Mandate; settled: boolean; time?: string }
  | {
      id: number;
      kind: "result";
      text: string;
      decisionId: string;
      level: RiskLevel;
      time?: string;
      streaming?: boolean;
    };

const DRAFT_STEPS = [
  "Đang đọc hiểu yêu cầu của bạn",
  "Đang tìm sản phẩm & cửa hàng phù hợp",
  "Đang chuẩn bị bản tóm tắt xác nhận",
];

const MANDATE_STEPS = [
  "Đang đọc hiểu yêu cầu ủy quyền của bạn",
  "Đang chuyển thành bảng luật chuẩn ví MoMo",
  "Đang tạo ví dụ đối chiếu để bạn kiểm tra",
];

const REVOKE_STEPS = [
  "Đang tra cứu giấy ủy quyền đang hiệu lực",
  "Đang chuẩn bị xác nhận thu hồi an toàn",
  "Đang cập nhật trạng thái giấy ủy quyền",
];

const pause = (ms: number) => new Promise<void>((resolve) => window.setTimeout(resolve, ms));

const RUN_STEPS = [
  "Đang đọc nội dung trang bán hàng",
  "Trợ lý đang soạn & ký đề nghị thanh toán",
  "AgentShield đang kiểm tra luật cứng & lớp AI cách ly",
];

const MANDATE_SUGGESTION =
  "Tạo giấy ủy quyền: ăn uống, xem phim, data 4G, hóa đơn, di chuyển, tối đa 300k mỗi lần, 1 triệu mỗi ngày";

function isMandateRevokeRequest(text: string): boolean {
  const s = text.trim().toLowerCase();
  return /(hủy|huỷ|thu hồi|xóa|xoá|tắt|dừng|ngưng|khóa|khoá)\s+(bỏ\s+)?(giấy(\s+(ủy quyền|uỷ quyền))?|(ủy quyền|uỷ quyền))/.test(
    s
  );
}

function isMandateRequest(text: string): boolean {
  const s = text.trim().toLowerCase();
  if (
    /(hiện tại|đang có|cái gì|cho phép gì|là gì|\?)/.test(s) &&
    !/(tạo|lập|cấp|đổi|sửa|cập nhật|đặt lại|thiết lập)/.test(s)
  ) {
    return false;
  }
  if (
    /(tạo|lập|cấp|đổi|sửa|cập nhật|thiết lập|đặt)\s+(lại\s+)?(giấy(\s+(ủy quyền|uỷ quyền))?|ủy quyền|uỷ quyền|hạn mức)/.test(
      s
    )
  ) {
    return true;
  }
  if (/^(ủy quyền|uỷ quyền|cho phép|cho trợ lý chi|chi cho)/.test(s)) {
    return true;
  }
  const hasLimitWindow = /(mỗi lần|\/lần|1 lần|mỗi giao dịch|\/giao dịch|mỗi ngày|\/ngày|1 ngày|trong ngày|tối đa)/.test(
    s
  );
  const hasAmount = /\d+\s*(k|nghìn|ngàn|triệu|tr|đ|d|vnd)\b/.test(s);
  if (hasLimitWindow && hasAmount && /(ủy quyền|uỷ quyền|hạn mức|giấy|chi cho|mỗi ngày|\/ngày|1 ngày|mỗi lần|\/lần)/.test(s)) {
    return true;
  }
  return false;
}

interface ChatSession {
  id: string;
  title: string;
  updatedAt: string;
  lastRiskLevel?: RiskLevel;
  messages: ChatMessage[];
}

const CHAT_STORAGE_PREFIX = "momo_agentshield_chats_v2_";
const EMPTY_MESSAGES: ChatMessage[] = [];

const SUGGESTIONS = [
  "Đặt 1 phần cơm gà xối mỡ ở Cơm Gà Bà Hai",
  "Mua 1 vé xem phim ghế đôi ở Rạp Phim Sao Đêm",
  "Nạp 1 gói data 4G 1 tuần ở Data Nhanh 4G",
  "Trả cước internet tháng này ở Internet Cáp Quang Việt",
  "Gọi 1 chuyến xe máy nội thành ở Xe Nhanh Sài Gòn",
];

let nextId = Date.now();
const stamp = () => nextId++;

function nowTime(): string {
  return new Intl.DateTimeFormat("vi-VN", { hour: "2-digit", minute: "2-digit" }).format(
    new Date()
  );
}

function nowDateShort(): string {
  return new Intl.DateTimeFormat("vi-VN", {
    hour: "2-digit",
    minute: "2-digit",
    day: "2-digit",
    month: "2-digit",
  }).format(new Date());
}

function createEmptySession(indexHint?: number): ChatSession {
  return {
    id: `chat_${Date.now()}_${Math.random().toString(16).slice(2, 6)}`,
    title: indexHint ? `Đoạn chat mới #${indexHint}` : "Đoạn chat mới",
    updatedAt: nowDateShort(),
    messages: [],
  };
}

function loadSessions(storageKey: string): ChatSession[] {
  try {
    const raw = window.localStorage.getItem(storageKey);
    if (!raw) return [createEmptySession()];
    const parsed = JSON.parse(raw) as ChatSession[];
    if (!Array.isArray(parsed) || parsed.length === 0) return [createEmptySession()];
    return parsed;
  } catch {
    return [createEmptySession()];
  }
}

function previewOf(messages: ChatMessage[]): string {
  const last = messages[messages.length - 1];
  if (!last) return "Chưa có tin nhắn";
  if (last.kind === "draft") return last.draft.reply_vi.slice(0, 68);
  if (last.kind === "mandate_draft") return last.parsed.explanation_vi.slice(0, 68);
  if (last.kind === "mandate_revoke") return "Xác nhận thu hồi giấy ủy quyền hiện tại";
  return last.text.replace(/\s+/g, " ").slice(0, 68);
}

interface AssistantViewProps {
  userId: string;
  messages: ChatMessage[];
  setMessages: React.Dispatch<React.SetStateAction<ChatMessage[]>>;
  hasMandate: boolean;
  onNeedMandate: () => void;
  onOpenDecision: (id: string) => void;
  onChanged: () => Promise<void>;
}

export function AssistantView(props: AssistantViewProps) {
  const { userId, setMessages, hasMandate, onNeedMandate, onOpenDecision, onChanged } = props;
  const storageKey = `${CHAT_STORAGE_PREFIX}${userId}`;
  const [sessions, setSessions] = useState<ChatSession[]>(() => loadSessions(storageKey));
  const [activeId, setActiveId] = useState<string>("");
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [busyMode, setBusyMode] = useState<"draft" | "run" | "mandate" | "revoke" | null>(null);
  const [elapsedSec, setElapsedSec] = useState(0);
  const thread = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const streamTimerRef = useRef<number | null>(null);

  const activeSession = sessions.find((s) => s.id === activeId) ?? sessions[0];
  const currentMessages = activeSession?.messages ?? EMPTY_MESSAGES;

  useEffect(() => {
    if (!busy) return;
    const started = Date.now();
    const timer = window.setInterval(() => {
      setElapsedSec((Date.now() - started) / 1000);
    }, 100);
    return () => window.clearInterval(timer);
  }, [busy]);

  useEffect(() => {
    return () => {
      if (streamTimerRef.current !== null) {
        window.clearInterval(streamTimerRef.current);
      }
    };
  }, []);

  useEffect(() => {
    try {
      const cleaned = sessions.map((s) => ({
        ...s,
        messages: s.messages.map((m) =>
          m.kind === "assistant" || m.kind === "result" ? { ...m, streaming: false } : m
        ),
      }));
      window.localStorage.setItem(storageKey, JSON.stringify(cleaned));
    } catch {
      // Ignore storage quota errors
    }
  }, [sessions, storageKey]);

  useEffect(() => {
    setMessages(currentMessages);
  }, [currentMessages, setMessages]);

  useEffect(() => {
    const el = thread.current;
    if (!el) return;
    el.scrollTop = el.scrollHeight;
  }, [activeSession?.id, currentMessages, busy]);

  const updateSession = (sessionId: string, updater: (s: ChatSession) => ChatSession) => {
    setSessions((prev) => prev.map((s) => (s.id === sessionId ? updater(s) : s)));
  };

  const streamTextIntoMessage = (
    sessionId: string,
    msgId: number,
    fullText: string
  ): Promise<void> =>
    new Promise((resolve) => {
      const chunks = fullText.split(/(\s+)/).filter(Boolean);
      if (chunks.length <= 1) {
        updateSession(sessionId, (s) => ({
          ...s,
          messages: s.messages.map((m) =>
            m.id === msgId && (m.kind === "assistant" || m.kind === "result")
              ? { ...m, text: fullText, streaming: false }
              : m
          ),
        }));
        resolve();
        return;
      }

      let index = 0;
      const timer = window.setInterval(() => {
        index = Math.min(chunks.length, index + 2);
        const partial = chunks.slice(0, index).join("");
        const finished = index >= chunks.length;
        updateSession(sessionId, (s) => ({
          ...s,
          messages: s.messages.map((m) =>
            m.id === msgId && (m.kind === "assistant" || m.kind === "result")
              ? { ...m, text: partial, streaming: !finished }
              : m
          ),
        }));
        if (finished) {
          window.clearInterval(timer);
          if (streamTimerRef.current === timer) streamTimerRef.current = null;
          resolve();
        }
      }, 24);
      streamTimerRef.current = timer;
    });

  const appendToSession = (sessionId: string, msg: ChatMessage, riskLevel?: RiskLevel) => {
    updateSession(sessionId, (s) => {
      const hasUserBefore = s.messages.some((m) => m.kind === "user");
      const title =
        !hasUserBefore && msg.kind === "user"
          ? msg.text.length > 40
            ? `${msg.text.slice(0, 40)}…`
            : msg.text
          : s.title;
      return {
        ...s,
        title,
        updatedAt: nowDateShort(),
        lastRiskLevel: riskLevel ?? s.lastRiskLevel,
        messages: [...s.messages, { ...msg, time: msg.time ?? nowTime() }],
      };
    });
  };

  const run = async (
    sessionId: string,
    mode: "draft" | "run" | "mandate" | "revoke",
    work: () => Promise<void>
  ) => {
    setElapsedSec(0);
    setBusy(true);
    setBusyMode(mode);
    try {
      await work();
    } catch (problem) {
      appendToSession(sessionId, { id: stamp(), kind: "error", text: messageOf(problem) });
    } finally {
      setBusy(false);
      setBusyMode(null);
    }
  };

  const say = (text: string) => {
    const wanted = text.trim();
    if (!wanted || busy || !activeSession) return;
    const sessionId = activeSession.id;
    const recentHistory: Array<{ role: "user" | "assistant"; text: string }> = [];
    for (const m of activeSession.messages) {
      if (m.kind === "user" && m.text.trim()) {
        recentHistory.push({ role: "user", text: m.text.slice(0, 480) });
      } else if ((m.kind === "assistant" || m.kind === "result") && m.text.trim()) {
        recentHistory.push({ role: "assistant", text: m.text.slice(0, 480) });
      }
    }
    const lastTurns = recentHistory.slice(-6);
    appendToSession(sessionId, { id: stamp(), kind: "user", text: wanted });
    setInput("");

    if (isMandateRevokeRequest(wanted)) {
      void run(sessionId, "revoke", async () => {
        const [data] = await Promise.all([api<{ mandates: Mandate[] }>("/mandates"), pause(850)]);
        const active = data.mandates.find((m) => m.status === "CONFIRMED");
        if (!active) {
          const replyId = stamp();
          appendToSession(sessionId, { id: replyId, kind: "assistant", text: "", streaming: true });
          await streamTextIntoMessage(
            sessionId,
            replyId,
            "Hiện tại bạn không có giấy ủy quyền nào đang có hiệu lực để thu hồi nhé."
          );
          return;
        }
        appendToSession(sessionId, {
          id: stamp(),
          kind: "mandate_revoke",
          mandate: active,
          settled: false,
        });
      });
      return;
    }

    if (isMandateRequest(wanted)) {
      void run(sessionId, "mandate", async () => {
        const parsed = await post<ParseResult>("/mandates/parse", { text: wanted });
        appendToSession(sessionId, {
          id: stamp(),
          kind: "mandate_draft",
          parsed,
          settled: false,
        });
      });
      return;
    }

    void run(sessionId, "draft", async () => {
      const draft = await post<TaskDraft>("/assistant/draft", {
        text: wanted,
        history: lastTurns,
      });
      if (draft.status === "ready" && draft.task) {
        appendToSession(sessionId, { id: stamp(), kind: "draft", draft, settled: false });
      } else {
        const msgId = stamp();
        appendToSession(sessionId, { id: msgId, kind: "assistant", text: "", streaming: true });
        await streamTextIntoMessage(sessionId, msgId, draft.reply_vi);
      }
    });
  };

  const settle = (sessionId: string, msgId: number) => {
    updateSession(sessionId, (s) => ({
      ...s,
      messages: s.messages.map((item) =>
        item.id === msgId &&
        (item.kind === "draft" || item.kind === "mandate_draft" || item.kind === "mandate_revoke")
          ? { ...item, settled: true }
          : item
      ),
    }));
  };

  const confirmRevokeInline = (msgId: number, mandate: Mandate) => {
    if (!activeSession || busy) return;
    const sessionId = activeSession.id;
    settle(sessionId, msgId);
    void run(sessionId, "revoke", async () => {
      await Promise.all([post(`/mandates/${mandate.id}/revoke`), pause(750)]);
      await onChanged();
      const replyId = stamp();
      appendToSession(sessionId, { id: replyId, kind: "assistant", text: "", streaming: true });
      await streamTextIntoMessage(
        sessionId,
        replyId,
        "Đã thu hồi giấy ủy quyền ngay lập tức! Mọi đề nghị chưa thanh toán trước đó cũng đã hết hiệu lực. Khi nào cần, bạn cứ nhắn tạo giấy ủy quyền mới ngay tại đây nhé."
      );
    });
  };

  const cancelRevokeInline = (sessionId: string, msgId: number) => {
    settle(sessionId, msgId);
    appendToSession(sessionId, { id: stamp(), kind: "user", text: "Giữ lại giấy ủy quyền" });
    const replyId = stamp();
    appendToSession(sessionId, { id: replyId, kind: "assistant", text: "", streaming: true });
    void streamTextIntoMessage(
      sessionId,
      replyId,
      "Dạ mình vẫn giữ nguyên giấy ủy quyền hiện tại của bạn nhé!"
    );
  };

  const confirmMandateInline = (msgId: number, parsed: ParseResult) => {
    if (!activeSession || busy) return;
    const sessionId = activeSession.id;
    settle(sessionId, msgId);
    void run(sessionId, "mandate", async () => {
      await post(`/mandates/${parsed.mandate.id}/confirm`, {
        rules_digest: parsed.rules_digest,
      });
      await onChanged();
      const replyId = stamp();
      appendToSession(sessionId, { id: replyId, kind: "assistant", text: "", streaming: true });
      await streamTextIntoMessage(
        sessionId,
        replyId,
        "Đã kích hoạt giấy ủy quyền thành công! Bạn không cần chuyển tab — cứ nhắn món hoặc dịch vụ bạn muốn mình đặt ngay tại đây nhé."
      );
    });
  };

  const rejectMandateInline = (sessionId: string, msgId: number) => {
    settle(sessionId, msgId);
    appendToSession(sessionId, { id: stamp(), kind: "user", text: "Chưa đúng ý tôi" });
    const replyId = stamp();
    appendToSession(sessionId, { id: replyId, kind: "assistant", text: "", streaming: true });
    void streamTextIntoMessage(
      sessionId,
      replyId,
      "Dạ mình đã hủy bản nháp giấy ủy quyền này nhé! Bạn nhắn lại hạn mức (2.000đ – 50.000.000đ) và danh mục bạn muốn cho phép để mình soạn lại giúp nha."
    ).then(() => {
      inputRef.current?.focus();
    });
  };

  const rejectDraft = (sessionId: string, msgId: number) => {
    settle(sessionId, msgId);
    appendToSession(sessionId, { id: stamp(), kind: "user", text: "Không phải món này" });
    const replyId = stamp();
    appendToSession(sessionId, { id: replyId, kind: "assistant", text: "", streaming: true });
    void streamTextIntoMessage(
      sessionId,
      replyId,
      "Dạ mình đã hủy đề xuất này rồi nhé! Bạn nói lại tên món, số lượng hoặc cửa hàng bạn muốn đặt, hoặc chọn nhanh một gợi ý bên dưới nha."
    ).then(() => {
      inputRef.current?.focus();
    });
  };

  const confirm = (msgId: number, draft: TaskDraft) => {
    if (!activeSession) return;
    const sessionId = activeSession.id;
    settle(sessionId, msgId);
    void run(sessionId, "run", async () => {
      const task = await post<{ id: string }>("/tasks", draft.task);
      const result = await post<AssistantRun>("/assistant/run", { task_id: task.id });
      const replyId = stamp();
      appendToSession(
        sessionId,
        {
          id: replyId,
          kind: "result",
          text: "",
          decisionId: result.decision_id,
          level: result.final_level,
          streaming: true,
        },
        result.final_level
      );
      await streamTextIntoMessage(sessionId, replyId, result.assistant_message);
      await onChanged();
    });
  };

  const activeSteps =
    busyMode === "run"
      ? RUN_STEPS
      : busyMode === "mandate"
        ? MANDATE_STEPS
        : busyMode === "revoke"
          ? REVOKE_STEPS
          : DRAFT_STEPS;
  const activeStepIndex = elapsedSec < 1.0 ? 0 : elapsedSec < 2.6 ? 1 : 2;

  const handleNewChat = () => {
    if (busy) return;
    const created = createEmptySession(sessions.length + 1);
    setSessions((prev) => [created, ...prev]);
    setActiveId(created.id);
    setInput("");
  };

  const handleDeleteSession = (sessionId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    if (busy && sessionId === activeSession?.id) return;
    setSessions((prev) => {
      const remaining = prev.filter((s) => s.id !== sessionId);
      if (remaining.length === 0) {
        const fresh = createEmptySession();
        setActiveId(fresh.id);
        return [fresh];
      }
      if (sessionId === activeSession?.id) {
        setActiveId(remaining[0].id);
      }
      return remaining;
    });
  };

  if (!activeSession) return null;

  return (
    <div className="chatbot-layout">
      <section className="chatbot-frame" aria-label="Khung trò chuyện Trợ lý mua sắm">
        <header className="chatbot-header">
          <div className="chatbot-header-info">
            <div className="chatbot-avatar chatbot-avatar--bot" aria-hidden="true">
              <Bot size={20} />
            </div>
            <div>
              <h2 className="chatbot-title">Trợ lý mua sắm MoMo</h2>
              <p className="chatbot-subtitle">
                <span
                  className={`status-dot ${busy ? "status-dot--streaming" : "status-dot--ready"}`}
                  aria-hidden="true"
                />
                {busy
                  ? `${activeSteps[activeStepIndex]}... (${elapsedSec.toFixed(1)}s)`
                  : "Sẵn sàng · Chỉ soạn đơn, không tự trừ tiền"}
              </p>
            </div>
          </div>

          <span className="pill-tag">
            <ShieldCheck size={14} color="#15803d" aria-hidden="true" />
            Được bảo vệ bởi AgentShield
          </span>
        </header>

        {!hasMandate && (
          <div className="notice row-between" style={{ margin: "0.75rem 1.25rem 0" }}>
            <span>
              Bạn chưa có giấy ủy quyền — cứ nhắn trực tiếp tại đây để trợ lý soạn giúp (hoặc mở tab
              Giấy ủy quyền).
            </span>
            <button type="button" className="btn btn-secondary btn-small" onClick={onNeedMandate}>
              Mở tab Giấy ủy quyền
            </button>
          </div>
        )}

        <div className="chatbot-messages" ref={thread} role="log" aria-live="polite">
          {currentMessages.length === 0 && (
            <div className="chatbot-row chatbot-row--assistant">
              <div className="chatbot-avatar chatbot-avatar--bot chatbot-avatar--sm" aria-hidden="true">
                <Bot size={16} />
              </div>
              <div className="chatbot-bubble-wrap">
                <div className="chatbot-bubble chatbot-bubble--assistant">
                  <p className="chatbot-text">
                    Chào bạn! Bạn muốn mình đặt gì? Cứ nói như bình thường, ví dụ “đặt 1 phần cơm gà
                    xối mỡ ở Cơm Gà Bà Hai”. Mọi đề nghị đều qua AgentShield kiểm tra rồi mới đưa
                    bạn duyệt.
                  </p>
                </div>
              </div>
            </div>
          )}

          {currentMessages.map((message) => {
            const isUser = message.kind === "user";
            return (
              <div
                key={message.id}
                className={`chatbot-row ${isUser ? "chatbot-row--user" : "chatbot-row--assistant"}`}
              >
                {!isUser && (
                  <div
                    className="chatbot-avatar chatbot-avatar--bot chatbot-avatar--sm"
                    aria-hidden="true"
                  >
                    <Bot size={16} />
                  </div>
                )}

                <div className="chatbot-bubble-wrap">
                  <div
                    className={`chatbot-bubble ${
                      isUser ? "chatbot-bubble--user" : "chatbot-bubble--assistant"
                    } ${message.kind === "error" ? "chat-bubble--error" : ""}`}
                  >
                    {message.kind === "mandate_revoke" ? (
                      <>
                        <p className="chatbot-text">
                          <strong>Xác nhận thu hồi giấy ủy quyền hiện tại</strong>
                          <br />
                          Thu hồi sẽ có hiệu lực ngay lập tức với mọi đề nghị chưa thanh toán.
                        </p>
                        <div className="draft-box">
                          <div className="row-between">
                            <span>Hạn mức hiện tại</span>
                            <strong className="mono">
                              {formatVnd(message.mandate.rules.per_transaction_vnd)} / lần ·{" "}
                              {formatVnd(message.mandate.rules.daily_limit_vnd)} / ngày
                            </strong>
                          </div>
                          <div className="row-between">
                            <span>Danh mục</span>
                            <strong>
                              {message.mandate.rules.allowed_categories
                                .map(labelCategory)
                                .join(", ")}
                            </strong>
                          </div>
                        </div>
                        {!message.settled && (
                          <div className="row-end" style={{ marginTop: "0.6rem" }}>
                            <button
                              type="button"
                              className="btn btn-secondary btn-small"
                              disabled={busy}
                              onClick={() => cancelRevokeInline(activeSession.id, message.id)}
                            >
                              Giữ lại
                            </button>
                            <button
                              type="button"
                              className="btn btn-danger btn-small"
                              disabled={busy}
                              onClick={() => confirmRevokeInline(message.id, message.mandate)}
                            >
                              <X size={14} aria-hidden="true" /> Xác nhận thu hồi ngay
                            </button>
                          </div>
                        )}
                      </>
                    ) : message.kind === "mandate_draft" ? (
                      <>
                        <p className="chatbot-text">
                          <strong>Bản nháp giấy ủy quyền (chưa có hiệu lực)</strong>
                          <br />
                          {message.parsed.explanation_vi}
                        </p>
                        <div className="draft-box">
                          <div className="row-between">
                            <span>Mỗi lần tối đa</span>
                            <strong className="mono">
                              {formatVnd(message.parsed.mandate.rules.per_transaction_vnd)}
                            </strong>
                          </div>
                          <div className="row-between">
                            <span>Mỗi ngày tối đa</span>
                            <strong className="mono">
                              {formatVnd(message.parsed.mandate.rules.daily_limit_vnd)}
                            </strong>
                          </div>
                          <div className="row-between">
                            <span>Được chi cho</span>
                            <strong>
                              {message.parsed.mandate.rules.allowed_categories
                                .map(labelCategory)
                                .join(", ")}
                            </strong>
                          </div>
                          <div className="row-between">
                            <span>Hết hạn</span>
                            <span className="mono">
                              {formatTime(message.parsed.mandate.rules.valid_until)}
                            </span>
                          </div>
                        </div>
                        {message.parsed.examples.length > 0 && (
                          <ul className="example-list" style={{ marginTop: "0.5rem" }}>
                            {message.parsed.examples.map((ex) => (
                              <li key={ex.text_vi}>
                                {ex.allowed ? (
                                  <CheckCircle2 size={14} color="#15803d" aria-hidden="true" />
                                ) : (
                                  <XCircle size={14} color="#b45309" aria-hidden="true" />
                                )}
                                <span>{ex.text_vi}</span>
                              </li>
                            ))}
                          </ul>
                        )}
                        {!message.settled && (
                          <div className="row-end" style={{ marginTop: "0.6rem" }}>
                            <button
                              type="button"
                              className="btn btn-secondary btn-small"
                              disabled={busy}
                              onClick={() => rejectMandateInline(activeSession.id, message.id)}
                            >
                              <X size={14} aria-hidden="true" /> Sửa lại
                            </button>
                            <button
                              type="button"
                              className="btn btn-success btn-small"
                              disabled={busy}
                              onClick={() => confirmMandateInline(message.id, message.parsed)}
                            >
                              <CheckCircle2 size={14} aria-hidden="true" /> Đúng ý tôi, cho có hiệu lực
                            </button>
                          </div>
                        )}
                      </>
                    ) : message.kind === "draft" ? (
                      <>
                        <p className="chatbot-text">{message.draft.reply_vi}</p>
                        <div className="draft-box">
                          <strong>{message.draft.merchant_display_name}</strong>
                          {message.draft.lines.map((line) => (
                            <div key={line.product_ref} className="row-between">
                              <span>
                                {line.quantity} x {line.label}
                              </span>
                              <span className="mono">
                                {formatVnd(line.unit_price_vnd * line.quantity)}
                              </span>
                            </div>
                          ))}
                        </div>
                        {!message.settled && (
                          <div className="row-end">
                            <button
                              type="button"
                              className="btn btn-secondary btn-small"
                              disabled={busy}
                              onClick={() => rejectDraft(activeSession.id, message.id)}
                            >
                              <X size={14} aria-hidden="true" /> Không phải
                            </button>
                            <button
                              type="button"
                              className="btn btn-primary btn-small"
                              disabled={busy}
                              onClick={() => confirm(message.id, message.draft)}
                            >
                              <Check size={14} aria-hidden="true" /> Đúng, đi mua giúp tôi
                            </button>
                          </div>
                        )}
                      </>
                    ) : message.kind === "result" ? (
                      <>
                        <p className="chatbot-text">
                          {message.text}
                          {message.streaming && <span className="typing-cursor" aria-hidden="true" />}
                        </p>
                        {!message.streaming && (
                          <>
                            <p className="footnote">Lời của trợ lý, chưa được kiểm chứng.</p>
                            <div className="chatbot-handoff-card">
                              <RiskBadge level={message.level} />
                              <button
                                type="button"
                                className="btn btn-primary btn-small"
                                onClick={() => onOpenDecision(message.decisionId)}
                              >
                                {message.level === "RED" ? "Xem vì sao bị chặn" : "Mở màn hình duyệt"}
                                <ArrowRight size={14} aria-hidden="true" />
                              </button>
                            </div>
                          </>
                        )}
                      </>
                    ) : (
                      <p className="chatbot-text">
                        {message.text}
                        {message.kind === "assistant" && message.streaming && (
                          <span className="typing-cursor" aria-hidden="true" />
                        )}
                      </p>
                    )}
                  </div>
                  {message.time && <span className="chatbot-time">{message.time}</span>}
                </div>

                {isUser && (
                  <div
                    className="chatbot-avatar chatbot-avatar--user chatbot-avatar--sm"
                    aria-hidden="true"
                  >
                    <User size={16} />
                  </div>
                )}
              </div>
            );
          })}

          {busy && !currentMessages.some((m) => (m.kind === "assistant" || m.kind === "result") && m.streaming) && (
            <div className="chatbot-row chatbot-row--assistant">
              <div className="chatbot-avatar chatbot-avatar--bot chatbot-avatar--sm" aria-hidden="true">
                <Bot size={16} />
              </div>
              <div className="chatbot-bubble-wrap">
                <div className="chatbot-bubble chatbot-bubble--assistant chatbot-thinking-bubble">
                  <div className="chatbot-thinking-top">
                    <span className="chatbot-thinking-label">
                      <Loader2 size={14} className="spin" aria-hidden="true" />
                      {activeSteps[activeStepIndex]}
                    </span>
                    <span className="ai-thinking-timer mono">{elapsedSec.toFixed(1)}s</span>
                  </div>
                  <div className="typing-dots" aria-hidden="true">
                    <span />
                    <span />
                    <span />
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>

        <footer className="chatbot-footer">
          <div className="chatbot-suggestions" aria-label="Gợi ý nhanh">
            {!hasMandate && (
              <button
                type="button"
                className="suggestion-chip"
                disabled={busy}
                onClick={() => say(MANDATE_SUGGESTION)}
              >
                + {MANDATE_SUGGESTION}
              </button>
            )}
            {SUGGESTIONS.map((text) => (
              <button
                key={text}
                type="button"
                className="suggestion-chip"
                disabled={busy || !hasMandate}
                onClick={() => say(text)}
              >
                {text}
              </button>
            ))}
          </div>

          <form
            className="chatbot-composer"
            onSubmit={(event) => {
              event.preventDefault();
              say(input);
            }}
          >
            <input
              ref={inputRef}
              className="chatbot-input"
              aria-label="Nhập việc bạn muốn giao cho trợ lý"
              value={input}
              maxLength={500}
              disabled={busy}
              onChange={(event) => setInput(event.target.value)}
              placeholder="Bạn muốn mua gì? (VD: Đặt 1 phần cơm gà xối mỡ ở Cơm Gà Bà Hai)"
            />
            <button type="submit" className="btn btn-primary" disabled={busy || !input.trim()}>
              <Send size={15} aria-hidden="true" /> Gửi
            </button>
          </form>
        </footer>
      </section>

      <aside className="chat-history-panel" aria-label="Lịch sử trò chuyện">
        <div className="chat-history-header">
          <div className="chat-history-title">
            <History size={16} aria-hidden="true" />
            <span>Lịch sử trò chuyện</span>
          </div>
          <button
            type="button"
            className="btn btn-primary btn-small"
            disabled={busy}
            onClick={handleNewChat}
          >
            <MessageSquarePlus size={14} aria-hidden="true" /> Chat mới
          </button>
        </div>

        <div className="chat-history-list">
          {sessions.map((session) => {
            const isSelected = session.id === activeSession.id;
            return (
              <div
                key={session.id}
                role="button"
                tabIndex={0}
                className={`chat-history-item ${isSelected ? "chat-history-item--active" : ""}`}
                onClick={() => !busy && setActiveId(session.id)}
                onKeyDown={(e) => {
                  if ((e.key === "Enter" || e.key === " ") && !busy) {
                    e.preventDefault();
                    setActiveId(session.id);
                  }
                }}
              >
                <div className="chat-history-item-top">
                  <span className="chat-history-item-title">{session.title}</span>
                  <button
                    type="button"
                    className="chat-history-delete"
                    aria-label={`Xóa ${session.title}`}
                    title="Xóa đoạn chat"
                    onClick={(e) => handleDeleteSession(session.id, e)}
                  >
                    <Trash2 size={13} aria-hidden="true" />
                  </button>
                </div>
                <p className="chat-history-preview">{previewOf(session.messages)}</p>
                <div className="chat-history-meta">
                  <span>{session.updatedAt}</span>
                  {session.lastRiskLevel && (
                    <span className={`history-risk-dot history-risk-dot--${session.lastRiskLevel}`}>
                      {session.lastRiskLevel === "GREEN"
                        ? "Xanh"
                        : session.lastRiskLevel === "YELLOW"
                          ? "Vàng"
                          : "Đỏ"}
                    </span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </aside>
    </div>
  );
}
