/**
 * Página de Personas — CRUD completo integrado com API /personas.
 * Lista, cria, edita e desativa personas.
 */
import { useEffect, useState, useCallback } from 'react'
import {
  Plus,
  Bot,
  Loader2,
  AlertCircle,
  Pencil,
  Trash2,
  X,
  MessageSquare,
  ChevronRight,
  HelpCircle,
} from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { personasServico } from '../servicos/personas'
import type { PersonaResposta, PersonaCriar } from '../tipos'
import toast from 'react-hot-toast'

interface FormPersona {
  nome: string
  descricao_perfil: string
  categorias_interesse: string
  tom_de_voz: string
  pontuacao_minima: number
}

const formVazio: FormPersona = {
  nome: '',
  descricao_perfil: '',
  categorias_interesse: '',
  tom_de_voz: '',
  pontuacao_minima: 6.0,
}

/** Label com ícone "?" e tooltip nativo ao passar o mouse */
function LabelComDica({ label, dica, obrigatorio }: { label: string; dica: string; obrigatorio?: boolean }) {
  return (
    <div className="flex items-center gap-1.5 mb-1">
      <label className="block text-sm font-medium text-gray-700">
        {label}{obrigatorio && ' *'}
      </label>
      <span title={dica} className="cursor-help text-gray-400 hover:text-brand-600 transition-colors">
        <HelpCircle className="w-3.5 h-3.5" />
      </span>
    </div>
  )
}

export default function PaginaPersonas() {
  const navigate = useNavigate()
  const [personas, setPersonas] = useState<PersonaResposta[]>([])
  const [total, setTotal] = useState(0)
  const [pagina, setPagina] = useState(1)
  const [carregando, setCarregando] = useState(true)
  const [erro, setErro] = useState<string | null>(null)

  // Modal state
  const [modalAberto, setModalAberto] = useState(false)
  const [editando, setEditando] = useState<PersonaResposta | null>(null)
  const [form, setForm] = useState<FormPersona>(formVazio)
  const [salvando, setSalvando] = useState(false)

  const carregar = useCallback(async () => {
    setCarregando(true)
    setErro(null)
    try {
      const resp = await personasServico.listar(pagina, 20)
      // The backend wraps in RespostaBase — check for both shapes
      const dados = (resp as unknown as { dados?: { itens: PersonaResposta[]; total: number } }).dados ?? resp
      if ('itens' in dados) {
        setPersonas(dados.itens)
        setTotal(dados.total)
      }
    } catch (e: unknown) {
      setErro(e instanceof Error ? e.message : 'Erro ao carregar personas')
    } finally {
      setCarregando(false)
    }
  }, [pagina])

  useEffect(() => {
    carregar()
  }, [carregar])

  function abrirCriar() {
    setEditando(null)
    setForm(formVazio)
    setModalAberto(true)
  }

  function abrirEditar(persona: PersonaResposta) {
    setEditando(persona)
    setForm({
      nome: persona.nome,
      descricao_perfil: persona.descricao_perfil,
      categorias_interesse: persona.categorias_interesse.join(', '),
      tom_de_voz: persona.tom_de_voz,
      pontuacao_minima: persona.pontuacao_minima,
    })
    setModalAberto(true)
  }

  async function salvar() {
    if (!form.nome.trim() || !form.descricao_perfil.trim() || !form.tom_de_voz.trim()) {
      toast.error('Preencha todos os campos obrigatórios')
      return
    }

    const categorias = form.categorias_interesse
      .split(',')
      .map((c) => c.trim())
      .filter(Boolean)

    if (categorias.length === 0) {
      toast.error('Informe ao menos uma categoria de interesse')
      return
    }

    setSalvando(true)
    try {
      const dados: PersonaCriar = {
        nome: form.nome.trim(),
        descricao_perfil: form.descricao_perfil.trim(),
        categorias_interesse: categorias,
        tom_de_voz: form.tom_de_voz.trim(),
        pontuacao_minima: form.pontuacao_minima,
      }

      if (editando) {
        await personasServico.atualizar(editando.id, dados)
        toast.success('Persona atualizada')
      } else {
        await personasServico.criar(dados)
        toast.success('Persona criada')
      }

      setModalAberto(false)
      carregar()
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : 'Erro ao salvar persona'
      // Check for 402 (plan limit)
      if (typeof e === 'object' && e !== null && 'response' in e) {
        const axiosErr = e as { response?: { status?: number; data?: { detail?: string } } }
        if (axiosErr.response?.status === 402) {
          toast.error(axiosErr.response.data?.detail ?? 'Limite do plano atingido')
          setSalvando(false)
          return
        }
      }
      toast.error(msg)
    } finally {
      setSalvando(false)
    }
  }

  async function desativar(persona: PersonaResposta) {
    if (!confirm(`Desativar persona "${persona.nome}"?`)) return
    try {
      await personasServico.excluir(persona.id)
      toast.success('Persona desativada')
      carregar()
    } catch {
      toast.error('Erro ao desativar persona')
    }
  }

  const totalPaginas = Math.ceil(total / 20)

  if (carregando && personas.length === 0) {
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

  return (
    <div className="p-8">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Personas</h1>
          <p className="text-sm text-gray-500 mt-1">
            Cada persona representa um perfil de audiência com interesses específicos
          </p>
        </div>
        <button onClick={abrirCriar} className="btn-primario">
          <Plus className="w-4 h-4" />
          Nova Persona
        </button>
      </div>

      {personas.length === 0 ? (
        <div className="card">
          <div className="card-body flex flex-col items-center justify-center py-16 text-center">
            <div className="w-12 h-12 bg-brand-50 rounded-full flex items-center justify-center mb-4">
              <Bot className="w-6 h-6 text-brand-600" />
            </div>
            <h3 className="text-sm font-semibold text-gray-900 mb-1">Nenhuma persona criada</h3>
            <p className="text-sm text-gray-500 max-w-xs">
              Crie personas para segmentar suas mensagens para diferentes grupos de WhatsApp.
            </p>
            <button onClick={abrirCriar} className="btn-primario mt-4 text-sm">
              <Plus className="w-4 h-4" />
              Criar primeira persona
            </button>
          </div>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {personas.map((persona) => (
              <div
                key={persona.id}
                className={`card p-5 transition-shadow hover:shadow-md ${
                  !persona.ativa ? 'opacity-50' : ''
                }`}
              >
                <div className="flex items-start justify-between mb-3">
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 rounded-full bg-brand-100 flex items-center justify-center">
                      <Bot className="w-5 h-5 text-brand-600" />
                    </div>
                    <div>
                      <h3 className="text-sm font-semibold text-gray-900">{persona.nome}</h3>
                      <span
                        className={`text-xs px-1.5 py-0.5 rounded-full ${
                          persona.ativa
                            ? 'bg-green-50 text-green-700'
                            : 'bg-gray-100 text-gray-500'
                        }`}
                      >
                        {persona.ativa ? 'Ativa' : 'Inativa'}
                      </span>
                    </div>
                  </div>
                  <div className="flex gap-1">
                    <button
                      onClick={() => abrirEditar(persona)}
                      className="p-1.5 rounded-md hover:bg-gray-100 text-gray-400 hover:text-gray-600"
                    >
                      <Pencil className="w-3.5 h-3.5" />
                    </button>
                    {persona.ativa && (
                      <button
                        onClick={() => desativar(persona)}
                        className="p-1.5 rounded-md hover:bg-red-50 text-gray-400 hover:text-red-600"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                </div>

                <p className="text-xs text-gray-500 line-clamp-2 mb-3">{persona.descricao_perfil}</p>

                <div className="flex flex-wrap gap-1 mb-3">
                  {persona.categorias_interesse.slice(0, 4).map((cat) => (
                    <span key={cat} className="text-[10px] px-2 py-0.5 bg-gray-100 text-gray-600 rounded-full">
                      {cat}
                    </span>
                  ))}
                  {persona.categorias_interesse.length > 4 && (
                    <span className="text-[10px] px-2 py-0.5 bg-gray-100 text-gray-400 rounded-full">
                      +{persona.categorias_interesse.length - 4}
                    </span>
                  )}
                </div>

                <div className="flex items-center justify-between pt-3 border-t border-gray-100">
                  <div className="flex items-center gap-1 text-xs text-gray-500">
                    <MessageSquare className="w-3 h-3" />
                    <span>{(persona as unknown as { total_grupos?: number }).total_grupos ?? 0} grupos</span>
                  </div>
                  <button
                    onClick={() => navigate(`/grupos?persona=${persona.id}`)}
                    className="text-xs text-brand-600 hover:text-brand-700 flex items-center gap-0.5"
                  >
                    Ver grupos <ChevronRight className="w-3 h-3" />
                  </button>
                </div>
              </div>
            ))}
          </div>

          {/* Pagination */}
          {totalPaginas > 1 && (
            <div className="flex justify-center gap-2 mt-6">
              <button
                onClick={() => setPagina((p) => Math.max(1, p - 1))}
                disabled={pagina === 1}
                className="btn-secundario text-xs disabled:opacity-50"
              >
                Anterior
              </button>
              <span className="text-sm text-gray-500 flex items-center">
                {pagina} / {totalPaginas}
              </span>
              <button
                onClick={() => setPagina((p) => Math.min(totalPaginas, p + 1))}
                disabled={pagina === totalPaginas}
                className="btn-secundario text-xs disabled:opacity-50"
              >
                Próxima
              </button>
            </div>
          )}
        </>
      )}

      {/* Modal Criar/Editar */}
      {modalAberto && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-2xl mx-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between p-5 border-b border-gray-200">
              <h2 className="text-lg font-semibold text-gray-900">
                {editando ? 'Editar Persona' : 'Nova Persona'}
              </h2>
              <button
                onClick={() => setModalAberto(false)}
                className="p-1 rounded-md hover:bg-gray-100 text-gray-400"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="p-6 space-y-5">
              <div>
                <LabelComDica label="Nome" obrigatorio dica="Identifique esta persona. Ex: &quot;Tech Lovers&quot;, &quot;Mamães Econômicas&quot;." />
                <input
                  type="text"
                  value={form.nome}
                  onChange={(e) => setForm({ ...form, nome: e.target.value })}
                  className="input"
                  placeholder="Ex: Tech Lovers"
                  maxLength={100}
                />
              </div>
              <div>
                <LabelComDica label="Descrição do perfil" obrigatorio dica="Descreva quem é essa persona: faixa etária, hábitos de compra, interesses, nível de renda, etc. Quanto mais detalhada, melhores as mensagens geradas pela IA." />
                <textarea
                  value={form.descricao_perfil}
                  onChange={(e) => setForm({ ...form, descricao_perfil: e.target.value })}
                  className="input min-h-[100px] resize-y"
                  placeholder="Descreva com detalhes quem é esta persona, seus interesses e comportamento de compra..."
                  maxLength={2000}
                />
                <p className="text-[10px] text-gray-400 mt-0.5">Mín. 20 caracteres</p>
              </div>
              <div>
                <LabelComDica label="Categorias de interesse" obrigatorio dica="Liste os nichos de produtos que interessam a esta persona, separados por vírgula. A IA usará isso para filtrar as ofertas mais relevantes." />
                <input
                  type="text"
                  value={form.categorias_interesse}
                  onChange={(e) => setForm({ ...form, categorias_interesse: e.target.value })}
                  className="input"
                  placeholder="Tecnologia, Games, Eletrônicos (separadas por vírgula)"
                />
              </div>
              <div>
                <LabelComDica label="Tom de voz" obrigatorio dica="Defina o estilo de comunicação: formal, descontraído, urgente, humorístico, etc. A IA seguirá esse tom ao criar as mensagens para os grupos." />
                <textarea
                  value={form.tom_de_voz}
                  onChange={(e) => setForm({ ...form, tom_de_voz: e.target.value })}
                  className="input min-h-[70px] resize-y"
                  placeholder="Descreva como a IA deve escrever as mensagens para esta persona..."
                  maxLength={500}
                />
                <p className="text-[10px] text-gray-400 mt-0.5">Mín. 10 caracteres</p>
              </div>

              {/* Pontuação mínima — destaque visual */}
              <div className="rounded-lg border border-brand-200 bg-brand-50/40 p-4">
                <LabelComDica label="Pontuação mínima" dica="Nota de corte (0–10) usada pela IA para filtrar ofertas. Somente ofertas com score acima deste valor serão enviadas para os grupos desta persona." />
                <div className="flex items-center gap-4 mt-2">
                  <input
                    type="range"
                    min={0}
                    max={10}
                    step={0.5}
                    value={form.pontuacao_minima}
                    onChange={(e) => setForm({ ...form, pontuacao_minima: parseFloat(e.target.value) })}
                    className="flex-1 h-2 rounded-lg appearance-none cursor-pointer accent-brand-600"
                  />
                  <span className="text-xl font-bold text-brand-700 tabular-nums w-12 text-center">
                    {form.pontuacao_minima.toFixed(1)}
                  </span>
                </div>
                <div className="flex justify-between text-[10px] text-gray-500 mt-1">
                  <span>0 — qualquer oferta</span>
                  <span>10 — só excelentes</span>
                </div>
              </div>
            </div>
            <div className="flex justify-end gap-3 p-5 border-t border-gray-200">
              <button onClick={() => setModalAberto(false)} className="btn-secundario text-sm">
                Cancelar
              </button>
              <button onClick={salvar} disabled={salvando} className="btn-primario text-sm disabled:opacity-50">
                {salvando ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
                {editando ? 'Salvar alterações' : 'Criar persona'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
