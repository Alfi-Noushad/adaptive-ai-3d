export function getPublicBaseUrl(): string {
  const configured = import.meta.env.VITE_PUBLIC_BASE_URL?.trim()
  const baseUrl = configured || window.location.origin
  return baseUrl.replace(/\/+$/, '')
}

export function getArLink(projectId: string): string {
  return `${getPublicBaseUrl()}/ar/${encodeURIComponent(projectId)}`
}

export function isLocalhostUrl(url: string): boolean {
  try {
    const hostname = new URL(url).hostname.toLowerCase()
    return hostname === 'localhost'
      || hostname === '127.0.0.1'
      || hostname === '[::1]'
      || hostname === '::1'
  } catch {
    return false
  }
}
