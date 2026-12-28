import { useEffect, useState, type FormEvent } from 'react'
import { api, day, type Waiting } from './api'

export function Inbox({ onChange }: { onChange: () => void }) {
  const [list, setList] = useState<Waiting[] | null>(null)
  const [error, setError] = useState('')
  const load = () => api<Waiting[]>('/inbox').then(setList, (e: Error) => setError(e.message))
  useEffect(() => { void load() }, [])
  return (
    <main className="page">
      <h1>Inbox</h1>
      <p className="soft">Questions the documents didn't answer, oldest first.</p>
      {error && <p role="alert">{error}</p>}
      {!list && !error && <p className="soft">Loading…</p>}
      {list?.length === 0 && <p>Nobody is waiting for an answer.</p>}
      {list?.map((q) => (
        <ReplyForm key={q.id} question={q} onDone={() => {
          setList((all) => all!.filter((other) => other.id !== q.id))
          onChange()
        }} />
      ))}
    </main>
  )
}

function ReplyForm({ question, onDone }: { question: Waiting; onDone: () => void }) {
  const [visible, setVisible] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = Object.fromEntries(new FormData(event.currentTarget))
    setBusy(true)
    setError('')
    try {
      await api(`/inbox/${question.id}/reply`, form)
      onDone()
    } catch (e) {
      setError((e as Error).message)
      setBusy(false)
    }
  }
  const choice = (value: string, label: string, hint: string) => (
    <label className="choice">
      <input type="radio" name="visible_to" value={value} required checked={visible === value} onChange={() => setVisible(value)} />
      <span>{label}<small>{hint}</small></span>
    </label>
  )
  return (
    <article>
      <h2>{question.text}</h2>
      <p className="soft">{question.asked_by}, {day(question.asked_at)}</p>
      <form className="fields" onSubmit={submit}>
        <label>Your answer<textarea name="answer" rows={3} required maxLength={2000} /></label>
        <fieldset>
          <legend>Who can see this answer?</legend>
          {choice('everyone', 'Everyone', 'Saved for all staff who ask something similar')}
          {choice('managers', 'Managers only', `Saved for managers. ${question.asked_by} gets a separate reply`)}
          {choice('person', `Just ${question.asked_by}`, 'Not saved for anyone else')}
        </fieldset>
        {visible === 'managers' && (
          <label>Reply to {question.asked_by}
            <textarea name="reply" rows={2} required maxLength={2000} placeholder="Leave out anything they should not know" />
          </label>
        )}
        {(visible === 'everyone' || visible === 'managers') && (
          <label>Question as {visible === 'everyone' ? 'others' : 'managers'} will see it
            <input name="question" required minLength={3} maxLength={500} defaultValue={question.text} />
            <small>Remove names and personal details.</small>
          </label>
        )}
        {error && <p role="alert">{error}</p>}
        <button disabled={busy}>{busy ? 'Sending…' : 'Send answer'}</button>
      </form>
    </article>
  )
}
