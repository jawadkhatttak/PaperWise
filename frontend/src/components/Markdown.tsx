import ReactMarkdown from 'react-markdown'

/** Renders answer text. Raw HTML and remote images are never rendered. */
export function Markdown({ text }: { text: string }) {
  return (
    <div className="prose-answer">
      <ReactMarkdown disallowedElements={['img']} components={{ a: ({ children }) => <span>{children}</span> }}>
        {text}
      </ReactMarkdown>
    </div>
  )
}
