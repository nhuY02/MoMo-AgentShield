import { CheckCircle2, ShieldAlert, ShieldOff } from "lucide-react";
import type { RiskLevel } from "../types/contracts";

interface RiskBadgeProps {
  level: RiskLevel;
  showAction?: boolean;
}

const RISK_META: Record<
  RiskLevel,
  { label: string; action: string; Icon: typeof CheckCircle2 }
> = {
  GREEN: {
    label: "Xanh",
    action: "Duyệt nhanh",
    Icon: CheckCircle2,
  },
  YELLOW: {
    label: "Vàng",
    action: "Xem kỹ + WebAuthn",
    Icon: ShieldAlert,
  },
  RED: {
    label: "Đỏ",
    action: "Đã chặn",
    Icon: ShieldOff,
  },
};

export function RiskBadge({ level, showAction = true }: RiskBadgeProps) {
  const { label, action, Icon } = RISK_META[level];
  return (
    <span
      className={`risk-badge risk-badge--${level} ${
        showAction ? "risk-badge--full" : "risk-badge--compact"
      }`}
    >
      <Icon size={14} aria-hidden="true" style={{ flexShrink: 0 }} />
      <span>{showAction ? `${label} — ${action}` : label}</span>
    </span>
  );
}
