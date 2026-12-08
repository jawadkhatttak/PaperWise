import type {
  Analytics, ClassLevel, DocumentPreviewInfo, Evaluation, GroupedQuestions, Meta, MockExam, MockResult, MockTemplate,
  OcrResult, Paper, QAResponse, Question, QuestionType, SourceDocument,
} from './types'

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

const REQUEST_TIMEOUT_MS = 150_000

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    // An AI answer may try several providers, so allow a long time, but never wait forever.
    response = await fetch(`/api${path}`, { signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS), ...init })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'TimeoutError') {
      throw new ApiError('The server took too long to answer. Try again in a moment.', 0)
    }
    throw new ApiError('PaperWise cannot reach its server. Check that it is running.', 0)
  }
  if (!response.ok) {
    let message = `Request failed (${response.status}).`
    try {
      const body = await response.json()
      if (typeof body.detail === 'string') message = body.detail
      else if (Array.isArray(body.detail)) message = body.detail.map((d: { msg: string }) => d.msg).join('; ')
    } catch {
      if (response.status >= 500) message = 'The server had a problem. Check the server window for details.'
    }
    throw new ApiError(message, response.status)
  }
  return response.json() as Promise<T>
}

const post = <T>(path: string, body: unknown) =>
  request<T>(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

function query(params: Record<string, string | number | boolean | null | undefined | (string | number)[]>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (Array.isArray(value)) value.forEach((v) => search.append(key, String(v)))
    else if (value !== null && value !== undefined && value !== '') search.set(key, String(value))
  }
  return `?${search}`
}

interface Scope { class_level: ClassLevel; subject: string }

export const api = {
  meta: () => request<Meta>('/meta'),
  outcomes: (chapterId: number) => request<{ code: string; category: string; text: string; level: string | null }[]>(`/chapters/${chapterId}/outcomes`),
  ask: (body: Scope & { question: string; chapter: number | null; marks: number | null }) => post<QAResponse>('/qa', body),
  followUp: (body: Scope & { messages: { role: 'user' | 'assistant'; content: string }[] }) =>
    post<QAResponse>('/qa/follow-up', body),
  ocr: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<OcrResult>('/ocr', { method: 'POST', body: form })
  },
  searchQuestions: (params: Scope & { q: string; chapter?: number | null; include_model: boolean }) =>
    request<GroupedQuestions>(`/questions/search${query({ ...params })}`),
  related: (id: number) => request<GroupedQuestions & { question: Question }>(`/questions/${id}/related`),
  questionsByKeys: (keys: string[]) => request<Question[]>(`/questions${query({ keys })}`),
  paperQuestions: (scope: Scope, paperId: number) => request<Question[]>(`/questions${query({ ...scope, paper_id: paperId })}`),
  papers: (scope: Scope) => request<Paper[]>(`/papers${query({ ...scope })}`),
  documents: () => request<SourceDocument[]>('/documents'),
  document: (id: number) => request<DocumentPreviewInfo>(`/documents/${id}`),
  analytics: (scope: Scope, includeModel: boolean) => request<Analytics>(`/analytics${query({ ...scope, include_model: includeModel })}`),
  practice: (body: Scope & Record<string, unknown>) =>
    post<{ questions: Question[]; available: number; requested: number }>('/practice/session', body),
  generate: (body: Scope & { chapter: number; type: QuestionType; count: number; topic_id: number | null }) =>
    post<{ questions: Question[]; rejected: number; model: string }>('/practice/generate', body),
  evaluate: (question_id: number, answer: string, use_ai = true) => post<Evaluation>('/evaluate', { question_id, answer, use_ai }),
  mockTemplates: () => request<MockTemplate[]>('/mock/templates'),
  createMock: (template_key: string) => post<MockExam>('/mock/exams', { template_key }),
  submitMock: (id: string, answers: Record<number, string>, use_ai: boolean) =>
    post<MockResult>(`/mock/exams/${encodeURIComponent(id)}/submit`, { answers, use_ai }),
}

export const documentPageUrl = (id: number, page: number) => `/api/documents/${id}/pages/${page}/image`
export const pageImageUrl = (textbookId: number, page: number) => `/api/textbooks/${textbookId}/pages/${page}/image`
