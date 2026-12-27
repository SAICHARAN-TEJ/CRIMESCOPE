/** Passkeys in the browser. The device checks the person and the address of this site. */
import { ApiError, auth, me, type Step } from '@/api'

const PK = globalThis.PublicKeyCredential as any
export const canUsePasskeys = () => typeof PK?.parseCreationOptionsFromJSON === 'function'

async function ask(work: () => Promise<Credential | null>): Promise<any> {
  try {
    const credential = await work()
    if (credential) return (credential as any).toJSON()
  } catch (e) {
    if ((e as Error).name === 'InvalidStateError') throw new ApiError('This device already has a passkey for you.', 0)
  }
  throw new ApiError('No passkey was used. You can try again.', 0)
}

export async function signInWithPasskey(): Promise<Step> {
  const { setup, options } = await auth.passkeyOptions()
  const publicKey = PK.parseRequestOptionsFromJSON(options)
  return auth.passkey(setup, await ask(() => navigator.credentials.get({ publicKey })))
}

export async function addPasskey(ticket?: string): Promise<Step> {
  const { setup, options } = await me.startPasskey(ticket)
  const publicKey = PK.parseCreationOptionsFromJSON(options)
  const credential = await ask(() => navigator.credentials.create({ publicKey }))
  return me.addPasskey(setup, credential, deviceName(navigator.userAgent), ticket)
}

/** "Chrome on Windows": enough to recognise one's own devices. */
export function deviceName(agent: string): string {
  const pick = (names: [RegExp, string][]) => names.find(([p]) => p.test(agent))?.[1]
  const browser = pick([[/Edg\//, 'Edge'], [/Firefox\//, 'Firefox'], [/OPR\//, 'Opera'], [/Chrome\//, 'Chrome'], [/Safari\//, 'Safari']])
  const system = pick([[/iPhone|iPad/, 'iPhone or iPad'], [/Android/, 'Android'], [/Windows/, 'Windows'], [/Mac OS/, 'Mac'], [/Linux/, 'Linux']])
  return browser && system ? `${browser} on ${system}` : browser ?? system ?? 'Unknown device'
}
