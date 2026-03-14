/**
 * Dashboard principal.
 * Fase 1: Placeholder com estrutura de cards para KPIs.
 * Implementação completa na Fase 2 (integração com endpoint /dashboard).
 */
import { TrendingUp, Send, ShoppingCart, Percent } from 'lucide-react'

const kpis = [
  { label: 'Publicações hoje', valor: '—', icone: Send, cor: 'text-blue-600', bg: 'bg-blue-50' },
  { label: 'Ofertas processadas', valor: '—', icone: ShoppingCart, cor: 'text-green-600', bg: 'bg-green-50' },
  { label: 'Receita estimada', valor: '—', icone: TrendingUp, cor: 'text-purple-600', bg: 'bg-purple-50' },
  { label: 'Taxa de aprovação IA', valor: '—', icone: Percent, cor: 'text-orange-600', bg: 'bg-orange-50' },
]

export default function PaginaDashboard() {
  return (
    <div className="p-8">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900">Dashboard</h1>
        <p className="text-sm text-gray-500 mt-1">Visão geral do seu desempenho</p>
      </div>

      {/* KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 mb-8">
        {kpis.map(({ label, valor, icone: Icone, cor, bg }) => (
          <div key={label} className="card p-5">
            <div className="flex items-center justify-between mb-3">
              <span className="text-sm font-medium text-gray-600">{label}</span>
              <div className={`p-2 rounded-lg ${bg}`}>
                <Icone className={`w-4 h-4 ${cor}`} />
              </div>
            </div>
            <p className="text-2xl font-bold text-gray-900">{valor}</p>
            <p className="text-xs text-gray-400 mt-1">Disponível na Fase 2</p>
          </div>
        ))}
      </div>

      {/* Placeholder gráfico */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card">
          <div className="card-header">
            <h2 className="text-sm font-semibold text-gray-700">Publicações por dia</h2>
          </div>
          <div className="card-body flex items-center justify-center h-48 text-gray-400 text-sm">
            Gráfico disponível na Fase 2
          </div>
        </div>
        <div className="card">
          <div className="card-header">
            <h2 className="text-sm font-semibold text-gray-700">Receita por marketplace</h2>
          </div>
          <div className="card-body flex items-center justify-center h-48 text-gray-400 text-sm">
            Gráfico disponível na Fase 2
          </div>
        </div>
      </div>
    </div>
  )
}
