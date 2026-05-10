/**
 * Página de Plano & Cobrança — integrado com APIs /usuarios/planos e /cobranca.
 * Exibe planos reais do banco, plano atual do usuário, e Stripe Checkout/Portal.
 */
import { useEffect, useState, useCallback } from 'react'
import {
  CreditCard,
  Loader2,
  AlertCircle,
  Check,
  Crown,
  ExternalLink,
  Zap,
} from 'lucide-react'
import { cobrancaServico } from '../servicos/cobranca'
import { useAuthStore } from '../contextos/authStore'
import type { PlanoResumido, LimitePlanoResposta } from '../tipos'
import toast from 'react-hot-toast'

function formatarMoeda(valor: number) {
  return valor.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })
}

export default function PaginaCobranca() {
  const usuario = useAuthStore((s) => s.usuario)
  const [planos, setPlanos] = useState<PlanoResumido[]>([])
  const [limites, setLimites] = useState<LimitePlanoResposta | null>(null)
  const [carregando, setCarregando] = useState(true)
  const [erro, setErro] = useState<string | null>(null)
  const [assinando, setAssinando] = useState<string | null>(null)
  const [abrindoPortal, setAbrindoPortal] = useState(false)

  const carregar = useCallback(async () => {
    setCarregando(true)
    setErro(null)
    try {
      const [rPlanos, rLimites] = await Promise.all([
        cobrancaServico.listarPlanos(),
        cobrancaServico.obterLimites().catch(() => null),
      ])
      setPlanos(rPlanos.dados ?? [])
      if (rLimites && rLimites.dados) {
        setLimites(rLimites.dados)
      }
    } catch (e: unknown) {
      setErro(e instanceof Error ? e.message : 'Erro ao carregar planos')
    } finally {
      setCarregando(false)
    }
  }, [])

  useEffect(() => {
    carregar()
  }, [carregar])

  async function assinar(planoId: string) {
    setAssinando(planoId)
    try {
      const resp = await cobrancaServico.criarCheckout(planoId)
      if (resp.dados?.url) {
        window.location.href = resp.dados.url
      } else {
        toast.error('Erro ao criar sessão de checkout')
      }
    } catch (e: unknown) {
      if (typeof e === 'object' && e !== null && 'response' in e) {
        const axiosErr = e as { response?: { data?: { detail?: string } } }
        toast.error(axiosErr.response?.data?.detail ?? 'Erro ao iniciar checkout')
      } else {
        toast.error('Erro ao iniciar checkout')
      }
    } finally {
      setAssinando(null)
    }
  }

  async function abrirPortal() {
    setAbrindoPortal(true)
    try {
      const resp = await cobrancaServico.acessarPortal()
      if (resp.dados?.url) {
        window.location.href = resp.dados.url
      } else {
        toast.error('Erro ao abrir portal do Stripe')
      }
    } catch (e: unknown) {
      if (typeof e === 'object' && e !== null && 'response' in e) {
        const axiosErr = e as { response?: { data?: { detail?: string } } }
        toast.error(axiosErr.response?.data?.detail ?? 'Erro ao abrir portal')
      } else {
        toast.error('Erro ao abrir portal')
      }
    } finally {
      setAbrindoPortal(false)
    }
  }

  const planoAtualNome = usuario?.plano?.nome ?? limites?.plano_nome ?? 'Free'

  if (carregando) {
    return (
      <div className="flex items-center justify-center h-full min-h-[400px]">
        <Loader2 className="w-8 h-8 animate-spin text-brand-600" />
      </div>
    )
  }

  if (erro) {
    return (
      <div className="flex flex-col items-center justify-center h-full min-h-[400px] gap-3">
        <AlertCircle className="w-10 h-10 text-red-400" />
        <p className="text-sm text-red-600">{erro}</p>
        <button onClick={carregar} className="btn-primario text-sm">
          Tentar novamente
        </button>
      </div>
    )
  }

  // Find the "most popular" plan (Pro or the 3rd plan by price)
  const planoDestaque = planos.find((p) => p.nome.toLowerCase() === 'pro') ?? planos[2]

  return (
    <div>
      <div className="bg-white border-b border-gray-200 px-6 py-4 flex items-center gap-3 shrink-0">
        <CreditCard className="w-5 h-5 text-brand-600" />
        <div>
          <h1 className="text-lg font-bold text-gray-900">Plano &amp; Cobrança</h1>
          <p className="text-sm text-gray-500">Gerencie sua assinatura</p>
        </div>
      </div>
      <div className="p-8">

      {/* Plano atual + uso */}
      {limites && (
        <div className="card p-5 mb-6">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-full bg-brand-100 flex items-center justify-center">
                <Crown className="w-5 h-5 text-brand-600" />
              </div>
              <div>
                <p className="text-sm font-semibold text-gray-900">Plano atual: {limites.plano_nome}</p>
                {limites.trial_ativo && limites.trial_expira_em && (
                  <p className="text-xs text-amber-600">
                    Trial expira em {new Date(limites.trial_expira_em).toLocaleDateString('pt-BR')}
                  </p>
                )}
              </div>
            </div>
            <button
              onClick={abrirPortal}
              disabled={abrindoPortal}
              className="btn-secundario text-sm"
            >
              {abrindoPortal ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <ExternalLink className="w-4 h-4" />
              )}
              Gerenciar assinatura
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <p className="text-xs text-gray-500 mb-1">Personas</p>
              <div className="flex items-center gap-2">
                <div className="flex-1 bg-gray-200 rounded-full h-2">
                  <div
                    className="bg-brand-600 h-2 rounded-full transition-all"
                    style={{
                      width: `${limites.personas_max === -1 ? 10 : Math.min(100, (limites.personas_usadas / limites.personas_max) * 100)}%`,
                    }}
                  />
                </div>
                <span className="text-xs text-gray-600">
                  {limites.personas_usadas}/{limites.personas_max === -1 ? '∞' : limites.personas_max}
                </span>
              </div>
            </div>
            <div>
              <p className="text-xs text-gray-500 mb-1">Publicações hoje</p>
              <div className="flex items-center gap-2">
                <div className="flex-1 bg-gray-200 rounded-full h-2">
                  <div
                    className="bg-green-500 h-2 rounded-full transition-all"
                    style={{
                      width: `${limites.publicacoes_max_dia === -1 ? 10 : Math.min(100, (limites.publicacoes_hoje / limites.publicacoes_max_dia) * 100)}%`,
                    }}
                  />
                </div>
                <span className="text-xs text-gray-600">
                  {limites.publicacoes_hoje}/{limites.publicacoes_max_dia === -1 ? '∞' : limites.publicacoes_max_dia}
                </span>
              </div>
            </div>
            <div>
              <p className="text-xs text-gray-500 mb-1">Marketplaces</p>
              <div className="flex flex-wrap gap-1">
                {limites.marketplaces_disponiveis.map((m) => (
                  <span key={m} className="text-[10px] px-2 py-0.5 bg-gray-100 text-gray-600 rounded-full">
                    {m}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Planos */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4 mb-6">
        {planos.map((plano) => {
          const ehAtual = plano.nome.toLowerCase() === planoAtualNome.toLowerCase()
          const ehDestaque = planoDestaque && plano.id === planoDestaque.id
          const ehFree = plano.preco_mensal === 0

          return (
            <div
              key={plano.id}
              className={`card p-5 relative ${ehDestaque ? 'ring-2 ring-brand-500' : ''} ${
                ehAtual ? 'bg-brand-50/30' : ''
              }`}
            >
              {ehDestaque && (
                <span className="absolute -top-2.5 left-1/2 -translate-x-1/2 text-[10px] font-semibold bg-brand-600 text-white px-3 py-0.5 rounded-full">
                  Mais popular
                </span>
              )}
              {ehAtual && (
                <span className="absolute top-3 right-3">
                  <Check className="w-5 h-5 text-brand-600" />
                </span>
              )}

              <h3 className="font-semibold text-gray-900 mt-1">{plano.nome}</h3>
              <p className="text-xl font-bold text-gray-900 mt-1">
                {ehFree ? 'Grátis' : `${formatarMoeda(plano.preco_mensal)}/mês`}
              </p>

              <ul className="mt-3 space-y-1.5 text-xs text-gray-600">
                <li className="flex items-center gap-1.5">
                  <Check className="w-3 h-3 text-green-500" />
                  {plano.max_personas === -1 ? 'Personas ilimitadas' : `${plano.max_personas} persona${plano.max_personas !== 1 ? 's' : ''}`}
                </li>
                <li className="flex items-center gap-1.5">
                  <Check className="w-3 h-3 text-green-500" />
                  {plano.max_grupos_por_persona === -1 ? 'Grupos ilimitados' : `${plano.max_grupos_por_persona} grupo${plano.max_grupos_por_persona !== 1 ? 's' : ''}/persona`}
                </li>
                <li className="flex items-center gap-1.5">
                  <Check className="w-3 h-3 text-green-500" />
                  {plano.max_publicacoes_dia === -1 ? 'Publicações ilimitadas' : `${plano.max_publicacoes_dia} pub/dia`}
                </li>
                <li className="flex items-center gap-1.5">
                  <Check className="w-3 h-3 text-green-500" />
                  {plano.marketplaces_permitidos.join(', ')}
                </li>
                {plano.duracao_trial_dias > 0 && (
                  <li className="flex items-center gap-1.5">
                    <Zap className="w-3 h-3 text-amber-500" />
                    {plano.duracao_trial_dias} dias de trial
                  </li>
                )}
              </ul>

              <button
                onClick={() => assinar(plano.id)}
                disabled={ehAtual || ehFree || assinando !== null}
                className={`w-full mt-4 text-xs flex items-center justify-center gap-1.5 py-2 px-3 rounded-lg font-medium transition-colors ${
                  ehAtual
                    ? 'bg-brand-50 text-brand-700 cursor-default'
                    : ehFree
                      ? 'bg-gray-100 text-gray-400 cursor-default'
                      : ehDestaque
                        ? 'btn-primario'
                        : 'btn-secundario'
                }`}
              >
                {assinando === plano.id ? (
                  <Loader2 className="w-3 h-3 animate-spin" />
                ) : (
                  <CreditCard className="w-3 h-3" />
                )}
                {ehAtual ? 'Plano atual' : ehFree ? 'Plano gratuito' : 'Assinar'}
              </button>
            </div>
          )
        })}
      </div>

      {planos.length === 0 && (
        <div className="card">
          <div className="card-body flex items-center justify-center py-12 text-sm text-gray-400">
            Nenhum plano disponível no momento
          </div>
        </div>
      )}
      </div>
    </div>
  )
}
