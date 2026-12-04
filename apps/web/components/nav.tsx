'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { Briefcase, FileText, Activity, Settings, Home } from 'lucide-react'
import { cn } from '@/lib/utils'

const links = [
  { href: '/', label: 'Jobs', icon: Home },
  { href: '/pipeline', label: 'Pipeline', icon: Activity },
  { href: '/cv', label: 'CV Maker', icon: FileText },
  { href: '/settings', label: 'Settings', icon: Settings },
]

export function Nav() {
  const pathname = usePathname()
  return (
    <nav className="w-56 shrink-0 min-h-screen border-r border-sidebar-border bg-sidebar flex flex-col">
      <div className="p-6 border-b border-border">
        <span className="text-sm font-medium tracking-tight text-foreground">
          Job Intel
        </span>
      </div>
      <div className="flex-1 p-4 space-y-1">
        {links.map(({ href, label, icon: Icon }) => {
          const active = pathname === href || (href !== '/' && pathname.startsWith(href))
          return (
            <Link
              key={href}
              href={href}
              className={cn(
                'w-full flex items-center gap-3 px-3 py-2 rounded-md text-xs font-medium transition-colors',
                active
                  ? 'text-foreground bg-card border-l-2 border-l-foreground'
                  : 'text-muted-foreground hover:text-foreground hover:bg-card/50',
              )}
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span>{label}</span>
            </Link>
          )
        })}
      </div>
      <div className="p-4 border-t border-border text-center">
        <p className="text-xs text-muted-foreground">Job Intelligence</p>
        <p className="text-xs text-muted-foreground/60 mt-1">v1.0</p>
      </div>
    </nav>
  )
}
