export type Me = { name: string; role: 'employee' | 'manager'; new_replies: number; waiting: number }
export type Source = { document_id: string; title: string; section: string; text: string }
export type Match = { id: string; question: string; answer: string; author_name: string; updated_on: string }
export type Saved = Match & { visible_to: 'everyone' | 'managers' }
export type Reply = { demo: boolean } & (
  | { kind: 'documents'; text: string; sources: Source[] }
  | { kind: 'saved'; saved: Match }
  | { kind: 'sent' })
export type MyQuestion = {
  id: string; text: string; asked_at: string; is_new: boolean
  reply: string | null; author_name: string | null; replied_at: string | null
}
export type Waiting = { id: string; text: string; asked_at: string; asked_by: string }
export type Doc = { id: string; title: string; updated_on: string; body: string }

export const day = (date: string) => new Date(date).toLocaleDateString('en-GB', { dateStyle: 'long' })

const API_URL = import.meta.env.VITE_API_URL ?? '' // empty on your own computer
const LOGIN_URL = import.meta.env.VITE_SUPABASE_URL ?? ''
const KEY = 'session'

// The token lasts an hour and is forgotten when the tab is closed.
export const token = () => sessionStorage.getItem(KEY)
export const signOut = () => {
  sessionStorage.removeItem(KEY)
  window.dispatchEvent(new Event('signed-out'))
}

async function send(url: string, init: RequestInit): Promise<Response> {
  try {
    return await fetch(url, init)
  } catch {
    throw new Error('No connection. Check your internet and try again.')
  }
}

/** A free server sleeps when nobody uses it. Wake it while the person is still typing. */
export const wakeServer = () => { fetch(`${API_URL}/api/health`).catch(() => {}) }

export async function signIn(email: string, password: string): Promise<void> {
  const reply = await send(`${LOGIN_URL}/auth/v1/token?grant_type=password`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', apikey: import.meta.env.VITE_SUPABASE_KEY ?? '' },
    body: JSON.stringify({ email, password }),
  })
  if (reply.status === 400) throw new Error('Wrong email or password.')
  if (!reply.ok) throw new Error('Signing in does not work right now. Please try again later.')
  sessionStorage.setItem(KEY, (await reply.json()).access_token)
}

export async function api<T>(path: string, body?: unknown, method = body ? 'POST' : 'GET'): Promise<T> {
  const reply = await send(`${API_URL}/api${path}`, {
    method,
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token()}` },
    body: body ? JSON.stringify(body) : undefined,
  })
  if (reply.status === 401) {
    signOut()
    throw new Error('Please sign in again.')
  }
  const data = await reply.json().catch(() => null)
  if (!reply.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : 'Something went wrong. Please try again.')
  return data as T
}
