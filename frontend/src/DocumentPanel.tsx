import { useEffect, useRef, useState } from 'react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { api, day, type Doc, type Source } from './api'

/** The whole document, with the section that the answer came from marked. */
export function DocumentPanel({ source, onClose }: { source: Source; onClose: () => void }) {
  const [doc, setDoc] = useState<Doc | null>(null)
  const [error, setError] = useState('')
  const used = useRef<HTMLElement>(null)
  const close = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    close.current?.focus()
    api<Doc>(`/documents/${encodeURIComponent(source.document_id)}`).then(setDoc, (e: Error) => setError(e.message))
  }, [source])
  useEffect(() => { if (doc) used.current?.scrollIntoView?.({ block: 'center' }) }, [doc])

  return (
    <aside aria-label="Source document" onKeyDown={(e) => e.key === 'Escape' && onClose()}>
      <button ref={close} className="quiet close" onClick={onClose}>Close</button>
      {error && <p role="alert">{error}</p>}
      {!doc && !error && <p className="soft">Opening…</p>}
      {doc && <>
        <h2>{doc.title}</h2>
        <p className="soft">Updated {day(doc.updated_on)}</p>
        {doc.body.replace(/^# .*\n?/, '').trim().split(/^(?=## )/m).map((part) => {
          const name = part.match(/^## (.*)/)?.[1].trim() ?? 'Introduction'
          const isUsed = name === source.section
          return (
            <section key={name} ref={isUsed ? used : undefined} className={isUsed ? 'used' : undefined}>
              {isUsed && <p className="tag">The answer came from here</p>}
              <Markdown remarkPlugins={[remarkGfm]} components={{ h2: 'h3' }}>{part}</Markdown>
            </section>
          )
        })}
      </>}
    </aside>
  )
}
