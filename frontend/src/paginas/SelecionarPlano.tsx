import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import api from '../servicos/api'
import { useAuthStore } from '../contextos/authStore'
import toast from 'react-hot-toast'
import { Check, Zap, Loader2 } from 'lucide-react'

interface Plano {
  id: string
  nome: string
  preco_mensal: number
  max_personas: number
  max_grupos_por_persona: number
  max_publicacoes_dia: number
  marketplaces_permitidos: string[]
  duracao_trial_dias: number
}

export default function SelecionarPlano() {
  const navigate = useNavigate()
  const autenticado = useAuthStore((s) => s.autenticado)
  const [planos, setPlanos] = useState<Plano[]>([])
  const [carregando, setCarregando] = useState(true)
  const [planoSelecionado, setPlanoSelecionado] = useState<string | null>(null)
  const [aguardando, setAguardando] = useState(false)

  useEffect(() => {
    if (!autenticado) {
      navigate('/login', { replace: true })
      return
    }
    api.get('/usuarios/planos')
      .then((r) => setPlanos(r.data.dados ?? r.data))
      .catch(() => toast.error('Erro ao carregar planos'))
      .finally(() => setCarregando(false))
  }, [autenticado, navigate])

  function handleContratar(planoId: string) {
    setPlanoSelecionado(planoId)
    setAguardando(true)
    toast.success(
      'Solicitação registrada! Aguarde a aprovação manual pelo administrador. Você será notificado em breve.',
      { duration: 6000 }
    )
  }

  function handleAcessarGratis() {
    navigate('/dashboard', { replace: true })
  }

  if (carregando) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <Loader2 className="w-8 h-8 text-brand-600 animate-spin" />
      </div>
    )
  }

  const planosOrdenados = [...planos].sort((a, b) => a.preco_mensal - b.preco_mensal)

  return (
    <div className="min-h-screen bg-gray-50 py-12 px-4">
      <div className="max-w-5xl mx-auto">
        {/* Header */}
        <div className="text-center mb-12">
          <div className="flex items-center justify-center gap-2 text-brand-600 mb-4">
            <Zap className="w-6 h-6" />
            <span className="font-bold text-lg">AchadinhosIA</span>
          </div>
          <h1 className="text-3xl font-extrabold text-gray-900 mb-3">Escolha seu plano</h1>
          <p className="text-gray-500 max-w-lg mx-auto">
            Selecione o plano ideal para o seu negócio. Após a seleção, o administrador aprovará sua assinatura manualmente.
          </p>
        </div>

        {aguardando && planoSelecionado && (
          <div className="mb-8 p-4 bg-amber-50 border border-amber-200 rounded-xl text-amber-800 text-center text-sm font-medium">
            Aguardando aprovação do plano <strong>{planos.find(p => p.id === planoSelecionado)?.nome}</strong>.
            O administrador processará sua solicitação em breve.
          </div>
        )}

        {/* Planos */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6 mb-10">
          {planosOrdenados.map((plano) => {
            const isGratis = plano.preco_mensal === 0
            const isDestaque = plano.nome.toLowerCase() === 'pro'
            const isSelecionado = planoSelecionado === plano.id

            return (
              <div
                key={plano.id}
                className={`relative bg-white rounded-2xl border-2 p-6 flex flex-col ${
                  isDestaque
                    ? 'border-brand-500 shadow-lg'
                    : isSelecionado
                    ? 'border-green-400'
                    : 'border-gray-200'
                }`}
              >
                {isDestaque && (
                  <span className="absolute -top-3 left-1/2 -translate-x-1/2 bg-brand-600 text-white text-xs font-bold px-3 py-1 rounded-full">
                    Popular
                  </span>
                )}
                <div className="mb-4">
                  <h2 className="text-xl font-bold text-gray-900">{plano.nome}</h2>
                  <div className="mt-2">
                    {isGratis ? (
                      <span className="text-3xl font-extrabold text-gray-900">Grátis</span>
                    ) : (
                      <>
                        <span className="text-3xl font-extrabold text-gray-900">
                          R$ {plano.preco_mensal.toFixed(2)}
                        </span>
                        <span className="text-gray-400 text-sm">/mês</span>
                      </>
                    )}
                  </div>
                </div>

                <ul className="space-y-2 flex-1 mb-6 text-sm text-gray-600">
                  <li className="flex items-center gap-2">
                    <Check className="w-4 h-4 text-green-500 shrink-0" />
                    {plano.max_personas} persona{plano.max_personas !== 1 ? 's' : ''}
                  </li>
                  <li className="flex items-center gap-2">
                    <Check className="w-4 h-4 text-green-500 shrink-0" />
                    {plano.max_grupos_por_persona} grupos por persona
                  </li>
                  <li className="flex items-center gap-2">
                    <Check className="w-4 h-4 text-green-500 shrink-0" />
                    {plano.max_publicacoes_dia} publicações/dia
                  </li>
                  {plano.marketplaces_permitidos.map((mp) => (
                    <li key={mp} className="flex items-center gap-2">
                      <Check className="w-4 h-4 text-green-500 shrink-0" />
                      {mp.toUpperCase()}
                    </li>
                  ))}
                  {plano.duracao_trial_dias > 0 && (
                    <li className="flex items-center gap-2">
                      <Check className="w-4 h-4 text-green-500 shrink-0" />
                      {plano.duracao_trial_dias} dias de trial
                    </li>
                  )}
                </ul>

                {isSelecionado ? (
                  <div className="w-full py-3 bg-green-50 text-green-700 font-semibold text-center rounded-xl text-sm border border-green-200">
                    Aguardando aprovação...
                  </div>
                ) : isGratis ? (
                  <button
                    onClick={handleAcessarGratis}
                    className="w-full py-3 bg-gray-100 text-gray-700 font-semibold rounded-xl hover:bg-gray-200 transition-colors text-sm"
                  >
                    Continuar grátis
                  </button>
                ) : (
                  <button
                    onClick={() => handleContratar(plano.id)}
                    disabled={aguardando}
                    className={`w-full py-3 font-semibold rounded-xl transition-colors text-sm ${
                      isDestaque
                        ? 'bg-brand-600 text-white hover:bg-brand-700 disabled:opacity-50'
                        : 'bg-gray-900 text-white hover:bg-gray-700 disabled:opacity-50'
                    }`}
                  >
                    Contratar
                  </button>
                )}
              </div>
            )
          })}
        </div>

        <p className="text-center text-xs text-gray-400">
          A aprovação é feita manualmente pelo administrador. Entre em contato pelo suporte se precisar de ajuda.
        </p>
      </div>
    </div>
  )
}
