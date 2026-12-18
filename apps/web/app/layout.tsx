import type { Metadata } from 'next'
import { Geist, Geist_Mono } from 'next/font/google'
import './globals.css'
import { Nav } from '@/components/nav'
import { Toaster } from '@/components/ui/sonner'
import { TooltipProvider } from '@/components/ui/tooltip'

const geistSans = Geist({ subsets: ['latin'], variable: '--font-geist-sans' })
const geistMono = Geist_Mono({ subsets: ['latin'], variable: '--font-geist-mono' })

export const metadata: Metadata = {
  title: 'Job Radar',
  description: 'Búsqueda de trabajo y CVs, en tu máquina',
}

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode
}>) {
  return (
    <html lang="es" className={`dark ${geistSans.variable} ${geistMono.variable}`}>
      <body className="font-sans antialiased min-h-screen bg-background text-foreground">
        <TooltipProvider delayDuration={300}>
          <div className="flex h-screen overflow-hidden">
            <Nav />
            <main className="flex-1 min-w-0 overflow-auto">{children}</main>
          </div>
        </TooltipProvider>
        <Toaster />
      </body>
    </html>
  )
}
