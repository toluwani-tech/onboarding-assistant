import { useEffect, useRef, useState, type FormEvent } from 'react'
import { api, day, type Reply, type Source } from './api'
import { DocumentPanel } from './DocumentPanel'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

type Turn = { id: number; question: string; reply?: Reply; error?: string; passedOn?: boolean }

const EXAMPLES = ['When do I get paid?', 'Can I swap a shift?', 'What do I do if I am ill?']

export function Chat({ onSent }: { onSent: () => void }) {
  const [turns, setTurns] = useState<Turn[]>([])
  const [text, setText] = useState('')
  const [open, setOpen] = useState<Source | null>(null)
  const end = useRef<HTMLDivElement>(null)
  const busy = turns.some((t) => !t.reply && !t.error)
  useEffect(() => { if (turns.length) end.current?.scrollIntoView?.({ block: 'end' }) }, [turns])

  const change = (id: number, part: Partial<Turn>) => setTurns((all) => all.map((t) => (t.id === id ? { ...t, ...part } : t)))
  const ask = async (question: string) => {
    question = question.trim()
    if (question.length < 3 || busy) return
    const id = turns.length
    const update = (part: Partial<Turn>) => change(id, part)
    setTurns((all) => [...all, { id, question }])
    setText('')
    try {
      const reply = await api<Reply>('/questions', { text: question })
      update({ reply })
      if (reply.kind === 'sent') onSent()
    } catch (e) {
      update({ error: (e as Error).message })
      setText((now) => now || question) // so nobody has to type it again
    }
  }
  const passOn = async (turn: Turn) => {
    change(turn.id, { passedOn: true, error: undefined })
    try {
      await api('/my-questions', { text: turn.question })
      onSent()
    } catch (e) {
      change(turn.id, { passedOn: false, error: (e as Error).message })
    }
  }
  const submit = (event: FormEvent) => { event.preventDefault(); void ask(text) }

  return (
    <div className={open ? 'work reading' : 'work'}>
      <main className="chat">
        <div className="turns" aria-live="polite">
          {turns.length === 0 && (
            <section className="empty">
              <h1>What would you like to know?</h1>
              <p>Answers come from our staff documents, and you can open the source of each one.</p>
              <div className="examples">
                {EXAMPLES.map((q) => <button key={q} className="example" onClick={() => ask(q)}>{q}</button>)}
              </div>
            </section>
          )}
          {turns.map((t) => (
            <article key={t.id}>
              <h2>{t.question}</h2>
              {t.error && <p role="alert">{t.error}</p>}
              {!t.reply && !t.error && <Working />}
              {t.reply?.kind === 'sent' && (
                <p>I couldn't find an answer to this, so I sent your question to a manager. The reply will appear in My questions.</p>
              )}
              {t.reply?.kind === 'saved' && (
                <div className="saved">
                  <p>A manager answered a similar question. Check that it's the same as yours:</p>
                  <p className="asked">“{t.reply.saved.question}”</p>
                  <p className="answer">{t.reply.saved.answer}</p>
                  <p className="soft">{t.reply.saved.author_name}, {day(t.reply.saved.updated_on)}</p>
                </div>
              )}
              {t.reply?.kind === 'documents' && <>
                <p className="answer">{t.reply.text}</p>
                <div className="sources">
                  {t.reply.sources.map((s) => (
                    <section key={s.document_id + s.section}>
                      {/* In demo mode the answer already is this text. */}
                      {!t.reply!.demo && <Markdown remarkPlugins={[remarkGfm]}>{s.text}</Markdown>}
                      <button onClick={() => setOpen(s)}><span className="soft">Source</span> {s.title}: {s.section}</button>
                    </section>
                  ))}
                </div>
              </>}
              {t.reply && t.reply.kind !== 'sent' && (t.passedOn
                ? <p role="status">Your question was sent to a manager. The reply will appear in My questions.</p>
                : <button className="quiet other" onClick={() => passOn(t)}>This isn't what I asked. Send it to a manager</button>)}
              {t.reply?.demo && (
                <p className="demo">
                  {t.reply.kind === 'documents'
                    ? 'Demo mode: this is the closest passage, not a real answer. It may not fit your question.'
                    : 'Demo mode: no AI is used, so the documents may cover this after all.'}
                </p>
              )}
            </article>
          ))}
          <div ref={end} />
        </div>
        <form className="composer" onSubmit={submit}>
          <input aria-label="Your question" placeholder="Type your question" value={text} maxLength={500}
            onChange={(e) => setText(e.target.value)} autoFocus />
          <button disabled={busy || text.trim().length < 3}>Ask</button>
        </form>
      </main>
      {open && <DocumentPanel key={open.document_id + open.section} source={open} onClose={() => setOpen(null)} />}
    </div>
  )
}

function Working() {
  const [slow, setSlow] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), 8000)
    return () => clearTimeout(timer)
  }, [])
  return <p className="soft">{slow ? 'Still working on it. Some answers take up to a minute…' : 'Looking through the documents…'}</p>
}
