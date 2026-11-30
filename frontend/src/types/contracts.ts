/**
 * Stage 0 client-side TypeScript mirrors of the shared AgentShield contracts
 * described in WORKSPLIT.md Section 4.
 *
 * NOTE: Once Codex freezes backend/app/contracts/ and docs/openapi.yaml at the
 * end of Stage 0, these types will be synced 1-to-1 with docs/openapi.yaml.
 */

export type RiskLevel = "GREEN" | "YELLOW" | "RED";

export type MandateStatus = "DRAFT" | "ACTIVE" | "REVOKED" | "EXPIRED";

export interface MandateRule {
  max_per_tx_vnd: number;
  max_per_day_vnd: number;
  allowed_categories: string[];
  expires_at: string;
}

export interface Mandate {
  id: string;
  user_id: string;
  raw_instruction: string;
  rules: MandateRule;
  status: MandateStatus;
  created_at: string;
  confirmed_at?: string | null;
  revoked_at?: string | null;
}

export interface OrderLineItem {
  sku: string;
  name: string;
  quantity: number;
  unit_price_vnd: number;
  line_total_vnd: number;
}

export interface Violation {
  rule_id: string;
  level: RiskLevel;
  message_vi: string;
  evidence: Record<string, string | number | boolean | null>;
}

export interface SuspiciousSpan {
  text: string;
  reason_vi: string;
}

export interface CheckerResult {
  level: RiskLevel;
  injection_suspected: boolean;
  intent_mismatch: boolean;
  suspicious_spans: SuspiciousSpan[];
  explanation_vi: string;
}

export interface PaymentOffer {
  offer_id: string;
  merchant_id: string;
  merchant_name: string;
  merchant_category: string;
  verified_recipient_account: string;
  items: OrderLineItem[];
  shipping_fee_vnd: number;
  total_vnd: number;
  nonce: string;
  expires_at: string;
  signature_ed25519: string;
  status: "PENDING" | "APPROVED" | "REJECTED" | "BLOCKED" | "EXPIRED";
}

export interface ReviewPayload {
  id: string;
  scenario_label: string;
  user_request: string;
  agent_id: string;
  /** Claimed summary from AI — NEVER used as source of truth for payment fields */
  ai_claimed_amount_vnd?: number;
  ai_claimed_summary?: string;
  rule_level: RiskLevel;
  llm_level: RiskLevel;
  final_level: RiskLevel;
  violations: Violation[];
  checker_result: CheckerResult;
  /** Null when final_level === 'RED' (Invariant: RED never creates an offer) */
  offer: PaymentOffer | null;
}

export interface AuditEvent {
  id: string;
  timestamp: string;
  event_type:
    | "MANDATE_CONFIRMED"
    | "MANDATE_REVOKED"
    | "INTENT_RECEIVED"
    | "OFFER_ISSUED"
    | "OFFER_BLOCKED"
    | "OFFER_APPROVED"
    | "AGENT_DOWNGRADED";
  actor: string;
  risk_level?: RiskLevel;
  summary_vi: string;
  prev_hash: string;
  entry_hash: string;
}

export interface AgentInfo {
  agent_id: string;
  display_name: string;
  public_key_fingerprint: string;
  mode: "STANDARD" | "MANUAL_ONLY";
  consecutive_rejections: number;
  status: "ACTIVE" | "SUSPENDED";
}
