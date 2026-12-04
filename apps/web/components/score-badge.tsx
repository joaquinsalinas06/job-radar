import { cn } from '@/lib/utils'

interface ScoreBadgeProps {
  score: number | null
  className?: string
  size?: 'sm' | 'md'
}

export function ScoreBadge({ score, className, size = 'sm' }: ScoreBadgeProps) {
  if (score == null) {
    return (
      <span
        className={cn(
          'inline-flex items-center rounded font-mono bg-muted text-muted-foreground',
          size === 'sm' ? 'px-1.5 py-0.5 text-[11px]' : 'px-2 py-1 text-sm',
          className,
        )}
      >
        —
      </span>
    )
  }
  const pct = Math.round(score * 100)
  const color =
    score >= 0.75
      ? 'bg-emerald-950/80 text-emerald-400 border border-emerald-800/60'
      : score >= 0.5
        ? 'bg-amber-950/80 text-amber-400 border border-amber-800/60'
        : 'bg-red-950/80 text-red-400 border border-red-900/60'

  return (
    <span
      className={cn(
        'inline-flex items-center rounded font-mono tabular-nums',
        size === 'sm' ? 'px-1.5 py-0.5 text-[11px]' : 'px-2 py-1 text-sm',
        color,
        className,
      )}
    >
      {pct}%
    </span>
  )
}
