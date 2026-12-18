import { cn } from '@/lib/utils'

interface ScoreBadgeProps {
  score: number | null
  className?: string
  size?: 'sm' | 'md'
}

// Anillo: emerald ≥85, amber ≥70, zinc por debajo.
export function ScoreBadge({ score, className, size = 'sm' }: ScoreBadgeProps) {
  const pct = score == null ? null : Math.round(score * 100)
  const tone = pct == null ? 'text-zinc-500' : pct >= 85 ? 'text-emerald-400' : pct >= 70 ? 'text-amber-400' : 'text-zinc-400'
  return (
    <span
      className={cn('relative inline-flex shrink-0 items-center justify-center', size === 'sm' ? 'size-11' : 'size-20', tone, className)}
      role="img"
      aria-label={pct == null ? 'Sin puntaje' : `Puntaje ${pct} de 100`}
    >
      <svg viewBox="0 0 36 36" className="absolute inset-0 -rotate-90">
        <circle cx="18" cy="18" r="15.5" fill="none" stroke="var(--border)" strokeWidth="2.5" />
        {pct != null && (
          <circle
            cx="18" cy="18" r="15.5" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round"
            pathLength={100} strokeDasharray="100" strokeDashoffset={100 - pct}
            style={{ animation: 'ring-in 700ms var(--ease-out) both' }}
          />
        )}
      </svg>
      <span className={cn('font-mono tabular-nums', size === 'sm' ? 'text-xs' : 'text-xl')}>{pct ?? '—'}</span>
    </span>
  )
}
