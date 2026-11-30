import { useState } from "react";
import { Link2, Lock, ScrollText } from "lucide-react";
import type { AuditEvent, RiskLevel } from "../types/contracts";
import { formatTimeVi } from "../utils/format";
import { RiskBadge } from "./RiskBadge";

interface AuditViewProps {
  events: AuditEvent[];
}

export function AuditView({ events }: AuditViewProps) {
  const [riskFilter, setRiskFilter] = useState<"ALL" | RiskLevel>("ALL");

  const filtered =
    riskFilter === "ALL" ? events : events.filter((e) => e.risk_level === riskFilter);

  return (
    <section className="card">
      <div className="card-header">
        <div>
          <h2 className="card-title">
            <ScrollText
              size={18}
              aria-hidden="true"
              style={{ verticalAlign: "text-bottom", marginRight: "0.4rem" }}
            />
            Nhật ký kiểm toán bất biến (Append-only Audit Log)
          </h2>
          <p className="card-subtitle">
            Ép chỉ-thêm ở mức PostgreSQL (trigger chặn UPDATE/DELETE) và liên kết chuỗi hash để phát
            hiện chỉnh sửa.
          </p>
        </div>

        <div style={{ display: "flex", gap: "0.5rem", alignItems: "center", flexWrap: "wrap" }}>
          <span className="pill-tag">
            <Lock size={12} aria-hidden="true" />
            Chỉ đọc · Append-only
          </span>
          <label htmlFor="audit-risk-filter" style={{ fontSize: "0.82rem", color: "var(--text-secondary)" }}>
            Lọc mức:
          </label>
          <select
            id="audit-risk-filter"
            className="select-field"
            style={{ width: "auto", padding: "0.35rem 0.65rem" }}
            value={riskFilter}
            onChange={(e) => setRiskFilter(e.target.value as "ALL" | RiskLevel)}
          >
            <option value="ALL">Tất cả</option>
            <option value="GREEN">Xanh</option>
            <option value="YELLOW">Vàng</option>
            <option value="RED">Đỏ</option>
          </select>
        </div>
      </div>

      <div
        tabIndex={0}
        role="region"
        aria-labelledby="audit-log-table-caption"
        className="table-wrapper"
      >
        <table className="data-table">
          <caption id="audit-log-table-caption">
            Chuỗi sự kiện kiểm toán AgentShield ({filtered.length} bản ghi)
          </caption>
          <thead>
            <tr>
              <th>Thời gian</th>
              <th>Sự kiện</th>
              <th>Chủ thể</th>
              <th>Mức</th>
              <th>Mô tả</th>
              <th>Chuỗi Hash</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((ev) => (
              <tr key={ev.id}>
                <th className="mono" style={{ whiteSpace: "nowrap" }}>
                  {formatTimeVi(ev.timestamp)}
                </th>
                <td data-label="Sự kiện" className="mono">
                  {ev.event_type}
                </td>
                <td data-label="Chủ thể" className="mono">
                  {ev.actor}
                </td>
                <td data-label="Mức">
                  {ev.risk_level ? <RiskBadge level={ev.risk_level} showAction={false} /> : "—"}
                </td>
                <td data-label="Mô tả">{ev.summary_vi}</td>
                <td data-label="Chuỗi Hash" className="mono" style={{ fontSize: "0.75rem" }}>
                  <Link2 size={12} aria-hidden="true" style={{ marginRight: "0.25rem", verticalAlign: "middle" }} />
                  {ev.prev_hash.slice(0, 6)}… → {ev.entry_hash.slice(0, 8)}…
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
