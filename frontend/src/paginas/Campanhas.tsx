import { useCallback, useEffect, useState } from 'react'
import {
  AlertCircle,
  Boxes,
  CheckCircle2,
  Clock3,
  Loader2,
  Megaphone,
  Plus,
  RefreshCw,
  Send,
  Shield,
  TrendingUp,
  Users,
  X,
  Zap,
} from 'lucide-react'
import toast from 'react-hot-toast'

import { personasServico } from '../servicos/personas'
import { shopeeServico } from '../servicos/shopee'
import type {
  CampanhaShopeeCriar,
  CampanhaShopeeResposta,
  GrupoWhatsAppCampanhaResposta,
  GrupoWhatsAppEvolution,
  MetricasCampanhasResposta,
  PersonaResposta,
} from '../tipos'

export default function PaginaCampanhas() {
  const [campanhas, setCampanhas] = useState<CampanhaShopeeResposta[]>([])
  const [personas, setPersonas] = useState<PersonaResposta[]>([])
  const [metricas, setMetricas] = useState<MetricasCampanhasResposta | null>(null)
  const [carregandoCampanhas, setCarregandoCampanhas] = useState(true)
  const [criandoCampanha, setCriandoCampanha] = useState(false)
  const [formCampanha, setFormCampanha] = useState<CampanhaShopeeCriar>({
    persona_id: '',
    nome: '',
    max_membros_por_grupo: 250,
    max_envios_por_dia: 5,
  })

  const [campanhaExpandida, setCampanhaExpandida] = useState<string | null>(null)
  const [gruposWhatsApp, setGruposWhatsApp] = useState<GrupoWhatsAppEvolution[]>([])
  const [gruposCampanha, setGruposCampanha] = useState<GrupoWhatsAppCampanhaResposta[]>([])
  const [carregandoGrupos, setCarregandoGrupos] = useState(false)
  const [adicionandoGrupo, setAdicionandoGrupo] = useState(false)

  const carregarCampanhas = useCallback(async () => {
    setCarregandoCampanhas(true)
    try {
      const [listaCampanhas, listaPersonas, metricsData] = await Promise.all([
        shopeeServico.listarCampanhas(),
        personasServico.listar(),
        shopeeServico.buscarMetricasCampanhas().catch(() => null),
      ])
      const personasItens = listaPersonas.dados?.itens ?? []
      setCampanhas(listaCampanhas)
      setPersonas(personasItens)
      setMetricas(metricsData)
      if (!formCampanha.persona_id && personasItens.length > 0) {
        setFormCampanha((old) => ({ ...old, persona_id: personasItens[0].id }))
      }
    } catch {
      toast.error('Não foi possível carregar campanhas Shopee')
    } finally {
      setCarregandoCampanhas(false)
    }
  }, [formCampanha.persona_id])

  useEffect(() => {
    carregarCampanhas()
  }, [carregarCampanhas])

  async function expandirCampanha(campanhaId: string) {
    if (campanhaExpandida === campanhaId) {
      setCampanhaExpandida(null)
      return
    }

    setCampanhaExpandida(campanhaId)
    setCarregandoGrupos(true)
    try {
      const [gruposWA, todasCampanhasComGrupos] = await Promise.all([
        shopeeServico.listarGruposWhatsApp(),
        Promise.all(campanhas.map((c) => shopeeServico.listarGruposCampanha(c.id))),
      ])
      const todosGruposCampanha = todasCampanhasComGrupos.flat()
      setGruposCampanha(todosGruposCampanha)
      setGruposWhatsApp(gruposWA)
    } catch (err) {
      toast.error('Falha ao carregar grupos')
      console.error(err)
    } finally {
      setCarregandoGrupos(false)
    }
  }

  async function adicionarGrupoNaCampanha(campanhaId: string, grupoId: string, nomeGrupo: string) {
    setAdicionandoGrupo(true)
    try {
      const novoGrupo = await shopeeServico.adicionarGrupoCampanha(campanhaId, grupoId, nomeGrupo)
      setGruposCampanha((prev) => [...prev, novoGrupo])
      setCampanhas((prev) =>
        prev.map((c) => (c.id === campanhaId ? { ...c, total_grupos: c.total_grupos + 1 } : c)),
      )
      toast.success('Grupo adicionado à campanha!')
    } catch (err: any) {
      toast.error(err.response?.data?.detalhe || 'Falha ao adicionar grupo')
    } finally {
      setAdicionandoGrupo(false)
    }
  }

  async function removerGrupoDaCampanha(campanhaId: string, grupoId: string) {
    if (!window.confirm('Remover este grupo da campanha?')) return
    try {
      await shopeeServico.removerGrupoCampanha(campanhaId, grupoId)
      setGruposCampanha((prev) => prev.filter((g) => g.id !== grupoId))
      setCampanhas((prev) =>
        prev.map((c) =>
          c.id === campanhaId ? { ...c, total_grupos: Math.max(0, c.total_grupos - 1) } : c,
        ),
      )
      toast.success('Grupo removido da campanha')
    } catch {
      toast.error('Falha ao remover grupo')
    }
  }

  async function criarCampanha() {
    if (!formCampanha.persona_id || !formCampanha.nome.trim()) {
      toast.error('Selecione uma persona e informe um nome para a campanha')
      return
    }
    setCriandoCampanha(true)
    try {
      await shopeeServico.criarCampanha(formCampanha)
      toast.success('Campanha criada com sucesso')
      setFormCampanha((old) => ({ ...old, nome: '' }))
      await carregarCampanhas()
    } catch {
      toast.error('Não foi possível criar a campanha')
    } finally {
      setCriandoCampanha(false)
    }
  }

  async function alternarCampanha(campanha: CampanhaShopeeResposta) {
    try {
      await shopeeServico.atualizarCampanha(campanha.id, { ativo: !campanha.ativo })
      await carregarCampanhas()
    } catch {
      toast.error('Falha ao atualizar status da campanha')
    }
  }

  return (
    <div>
      <div className="bg-white border-b border-gray-200 px-6 py-4 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3">
          <Megaphone className="w-5 h-5 text-brand-600" />
          <div>
            <h1 className="text-lg font-bold text-gray-900">Campanhas Shopee</h1>
            <p className="text-sm text-gray-500">Regras de envio automático por persona e grupos</p>
          </div>
        </div>
        <button className="btn-secundario" onClick={carregarCampanhas}>
          <RefreshCw className="w-4 h-4" /> Atualizar
        </button>
      </div>
      <div className="p-8 space-y-6">

      {/* ── Painel de limites e totais globais ── */}
      {metricas && (
        <div className="space-y-3">

          {/* Card de cadenciamento — destaque full-width */}
          <div className="card p-4">
            <div className="flex items-start justify-between gap-4 flex-wrap">
              <div className="flex items-center gap-3">
                <TrendingUp className="w-5 h-5 text-orange-500 shrink-0" />
                <div>
                  <p className="text-xs text-gray-500 uppercase tracking-wide font-medium">Cadenciamento anti-ban (global · todas as campanhas)</p>
                  <p className="text-sm font-bold text-gray-900 mt-0.5">{metricas.nivel_warming_nome}</p>
                  <p className="text-xs text-gray-500 mt-0.5">
                    <span className="font-semibold text-orange-600">{metricas.limite_warming} msg/dia</span>
                    {' · '}{metricas.dias_ativo_whatsapp} dias ativo
                    {metricas.proximo_nivel_em_dias > 0 && (
                      <> · <span className="text-gray-400">próx. nível em {metricas.proximo_nivel_em_dias} dia{metricas.proximo_nivel_em_dias !== 1 && 's'} ({metricas.proximo_nivel_limite} msg/dia)</span></>
                    )}
                    {metricas.proximo_nivel_em_dias === 0 && (
                      <> · <span className="text-green-600 font-medium">nível máximo atingido</span></>
                    )}
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-1.5">
                {[
                  { num: 1, label: 'S1', limit: 20 },
                  { num: 2, label: 'S2', limit: 50 },
                  { num: 3, label: 'S3', limit: 100 },
                  { num: 4, label: 'S4', limit: 200 },
                  { num: 5, label: 'M2+', limit: 500 },
                ].map((etapa, idx, arr) => (
                  <div key={etapa.num} className="flex items-center gap-1.5">
                    <div className="flex flex-col items-center gap-0.5">
                      <div
                        className={`w-8 h-8 rounded-full flex items-center justify-center text-xs font-bold border-2 transition-colors ${
                          metricas.nivel_warming_numero > etapa.num
                            ? 'bg-orange-500 border-orange-500 text-white'
                            : metricas.nivel_warming_numero === etapa.num
                            ? 'bg-orange-100 border-orange-500 text-orange-700'
                            : 'bg-gray-100 border-gray-200 text-gray-400'
                        }`}
                      >
                        {etapa.label}
                      </div>
                      <span className="text-[10px] text-gray-400">{etapa.limit}</span>
                    </div>
                    {idx < arr.length - 1 && (
                      <div className={`w-6 h-0.5 mb-3 ${metricas.nivel_warming_numero > etapa.num ? 'bg-orange-400' : 'bg-gray-200'}`} />
                    )}
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* 3 cards menores */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="card p-3 flex items-center gap-3">
              <Shield className="w-5 h-5 text-indigo-500 shrink-0" />
              <div>
                <p className="text-xs text-gray-500">Limite do plano</p>
                <p className="text-sm font-bold text-gray-900">
                  {metricas.limite_plano === -1 ? 'Ilimitado' : `${metricas.limite_plano} msg/dia`}
                </p>
              </div>
            </div>
            <div className="card p-3 flex items-center gap-3">
              <Zap className="w-5 h-5 text-green-500 shrink-0" />
              <div>
                <p className="text-xs text-gray-500">Enviados hoje</p>
                <p className="text-sm font-bold text-gray-900">{metricas.enviados_hoje_total}</p>
                <p className="text-xs text-gray-400">todas as campanhas</p>
              </div>
            </div>
            <div className="card p-3 flex items-center gap-3">
              <Send className="w-5 h-5 text-blue-500 shrink-0" />
              <div>
                <p className="text-xs text-gray-500">Total histórico</p>
                <p className="text-sm font-bold text-gray-900">{metricas.total_enviados_geral}</p>
                <p className="text-xs text-gray-400">desde o início</p>
              </div>
            </div>
          </div>

        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        {/* ── Formulário Nova Campanha ── */}
        <div className="card p-4 xl:col-span-1">
          <h2 className="text-base font-semibold text-gray-900">Nova campanha</h2>
          <p className="text-xs text-gray-500 mt-1">Crie regras de envio por persona.</p>

          <div className="space-y-3 mt-4">
            <div>
              <label className="label">Persona</label>
              <select
                className="input"
                value={formCampanha.persona_id}
                onChange={(e) => setFormCampanha((old) => ({ ...old, persona_id: e.target.value }))}
              >
                <option value="">Selecione...</option>
                {personas.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.nome}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="label">Nome da campanha</label>
              <input
                className="input"
                placeholder="Ex.: Gamer Promo Flash"
                value={formCampanha.nome}
                onChange={(e) => setFormCampanha((old) => ({ ...old, nome: e.target.value }))}
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="label">Início</label>
                <input
                  type="time"
                  className="input"
                  value={formCampanha.horario_inicio_envio ?? ''}
                  onChange={(e) =>
                    setFormCampanha((old) => ({
                      ...old,
                      horario_inicio_envio: e.target.value || undefined,
                    }))
                  }
                />
              </div>
              <div>
                <label className="label">Fim</label>
                <input
                  type="time"
                  className="input"
                  value={formCampanha.horario_fim_envio ?? ''}
                  onChange={(e) =>
                    setFormCampanha((old) => ({
                      ...old,
                      horario_fim_envio: e.target.value || undefined,
                    }))
                  }
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="label">Máx. membros</label>
                <input
                  type="number"
                  className="input"
                  value={formCampanha.max_membros_por_grupo ?? 250}
                  onChange={(e) =>
                    setFormCampanha((old) => ({
                      ...old,
                      max_membros_por_grupo: Number(e.target.value),
                    }))
                  }
                />
              </div>
              <div>
                <label className="label">Envios/dia</label>
                <input
                  type="number"
                  className="input"
                  value={formCampanha.max_envios_por_dia ?? 5}
                  onChange={(e) =>
                    setFormCampanha((old) => ({
                      ...old,
                      max_envios_por_dia: Number(e.target.value),
                    }))
                  }
                />
              </div>
            </div>

            <button onClick={criarCampanha} disabled={criandoCampanha} className="btn-primario w-full">
              {criandoCampanha ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Plus className="w-4 h-4" />
              )}
              Criar campanha
            </button>
          </div>
        </div>

        {/* ── Lista de Campanhas ── */}
        <div className="card p-4 xl:col-span-2">
          <h2 className="text-base font-semibold text-gray-900 mb-4">Campanhas ativas</h2>

          {carregandoCampanhas ? (
            <div className="py-8 text-center text-gray-500">
              <Loader2 className="w-5 h-5 animate-spin inline mr-2" /> Carregando campanhas...
            </div>
          ) : campanhas.length === 0 ? (
            <div className="py-8 text-center text-gray-500">Nenhuma campanha cadastrada</div>
          ) : (
            <div className="space-y-3">
              {campanhas.map((campanha) => {
                const expandido = campanhaExpandida === campanha.id
                const gruposVinculados = expandido
                  ? gruposCampanha.filter((g) => g.campanha_id === campanha.id)
                  : []
                const idsGruposVinculados = new Set(gruposCampanha.map((gc) => gc.id_grupo_whatsapp))
                const gruposDisponiveis = expandido
                  ? gruposWhatsApp.filter((gwa) => !idsGruposVinculados.has(gwa.id_grupo_whatsapp))
                  : []

                return (
                  <div key={campanha.id} className="border border-gray-200 rounded-lg p-4">
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex-1">
                        <p className="font-semibold text-gray-900">{campanha.nome}</p>
                        <p className="text-xs text-gray-500 mt-1">
                          Persona: {personas.find((p) => p.id === campanha.persona_id)?.nome ?? 'N/A'}
                        </p>
                      </div>
                      <div className="flex gap-2">
                        <button
                          className="btn-secundario text-xs"
                          onClick={() => expandirCampanha(campanha.id)}
                        >
                          <Users className="w-3.5 h-3.5" />
                          {campanha.total_grupos} grupo{campanha.total_grupos !== 1 && 's'}
                        </button>
                        <button
                          className={campanha.ativo ? 'btn-secundario text-xs' : 'btn-primario text-xs'}
                          onClick={() => alternarCampanha(campanha)}
                        >
                          {campanha.ativo ? 'Pausar' : 'Ativar'}
                        </button>
                      </div>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 mt-3 text-xs text-gray-600">
                      <p className="flex items-center gap-1">
                        <Boxes className="w-3.5 h-3.5" /> Máx. membros: {campanha.max_membros_por_grupo}
                      </p>
                      <p className="flex items-center gap-1">
                        <Send className="w-3.5 h-3.5" /> Envios/dia: {campanha.max_envios_por_dia}
                      </p>
                      <p className="flex items-center gap-1">
                        <Clock3 className="w-3.5 h-3.5" /> Janela:{' '}
                        {campanha.horario_inicio_envio ?? '--:--'} -{' '}
                        {campanha.horario_fim_envio ?? '--:--'}
                      </p>
                    </div>

                    {/* Métricas de envio da campanha */}
                    <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 mt-2 pt-2 border-t border-gray-100 text-xs text-gray-600">
                      <p className="flex items-center gap-1">
                        <Users className="w-3.5 h-3.5 text-gray-400" /> {campanha.total_membros} membros
                      </p>
                      <p className="flex items-center gap-1">
                        <CheckCircle2 className="w-3.5 h-3.5 text-green-500" /> {campanha.total_enviados} enviados
                      </p>
                      <p className="flex items-center gap-1">
                        <Clock3 className="w-3.5 h-3.5 text-yellow-500" /> {campanha.total_pendentes} pendentes
                      </p>
                      <p className="flex items-center gap-1">
                        <AlertCircle className="w-3.5 h-3.5 text-red-500" /> {campanha.total_falhas} falhas
                      </p>
                      <p className="flex items-center gap-1">
                        <Zap className="w-3.5 h-3.5 text-blue-500" /> {campanha.enviados_hoje} hoje
                      </p>
                    </div>

                    {expandido && (
                      <div className="mt-4 pt-4 border-t border-gray-200">
                        {carregandoGrupos ? (
                          <div className="py-4 text-center text-gray-500">
                            <Loader2 className="w-4 h-4 animate-spin inline mr-2" /> Carregando grupos...
                          </div>
                        ) : (
                          <>
                            {gruposVinculados.length > 0 && (
                              <div className="mb-4">
                                <h3 className="text-sm font-medium text-gray-900 mb-2">
                                  Grupos vinculados
                                </h3>
                                <div className="space-y-2">
                                  {gruposVinculados.map((grupo) => (
                                    <div
                                      key={grupo.id}
                                      className="flex items-center justify-between bg-gray-50 rounded p-2 text-xs"
                                    >
                                      <div className="flex-1">
                                        <p className="font-medium text-gray-900">
                                          {grupo.nome_exibicao || `Grupo #${grupo.numero}`}
                                        </p>
                                        <p className="text-gray-500 text-xs">{grupo.id_grupo_whatsapp}</p>
                                      </div>
                                      <button
                                        onClick={() => removerGrupoDaCampanha(campanha.id, grupo.id)}
                                        className="btn-secundario text-xs px-2 py-1"
                                      >
                                        <X className="w-3 h-3" /> Remover
                                      </button>
                                    </div>
                                  ))}
                                </div>
                              </div>
                            )}

                            <div>
                              <h3 className="text-sm font-medium text-gray-900 mb-2">
                                Adicionar grupo
                              </h3>
                              {gruposDisponiveis.length === 0 ? (
                                <p className="text-xs text-gray-500 py-2">
                                  {gruposWhatsApp.length === 0
                                    ? 'Nenhum grupo WhatsApp encontrado. Verifique sua instância Evolution.'
                                    : 'Todos os grupos já foram adicionados a alguma campanha.'}
                                </p>
                              ) : (
                                <div className="space-y-2">
                                  {gruposDisponiveis.map((grupo) => (
                                    <div
                                      key={grupo.id}
                                      className="flex items-center justify-between bg-blue-50 border border-blue-100 rounded p-2 text-xs"
                                    >
                                      <div className="flex-1">
                                        <p className="font-medium text-gray-900">{grupo.nome}</p>
                                        <p className="text-gray-500 text-xs">
                                          {grupo.membros_estimados || 0} membros ·{' '}
                                          {grupo.id_grupo_whatsapp}
                                        </p>
                                      </div>
                                      <button
                                        onClick={() =>
                                          adicionarGrupoNaCampanha(
                                            campanha.id,
                                            grupo.id_grupo_whatsapp,
                                            grupo.nome,
                                          )
                                        }
                                        disabled={adicionandoGrupo}
                                        className="btn-primario text-xs px-2 py-1"
                                      >
                                        {adicionandoGrupo ? (
                                          <Loader2 className="w-3 h-3 animate-spin" />
                                        ) : (
                                          <>
                                            <Plus className="w-3 h-3" /> Adicionar
                                          </>
                                        )}
                                      </button>
                                    </div>
                                  ))}
                                </div>
                              )}
                            </div>
                          </>
                        )}
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          )}
        </div>
      </div>
      </div>
    </div>
  )
}
