/**
 * Admin: Monitoramento Master — gerenciar grupos do número master global.
 * O admin's instance é o master — grupos salvos ficam visibilidade='global'.
 * Reutiliza PaginaMonitoramento com banner de contexto admin injetado via
 * um portal de contexto (evita double-header).
 */
import { Shield, Radio } from 'lucide-react'
import PaginaMonitoramento from '../Monitoramento'

/** Banner fixo de contexto admin injetado acima do header da página */
function BannerAdminMaster() {
  return (
    <div className="flex items-center gap-2 bg-amber-50 border-b border-amber-200 px-6 py-2">
      <Shield className="w-4 h-4 text-amber-600 shrink-0" />
      <p className="text-xs text-amber-800">
        <strong>Modo Master:</strong> Grupos monitorados aqui têm visibilidade{' '}
        <strong>global</strong> — capturas disponíveis para todos os usuários da plataforma.
      </p>
      <Radio className="w-3.5 h-3.5 text-amber-500 ml-auto shrink-0" />
    </div>
  )
}

export default function PaginaAdminMonitoramento() {
  return (
    <div className="flex flex-col h-full">
      <BannerAdminMaster />
      <div className="flex-1 overflow-hidden">
        <PaginaMonitoramento />
      </div>
    </div>
  )
}
