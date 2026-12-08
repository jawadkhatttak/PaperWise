import type { Question } from '../api/types'
import { inputClass } from './ui'

export function AnswerInput({ question, value, onChange, disabled }: {
  question: Question
  value: string
  onChange: (value: string) => void
  disabled?: boolean
}) {
  if (question.type === 'mcq' && question.options) {
    return (
      <fieldset disabled={disabled} className="mt-3 space-y-2">
        <legend className="sr-only">Choose one option</legend>
        {question.options.map((option, i) => {
          const letter = 'ABCD'[i]
          return (
            <label key={letter} className={`flex cursor-pointer items-start gap-3 rounded-lg border p-3 ${value === letter ? 'border-brand-700 bg-brand-50' : 'border-slate-200 bg-white'}`}>
              <input type="radio" name={`q-${question.id}`} value={letter} checked={value === letter} onChange={() => onChange(letter)} className="mt-1" />
              <span><strong>{letter}.</strong> {option}</span>
            </label>
          )
        })}
      </fieldset>
    )
  }
  return (
    <div className="mt-3">
      <textarea
        aria-label="Your answer"
        className={`${inputClass} min-h-32`}
        rows={question.type === 'long' ? 9 : 6}
        maxLength={8000}
        disabled={disabled}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={question.self_mark ? 'Draw this on paper, then check it against the marking points.' : 'Write your answer. For numericals show the data, formula, working and unit.'}
      />
    </div>
  )
}
