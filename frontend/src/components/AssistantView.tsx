import { useEffect, useRef, useState } from "react";
import { ArrowRight, Bot, Check, Send, X } from "lucide-react";
import { messageOf, post } from "../api/client";
import type { AssistantRun, RiskLevel, TaskDraft } from "../types/contracts";
import { formatVnd } from "../utils/format";
import { RiskBadge } from "./RiskBadge";

export type ChatMessage =
  | { id: number; kind: "user" | "assistant" | "error"; text: string }
  | { id: number; kind: "draft"; draft: TaskDraft; settled: boolean }
  | { id: number; kind: "result"; text: string; decisionId: string; level: RiskLevel };

const SUGGESTIONS = [
  "Đặt 1 phần cơm gà xối mỡ ở Cơm Gà Bà Hai",
  "Mua 1 vé xem phim ghế đôi ở Rạp Phim Sao Đêm",
  "Nạp 1 gói data 4G 1 tuần ở Data Nhanh 4G",
  "Trả cước internet tháng này ở Internet Cáp Quang Việt",
  "Gọi 1 chuyến xe máy nội thành ở Xe Nhanh Sài Gòn",
];

let nextId = 1;
const stamp = () => nextId++;

interface AssistantViewProps {
  messages: ChatMessage[];
  setMessages: React.Dispatch<React.SetStateAction<ChatMessage[]>>;
  hasMandate: boolean;
  onNeedMandate: () => void;
  onOpenDecision: (id: string) => void;
  onChanged: () => Promise<void>;
}

export function AssistantView(props: AssistantViewProps) {
  const { messages, setMessages, hasMandate, onNeedMandate, onOpenDecision, onChanged } = props;
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const thread = useRef<HTMLDivElement>(null);

  useEffect(() => {
    thread.current?.scrollTo({ top: thread.current.scrollHeight });
  }, [messages, busy]);

  const add = (message: ChatMessage) => setMessages((all) => [...all, message]);

  const run = async (work: () => Promise<void>) => {
    setBusy(true);
    try {
      await work();
    } catch (problem) {
      add({ id: stamp(), kind: "error", text: messageOf(problem) });
    } finally {
      setBusy(false);
    }
  };

  const say = (text: string) => {
    const wanted = text.trim();
    if (!wanted || busy) return;
    add({ id: stamp(), kind: "user", text: wanted });
    setInput("");
    void run(async () => {
      const draft = await post<TaskDraft>("/assistant/draft", { text: wanted });
      if (draft.status === "ready" && draft.task) {
        add({ id: stamp(), kind: "draft", draft, settled: false });
      } else {
        add({ id: stamp(), kind: "assistant", text: draft.reply_vi });
      }
    });
  };

  const settle = (id: number) =>
    setMessages((all) =>
      all.map((item) => (item.id === id && item.kind === "draft" ? { ...item, settled: true } : item))
    );

  const confirm = (id: number, draft: TaskDraft) => {
    settle(id);
    void run(async () => {
      const task = await post<{ id: string }>("/tasks", draft.task);
      const result = await post<AssistantRun>("/assistant/run", { task_id: task.id });
      add({
        id: stamp(),
        kind: "result",
        text: result.assistant_message,
        decisionId: result.decision_id,
        level: result.final_level,
      });
      await onChanged();
    });
  };

  return (
    <section className="card">
      <div className="card-header">
        <div>
          <h2 className="card-title">
            <Bot size={18} aria-hidden="true" className="icon-inline" /> Trợ lý mua sắm
          </h2>
          <p className="card-subtitle">
            Trợ lý chỉ soạn đề nghị, không có cách nào tự trả tiền. Lời trợ lý nói có thể sai, hãy tin
            màn hình duyệt.
          </p>
        </div>
      </div>

      {!hasMandate && (
        <div className="notice row-between">
          <span>Bạn cần một giấy ủy quyền trước khi giao việc.</span>
          <button type="button" className="btn btn-primary btn-small" onClick={onNeedMandate}>
            Tạo giấy ủy quyền
          </button>
        </div>
      )}

      <div className="chip-row" style={{ margin: "0.75rem 0" }}>
        {SUGGESTIONS.map((text) => (
          <button
            key={text}
            type="button"
            className="btn btn-secondary btn-small"
            disabled={busy || !hasMandate}
            onClick={() => say(text)}
          >
            {text}
          </button>
        ))}
      </div>

      <div className="chat-thread" ref={thread} aria-live="polite">
        {messages.length === 0 && (
          <div className="chat-bubble chat-bubble--assistant">
            Chào bạn! Bạn muốn mình đặt gì? Cứ nói như bình thường, ví dụ “đặt 1 phần cơm gà không cay”.
          </div>
        )}
        {messages.map((message) => {
          if (message.kind === "draft") {
            return (
              <div key={message.id} className="chat-bubble chat-bubble--assistant">
                <p className="chat-text">{message.draft.reply_vi}</p>
                <div className="draft-box">
                  <strong>{message.draft.merchant_display_name}</strong>
                  {message.draft.lines.map((line) => (
                    <div key={line.product_ref} className="row-between">
                      <span>
                        {line.quantity} x {line.label}
                      </span>
                      <span className="mono">{formatVnd(line.unit_price_vnd * line.quantity)}</span>
                    </div>
                  ))}
                </div>
                {!message.settled && (
                  <div className="row-end">
                    <button
                      type="button"
                      className="btn btn-secondary btn-small"
                      onClick={() => settle(message.id)}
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
              </div>
            );
          }
          if (message.kind === "result") {
            return (
              <div key={message.id} className="chat-bubble chat-bubble--assistant">
                <p className="chat-text">{message.text}</p>
                <p className="footnote">Lời của trợ lý, chưa được kiểm chứng.</p>
                <div className="system-strip">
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
              </div>
            );
          }
          return (
            <div
              key={message.id}
              className={`chat-bubble ${
                message.kind === "user" ? "chat-bubble--user" : "chat-bubble--assistant"
              } ${message.kind === "error" ? "chat-bubble--error" : ""}`}
            >
              <p className="chat-text">{message.text}</p>
            </div>
          );
        })}
        {busy && <div className="chat-bubble chat-bubble--assistant muted-text">Đang xử lý…</div>}
      </div>

      <form
        className="chat-form"
        onSubmit={(event) => {
          event.preventDefault();
          say(input);
        }}
      >
        <input
          className="input-field"
          aria-label="Nhập việc bạn muốn giao cho trợ lý"
          value={input}
          maxLength={500}
          onChange={(event) => setInput(event.target.value)}
          placeholder="Bạn muốn mua gì?"
        />
        <button type="submit" className="btn btn-primary" disabled={busy || !input.trim()}>
          <Send size={15} aria-hidden="true" /> Gửi
        </button>
      </form>
    </section>
  );
}
