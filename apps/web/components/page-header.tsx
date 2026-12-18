import type { LucideIcon } from 'lucide-react'

export function PageHeader({ icon: Icon, title, description, children }: {
  icon: LucideIcon
  title: string
  description?: React.ReactNode
  children?: React.ReactNode
}) {
  return (
    <header className="flex flex-wrap items-center gap-4">
      <span className="surface flex size-10 shrink-0 items-center justify-center text-sage">
        <Icon className="size-4.5" />
      </span>
      <div className="min-w-48 flex-1">
        <h1 className="text-lg font-medium tracking-tight">{title}</h1>
        {description && <p className="text-sm text-muted-foreground">{description}</p>}
      </div>
      {children}
    </header>
  )
}

export function EmptyState({ icon: Icon, title, children }: {
  icon: LucideIcon
  title: string
  children?: React.ReactNode
}) {
  return (
    <div className="rise flex flex-col items-center gap-2 px-6 py-16 text-center">
      <span className="surface mb-1 flex size-14 items-center justify-center rounded-full text-sage">
        <Icon className="size-6" />
      </span>
      <p className="text-sm font-medium">{title}</p>
      {children && <div className="max-w-sm text-sm text-muted-foreground">{children}</div>}
    </div>
  )
}
