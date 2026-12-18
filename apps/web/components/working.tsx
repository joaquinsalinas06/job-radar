'use client'

import { useEffect, useState } from 'react'
import { cn } from '@/lib/utils'

/** Algo tarda: dice qué está haciendo y cuánto lleva. Sin barras de progreso inventadas. */
export function Working({ title, detail, className }: { title: string; detail?: string; className?: string }) {
  const [seconds, setSeconds] = useState(0)
  useEffect(() => {
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000)
    return () => clearInterval(timer)
  }, [])

  return (
    <div role="status" className={cn('surface rise flex items-center gap-3 overflow-hidden p-4', className)}>
      <span className="relative size-9 shrink-0 overflow-hidden rounded-full border border-sage/40">
        <span className="absolute inset-0 animate-[sweep_1.4s_linear_infinite]"
          style={{ background: 'conic-gradient(from 0deg, transparent 55%, var(--sage))' }} />
        <span className="absolute inset-[3px] rounded-full bg-card" />
        <span className="absolute inset-[15px] rounded-full bg-primary motion-safe:animate-pulse" />
      </span>
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium">{title}</p>
        {detail && <p className="truncate text-xs text-muted-foreground">{detail}</p>}
      </div>
      <span className="font-mono text-xs tabular-nums text-muted-foreground">{seconds}s</span>
    </div>
  )
}
