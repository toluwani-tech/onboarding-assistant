import { useEffect, useState, type FormEvent } from 'react'
import { api, day, type Saved } from './api'

export function SavedAnswers() {
  const [list, setList] = useState<Saved[] | null>(null)
  const [editing, setEditing] = useState('')
  const [removing, setRemoving] = useState('')
  const [error, setError] = useState('')
  const load = () => api<Saved[]>('/saved-answers').then(setList, (e: Error) => setError(e.message))
  useEffect(() => { void load() }, [])

  const run = async (work: () => Promise<unknown>) => {
    setError('')
    try {
      await work()
      setEditing('')
      setRemoving('')
      await load()
    } catch (e) {
      setError((e as Error).message)
    }
  }
  const save = (id: string) => (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = Object.fromEntries(new FormData(event.currentTarget))
    void run(() => api(`/saved-answers/${id}`, form, 'PUT'))
  }
  return (
    <main className="page">
      <h1>Saved answers</h1>
      <p className="soft">Offered when someone asks something similar. If a rule changes, change it here.</p>
      {error && <p role="alert">{error}</p>}
      {!list && !error && <p className="soft">Loading…</p>}
      {list?.length === 0 && <p>No saved answers yet. They come from your replies in the inbox.</p>}
      {list?.map((s) => (
        <article key={s.id}>
          {editing === s.id ? (
            <form className="fields" onSubmit={save(s.id)}>
              <label>Question<input name="question" required minLength={3} maxLength={500} defaultValue={s.question} /></label>
              <label>Answer<textarea name="answer" rows={3} required maxLength={2000} defaultValue={s.answer} /></label>
              <label>Who can see it?
                <select name="visible_to" defaultValue={s.visible_to}>
                  <option value="everyone">Everyone</option><option value="managers">Managers only</option>
                </select>
              </label>
              <div className="row"><button>Save</button><button type="button" className="quiet" onClick={() => setEditing('')}>Cancel</button></div>
            </form>
          ) : <>
            <h2>{s.question}</h2>
            <p className="answer">{s.answer}</p>
            <p className="soft">{s.visible_to === 'everyone' ? 'Everyone' : 'Managers only'} · {s.author_name}, {day(s.updated_on)}</p>
            {removing === s.id ? (
              <div className="row">
                <span>Remove this answer for good?</span>
                <button onClick={() => run(() => api(`/saved-answers/${s.id}`, undefined, 'DELETE'))}>Remove</button>
                <button className="quiet" onClick={() => setRemoving('')}>Keep</button>
              </div>
            ) : (
              <div className="row">
                <button className="quiet" onClick={() => setEditing(s.id)}>Edit</button>
                <button className="quiet" onClick={() => setRemoving(s.id)}>Remove</button>
              </div>
            )}
          </>}
        </article>
      ))}
    </main>
  )
}
