'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { useEffect, useState } from 'react'
import { Activity, FileText, HeartPulse, MessagesSquare, Radar, Send, Settings, type LucideIcon } from 'lucide-react'
import { API_URL } from '@/lib/api'
import { cn } from '@/lib/utils'

const links: { href: string; label: string; icon: LucideIcon }[] = [
  { href: '/', label: 'Ofertas', icon: Radar },
  { href: '/apply', label: 'Postular', icon: Send },
  { href: '/cv', label: 'Mis CVs', icon: FileText },
  { href: '/chat', label: 'Chat', icon: MessagesSquare },
  { href: '/status', label: 'Estado', icon: HeartPulse },
  { href: '/pipeline', label: 'Historial', icon: Activity },
  { href: '/settings', label: 'Ajustes', icon: Settings },
]

interface Health {
  kev?: boolean | string
  ollama?: boolean | string
}

const up = (v: unknown) => v === true || v === 'ok' || v === 'available'

function SystemStatus() {
  const [health, setHealth] = useState<Health | null>(null)

  useEffect(() => {
    const check = () =>
      fetch(`${API_URL}/health`, { cache: 'no-store' })
        .then((r) => r.json())
        .then(setHealth)
        .catch(() => setHealth(null))
    check()
    const timer = setInterval(check, 20000)
    return () => clearInterval(timer)
  }, [])

  const services = [
    { name: 'API', ok: health !== null, hint: 'uvicorn apps.api.main:app' },
    { name: 'Kev', ok: up(health?.kev), hint: 'Filtro de relevancia local' },
    { name: 'Ollama', ok: up(health?.ollama), hint: 'Similitud semántica' },
  ]

  return (
    <ul className="space-y-1.5 border-t border-sidebar-border p-4 max-lg:px-3">
      {services.map((s) => (
        <li key={s.name} title={`${s.name}: ${s.ok ? 'activo' : 'apagado'} · ${s.hint}`}
          className="flex items-center gap-2 text-xs text-muted-foreground max-lg:justify-center">
          <span className={cn('size-1.5 rounded-full transition-colors', s.ok ? 'bg-emerald-400' : 'bg-zinc-600')} />
          <span className="max-lg:sr-only">{s.name} {s.ok ? 'activo' : 'apagado'}</span>
        </li>
      ))}
    </ul>
  )
}

export function Nav() {
  const pathname = usePathname()
  const index = links.findIndex(({ href }) => (href === '/' ? pathname === '/' || pathname.startsWith('/jobs') : pathname.startsWith(href)))

  return (
    <nav className="flex w-56 shrink-0 flex-col border-r border-sidebar-border bg-sidebar max-lg:w-16">
      <Link href="/" className="flex h-16 items-center gap-2.5 px-5 max-lg:justify-center max-lg:px-0">
        <span className="relative size-7 overflow-hidden rounded-full border border-sage/50">
          <span className="absolute inset-0 motion-safe:animate-[sweep_5s_linear_infinite]"
            style={{ background: 'conic-gradient(from 0deg, transparent 70%, color-mix(in oklab, var(--sage), transparent 35%))' }} />
          <span className="absolute inset-[11px] rounded-full bg-primary" />
        </span>
        <span className="text-sm font-medium tracking-tight max-lg:sr-only">Job Radar</span>
      </Link>

      <div className="relative flex-1 px-3 pt-2">
        {index >= 0 && (
          <span aria-hidden className="surface absolute inset-x-3 top-2 h-10 transition-transform duration-250 ease-out"
            style={{ transform: `translateY(${index * 2.75}rem)` }} />
        )}
        <div className="relative flex flex-col gap-1">
          {links.map(({ href, label, icon: Icon }, i) => (
            <Link key={href} href={href} aria-current={i === index ? 'page' : undefined} title={label}
              className={cn(
                'flex h-10 items-center gap-3 rounded-lg px-3 text-sm transition-colors max-lg:justify-center max-lg:px-0',
                i === index ? 'font-medium text-foreground' : 'text-muted-foreground hover:text-foreground',
              )}>
              <Icon className={cn('size-4 shrink-0 transition-colors', i === index && 'text-sage')} />
              <span className="max-lg:sr-only">{label}</span>
            </Link>
          ))}
        </div>
      </div>

      <SystemStatus />
    </nav>
  )
}
