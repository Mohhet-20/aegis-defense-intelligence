// Passkeys in the browser: turn the server's JSON options into what navigator.credentials
// expects (ArrayBuffers), and the browser's credential back into JSON for the server.
// Written out rather than relying on PublicKeyCredential.parseCreationOptionsFromJSON /
// toJSON(), which not every supported browser has yet.

type Json = Record<string, unknown>

export function passkeysSupported(): boolean {
  return typeof window !== 'undefined' && typeof window.PublicKeyCredential === 'function' && !!navigator.credentials
}

export function fromB64url(value: string): ArrayBuffer {
  const b64 = value.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - (value.length % 4)) % 4)
  const bin = atob(b64)
  const out = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i)
  return out.buffer
}

export function toB64url(buf: ArrayBuffer | ArrayBufferView | null): string | null {
  if (!buf) return null
  const bytes = buf instanceof ArrayBuffer ? new Uint8Array(buf) : new Uint8Array(buf.buffer, buf.byteOffset, buf.byteLength)
  let bin = ''
  for (const b of bytes) bin += String.fromCharCode(b)
  return btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}

const descriptors = (list: unknown) =>
  Array.isArray(list) ? list.map((d: Json) => ({ ...d, id: fromB64url(String(d.id)) })) : undefined

export function creationOptions(o: Json): PublicKeyCredentialCreationOptions {
  const user = o.user as Json
  return {
    ...(o as unknown as PublicKeyCredentialCreationOptions),
    challenge: fromB64url(String(o.challenge)),
    user: { ...(user as unknown as PublicKeyCredentialUserEntity), id: fromB64url(String(user.id)) },
    excludeCredentials: descriptors(o.excludeCredentials) as PublicKeyCredentialDescriptor[] | undefined,
  }
}

export function requestOptions(o: Json): PublicKeyCredentialRequestOptions {
  return {
    ...(o as unknown as PublicKeyCredentialRequestOptions),
    challenge: fromB64url(String(o.challenge)),
    allowCredentials: descriptors(o.allowCredentials) as PublicKeyCredentialDescriptor[] | undefined,
  }
}

export function credentialToJson(cred: PublicKeyCredential): Json {
  const r = cred.response as AuthenticatorAttestationResponse & AuthenticatorAssertionResponse
  const response: Json = { clientDataJSON: toB64url(r.clientDataJSON) }
  if ('attestationObject' in r && r.attestationObject) {
    response.attestationObject = toB64url(r.attestationObject)
    if (typeof r.getTransports === 'function') response.transports = r.getTransports()
  } else {
    response.authenticatorData = toB64url(r.authenticatorData)
    response.signature = toB64url(r.signature)
    response.userHandle = toB64url(r.userHandle)
  }
  return {
    id: cred.id,
    rawId: toB64url(cred.rawId),
    type: cred.type,
    response,
    authenticatorAttachment: cred.authenticatorAttachment ?? undefined,
    clientExtensionResults: cred.getClientExtensionResults?.() ?? {},
  }
}

/** A friendly message for the browser's errors; null when the person simply cancelled. */
export function passkeyErrorMessage(err: unknown): string | null {
  const name = err instanceof DOMException ? err.name : ''
  if (name === 'NotAllowedError' || name === 'AbortError') return null
  if (name === 'InvalidStateError') return 'This passkey is already registered.'
  if (name === 'SecurityError') return 'Passkeys need AEGIS to be opened at its domain name (for example http://localhost), not an IP address.'
  if (name === 'NotSupportedError') return 'This browser or device cannot create a passkey of the required kind.'
  return err instanceof Error ? err.message : 'The passkey step failed.'
}

export async function createPasskey(options: Json): Promise<Json> {
  const cred = (await navigator.credentials.create({ publicKey: creationOptions(options) })) as PublicKeyCredential | null
  if (!cred) throw new DOMException('cancelled', 'NotAllowedError')
  return credentialToJson(cred)
}

export async function signWithPasskey(options: Json): Promise<Json> {
  const cred = (await navigator.credentials.get({ publicKey: requestOptions(options) })) as PublicKeyCredential | null
  if (!cred) throw new DOMException('cancelled', 'NotAllowedError')
  return credentialToJson(cred)
}
