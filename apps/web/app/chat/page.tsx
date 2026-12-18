import { MessagesSquare } from 'lucide-react'
import { Chat } from '@/components/chat'
import { PageHeader } from '@/components/page-header'

export default function ChatPage() {
  return (
    <div className="flex h-full flex-col gap-4 px-8 py-6">
      <PageHeader icon={MessagesSquare} title="Chat" description="Tu Claude, con tu perfil a mano. Usa tu suscripción." />
      <Chat className="flex-1" suggestions={[
        'Busca prácticas de desarrollo en Lima desde S/ 1,200',
        '¿Qué me falta aprender para las ofertas que busco?',
        'Revisa mis logros y dime cuáles están débiles',
        'Escribe un mensaje corto para un reclutador',
      ]} />
    </div>
  )
}
