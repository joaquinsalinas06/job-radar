'use client'

import * as React from 'react'

// ponytail: React todavía exporta ViewTransition como unstable_; si no existe, se pinta sin animar.
const ViewTransition = (React as unknown as {
  unstable_ViewTransition?: React.ComponentType<{ name?: string; children: React.ReactNode }>
}).unstable_ViewTransition

/** El mismo `name` en dos vistas hace que el elemento viaje de una a otra. */
export function Morph({ name, children }: { name?: string; children: React.ReactNode }) {
  return ViewTransition ? <ViewTransition name={name}>{children}</ViewTransition> : <>{children}</>
}
