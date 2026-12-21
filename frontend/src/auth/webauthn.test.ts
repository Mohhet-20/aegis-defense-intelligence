import { describe, expect, it } from 'vitest'
import { creationOptions, credentialToJson, fromB64url, passkeyErrorMessage, requestOptions, toB64url } from './webauthn'

const bytes = (b: ArrayBuffer | ArrayBufferView) => Array.from(b instanceof ArrayBuffer ? new Uint8Array(b) : new Uint8Array(b.buffer))

describe('base64url', () => {
  it('round-trips every byte value without padding or +/ characters', () => {
    const all = new Uint8Array(256).map((_, i) => i)
    const text = toB64url(all)!
    expect(text).not.toMatch(/[+/=]/)
    expect(bytes(fromB64url(text))).toEqual(Array.from(all))
    expect(toB64url(null)).toBeNull()
  })
})

describe('options from the server', () => {
  it('decodes the challenge, user id and credential ids', () => {
    const c = creationOptions({
      challenge: toB64url(new Uint8Array([1, 2, 3])), rp: { id: 'localhost', name: 'AEGIS' },
      user: { id: toB64url(new Uint8Array([9])), name: 'analyst', displayName: 'Analyst' },
      pubKeyCredParams: [{ type: 'public-key', alg: -7 }],
      excludeCredentials: [{ type: 'public-key', id: toB64url(new Uint8Array([7, 7])) }],
    })
    expect(bytes(c.challenge as ArrayBuffer)).toEqual([1, 2, 3])
    expect(bytes(c.user.id as ArrayBuffer)).toEqual([9])
    expect(bytes(c.excludeCredentials![0].id as ArrayBuffer)).toEqual([7, 7])
    expect(c.rp.id).toBe('localhost')

    const r = requestOptions({ challenge: toB64url(new Uint8Array([5])), rpId: 'localhost' })
    expect(bytes(r.challenge as ArrayBuffer)).toEqual([5])
    expect(r.allowCredentials).toBeUndefined()
  })
})

describe('credential to JSON', () => {
  it('encodes an assertion for the server', () => {
    const cred = {
      id: 'AQI', rawId: new Uint8Array([1, 2]).buffer, type: 'public-key', authenticatorAttachment: 'platform',
      getClientExtensionResults: () => ({}),
      response: { clientDataJSON: new Uint8Array([3]).buffer, authenticatorData: new Uint8Array([4]).buffer,
        signature: new Uint8Array([5]).buffer, userHandle: null },
    } as unknown as PublicKeyCredential
    expect(credentialToJson(cred)).toEqual({
      id: 'AQI', rawId: 'AQI', type: 'public-key', authenticatorAttachment: 'platform', clientExtensionResults: {},
      response: { clientDataJSON: 'Aw', authenticatorData: 'BA', signature: 'BQ', userHandle: null },
    })
  })

  it('encodes a registration with its transports', () => {
    const cred = {
      id: 'AQI', rawId: new Uint8Array([1, 2]).buffer, type: 'public-key', authenticatorAttachment: null,
      response: { clientDataJSON: new Uint8Array([3]).buffer, attestationObject: new Uint8Array([6]).buffer, getTransports: () => ['internal'] },
    } as unknown as PublicKeyCredential
    const json = credentialToJson(cred) as { response: Record<string, unknown> }
    expect(json.response).toEqual({ clientDataJSON: 'Aw', attestationObject: 'Bg', transports: ['internal'] })
  })
})

describe('error messages', () => {
  it('stays quiet when the person cancels and explains the rest', () => {
    expect(passkeyErrorMessage(new DOMException('x', 'NotAllowedError'))).toBeNull()
    expect(passkeyErrorMessage(new DOMException('x', 'InvalidStateError'))).toMatch(/already registered/)
    expect(passkeyErrorMessage(new DOMException('x', 'SecurityError'))).toMatch(/domain name/)
  })
})
