// Se remonta en cada navegación: transición de entrada entre páginas.
export default function Template({ children }: { children: React.ReactNode }) {
  return <div className="rise h-full">{children}</div>
}
