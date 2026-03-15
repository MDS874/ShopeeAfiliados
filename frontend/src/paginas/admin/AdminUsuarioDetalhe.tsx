import { useEffect, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import {
  ArrowLeft,
  Shield,
  Bot,
  MessageSquare,
  CreditCard,
  Clock,
  User,
  Calendar,
} from 'lucide-react'
import toast from 'react-hot-toast'
import { adminServico } from '../../servicos/admin'
import type { AdminUsuarioDetalhe, AdminGrupoResumo } from '../../tipos'

const STATUS_CORES: Record<string, string> = {
  ativo: 'bg-green-100 text-green-700',
  suspenso: 'bg-yellow-100 text-yellow-700',
  cancelado: 'bg-red-100 text-red-700',
}

export default function PaginaAdminUsuarioDetalhe() {
  const { id } = useParams<{ id: string }>()
  const [usuario, setUsuario] = useState<AdminUsuarioDetalhe | null>(null)
  const [grupos, setGrupos] = useState<AdminGrupoResumo[]>([])
  const [carregando, setCarregando] = useState(true)

  useEffect(() => {
    if (id) carregar(id)
  }, [id])

  async function carregar(userId: string) {
    setCarregando(true)
    try {
      const [resUser, resGrupos] = await Promise.all([
        adminServico.obterUsuario(userId),
        adminServico.listarGruposUsuario(userId),
      ])
      if (resUser.dados) setUsuario(resUser.dados)
      if (resGrupos.dados) setGrupos(resGrupos.dados)
    } catch {
      toast.error('Erro ao carregar dados do usuário')
    } finally {
      setCarregando(false)
    }
  }

  if (carregando || !usuario) {
    return (
      <div className="p-6">
        <Link to="/admin/usuarios" className="text-sm text-brand-600 hover:text-brand-700 flex items-center gap-1 mb-4">
          <ArrowLeft className="w-4 h-4" /> Voltar
        </Link>
        <div className="flex items-center justify-center h-64 text-gray-400">Carregando...</div>
      </div>
    )
  }

  return (
    <div className="p-6 space-y-6">
      {/* Header */}
      <div>
        <Link to="/admin/usuarios" className="text-sm text-brand-600 hover:text-brand-700 flex items-center gap-1 mb-4">
          <ArrowLeft className="w-4 h-4" /> Voltar para lista
        </Link>

        <div className="flex items-start gap-4">
          <div className="w-14 h-14 rounded-full bg-brand-100 flex items-center justify-center text-brand-700 font-bold text-xl shrink-0">
            {usuario.nome.charAt(0).toUpperCase()}
          </div>
          <div>
            <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2">
              {usuario.nome}
              {usuario.perfil_admin && (
                <span className="inline-flex items-center gap-1 text-xs font-medium text-amber-600 bg-amber-50 px-2 py-0.5 rounded-full">
                  <Shield className="w-3 h-3" /> Admin
                </span>
              )}
            </h1>
            <p className="text-sm text-gray-500">{usuario.email}</p>
          </div>
        </div>
      </div>

      {/* Info cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <InfoCard
          icone={User}
          label="Status"
          valor={
            <span className={`inline-flex text-xs font-medium px-2 py-0.5 rounded-full ${STATUS_CORES[usuario.status] ?? 'bg-gray-100 text-gray-600'}`}>
              {usuario.status}
            </span>
          }
        />
        <InfoCard
          icone={CreditCard}
          label="Plano"
          valor={usuario.plano ? `${usuario.plano.nome} — R$ ${usuario.plano.preco_mensal.toFixed(2)}/mês` : 'Free'}
        />
        <InfoCard
          icone={Clock}
          label="Trial"
          valor={
            usuario.em_trial
              ? `Ativo até ${new Date(usuario.trial_expira_em!).toLocaleDateString('pt-BR')}`
              : 'Expirado / N/A'
          }
        />
        <InfoCard
          icone={Calendar}
          label="Cadastro"
          valor={new Date(usuario.criado_em).toLocaleDateString('pt-BR', { day: '2-digit', month: 'short', year: 'numeric' })}
        />
      </div>

      {/* Stripe */}
      {(usuario.stripe_cliente_id || usuario.stripe_assinatura_id) && (
        <div className="card">
          <div className="card-body">
            <h2 className="text-lg font-semibold text-gray-900 mb-3 flex items-center gap-2">
              <CreditCard className="w-5 h-5 text-brand-600" /> Stripe
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
              <div>
                <span className="text-gray-500">Cliente ID:</span>{' '}
                <span className="font-mono text-gray-700">{usuario.stripe_cliente_id ?? '—'}</span>
              </div>
              <div>
                <span className="text-gray-500">Assinatura ID:</span>{' '}
                <span className="font-mono text-gray-700">{usuario.stripe_assinatura_id ?? '—'}</span>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Personas */}
      <div className="card">
        <div className="card-body">
          <h2 className="text-lg font-semibold text-gray-900 mb-4 flex items-center gap-2">
            <Bot className="w-5 h-5 text-brand-600" /> Personas ({usuario.personas.length})
          </h2>
          {usuario.personas.length === 0 ? (
            <p className="text-sm text-gray-400">Nenhuma persona criada</p>
          ) : (
            <div className="space-y-3">
              {usuario.personas.map((p) => (
                <div key={p.id} className="flex items-center justify-between p-3 bg-gray-50 rounded-lg">
                  <div className="flex items-center gap-3">
                    <Bot className="w-5 h-5 text-brand-500" />
                    <div>
                      <p className="text-sm font-medium text-gray-900">{p.nome}</p>
                      <p className="text-xs text-gray-500">
                        {p.total_grupos} grupo{p.total_grupos !== 1 ? 's' : ''} • Criada em{' '}
                        {new Date(p.criado_em).toLocaleDateString('pt-BR')}
                      </p>
                    </div>
                  </div>
                  <span
                    className={`text-xs font-medium px-2 py-0.5 rounded-full ${
                      p.ativa ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-500'
                    }`}
                  >
                    {p.ativa ? 'Ativa' : 'Inativa'}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Grupos */}
      <div className="card">
        <div className="card-body">
          <h2 className="text-lg font-semibold text-gray-900 mb-4 flex items-center gap-2">
            <MessageSquare className="w-5 h-5 text-brand-600" /> Grupos WhatsApp ({grupos.length})
          </h2>
          {grupos.length === 0 ? (
            <p className="text-sm text-gray-400">Nenhum grupo vinculado</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-gray-200">
                    <th className="text-left text-xs font-medium text-gray-500 uppercase py-2 px-3">Nome</th>
                    <th className="text-left text-xs font-medium text-gray-500 uppercase py-2 px-3">ID Grupo</th>
                    <th className="text-center text-xs font-medium text-gray-500 uppercase py-2 px-3">Membros</th>
                    <th className="text-center text-xs font-medium text-gray-500 uppercase py-2 px-3">Status</th>
                    <th className="text-left text-xs font-medium text-gray-500 uppercase py-2 px-3">Criado em</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  {grupos.map((g) => (
                    <tr key={g.id}>
                      <td className="py-2 px-3 text-gray-900">{g.nome}</td>
                      <td className="py-2 px-3 font-mono text-xs text-gray-500">{g.id_grupo_whatsapp}</td>
                      <td className="py-2 px-3 text-center text-gray-700">{g.membros_estimados ?? '—'}</td>
                      <td className="py-2 px-3 text-center">
                        <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${g.ativo ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-500'}`}>
                          {g.ativo ? 'Ativo' : 'Inativo'}
                        </span>
                      </td>
                      <td className="py-2 px-3 text-gray-500">{new Date(g.criado_em).toLocaleDateString('pt-BR')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

function InfoCard({
  icone: Icone,
  label,
  valor,
}: {
  icone: React.ElementType
  label: string
  valor: React.ReactNode
}) {
  return (
    <div className="card">
      <div className="card-body flex items-start gap-3">
        <Icone className="w-5 h-5 text-gray-400 mt-0.5" />
        <div>
          <p className="text-xs text-gray-500">{label}</p>
          <div className="text-sm font-medium text-gray-900 mt-0.5">{valor}</div>
        </div>
      </div>
    </div>
  )
}
