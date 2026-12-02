import type { PaymentOffer } from "../types/contracts";

/** Same bytes as backend/app/contracts/canonical.py: sorted keys, no spaces, plain Unicode. */
export function canonicalJson(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(canonicalJson).join(",")}]`;
  if (value !== null && typeof value === "object") {
    const entries = Object.entries(value as Record<string, unknown>);
    entries.sort(([left], [right]) => (left < right ? -1 : left > right ? 1 : 0));
    return `{${entries.map(([key, item]) => `${JSON.stringify(key)}:${canonicalJson(item)}`).join(",")}}`;
  }
  return JSON.stringify(value);
}

/** The digest of exactly what is on screen, so a stale or swapped screen cannot be approved. */
export async function offerDigest(offer: PaymentOffer): Promise<string> {
  const bytes = new TextEncoder().encode(canonicalJson(offer));
  const hash = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(hash), (byte) => byte.toString(16).padStart(2, "0")).join("");
}
