'use client'

import type { LucideIcon } from 'lucide-react'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { cn } from '@/lib/utils'

const NONE = '__none' // Radix no admite un valor vacío

/** Desplegable propio: mismo lenguaje visual que el resto, con teclado y animación de Radix. */
export function Picker({ label, value, onChange, options, icon: Icon, size = 'default' }: {
  label: string
  value: string
  onChange: (value: string) => void
  options: readonly (readonly [string, string])[]
  icon?: LucideIcon
  size?: 'sm' | 'default'
}) {
  return (
    <Select value={value || NONE} onValueChange={(v) => onChange(v === NONE ? '' : v)}>
      <SelectTrigger aria-label={label} size={size}
        className={cn(
          'surface cursor-pointer gap-2 rounded-lg transition-[border-color,transform] duration-150 hover:border-sage/60 active:scale-[.97] data-[state=open]:border-sage [&>svg:last-child]:transition-transform data-[state=open]:[&>svg:last-child]:rotate-180',
          size === 'sm' && 'text-xs',
        )}>
        {Icon && <Icon className="size-3.5 text-sage" />}
        <SelectValue />
      </SelectTrigger>
      <SelectContent className="max-h-80 rounded-xl border-border bg-popover p-0.5 shadow-[0_18px_40px_-16px_rgb(0_0_0/.75)]">
        {options.map(([optionValue, text]) => (
          <SelectItem key={optionValue || NONE} value={optionValue || NONE}
            className="cursor-pointer rounded-lg py-2 pl-3 transition-colors data-[state=checked]:text-foreground">
            {text}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}
