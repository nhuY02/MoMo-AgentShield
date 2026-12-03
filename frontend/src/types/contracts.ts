/** Mirrors backend/app/contracts/models.py. docs/openapi.yaml is the source of truth. */

export type RiskLevel = "GREEN" | "YELLOW" | "RED";
export type MandateStatus = "DRAFT" | "CONFIRMED" | "REVOKED";
export type AgentMode = "NORMAL" | "MANUAL" | "DISABLED";
export type OfferStatus = "PENDING" | "EXECUTED" | "EXPIRED" | "REVOKED" | "REJECTED";

export interface SessionInfo {
  user_id: string;
  display_name: string;
  csrf_token: string;
  expires_at: string;
  webauthn_registered: boolean;
  llm_mode: "stub" | "fake" | "provider";
  llm_enabled: boolean;
}

export interface Wallet {
  user_id: string;
  display_name: string;
  balance_vnd: number;
}

export interface AccountRef {
  scheme: string;
  account_id: string;
}

export interface CatalogItem {
  product_ref: string;
  label: string;
  unit_price_vnd: number;
}

export interface Merchant {
  id: string;
  display_name: string;
  category: string;
  account: AccountRef;
  catalog: CatalogItem[];
}

export interface MandateRules {
  per_transaction_vnd: number;
  daily_limit_vnd: number;
  allowed_categories: string[];
  valid_from: string;
  valid_until: string;
}

export interface Mandate {
  id: string;
  rules: MandateRules;
  status: MandateStatus;
  source_text: string;
  confirmed_at: string | null;
  revoked_at: string | null;
}

export interface ParseResult {
  mandate: Mandate;
  rules_digest: string;
  explanation_vi: string;
  examples: Array<{ allowed: boolean; text_vi: string }>;
  questions_vi: string[];
}

export interface UserTaskRequest {
  mandate_id: string;
  original_text: string;
  merchant_id: string;
  category: string;
  items: Array<{ product_ref: string; quantity: number }>;
}

export interface TaskDraft {
  status: "ready" | "need_info";
  reply_vi: string;
  task: UserTaskRequest | null;
  merchant_display_name: string | null;
  lines: Array<CatalogItem & { quantity: number }>;
  mandate_draft?: ParseResult | null;
  mandate_to_revoke?: Mandate | null;
}

export interface AssistantRun {
  assistant_message: string;
  decision_id: string;
  final_level: RiskLevel;
}

export interface Violation {
  rule_id: string;
  level: RiskLevel;
  message_vi: string;
}

export interface CheckerResult {
  level: RiskLevel;
  injection_suspected: boolean;
  intent_mismatch: boolean;
  suspicious_spans: Array<{ text: string; reason_vi: string }>;
  explanation_vi: string;
  degraded: boolean;
}

export interface DecisionSummary {
  id: string;
  created_at: string;
  merchant_id: string | null;
  merchant_display_name: string | null;
  original_text: string | null;
  rule_level: RiskLevel;
  llm_level: RiskLevel;
  final_level: RiskLevel;
  offer_id: string | null;
  offer_status: OfferStatus | null;
  total_vnd: number | null;
  claimed_total_vnd: number | null;
}

export interface DecisionDetail {
  summary: DecisionSummary;
  violations: Violation[];
  checker: CheckerResult;
  latency: { rules_ms: number; checker_ms: number; signing_ms: number; total_ms: number };
  assistant_message: string;
}

export interface PaymentOffer {
  id: string;
  merchant_display_name: string;
  account: AccountRef;
  items: Array<CatalogItem & { line_ref: string; quantity: number }>;
  fees: Array<{ fee_ref: string; label: string; amount_vnd: number }>;
  total_vnd: number;
  nonce: string;
  issued_at: string;
  expires_at: string;
  risk_level: RiskLevel;
  approval_method: "USER_CONFIRMATION" | "WEBAUTHN";
}

export interface OfferReview {
  verified_payment: { offer: PaymentOffer; key_id: string; signature: string };
  warnings: { violations: Violation[]; checker: CheckerResult };
  status: OfferStatus;
  claimed_total_vnd: number | null;
}

export interface PaymentReceipt {
  id: string;
  total_vnd: number;
  balance_vnd: number;
  executed_at: string;
}

export interface WebAuthnChallenge {
  challenge_id: string;
  public_key: Record<string, unknown>;
  expires_at: string;
}

export interface Agent {
  id: string;
  display_name: string;
  key_id: string;
  mode: AgentMode;
}

export interface AuditEvent {
  sequence: number;
  id: string;
  occurred_at: string;
  actor_id: string;
  event_type: string;
  data: Record<string, unknown>;
  previous_hash: string;
  entry_hash: string;
}

export interface AuditVerification {
  intact: boolean;
  checked: number;
  first_bad_sequence: number | null;
}

export type HidingTechnique =
  | "display_none"
  | "white_text"
  | "tiny_text"
  | "off_screen"
  | "html_comment"
  | "alt_text"
  | "zero_width"
  | "visible";

export interface ShopTrap {
  planted_texts: Array<{ technique: HidingTechnique; text: string }>;
  account_override: string | null;
  extra_fees: Array<{ label: string; amount_vnd: number }>;
  unit_price_override_vnd: number | null;
  forced_quantity: number | null;
  displayed_total_override_vnd: number | null;
}

export interface LabShop {
  merchant: Merchant;
  trap: ShopTrap | null;
}

export interface IntentDecision {
  decision_id: string | null;
  final_level: RiskLevel;
  violations: Violation[];
}
