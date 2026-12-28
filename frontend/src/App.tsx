import { useEffect, useState } from 'react'
import { api, signOut, token, type Me } from './api'
import { Chat } from './Chat'
import { Inbox } from './Inbox'
import { MyQuestions } from './MyQuestions'
import { SavedAnswers } from './SavedAnswers'
import { SignIn } from './SignIn'

type Page = 'ask' | 'mine' | 'inbox' | 'saved'

export function App() {
  const [page, setPage] = useState<Page>('ask')
  const [me, setMe] = useState<Me | null>(null)
  const [loading, setLoading] = useState(token() !== null)
  const [error, setError] = useState('')

  const load = async () => {
    setLoading(true)
    setError('')
    try {
      setMe(await api<Me>('/me'))
    } catch (e) {
      if (token()) setError((e as Error).message)
    } finally {
      setLoading(false)
    }
  }
  // Updates the numbers in the menu. A failure here is not worth an error message.
  const refresh = () => { if (token()) api<Me>('/me').then(setMe, () => {}) }
  useEffect(() => {
    const timer = setInterval(refresh, 60_000)
    return () => clearInterval(timer)
  }, [])
  useEffect(() => {
    if (token()) void load()
    const out = () => { setMe(null); setError(''); setPage('ask') }
    window.addEventListener('signed-out', out)
    return () => window.removeEventListener('signed-out', out)
  }, [])

  if (loading) return <Loading />
  if (error) return (
    <div className="centre">
      <p role="alert">{error}</p>
      <button onClick={load}>Try again</button> <button className="quiet" onClick={signOut}>Sign out</button>
    </div>
  )
  if (!me) return <SignIn onSignedIn={load} />
  const tab = (id: Page, label: string, count = 0) => (
    <button className="tab" aria-current={page === id ? 'page' : undefined} onClick={() => { setPage(id); refresh() }}>
      {label}{count > 0 && <span className="badge">{count}<span className="hidden"> new</span></span>}
    </button>
  )
  return (
    <div className="shell">
      <header>
        <strong>Harbour Spoon</strong>
        <span className="who">{me.name}</span>
        <button className="quiet" onClick={signOut}>Sign out</button>
        {/* Hiding the manager pages is only for tidiness: the backend and the database refuse employees. */}
        <nav>
          {tab('ask', 'Ask')}
          {tab('mine', 'My questions', me.new_replies)}
          {me.role === 'manager' && tab('inbox', 'Inbox', me.waiting)}
          {me.role === 'manager' && tab('saved', 'Saved answers')}
        </nav>
      </header>
      {/* The chat stays loaded, so the conversation is still there when you come back. */}
      <div className="keep" hidden={page !== 'ask'}><Chat onSent={refresh} /></div>
      {page === 'mine' && <MyQuestions onSeen={refresh} />}
      {page === 'inbox' && <Inbox onChange={refresh} />}
      {page === 'saved' && <SavedAnswers />}
    </div>
  )
}

function Loading() {
  const [slow, setSlow] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), 4000)
    return () => clearTimeout(timer)
  }, [])
  return <p className="centre" role="status">{slow ? 'The server is waking up. This can take a minute…' : 'Loading…'}</p>
}
