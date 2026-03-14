/**
 * Página de Personas — Fase 1: Estrutura com listagem mock e botão de criação.
 * Implementação completa na Fase 3.
 */
import { Plus, Users } from 'lucide-react'

export default function PaginaPersonas() {
  return (
    <div className="p-8">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Personas</h1>
          <p className="text-sm text-gray-500 mt-1">
            Cada persona representa um perfil de audiência com interesses específicos
          </p>
        </div>
        <button className="btn-primario" disabled>
          <Plus className="w-4 h-4" />
          Nova Persona
        </button>
      </div>

      {/* Estado vazio */}
      <div className="card">
        <div className="card-body flex flex-col items-center justify-center py-16 text-center">
          <div className="w-12 h-12 bg-brand-50 rounded-full flex items-center justify-center mb-4">
            <Users className="w-6 h-6 text-brand-600" />
          </div>
          <h3 className="text-sm font-semibold text-gray-900 mb-1">Nenhuma persona criada</h3>
          <p className="text-sm text-gray-500 max-w-xs">
            Crie personas para segmentar suas mensagens para diferentes grupos de WhatsApp.
          </p>
          <p className="text-xs text-gray-400 mt-4">
            Funcionalidade completa disponível na Fase 3
          </p>
        </div>
      </div>
    </div>
  )
}
