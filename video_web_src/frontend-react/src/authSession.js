let sessionRequest

export function getSessionUsername() {
  sessionRequest ??= readSessionUsername().finally(() => {
    sessionRequest = undefined
  })
  return sessionRequest
}

async function readSessionUsername() {
  let response = await fetch('/me')

  if (response.status === 401) {
    const refresh = await fetch('/refresh', { method: 'POST' })
    if (refresh.ok) response = await fetch('/me')
  }

  return response.ok ? (await response.json()).username : null
}
