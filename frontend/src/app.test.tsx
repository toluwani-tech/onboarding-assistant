import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { App } from './App'

const json = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status }))
const source = { document_id: 'sick-leave', title: 'When you are ill', section: 'Telling us', text: 'Call the **front desk**.' }
let questions: () => Promise<Response>
let role = 'employee'
let sent: [string, string, unknown][] = []
let extra: Record<string, unknown> = {}

beforeEach(() => {
  sessionStorage.setItem('session', 'token')
  role = 'employee'; sent = []; extra = {}
  vi.stubGlobal('fetch', (url: string, init: RequestInit = { method: 'GET' }) => {
    if (init.method !== 'GET') sent.push([init.method!, url, init.body ? JSON.parse(String(init.body)) : null])
    if (url in extra && init.method === 'GET') return json(extra[url])
    if (init.method !== 'GET' && /inbox|my-questions|saved-answers/.test(url)) return Promise.resolve(new Response(null, { status: 204 }))
    if (url.includes('/auth/')) return json({ detail: 'x' }, 400)
    if (url === '/api/me') return json({ name: 'Eve', role, new_replies: 1, waiting: 2 })
    if (url === '/api/questions') {
      expect((init.headers as Record<string, string>).Authorization).toBe('Bearer token')
      return questions()
    }
    return json({ id: 'sick-leave', title: 'When you are ill', updated_on: '2026-11-16',
      body: '# When you are ill\n\n## Telling us\nCall the **restaurant**.\n\n## Proof of illness\nThree days.' })
  })
})
afterEach(() => { cleanup(); sessionStorage.clear(); vi.unstubAllGlobals() })

const ask = async (text = 'Can I text?') => {
  render(<App />)
  await userEvent.type(await screen.findByLabelText('Your question'), `${text}{Enter}`)
}

test('an answer opens its source with the right section marked', async () => {
  questions = () => json({ kind: 'documents', demo: false, text: 'No, call.', sources: [source] })
  await ask()
  await screen.findByText('No, call.')
  expect(screen.getByText('front desk')).toBeTruthy() // the rule itself is always shown under the answer
  await userEvent.click(screen.getByRole('button', { name: /When you are ill: Telling us/ }))
  const mark = await screen.findByText('The answer came from here')
  expect(mark.closest('section')!.textContent).toContain('Call the restaurant.')
  expect(mark.closest('section')!.textContent).not.toContain('Three days')
  await userEvent.click(screen.getByRole('button', { name: 'Close' }))
  expect(screen.queryByText('The answer came from here')).toBeNull()
})

test('an unknown question is sent to a manager, and that is said clearly', async () => {
  questions = () => json({ kind: 'sent', demo: true })
  await ask()
  await screen.findByText(/I sent your question to a manager/)
  expect(screen.queryByText('Source')).toBeNull()
  expect(screen.getByText(/Demo mode/)).toBeTruthy()
})

test('a failed question is explained and stays in the box', async () => {
  questions = () => json({ detail: 'The AI service is busy' }, 503)
  await ask('My long question')
  await screen.findByText('The AI service is busy')
  expect(screen.getByLabelText<HTMLInputElement>('Your question').value).toBe('My long question')
})

test('text from the AI is never treated as HTML', async () => {
  questions = () => json({ kind: 'documents', demo: false, text: '<img src=x>', sources: [source] })
  await ask()
  await screen.findByText('<img src=x>')
  expect(document.querySelector('img')).toBeNull()
})

test('an ended session returns to the sign-in page', async () => {
  questions = () => json({}, 401)
  await ask()
  await screen.findByRole('button', { name: 'Sign in' })
  expect(sessionStorage.getItem('session')).toBeNull()
})

test('a wrong password is explained', async () => {
  sessionStorage.clear()
  render(<App />)
  await userEvent.type(screen.getByLabelText('Email'), 'eve@example.test')
  await userEvent.type(screen.getByLabelText('Password'), 'nope{Enter}')
  await screen.findByText('Wrong email or password.')
})

test('a saved answer shows the original question and can be rejected', async () => {
  questions = () => json({ kind: 'saved', demo: false, saved: { id: 's', question: 'Can I keep my bike here?',
    answer: 'Yes.', author_name: 'Mia', updated_on: '2026-12-10' } })
  await ask('Can I park my car here?')
  await screen.findByText(/Can I keep my bike here/)
  expect(screen.getByText('Mia, 10 December 2026')).toBeTruthy()
  await userEvent.click(screen.getByRole('button', { name: /This isn't what I asked/ }))
  await screen.findByText(/Your question was sent to a manager/)
  expect(sent.at(-1)).toEqual(['POST', '/api/my-questions', { text: 'Can I park my car here?' }])
})

test('employees do not get the manager pages', async () => {
  render(<App />)
  await screen.findByRole('button', { name: /My questions/ })
  expect(screen.queryByRole('button', { name: /Inbox/ })).toBeNull()
})

test('my questions shows new replies and marks only those as seen', async () => {
  extra['/api/my-questions'] = [
    { id: 'a', text: 'First?', asked_at: '2026-12-01', reply: 'Yes', author_name: 'Mia', replied_at: '2026-12-02', is_new: true },
    { id: 'b', text: 'Second?', asked_at: '2026-12-03', reply: null, author_name: null, replied_at: null, is_new: false }]
  render(<App />)
  await userEvent.click(await screen.findByRole('button', { name: /My questions/ }))
  await screen.findByText('New answer')
  expect(screen.getByText(/Waiting for a manager since 3 December/)).toBeTruthy()
  expect(sent).toEqual([['POST', '/api/my-questions/seen', ['a']]])
})

test('a manager must choose who sees an answer, and managers-only needs a separate reply', async () => {
  role = 'manager'
  extra['/api/inbox'] = [{ id: 'q', text: 'More staff on Fridays?', asked_at: '2026-12-01', asked_by: 'Eve' }]
  render(<App />)
  await userEvent.click(await screen.findByRole('button', { name: /Inbox/ }))
  await userEvent.type(await screen.findByLabelText('Your answer'), 'From February.')
  expect(screen.getAllByRole<HTMLInputElement>('radio').some((r) => r.checked)).toBe(false)
  await userEvent.click(screen.getByRole('button', { name: 'Send answer' }))
  expect(sent).toEqual([])
  await userEvent.click(screen.getByRole('radio', { name: /Managers only/ }))
  await userEvent.type(screen.getByLabelText('Reply to Eve'), 'Not decided yet.')
  await userEvent.click(screen.getByRole('button', { name: 'Send answer' }))
  await screen.findByText('Nobody is waiting for an answer.')
  expect(sent).toEqual([['POST', '/api/inbox/q/reply', { answer: 'From February.', visible_to: 'managers',
    reply: 'Not decided yet.', question: 'More staff on Fridays?' }]])
})

test('removing a saved answer asks first', async () => {
  role = 'manager'
  extra['/api/saved-answers'] = [{ id: 's', question: 'Bike?', answer: 'Yes', author_name: 'Mia', updated_on: '2026-12-10', visible_to: 'everyone' }]
  render(<App />)
  await userEvent.click(await screen.findByRole('button', { name: 'Saved answers' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Remove' }))
  expect(sent).toEqual([])
  await userEvent.click(screen.getByRole('button', { name: 'Remove' }))
  expect(sent[0].slice(0, 2)).toEqual(['DELETE', '/api/saved-answers/s'])
})
