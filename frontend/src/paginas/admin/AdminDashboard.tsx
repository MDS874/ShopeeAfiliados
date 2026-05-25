import { useEffect, useState } from 'react'
import {
  Users,
  UserCheck,
  Clock,
  Bot,
  MessageSquare,
  Send,
  ShoppingBag,
  DollarSign,
  TrendingUp,
  BarChart3,
  Package,
  BrainCircuit,
  Wifi,
  KeyRound,
} from 'lucide-react'
import toast from 'react-hot-toast'
import { adminServico } from '../../servicos/admin'
import type { AdminDashboardGerencial } from '../../tipos'

export default function PaginaAdminDashboard() {
  const [dados, setDados] = useState<AdminDashboardGerencial | null>(null)
  const [carregando, setCarregando] = useState(true)
  const [dias, setDias] = useState(30)

  useEffect(() => {
    carregar()
  }, [dias])

  async function carregar() {
    setCarregando(true)
    try {
      const resp = await adminServico.dashboardGerencial(dias)
      if (resp.dados) setDados(resp.dados)
    } catch {
      toast.error('Erro ao carregar dashboard gerencial')
    } finally {
      setCarregando(false)
    }
  }

  if (carregando || !dados) {
    return (
      <div>
        <div className="bg-white border-b border-gray-200 px-6 py-4 flex items-center gap-3 shrink-0">
          <BarChart3 className="w-5 h-5 text-brand-600" />
          <div>
            <h1 className="text-lg font-bold text-gray-900">Dashboard Gerencial</h1>
            <p className="text-sm text-gray-500">Visão geral do sistema AfiliadoIA</p>
          </div>
        </div>
        <div className="flex items-center justify-center h-64 text-gray-400">Carregando...</div>
      </div>
    )
  }

  const { kpis } = dados

  const cards = [
    { label: 'Total Usuários', valor: kpis.total_usuarios, icone: Users, cor: 'bg-blue-50 text-blue-600' },
    { label: 'Usuários Ativos', valor: kpis.usuarios_ativos, icone: UserCheck, cor: 'bg-green-50 text-green-600' },
    { label: 'Em Trial', valor: kpis.usuarios_trial, icone: Clock, cor: 'bg-yellow-50 text-yellow-600' },
    { label: 'Personas', valor: kpis.total_personas, icone: Bot, cor: 'bg-purple-50 text-purple-600' },
    { label: 'Grupos', valor: kpis.total_grupos, icone: MessageSquare, cor: 'bg-indigo-50 text-indigo-600' },
    { label: 'Publicações', valor: kpis.total_publicacoes, icone: Send, cor: 'bg-pink-50 text-pink-600' },
    { label: 'Publicações Hoje', valor: kpis.publicacoes_hoje, icone: TrendingUp, cor: 'bg-orange-50 text-orange-600' },
    { label: 'Ofertas', valor: kpis.total_ofertas, icone: ShoppingBag, cor: 'bg-teal-50 text-teal-600' },
    { label: 'Receita Estimada', valor: `R$ ${kpis.receita_estimada_total.toFixed(2)}`, icone: DollarSign, cor: 'bg-emerald-50 text-emerald-600' },
    { label: 'Produtos Shopee', valor: kpis.total_produtos_shopee, icone: Package, cor: 'bg-rose-50 text-rose-600' },
    { label: 'Análises IA Hoje', valor: kpis.analises_ia_hoje, icone: BrainCircuit, cor: 'bg-violet-50 text-violet-600' },
    { label: 'WA Conectados', valor: kpis.instancias_conectadas, icone: Wifi, cor: 'bg-cyan-50 text-cyan-600' },
    { label: 'Cred. Shopee Config.', valor: kpis.usuarios_com_credenciais_shopee, icone: KeyRound, cor: 'bg-amber-50 text-amber-600' },
  ]

  const maxCadastros = Math.max(...dados.cadastros_por_dia.map((c) => c.quantidade), 1)
  const maxPubs = Math.max(...dados.publicacoes_por_dia.map((p) => p.quantidade), 1)

  return (
    <div>
      <div className="bg-white border-b border-gray-200 px-6 py-4 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3">
          <BarChart3 className="w-5 h-5 text-brand-600" />
          <div>
            <h1 className="text-lg font-bold text-gray-900">Dashboard Gerencial</h1>
            <p className="text-sm text-gray-500">Visão geral do sistema AfiliadoIA</p>
          </div>
        </div>
        <select
          className="input w-auto"
          value={dias}
          onChange={(e) => setDias(Number(e.target.value))}
        >
          <option value={7}>Últimos 7 dias</option>
          <option value={30}>Últimos 30 dias</option>
          <option value={90}>Últimos 90 dias</option>
          <option value={365}>Último ano</option>
        </select>
      </div>
      <div className="p-6 space-y-6">

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {cards.map(({ label, valor, icone: Icone, cor }) => (
          <div key={label} className="card">
            <div className="card-body flex items-center gap-4">
              <div className={`w-12 h-12 rounded-xl flex items-center justify-center ${cor}`}>
                <Icone className="w-6 h-6" />
              </div>
              <div>
                <p className="text-sm text-gray-500">{label}</p>
                <p className="text-2xl font-bold text-gray-900">{valor}</p>
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* Usuários por Plano */}
      <div className="card">
        <div className="card-body">
          <h2 className="text-lg font-semibold text-gray-900 mb-4 flex items-center gap-2">
            <BarChart3 className="w-5 h-5 text-brand-600" />
            Usuários por Plano
          </h2>
          {dados.usuarios_por_plano.length === 0 ? (
            <p className="text-sm text-gray-400">Sem dados</p>
          ) : (
            <div className="space-y-3">
              {dados.usuarios_por_plano.map((item) => {
                const percent = kpis.total_usuarios
                  ? Math.round((item.quantidade / kpis.total_usuarios) * 100)
                  : 0
                return (
                  <div key={item.plano}>
                    <div className="flex items-center justify-between text-sm mb-1">
                      <span className="font-medium text-gray-700">{item.plano}</span>
                      <span className="text-gray-500">
                        {item.quantidade} ({percent}%)
                      </span>
                    </div>
                    <div className="w-full bg-gray-100 rounded-full h-2.5">
                      <div
                        className="bg-brand-500 h-2.5 rounded-full transition-all"
                        style={{ width: `${percent}%` }}
                      />
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </div>
      </div>

      {/* Gráficos lado a lado */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Cadastros por dia */}
        <div className="card">
          <div className="card-body">
            <h2 className="text-lg font-semibold text-gray-900 mb-4">Cadastros por Dia</h2>
            {dados.cadastros_por_dia.length === 0 ? (
              <p className="text-sm text-gray-400">Sem dados no período</p>
            ) : (
              <div className="flex items-end gap-1 h-40">
                {dados.cadastros_por_dia.map((c) => (
                  <div key={c.data} className="flex-1 flex flex-col items-center group relative">
                    <div
                      className="w-full bg-brand-400 rounded-t hover:bg-brand-600 transition-colors min-h-[4px]"
                      style={{ height: `${(c.quantidade / maxCadastros) * 100}%` }}
                    />
                    <div className="hidden group-hover:block absolute -top-8 bg-gray-800 text-white text-xs px-2 py-1 rounded whitespace-nowrap z-10">
                      {c.data}: {c.quantidade}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Publicações por dia */}
        <div className="card">
          <div className="card-body">
            <h2 className="text-lg font-semibold text-gray-900 mb-4">Publicações por Dia</h2>
            {dados.publicacoes_por_dia.length === 0 ? (
              <p className="text-sm text-gray-400">Sem dados no período</p>
            ) : (
              <div className="flex items-end gap-1 h-40">
                {dados.publicacoes_por_dia.map((p) => (
                  <div key={p.data} className="flex-1 flex flex-col items-center group relative">
                    <div
                      className="w-full bg-indigo-400 rounded-t hover:bg-indigo-600 transition-colors min-h-[4px]"
                      style={{ height: `${(p.quantidade / maxPubs) * 100}%` }}
                    />
                    <div className="hidden group-hover:block absolute -top-8 bg-gray-800 text-white text-xs px-2 py-1 rounded whitespace-nowrap z-10">
                      {p.data}: {p.quantidade}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
      </div>
    </div>
  )
}
