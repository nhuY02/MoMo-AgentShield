import { useEffect, useState } from "react";
import { Link2, ScrollText } from "lucide-react";
import { api, messageOf } from "../api/client";
import type { AuditEvent, AuditVerification } from "../types/contracts";
import { formatTime, formatVnd, labelEvent, labelLevel, labelMode, labelRule } from "../utils/format";

function describe(event: AuditEvent): string {
  const { data } = event;
  const parts: string[] = [];
  if (typeof data.merchant === "string") parts.push(data.merchant);
  if (typeof data.total_vnd === "number") parts.push(formatVnd(data.total_vnd));
  if (typeof data.final_level === "string") parts.push(`mức ${labelLevel(data.final_level)}`);
  if (Array.isArray(data.rules) && data.rules.length > 0) {
    parts.push(data.rules.map((rule) => labelRule(String(rule))).join(", "));
  }
  if (typeof data.cancelled_offers === "number") parts.push(`hủy ${data.cancelled_offers} đề nghị chờ`);
  if (typeof data.mode === "string") parts.push(labelMode(data.mode));
  return parts.join(" · ");
}

export function AuditView() {
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [check, setCheck] = useState<AuditVerification | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    api<{ events: AuditEvent[] }>("/audit?limit=100&newest=true")
      .then((page) => alive && setEvents(page.events))
      .catch((problem: unknown) => alive && setError(messageOf(problem)));
    return () => {
      alive = false;
    };
  }, []);

  const verify = async () => {
    setError("");
    try {
      setCheck(await api<AuditVerification>("/audit/verify"));
    } catch (problem) {
      setError(messageOf(problem));
    }
  };

  return (
    <section className="card">
      <div className="card-header">
        <div>
          <h2 className="card-title">
            <ScrollText size={18} aria-hidden="true" className="icon-inline" /> Nhật ký
          </h2>
          <p className="card-subtitle">
            Database chỉ cho ghi thêm, không cho sửa hay xóa. Mỗi dòng khóa vào dòng trước bằng mã băm.
          </p>
        </div>
        <button type="button" className="btn btn-secondary" onClick={verify}>
          <Link2 size={15} aria-hidden="true" /> Kiểm tra chuỗi
        </button>
      </div>
      {error && <div className="notice notice--error">{error}</div>}
      {check && (
        <div className={`notice ${check.intact ? "notice--success" : "notice--error"}`}>
          {check.intact
            ? `Chuỗi còn nguyên: đã kiểm ${check.checked} dòng của toàn hệ thống.`
            : `Chuỗi bị sửa ở dòng ${check.first_bad_sequence ?? "?"}.`}
        </div>
      )}
      <div className="table-wrapper" role="region" aria-label="Nhật ký" tabIndex={0}>
        <table className="data-table">
          <thead>
            <tr>
              <th>Thời gian</th>
              <th>Sự kiện</th>
              <th>Chi tiết</th>
              <th>Mã băm</th>
            </tr>
          </thead>
          <tbody>
            {events.map((event) => (
              <tr key={event.id}>
                <th className="mono">{formatTime(event.occurred_at)}</th>
                <td data-label="Sự kiện">{labelEvent(event.event_type)}</td>
                <td data-label="Chi tiết">{describe(event)}</td>
                <td data-label="Mã băm" className="mono">
                  {event.previous_hash.slice(0, 6)}… → {event.entry_hash.slice(0, 6)}…
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
