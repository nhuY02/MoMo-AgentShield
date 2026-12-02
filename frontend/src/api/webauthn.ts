import type { WebAuthnChallenge } from "../types/contracts";
import { post } from "./client";

function toBytes(value: string): Uint8Array<ArrayBuffer> {
  const base64 = value.replace(/-/g, "+").replace(/_/g, "/");
  const binary = atob(base64.padEnd(Math.ceil(base64.length / 4) * 4, "="));
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
  return bytes;
}

function toBase64Url(buffer: ArrayBuffer): string {
  const binary = Array.from(new Uint8Array(buffer), (byte) => String.fromCharCode(byte)).join("");
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export async function deviceCanVerify(): Promise<boolean> {
  try {
    return (
      window.isSecureContext &&
      typeof PublicKeyCredential !== "undefined" &&
      (await PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable())
    );
  } catch {
    return false;
  }
}

type Json = Record<string, unknown>;

export async function registerDevice(): Promise<void> {
  const challenge = await post<WebAuthnChallenge>("/webauthn/register/options");
  const options = challenge.public_key as Json & { user: Json; excludeCredentials?: Json[] };
  const credential = (await navigator.credentials.create({
    publicKey: {
      ...(options as unknown as PublicKeyCredentialCreationOptions),
      challenge: toBytes(options.challenge as string),
      user: {
        ...(options.user as unknown as PublicKeyCredentialUserEntity),
        id: toBytes(options.user.id as string),
      },
      excludeCredentials: (options.excludeCredentials ?? []).map((item) => ({
        type: "public-key" as const,
        id: toBytes(item.id as string),
      })),
    },
  })) as PublicKeyCredential | null;
  if (!credential) throw new Error("Bạn đã hủy đăng ký thiết bị.");
  const response = credential.response as AuthenticatorAttestationResponse;
  await post("/webauthn/register/finish", {
    challenge_id: challenge.challenge_id,
    credential: {
      id: credential.id,
      rawId: toBase64Url(credential.rawId),
      type: "public-key",
      response: {
        clientDataJSON: toBase64Url(response.clientDataJSON),
        attestationObject: toBase64Url(response.attestationObject),
        transports: response.getTransports?.() ?? [],
      },
    },
  });
}

export interface Assertion {
  challenge_id: string;
  credential: Json;
}

/** The server derives the challenge from this exact offer, so the signature covers its amount. */
export async function verifyForOffer(offerId: string): Promise<Assertion> {
  const challenge = await post<WebAuthnChallenge>(`/offers/${offerId}/challenge`);
  const options = challenge.public_key as Json & { allowCredentials?: Json[] };
  const credential = (await navigator.credentials.get({
    publicKey: {
      ...(options as unknown as PublicKeyCredentialRequestOptions),
      challenge: toBytes(options.challenge as string),
      allowCredentials: (options.allowCredentials ?? []).map((item) => ({
        type: "public-key" as const,
        id: toBytes(item.id as string),
      })),
    },
  })) as PublicKeyCredential | null;
  if (!credential) throw new Error("Bạn đã hủy xác thực.");
  const response = credential.response as AuthenticatorAssertionResponse;
  return {
    challenge_id: challenge.challenge_id,
    credential: {
      id: credential.id,
      rawId: toBase64Url(credential.rawId),
      type: "public-key",
      response: {
        clientDataJSON: toBase64Url(response.clientDataJSON),
        authenticatorData: toBase64Url(response.authenticatorData),
        signature: toBase64Url(response.signature),
        userHandle: response.userHandle ? toBase64Url(response.userHandle) : null,
      },
    },
  };
}
