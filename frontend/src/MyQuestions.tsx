import { useEffect, useState } from 'react'
import { api, day, type MyQuestion } from './api'

export function MyQuestions({ onSeen }: { onSeen: () => void }) {
  const [list, setList] = useState<MyQuestion[] | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    const load = async () => {
      const all = await api<MyQuestion[]>('/my-questions')
      setList(all)
      const fresh = all.filter((q) => q.is_new).map((q) => q.id)
      if (fresh.length) {
        await api('/my-questions/seen', fresh)
        onSeen()
      }
    }
    load().catch((e: Error) => setError(e.message))
  }, [])
  return (
    <main className="page">
      <h1>My questions</h1>
      <p className="soft">Questions the documents didn't answer. A manager replies here.</p>
      {error && <p role="alert">{error}</p>}
      {!list && !error && <p className="soft">Loading…</p>}
      {list?.length === 0 && <p>You have no questions with a manager. When the documents don't cover something, it is sent for you.</p>}
      {list?.map((q) => (
        <article key={q.id}>
          <h2>{q.text} {q.is_new && <span className="badge">New answer</span>}</h2>
          {q.reply
            ? <><p className="answer">{q.reply}</p><p className="soft">{q.author_name}, {day(q.replied_at!)}</p></>
            : <p className="soft">Waiting for a manager since {day(q.asked_at)}</p>}
        </article>
      ))}
    </main>
  )
}
