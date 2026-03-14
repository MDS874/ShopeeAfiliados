import { MessageSquare } from 'lucide-react'

export default function PaginaGrupos() {
  return (
    <div className="p-8">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900">Grupos WhatsApp</h1>
        <p className="text-sm text-gray-500 mt-1">
          Gerencie os grupos vinculados a cada persona
        </p>
      </div>

      <div className="card">
        <div className="card-body flex flex-col items-center justify-center py-16 text-center">
          <div className="w-12 h-12 bg-green-50 rounded-full flex items-center justify-center mb-4">
            <MessageSquare className="w-6 h-6 text-green-600" />
          </div>
          <h3 className="text-sm font-semibold text-gray-900 mb-1">Nenhum grupo vinculado</h3>
          <p className="text-sm text-gray-500 max-w-xs">
            Vincule grupos de WhatsApp às suas personas para receber ofertas automáticas.
          </p>
          <p className="text-xs text-gray-400 mt-4">
            Funcionalidade completa disponível na Fase 3
          </p>
        </div>
      </div>
    </div>
  )
}
