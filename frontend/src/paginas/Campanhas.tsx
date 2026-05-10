import { useCallback, useEffect, useState } from 'react'
import {
  Boxes,
  Clock3,
  Loader2,
  Megaphone,
  Plus,
  RefreshCw,
  Send,
  Users,
  X,
} from 'lucide-react'
import toast from 'react-hot-toast'

import { personasServico } from '../servicos/personas'
import { shopeeServico } from '../servicos/shopee'
import type {
  CampanhaShopeeCriar,
  CampanhaShopeeResposta,
  GrupoWhatsAppCampanhaResposta,
  GrupoWhatsAppEvolution,
  PersonaResposta,
} from '../tipos'

export default function PaginaCampanhas() {
  const [campanhas, setCampanhas] = useState<CampanhaShopeeResposta[]>([])
  const [personas, setPersonas] = useState<PersonaResposta[]>([])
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
      const [listaCampanhas, listaPersonas] = await Promise.all([
        shopeeServico.listarCampanhas(),
        personasServico.listar(),
      ])
      const personasItens = listaPersonas.dados?.itens ?? []
      setCampanhas(listaCampanhas)
      setPersonas(personasItens)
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
