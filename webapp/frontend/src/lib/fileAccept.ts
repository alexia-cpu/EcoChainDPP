/**
 * `accept` filter for the inputs that take a signed credential (.vc.jwt).
 *
 * On iPhone/iPad Safari maps `accept` to iOS file types, and `.jwt` / `application/vc+jwt` have none,
 * so the Files picker greys out every credential. There we drop the filter and let the content check
 * do the work; on desktop the picker keeps showing only .jwt and .txt files.
 */
export function isIOS(userAgent: string, platform: string, maxTouchPoints: number): boolean {
  // iPadOS reports itself as a Mac, so a touch screen gives it away
  return /iPhone|iPad|iPod/.test(userAgent) || (platform === 'MacIntel' && maxTouchPoints > 1)
}

const JWT_ACCEPT = '.jwt,.txt,application/vc+jwt,text/plain'

export function credentialAcceptFor(userAgent: string, platform: string, maxTouchPoints: number): string | undefined {
  return isIOS(userAgent, platform, maxTouchPoints) ? undefined : JWT_ACCEPT
}

export const credentialAccept: string | undefined = typeof navigator === 'undefined'
  ? JWT_ACCEPT
  : credentialAcceptFor(navigator.userAgent, navigator.platform, navigator.maxTouchPoints)
