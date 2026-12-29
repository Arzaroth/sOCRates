export const labels = {
  interrupted: 'Interrupted', waiting: 'Not reviewed', published: 'Reviewed', empty: 'No files', running: 'Reviewing',
  cached: 'Publishing', retry: 'Retry due', skipped: 'Skipped', failed: 'Failed',
  large: 'Too large', draft: 'Draft', baseline: 'Baseline only',
}

export interface Revision {
  owner: string
  repo: string
  repoId: string
  number: number
  title: string
  head: string
  base: string
  open: boolean
  review: keyof typeof labels
  baseline: 'unknown' | 'match' | 'changed'
  attempts: string[]
  published: string[]
  updated: number
  started: number
  files: number
  findings: number
  error: boolean
}

export interface Board {
  scan: number
  finished: number
  failed: boolean
  unavailable: string[]
  revisions: Revision[]
}

const sha = (s: unknown) => typeof s === 'string' && /^[a-f0-9]{40}$/.test(s)
const count = (n: unknown) => Number.isSafeInteger(n) && Number(n) >= 0
const strings = (v: unknown): v is string[] => Array.isArray(v) && v.every(s => typeof s === 'string')

function validRow(r: Revision) {
  return r && typeof r.owner === 'string' && /^[a-zA-Z0-9-]+$/.test(r.owner)
    && typeof r.repoId === 'string' && /^[1-9]\d*$/.test(r.repoId)
    && typeof r.repo === 'string' && /^[\w.-]+$/.test(r.repo) && r.repo !== '..' && r.repo !== '.'
    && typeof r.title === 'string' && sha(r.head) && sha(r.base)
    && typeof r.open === 'boolean' && typeof r.error === 'boolean'
    && [r.number,r.updated,r.started,r.files,r.findings].every(count) && r.number > 0
    && typeof r.review === 'string' && Object.hasOwn(labels, r.review)
    && ['match','changed','unknown'].includes(r.baseline)
    && strings(r.attempts) && r.attempts.every(sha) && strings(r.published) && r.published.every(sha)
}

export function validBoard(b: Board) {
  return b && count(b.scan) && count(b.finished) && typeof b.failed === 'boolean'
    && strings(b.unavailable) && Array.isArray(b.revisions) && b.revisions.every(validRow)
}

export function key(r: Revision) {
  return `${r.repoId}/${r.number}/${r.head}`
}

export function resolveRevision(path: string, rows: Revision[]) {
  return rows.find(row => path === '/reviews/' + key(row))
}

export function mergeval(origin: string | null, r: Revision) {
  if (!origin) return
  try {
    const url = new URL(origin)
    if (url.protocol === 'https:' && url.origin === origin.replace(/\/$/, '')) {
      return url.origin + '/merges/' + key(r)
    }
  } catch { return }
}

export function attention(r: Revision) {
  return r.error || r.baseline === 'changed' || r.findings > 0
    || ['failed', 'large', 'retry', 'baseline', 'interrupted'].includes(r.review)
}

export function reviewLabel(r: Revision) {
  if (r.review === 'published' && r.findings) return r.findings === 1 ? '1 finding' : r.findings + ' findings'
  return labels[r.review]
}

export function trail(r: Revision) {
  const at = r.published.indexOf(r.head)
  const prior = at < 0 ? r.published : r.published.slice(0, at)
  return [...prior.slice(-2), r.head]
}

export function age(seconds: number) {
  const s = Math.max(0, Math.floor(seconds))
  if (s < 60) return s + 's'
  if (s < 3600) return Math.floor(s / 60) + 'm ' + s % 60 + 's'
  return Math.floor(s / 3600) + 'h ' + Math.floor(s % 3600 / 60) + 'm'
}

export function stale(now: number, beat: number) {
  return !Number.isSafeInteger(beat) || beat <= 0 || now - beat > 120 || beat - now > 30
}
