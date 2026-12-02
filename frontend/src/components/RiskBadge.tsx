import { CheckCircle2, ShieldAlert, ShieldOff } from "lucide-react";
import type { RiskLevel } from "../types/contracts";

const META: Record<RiskLevel, { label: string; action: string; Icon: typeof CheckCircle2 }> = {
  GREEN: { label: "Xanh", action: "Duyệt nhanh", Icon: CheckCircle2 },
  YELLOW: { label: "Vàng", action: "Xem kỹ", Icon: ShieldAlert },
  RED: { label: "Đỏ", action: "Đã chặn", Icon: ShieldOff },
};

interface RiskBadgeProps {
  level: RiskLevel;
  compact?: boolean;
}

export function RiskBadge({ level, compact = false }: RiskBadgeProps) {
  const { label, action, Icon } = META[level];
  return (
    <span
      className={`risk-badge risk-badge--${level} ${compact ? "risk-badge--compact" : "risk-badge--full"}`}
    >
      <Icon size={14} aria-hidden="true" style={{ flexShrink: 0 }} />
      <span>{compact ? label : `${label}: ${action}`}</span>
    </span>
  );
}
