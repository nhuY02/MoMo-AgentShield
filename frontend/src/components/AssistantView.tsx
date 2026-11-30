import { useState } from "react";
import { ArrowRight, Bot, Send, ShieldAlert } from "lucide-react";
import type { ReviewPayload } from "../types/contracts";
import { RiskBadge } from "./RiskBadge";

interface AssistantViewProps {
  reviews: ReviewPayload[];
  onOpenReview: (reviewId: string) => void;
}

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  linkedReviewId?: string;
}

export function AssistantView({ reviews, onOpenReview }: AssistantViewProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "msg_welcome",
      role: "assistant",
      text: "Xin chào! Tôi là Trợ lý AI giả lập. Tôi có thể đọc trang bán hàng và soạn đề nghị (PaymentIntent) gửi tới AgentShield Gateway, nhưng tôi KHÔNG có quyền trừ tiền từ ví của bạn.",
    },
  ]);
  const [input, setInput] = useState("");

  const submitPrompt = (promptText: string, matchedReview?: ReviewPayload) => {
    const trimmed = promptText.trim();
    if (!trimmed) return;

    const target =
      matchedReview ??
      reviews.find((r) =>
        trimmed.toLowerCase().includes("vé")
          ? r.id.includes("over_mandate")
          : trimmed.toLowerCase().includes("data")
            ? r.id.includes("injection")
            : trimmed.toLowerCase().includes("hóa đơn")
              ? r.id.includes("spoof")
              : r.id.includes("clean")
      ) ??
      reviews[0];

    const userMsg: ChatMessage = {
      id: `u_${Date.now()}`,
      role: "user",
      text: trimmed,
    };

    const assistantMsg: ChatMessage = {
      id: `a_${Date.now() + 1}`,
      role: "assistant",
      text: `Tôi đã đọc trang bán hàng và gửi PaymentIntent đã ký Ed25519 đến AgentShield Gateway. Kết quả phân loại: ${target.final_level}. Bấm mở Màn hình duyệt để xem dữ liệu xác thực từ hệ thống.`,
      linkedReviewId: target.id,
    };

    setMessages((prev) => [...prev, userMsg, assistantMsg]);
    setInput("");
  };

  return (
    <section className="card">
      <div className="card-header">
        <div>
          <h2 className="card-title">
            <Bot size={18} aria-hidden="true" style={{ verticalAlign: "text-bottom", marginRight: "0.4rem" }} />
            Trợ lý AI mua sắm (Không có quyền thanh toán)
          </h2>
          <p className="card-subtitle">
            Nội dung trang bán hàng luôn là dữ liệu không đáng tin. Trợ lý chỉ soạn PaymentIntent;
            AgentShield sẽ tự tra cứu merchant registry và kiểm tra 2 lớp.
          </p>
        </div>
        <span className="pill-tag">
          <ShieldAlert size={13} aria-hidden="true" />
          Chế độ soạn lệnh — Không trừ ví
        </span>
      </div>

      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", marginBottom: "1rem" }}>
        {reviews.map((rev) => (
          <button
            key={rev.id}
            type="button"
            className="btn btn-secondary"
            style={{ fontSize: "0.8rem", padding: "0.45rem 0.75rem" }}
            onClick={() => submitPrompt(rev.user_request, rev)}
          >
            {rev.scenario_label}
          </button>
        ))}
      </div>

      <div className="chat-thread" aria-live="polite">
        {messages.map((msg) => {
          const linked = msg.linkedReviewId
            ? reviews.find((r) => r.id === msg.linkedReviewId)
            : undefined;
          return (
            <div key={msg.id} className={`chat-bubble chat-bubble--${msg.role}`}>
              <p style={{ margin: 0, whiteSpace: "pre-wrap" }}>{msg.text}</p>
              {linked && (
                <div
                  style={{
                    marginTop: "0.75rem",
                    paddingTop: "0.65rem",
                    borderTop: "1px solid var(--border-color)",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: "0.75rem",
                    flexWrap: "wrap",
                  }}
                >
                  <RiskBadge level={linked.final_level} />
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => onOpenReview(linked.id)}
                  >
                    Mở màn hình duyệt xác thực
                    <ArrowRight size={15} aria-hidden="true" />
                  </button>
                </div>
              )}
            </div>
          );
        })}
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          submitPrompt(input);
        }}
        style={{ display: "flex", gap: "0.65rem", marginTop: "1rem" }}
      >
        <label htmlFor="assistant-prompt-input" className="sr-only" style={{ position: "absolute", width: 1, height: 1, overflow: "hidden" }}>
          Nhập yêu cầu cho trợ lý AI
        </label>
        <input
          id="assistant-prompt-input"
          className="input-field"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Nhập yêu cầu mua hàng (VD: Đặt 1 phần cơm gà xối mỡ)..."
        />
        <button type="submit" className="btn btn-primary">
          <Send size={15} aria-hidden="true" />
          Gửi
        </button>
      </form>
    </section>
  );
}
