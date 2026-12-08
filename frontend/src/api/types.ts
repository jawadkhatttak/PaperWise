export type ClassLevel = 9 | 10
export type QuestionType = 'mcq' | 'short' | 'long'
export type SourceType = 'past_paper' | 'model_paper' | 'textbook_exercise' | 'ai_generated'

export interface Chapter {
  id: number
  class_level: ClassLevel
  subject: string
  number: number
  title: string
  weight_marks: number | null
  question_counts: Partial<Record<QuestionType, number>>
  topics: { id: number; code: string; title: string }[]
}

export interface Meta {
  curriculum: { code: string; name: string; note: string }
  classes: { level: ClassLevel; name: string }[]
  subjects: { code: string; name: string; is_active: boolean }[]
  chapters: Chapter[]
  textbooks: { id: number; class_level: number; subject: string; title: string; academic_year: string | null; document_id: number; provenance: string }[]
  paper_years: { class_level: number; subject: string; year: number }[]
  ai: { configured: boolean; providers: { provider: string; model: string }[] }
}

export interface Question {
  id: number
  key: string
  type: QuestionType
  text: string
  options: string[] | null
  marks: number | null
  class_level: ClassLevel
  subject: string
  source_type: SourceType
  source_label: string
  year: number | null
  exam_type: string | null
  session?: string | null
  board: string | null
  section: string | null
  number: string | null
  chapter: number | null
  chapter_title: string | null
  topic_id: number | null
  topic: string | null
  original_chapter: number | null
  verified: boolean
  flagged: boolean
  self_mark: boolean
  has_official_scheme: boolean
  document_ids: number[]
  similarity?: number
}

export interface Citation {
  ref: string
  chunk_id: number
  textbook_id: number
  book_title: string
  academic_year: string | null
  class_level: number
  subject: string
  chapter_number: number
  chapter_title: string
  section: string | null
  page_start: number
  page_end: number
  excerpt: string
  provenance: string
}

export interface Solution {
  formula_id: string
  title: string
  steps: string[]
  answers: { label: string; value: number; unit: string }[]
}

export interface QAResponse {
  status: 'answered' | 'extract' | 'insufficient'
  mode: 'ai' | 'ai_tutor' | 'textbook_extract' | 'none'
  answer: string
  citations: Citation[]
  other_passages: Citation[]
  notices: string[]
  marking_scheme: { question: string; marks: number | null; year: number | null; points: { marks: number; label: string; expected: string }[]; note: string } | null
  calculation: Solution[]
  past_questions: Question[]
  other_class: { class_level: ClassLevel; chapter_number: number; chapter_title: string } | null
  provider: string | null
}

export interface PointResult {
  label: string
  marks: number
  awarded: number
  reason: string
  expected: string
  needs_check: boolean
}

export interface Evaluation {
  question_id: number
  method: 'mcq' | 'numerical' | 'rubric' | 'rubric+ai' | 'ai_estimate' | 'self_assessment'
  max_marks: number
  marks_awarded: number | null
  correct: boolean | null
  official_scheme: boolean
  feedback: string
  breakdown: PointResult[]
  correct_answer: string | null
  answer_note: string
  solution_steps: string[]
  references: Citation[]
  needs_check: boolean
}

export interface GroupedQuestions {
  repeated: Question[]
  similar: Question[]
  related: Question[]
}

export interface SourceDocument {
  id: number
  kind: string
  title: string
  year: number | null
  exam_type: string | null
  publisher: string | null
  source_url: string | null
  provenance: string
  license_note: string
  class_level: number | null
  edition: string | null
  available: boolean
  format: string
}

export interface DocumentPreviewInfo extends SourceDocument {
  pages: number
}

export interface Paper {
  id: number
  year: number
  exam_type: string
  session?: string | null
  board: string
  paper_code: string | null
  note: string
  documents: SourceDocument[]
}

export interface Analytics {
  disclaimer: string
  papers: { year: number; exam_type: string }[]
  total_questions: number
  marks_note: string
  chapters: { chapter: number; title: string; questions: number; marks: number; unknown_marks: number; by_year: Record<string, { questions: number; marks: number }> }[]
  topics: { topic_id: number; title: string; chapter: number; questions: number; marks: number; years: number[] }[]
  topics_note: string
  repeated: { text: string; times: number; years: number[]; type: QuestionType; occurrences: Question[] }[]
}

export interface MockTemplate {
  key: string
  name: string
  class_level: ClassLevel
  subject: string
  duration_minutes: number
  total_marks: number
  verified: boolean
  verification_note: string
  source_document_id: number | null
  sections: { code: string; title: string; type: QuestionType; set: number; attempt: number; marks_each: number }[]
}

export interface MockItem {
  item_id: number
  group: number
  part: string | null
  marks: number
  question: Question
}

export interface MockExam {
  id: string
  template_key: string
  name: string
  class_level: ClassLevel
  duration_minutes: number
  total_marks: number
  verified_pattern: boolean
  verification_note: string
  warnings: string[]
  sections: (MockTemplate['sections'][number] & { items: MockItem[] })[]
}

export interface MockItemResult extends Evaluation {
  item_id: number
  group: number
  part: string | null
  answer: string
  counted: boolean
  extra_attempt: boolean
  question: Question
}

export interface MockResult {
  exam_id: string
  name: string
  class_level: ClassLevel
  total_awarded: number
  total_marks: number
  pending_self_marking: number
  sections: { code: string; title: string; awarded: number; maximum: number; pending_self_marking: number; attempted: number; required: number; results: MockItemResult[] }[]
  chapters: { chapter: number; awarded: number; available: number }[]
  notice: string
}

export interface OcrResult {
  text: string
  confidence: number
  warnings: string[]
}
