/**
 * Página de Grupos WhatsApp — Visão unificada de todos os grupos do usuário.
 * Permite importar grupos do WhatsApp conectado e vincular a uma persona.
 * Segundo passo do fluxo: WhatsApp → Grupos → Personas
 */
import { useEffect, useState, useCallback, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  MessageSquare,
  Plus,
  Loader2,
  AlertCircle,
  Trash2,
  Users,
  X,
  Bot,
  Download,
  Smartphone,
  ArrowRight,
  Check,
  Search,
  UserPlus,
  Link2,
  Pencil,
  Image,
  Upload,
  RefreshCw,
} from 'lucide-react'
import { personasServico } from '../servicos/personas'
import { whatsappServico } from '../servicos/whatsapp'
import type {
  PersonaResposta,
  GrupoCriar,
  GrupoUnificado,
  GrupoWhatsappLive,
  CriarGrupoWhatsappResposta,
} from '../tipos'
import toast from 'react-hot-toast'

export default function PaginaGrupos() {
  const navigate = useNavigate()

  // Grupos unificados (de todas as personas)
  const [grupos, setGrupos] = useState<GrupoUnificado[]>([])
  const [personas, setPersonas] = useState<PersonaResposta[]>([])
  const [carregando, setCarregando] = useState(true)
  const [erro, setErro] = useState<string | null>(null)

  // Modal: vincular manualmente
  const [modalAberto, setModalAberto] = useState(false)
  const [formNome, setFormNome] = useState('')
  const [formIdGrupo, setFormIdGrupo] = useState('')
  const [formMembros, setFormMembros] = useState('')
  const [formPersonaId, setFormPersonaId] = useState('')
  const [salvando, setSalvando] = useState(false)

  // Modal: importar do WhatsApp
  const [modalImportarAberto, setModalImportarAberto] = useState(false)
  const [gruposLive, setGruposLive] = useState<GrupoWhatsappLive[]>([])
  const [carregandoLive, setCarregandoLive] = useState(false)
  const [selecionadosImportar, setSelecionadosImportar] = useState<Set<string>>(new Set())
  const [personaImportar, setPersonaImportar] = useState('')
  const [importando, setImportando] = useState(false)
  const [filtroGrupos, setFiltroGrupos] = useState('')

  // WhatsApp conectado?
  const [waConectado, setWaConectado] = useState<boolean | null>(null)

  // Modal: criar grupo no WhatsApp
  const [modalCriarAberto, setModalCriarAberto] = useState(false)
  const [criarNomeGrupo, setCriarNomeGrupo] = useState('')
  const [criarDescricao, setCriarDescricao] = useState('')
  const [criarFotoUrl, setCriarFotoUrl] = useState('')
  const [criarFotoBase64, setCriarFotoBase64] = useState('')
  const [criarFotoPreview, setCriarFotoPreview] = useState('')
  const [criarParticipantes, setCriarParticipantes] = useState('')
  const [criarPersonaId, setCriarPersonaId] = useState('')
  const [criarVincular, setCriarVincular] = useState(true)
  const [criandoGrupo, setCriandoGrupo] = useState(false)
  const [grupoCriado, setGrupoCriado] = useState<CriarGrupoWhatsappResposta | null>(null)
  const criarFotoRef = useRef<HTMLInputElement>(null)

  // Grupos criados mas não vinculados (pendentes de associação)
  interface GrupoPendente {
    id?: string  // UUID do banco (presente quando carregado do backend)
    id_grupo_whatsapp: string
    nome: string
    membros: number
  }
  const [gruposPendentes, setGruposPendentes] = useState<GrupoPendente[]>([])

  // Modal: editar grupo WhatsApp
  const [modalEditarAberto, setModalEditarAberto] = useState(false)
  const [editarGroupJid, setEditarGroupJid] = useState('')
  const [editarNome, setEditarNome] = useState('')
  const [editarDescricao, setEditarDescricao] = useState('')
  const [editarFotoUrl, setEditarFotoUrl] = useState('')
  const [editarFotoBase64, setEditarFotoBase64] = useState('')
  const [editarFotoPreview, setEditarFotoPreview] = useState('')
  const [editarFotoAtual, setEditarFotoAtual] = useState('')
  const [carregandoInfoGrupo, setCarregandoInfoGrupo] = useState(false)
  const [salvandoEdicao, setSalvandoEdicao] = useState(false)
  const editarFotoRef = useRef<HTMLInputElement>(null)

  // Modal: alterar persona de um grupo
  const [modalTrocarPersona, setModalTrocarPersona] = useState<GrupoUnificado | null>(null)
  const [novaPersonaId, setNovaPersonaId] = useState('')
  const [trocandoPersona, setTrocandoPersona] = useState(false)

  const carregarDados = useCallback(async () => {
    setCarregando(true)
    try {
      // Carregar em paralelo (inclui grupos pendentes do backend)
      const [gruposResp, personasResp, statusResp, pendentesResp] = await Promise.all([
        whatsappServico.listarMeusGrupos(),
        personasServico.listar(1, 100),
        whatsappServico.obterStatus(),
        whatsappServico.listarGruposPendentes(),
      ])

      // Grupos vinculados
      if (gruposResp.dados) {
        setGrupos(gruposResp.dados)
        const idsVinculados = new Set(gruposResp.dados.map((g) => g.id_grupo_whatsapp))

        // Carregar pendentes do backend, filtrando os que já foram vinculados
        if (pendentesResp.dados) {
          const pendentesDB: GrupoPendente[] = pendentesResp.dados
            .filter((p) => !idsVinculados.has(p.id_grupo_whatsapp))
            .map((p) => ({
              id: p.id,
              id_grupo_whatsapp: p.id_grupo_whatsapp,
              nome: p.nome,
              membros: p.membros_estimados ?? 1,
            }))
          setGruposPendentes(pendentesDB)

          // Remover do backend os que já foram vinculados
          for (const p of pendentesResp.dados) {
            if (idsVinculados.has(p.id_grupo_whatsapp)) {
              whatsappServico.removerGrupoPendente(p.id).catch(() => {})
            }
          }
        }
      } else {
        // Se não carregou grupos vinculados, carregar pendentes normalmente
        if (pendentesResp.dados) {
          setGruposPendentes(
            pendentesResp.dados.map((p) => ({
              id: p.id,
              id_grupo_whatsapp: p.id_grupo_whatsapp,
              nome: p.nome,
              membros: p.membros_estimados ?? 1,
            }))
          )
        }
      }

      // Personas
      const pData = (personasResp as unknown as { dados?: { itens: PersonaResposta[] } }).dados ?? personasResp
      if ('itens' in pData) {
        setPersonas((pData as { itens: PersonaResposta[] }).itens)
      }

      // Status WhatsApp
      setWaConectado(statusResp.dados?.status === 'conectado')
    } catch (e: unknown) {
      setErro(e instanceof Error ? e.message : 'Erro ao carregar dados')
    } finally {
      setCarregando(false)
    }
  }, [])

  useEffect(() => {
    carregarDados()
  }, [carregarDados])

  // ── Vincular manualmente ──────────────────────────────────────────────

  async function adicionarGrupo() {
    if (!formNome.trim() || !formIdGrupo.trim() || !formPersonaId) {
      toast.error('Preencha todos os campos obrigatórios')
      return
    }

    setSalvando(true)
    try {
      const dados: GrupoCriar = {
        id_grupo_whatsapp: formIdGrupo.trim(),
        nome: formNome.trim(),
        membros_estimados: formMembros ? parseInt(formMembros, 10) : undefined,
      }
      await personasServico.adicionarGrupo(formPersonaId, dados)
      toast.success('Grupo vinculado com sucesso!')
      fecharModal()
      carregarDados()
    } catch (e: unknown) {
      const axiosErr = e as { response?: { status?: number; data?: { detail?: string } } }
      if (axiosErr.response?.status === 402) {
        toast.error(axiosErr.response.data?.detail ?? 'Limite de grupos atingido')
      } else {
        toast.error('Erro ao adicionar grupo')
      }
    } finally {
      setSalvando(false)
    }
  }

  function fecharModal() {
    setModalAberto(false)
    setFormNome('')
    setFormIdGrupo('')
    setFormMembros('')
    setFormPersonaId('')
  }

  // ── Importar do WhatsApp ──────────────────────────────────────────────

  async function abrirModalImportar() {
    setModalImportarAberto(true)
    setCarregandoLive(true)
    setSelecionadosImportar(new Set())
    setPersonaImportar('')
    setFiltroGrupos('')
    try {
      const resp = await whatsappServico.listarGruposInstancia()
      if (resp.dados) {
        // Filtrar grupos já importados
        const idsExistentes = new Set(grupos.map((g) => g.id_grupo_whatsapp))
        setGruposLive(resp.dados.filter((g) => !idsExistentes.has(g.id_grupo_whatsapp)))
      }
    } catch {
      toast.error('Erro ao buscar grupos do WhatsApp')
    } finally {
      setCarregandoLive(false)
    }
  }

  function toggleSelecionado(id: string) {
    setSelecionadosImportar((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  async function importarGrupos() {
    if (selecionadosImportar.size === 0 || !personaImportar) {
      toast.error('Selecione pelo menos um grupo e uma persona')
      return
    }

    setImportando(true)
    let sucesso = 0
    let falha = 0

    for (const id of selecionadosImportar) {
      const grupo = gruposLive.find((g) => g.id_grupo_whatsapp === id)
      if (!grupo) continue
      try {
        const dados: GrupoCriar = {
          id_grupo_whatsapp: grupo.id_grupo_whatsapp,
          nome: grupo.nome,
          membros_estimados: grupo.membros ?? undefined,
        }
        await personasServico.adicionarGrupo(personaImportar, dados)
        sucesso++
      } catch {
        falha++
      }
    }

    if (sucesso > 0) toast.success(`${sucesso} grupo(s) importado(s)!`)
    if (falha > 0) toast.error(`${falha} grupo(s) falharam (limite atingido?)`)

    setImportando(false)
    setModalImportarAberto(false)
    carregarDados()
  }

  // ── Remover grupo ─────────────────────────────────────────────────────

  async function removerGrupo(grupo: GrupoUnificado) {
    if (!confirm(`Desvincular grupo "${grupo.nome}"?`)) return
    try {
      await personasServico.removerGrupo(grupo.persona_id, grupo.id)
      toast.success('Grupo desvinculado')
      carregarDados()
    } catch {
      toast.error('Erro ao desvincular grupo')
    }
  }

  // ── Vincular grupo pendente a persona ──────────────────────────────────

  const [modalVincularPendente, setModalVincularPendente] = useState<GrupoPendente | null>(null)
  const [vincularPersonaId, setVincularPersonaId] = useState('')
  const [vinculandoPendente, setVinculandoPendente] = useState(false)

  async function vincularGrupoPendente() {
    if (!modalVincularPendente || !vincularPersonaId) return
    setVinculandoPendente(true)
    try {
      const dados: GrupoCriar = {
        id_grupo_whatsapp: modalVincularPendente.id_grupo_whatsapp,
        nome: modalVincularPendente.nome,
        membros_estimados: modalVincularPendente.membros,
      }
      await personasServico.adicionarGrupo(vincularPersonaId, dados)
      toast.success('Grupo vinculado com sucesso!')
      // Remover do backend (grupos pendentes)
      const idRemover = modalVincularPendente.id || modalVincularPendente.id_grupo_whatsapp
      whatsappServico.removerGrupoPendente(idRemover).catch(() => {})
      // Remover da lista local
      setGruposPendentes((prev) => prev.filter((g) => g.id_grupo_whatsapp !== modalVincularPendente.id_grupo_whatsapp))
      setModalVincularPendente(null)
      setVincularPersonaId('')
      carregarDados()
    } catch (err: unknown) {
      const axErr = err as { response?: { status?: number; data?: { detail?: string } } }
      if (axErr.response?.status === 402) {
        toast.error(axErr.response.data?.detail ?? 'Limite de grupos da persona atingido')
      } else {
        toast.error('Erro ao vincular grupo')
      }
    } finally {
      setVinculandoPendente(false)
    }
  }

  // ── Helpers: leitura de arquivo como base64 ───────────────────────────

  function lerArquivoBase64(file: File): Promise<string> {
    return new Promise((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(reader.result as string)
      reader.onerror = reject
      reader.readAsDataURL(file)
    })
  }

  function handleFileChange(
    file: File | undefined,
    setBase64: (v: string) => void,
    setPreview: (v: string) => void,
  ) {
    if (!file) return
    if (!file.type.startsWith('image/')) {
      toast.error('Selecione um arquivo de imagem (JPG, PNG, etc.)')
      return
    }
    if (file.size > 5 * 1024 * 1024) {
      toast.error('Imagem muito grande (máx. 5 MB)')
      return
    }
    lerArquivoBase64(file).then((base64) => {
      setBase64(base64)
      setPreview(base64)
    })
  }

  // ── Trocar persona de um grupo ────────────────────────────────────────

  async function trocarPersona() {
    if (!modalTrocarPersona || !novaPersonaId) return
    if (novaPersonaId === modalTrocarPersona.persona_id) {
      toast('Essa já é a persona atual.', { icon: 'ℹ️' })
      return
    }

    setTrocandoPersona(true)
    try {
      // 1) Desvincular da persona atual
      await personasServico.removerGrupo(modalTrocarPersona.persona_id, modalTrocarPersona.id)
      // 2) Vincular à nova persona
      const dados: GrupoCriar = {
        id_grupo_whatsapp: modalTrocarPersona.id_grupo_whatsapp,
        nome: modalTrocarPersona.nome,
        membros_estimados: modalTrocarPersona.membros_estimados ?? undefined,
      }
      await personasServico.adicionarGrupo(novaPersonaId, dados)
      toast.success('Persona alterada com sucesso!')
      setModalTrocarPersona(null)
      setNovaPersonaId('')
      carregarDados()
    } catch (err: unknown) {
      const axErr = err as { response?: { status?: number; data?: { detail?: string } } }
      if (axErr.response?.status === 402) {
        toast.error(axErr.response.data?.detail ?? 'Limite de grupos da nova persona atingido')
      } else {
        toast.error('Erro ao trocar persona do grupo')
      }
    } finally {
      setTrocandoPersona(false)
    }
  }

  // ── Criar grupo no WhatsApp ───────────────────────────────────────────

  function fecharModalCriar() {
    setModalCriarAberto(false)
    setCriarNomeGrupo('')
    setCriarDescricao('')
    setCriarFotoUrl('')
    setCriarFotoBase64('')
    setCriarFotoPreview('')
    setCriarParticipantes('')
    setCriarPersonaId('')
    setCriarVincular(true)
    setGrupoCriado(null)
    if (criarFotoRef.current) criarFotoRef.current.value = ''
  }

  async function criarGrupoWhatsApp() {
    if (!criarNomeGrupo.trim()) {
      toast.error('Informe o nome do grupo')
      return
    }

    // Extrair números de telefone (remover espaços, traços, parênteses e filtrar vazios)
    const participantes = criarParticipantes
      .split(/[,;\n]+/)
      .map((n) => n.replace(/[\s\-\(\)\.+]/g, '').trim())
      .filter((n) => n.length >= 8)

    setCriandoGrupo(true)
    setGrupoCriado(null)

    try {
      const resp = await whatsappServico.criarGrupo({
        subject: criarNomeGrupo.trim(),
        participants: participantes,
        description: criarDescricao.trim() || undefined,
        image_url: criarFotoUrl.trim() || undefined,
        image_base64: criarFotoBase64 || undefined,
      })

      if (resp.dados) {
        setGrupoCriado(resp.dados)
        toast.success(`Grupo "${resp.dados.nome}" criado com sucesso!`)

        // Vincular automaticamente à persona selecionada
        let vinculou = false
        if (criarVincular && criarPersonaId && resp.dados.id_grupo_whatsapp) {
          try {
            const dadosGrupo: GrupoCriar = {
              id_grupo_whatsapp: resp.dados.id_grupo_whatsapp,
              nome: resp.dados.nome,
              membros_estimados: resp.dados.membros ?? undefined,
            }
            await personasServico.adicionarGrupo(criarPersonaId, dadosGrupo)
            toast.success('Grupo vinculado à persona automaticamente!')
            vinculou = true
          } catch (err: unknown) {
            const axErr = err as { response?: { status?: number; data?: { detail?: string } } }
            if (axErr.response?.status === 402) {
              toast('Grupo criado! Limite de grupos da persona atingido — vincule manualmente depois.', {
                icon: '⚠️',
                duration: 6000,
              })
            } else {
              toast('Grupo criado, mas não foi possível vincular à persona.', {
                icon: '⚠️',
                duration: 5000,
              })
            }
          }
        }

        // Sinalizar no estado do grupo criado se não vinculou
        if ((criarVincular && criarPersonaId && !vinculou) || !criarVincular || !criarPersonaId) {
          if (!vinculou) {
            setGrupoCriado({ ...resp.dados, _naoVinculado: true } as CriarGrupoWhatsappResposta & { _naoVinculado?: boolean })
          }
          // Persistir no backend como grupo pendente
          if (!vinculou && resp.dados.id_grupo_whatsapp) {
            try {
              await whatsappServico.salvarGrupoPendente({
                id_grupo_whatsapp: resp.dados.id_grupo_whatsapp,
                nome: resp.dados.nome,
                membros_estimados: resp.dados.membros ?? null,
              })
            } catch {
              // Falha silenciosa — o carregarDados vai buscar do backend
            }
          }
        }

        carregarDados()
      }
    } catch (e: unknown) {
      const axiosErr = e as { response?: { data?: { detail?: string } } }
      toast.error(axiosErr.response?.data?.detail ?? 'Erro ao criar grupo no WhatsApp')
    } finally {
      setCriandoGrupo(false)
    }
  }

  // ── Editar grupo no WhatsApp ────────────────────────────────────────

  async function abrirModalEditar(groupJid: string) {
    setModalEditarAberto(true)
    setEditarGroupJid(groupJid)
    setEditarNome('')
    setEditarDescricao('')
    setEditarFotoUrl('')
    setEditarFotoBase64('')
    setEditarFotoPreview('')
    setEditarFotoAtual('')
    setCarregandoInfoGrupo(true)
    if (editarFotoRef.current) editarFotoRef.current.value = ''

    try {
      const resp = await whatsappServico.obterInfoGrupo(groupJid)
      if (resp.dados) {
        setEditarNome(resp.dados.nome ?? '')
        setEditarDescricao(resp.dados.descricao ?? '')
        setEditarFotoUrl('')
        setEditarFotoAtual(resp.dados.foto_url ?? '')
      }
    } catch {
      toast.error('Erro ao carregar informações do grupo')
    } finally {
      setCarregandoInfoGrupo(false)
    }
  }

  function fecharModalEditar() {
    setModalEditarAberto(false)
    setEditarGroupJid('')
    setEditarNome('')
    setEditarDescricao('')
    setEditarFotoUrl('')
    setEditarFotoBase64('')
    setEditarFotoPreview('')
    setEditarFotoAtual('')
    if (editarFotoRef.current) editarFotoRef.current.value = ''
  }

  async function salvarEdicaoGrupo() {
    if (!editarGroupJid) return

    setSalvandoEdicao(true)
    try {
      const resp = await whatsappServico.editarGrupo({
        group_jid: editarGroupJid,
        subject: editarNome.trim() || undefined,
        description: editarDescricao,
        image_url: editarFotoUrl.trim() || undefined,
        image_base64: editarFotoBase64 || undefined,
      })

      if (resp.dados) {
        const { erros } = resp.dados
        if (erros && erros.length > 0) {
          toast(`Atualizado parcialmente. Falha em: ${erros.join(', ')}`, { icon: '⚠️' })
        } else {
          toast.success('Grupo atualizado com sucesso!')
        }
      }

      fecharModalEditar()
      carregarDados()
    } catch {
      toast.error('Erro ao atualizar grupo')
    } finally {
      setSalvandoEdicao(false)
    }
  }

  // ── Render ────────────────────────────────────────────────────────────

  if (carregando) {
    return (
      <div className="flex items-center justify-center h-full min-h-[400px]">
        <Loader2 className="w-8 h-8 animate-spin text-brand-600" />
      </div>
    )
  }

  if (erro && grupos.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center h-full min-h-[400px] gap-3">
        <AlertCircle className="w-10 h-10 text-red-400" />
        <p className="text-sm text-red-600">{erro}</p>
      </div>
    )
  }

  const gruposAtivos = grupos.filter((g) => g.ativo)

  return (
    <div>
      <div className="bg-white border-b border-gray-200 px-6 py-4 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3">
          <MessageSquare className="w-5 h-5 text-brand-600" />
          <div>
            <h1 className="text-lg font-bold text-gray-900">Grupos WhatsApp</h1>
            <p className="text-sm text-gray-500">
              Todos os seus grupos vinculados &mdash; {gruposAtivos.length} ativo(s)
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {waConectado && (
            <>
              <button onClick={() => setModalCriarAberto(true)} className="btn-primario text-sm bg-green-600 hover:bg-green-700">
                <UserPlus className="w-4 h-4 mr-1.5" />
                Criar Grupo
              </button>
              <button onClick={abrirModalImportar} className="btn-primario text-sm">
                <Download className="w-4 h-4 mr-1.5" />
                Importar do WhatsApp
              </button>
            </>
          )}
          <button onClick={() => setModalAberto(true)} className="btn-secundario text-sm">
            <Plus className="w-4 h-4 mr-1.5" />
            Vincular manualmente
          </button>
        </div>
      </div>
      <div className="p-8">

      {/* Aviso: WhatsApp não conectado */}
      {waConectado === false && (
        <div className="mb-6 bg-amber-50 border border-amber-200 rounded-lg p-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Smartphone className="w-5 h-5 text-amber-600" />
            <div>
              <p className="text-sm font-medium text-amber-800">WhatsApp não conectado</p>
              <p className="text-xs text-amber-600">
                Conecte seu WhatsApp para importar grupos automaticamente
              </p>
            </div>
          </div>
          <button
            onClick={() => navigate('/whatsapp')}
            className="text-xs font-medium text-amber-700 hover:text-amber-800 flex items-center gap-1"
          >
            Conectar agora <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Aviso: sem personas */}
      {personas.length === 0 && (
        <div className="mb-6 bg-blue-50 border border-blue-200 rounded-lg p-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Bot className="w-5 h-5 text-blue-600" />
            <div>
              <p className="text-sm font-medium text-blue-800">Nenhuma persona criada</p>
              <p className="text-xs text-blue-600">
                Crie pelo menos uma persona para poder vincular grupos
              </p>
            </div>
          </div>
          <button
            onClick={() => navigate('/personas')}
            className="text-xs font-medium text-blue-700 hover:text-blue-800 flex items-center gap-1"
          >
            Criar persona <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Tabela de grupos */}
      {grupos.length === 0 && gruposPendentes.length === 0 ? (
        <div className="card">
          <div className="card-body flex flex-col items-center justify-center py-16 text-center">
            <div className="w-12 h-12 bg-green-50 rounded-full flex items-center justify-center mb-4">
              <MessageSquare className="w-6 h-6 text-green-600" />
            </div>
            <h3 className="text-sm font-semibold text-gray-900 mb-1">Nenhum grupo vinculado</h3>
            <p className="text-sm text-gray-500 max-w-xs">
              {waConectado
                ? 'Importe grupos do WhatsApp ou vincule manualmente.'
                : 'Conecte seu WhatsApp primeiro para importar grupos automaticamente.'}
            </p>
            {waConectado ? (
              <button onClick={abrirModalImportar} className="btn-primario text-sm mt-4">
                <Download className="w-4 h-4 mr-1.5" />
                Importar do WhatsApp
              </button>
            ) : (
              <button onClick={() => navigate('/whatsapp')} className="btn-primario text-sm mt-4">
                <Smartphone className="w-4 h-4 mr-1.5" />
                Conectar WhatsApp
              </button>
            )}
          </div>
        </div>
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-gray-50 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  <th className="px-5 py-3">Grupo</th>
                  <th className="px-5 py-3">Persona</th>
                  <th className="px-5 py-3">Membros</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3 text-right">Ações</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {grupos.map((grupo) => (
                  <tr key={grupo.id} className={!grupo.ativo ? 'opacity-50' : ''}>
                    <td className="px-5 py-3.5">
                      <div className="flex items-center gap-3">
                        <div className="w-8 h-8 rounded-full bg-green-50 flex items-center justify-center shrink-0">
                          <MessageSquare className="w-4 h-4 text-green-600" />
                        </div>
                        <div>
                          <p className="font-medium text-gray-900">{grupo.nome}</p>
                          <p className="text-[10px] text-gray-400 font-mono">
                            {grupo.id_grupo_whatsapp}
                          </p>
                        </div>
                      </div>
                    </td>
                    <td className="px-5 py-3.5">
                      <span className="inline-flex items-center gap-1 text-xs bg-brand-50 text-brand-700 px-2 py-0.5 rounded-full">
                        <Bot className="w-3 h-3" />
                        {grupo.persona_nome}
                      </span>
                    </td>
                    <td className="px-5 py-3.5">
                      {grupo.membros_estimados != null ? (
                        <span className="flex items-center gap-1 text-xs text-gray-500">
                          <Users className="w-3 h-3" />
                          ~{grupo.membros_estimados}
                        </span>
                      ) : (
                        <span className="text-xs text-gray-300">&mdash;</span>
                      )}
                    </td>
                    <td className="px-5 py-3.5">
                      <span
                        className={`text-[10px] px-2 py-0.5 rounded-full ${
                          grupo.ativo
                            ? 'bg-green-50 text-green-700'
                            : 'bg-gray-100 text-gray-500'
                        }`}
                      >
                        {grupo.ativo ? 'Ativo' : 'Inativo'}
                      </span>
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      {grupo.ativo && (
                        <div className="flex items-center justify-end gap-1">
                          {waConectado && (
                            <button
                              onClick={() => abrirModalEditar(grupo.id_grupo_whatsapp)}
                              className="p-1.5 rounded-md hover:bg-blue-50 text-gray-400 hover:text-blue-600"
                              title="Editar grupo"
                            >
                              <Pencil className="w-3.5 h-3.5" />
                            </button>
                          )}
                          <button
                            onClick={() => {
                              setModalTrocarPersona(grupo)
                              setNovaPersonaId(grupo.persona_id)
                            }}
                            className="p-1.5 rounded-md hover:bg-purple-50 text-gray-400 hover:text-purple-600"
                            title="Alterar persona"
                          >
                            <RefreshCw className="w-3.5 h-3.5" />
                          </button>
                          <button
                            onClick={() => removerGrupo(grupo)}
                            className="p-1.5 rounded-md hover:bg-red-50 text-gray-400 hover:text-red-600"
                            title="Desvincular grupo"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* ── Grupos pendentes (criados mas não vinculados) ─────────────── */}
      {gruposPendentes.length > 0 && (
        <div className="mt-4 card overflow-hidden border-amber-200">
          <div className="bg-amber-50 px-5 py-3 flex items-center gap-2 border-b border-amber-200">
            <AlertCircle className="w-4 h-4 text-amber-600" />
            <span className="text-xs font-medium text-amber-800">
              Grupos no WhatsApp não vinculados a uma persona ({gruposPendentes.length})
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-amber-50/50 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  <th className="px-5 py-3">Grupo</th>
                  <th className="px-5 py-3">Persona</th>
                  <th className="px-5 py-3">Membros</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3 text-right">Ações</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {gruposPendentes.map((gp) => (
                  <tr key={gp.id_grupo_whatsapp} className="bg-amber-50/30">
                    <td className="px-5 py-3.5">
                      <div className="flex items-center gap-3">
                        <div className="w-8 h-8 rounded-full bg-amber-50 flex items-center justify-center shrink-0">
                          <MessageSquare className="w-4 h-4 text-amber-600" />
                        </div>
                        <div>
                          <p className="font-medium text-gray-900">{gp.nome}</p>
                          <p className="text-[10px] text-gray-400 font-mono">{gp.id_grupo_whatsapp}</p>
                        </div>
                      </div>
                    </td>
                    <td className="px-5 py-3.5">
                      <span className="inline-flex items-center gap-1 text-xs bg-amber-50 text-amber-700 px-2 py-0.5 rounded-full">
                        <AlertCircle className="w-3 h-3" />
                        Não vinculado
                      </span>
                    </td>
                    <td className="px-5 py-3.5">
                      <span className="flex items-center gap-1 text-xs text-gray-500">
                        <Users className="w-3 h-3" />
                        ~{gp.membros}
                      </span>
                    </td>
                    <td className="px-5 py-3.5">
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-amber-50 text-amber-700">
                        Pendente
                      </span>
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <div className="flex items-center justify-end gap-1">
                        {waConectado && (
                          <button
                            onClick={() => abrirModalEditar(gp.id_grupo_whatsapp)}
                            className="p-1.5 rounded-md hover:bg-blue-50 text-gray-400 hover:text-blue-600"
                            title="Editar grupo"
                          >
                            <Pencil className="w-3.5 h-3.5" />
                          </button>
                        )}
                        <button
                          onClick={() => {
                            setModalVincularPendente(gp)
                            setVincularPersonaId('')
                          }}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-xs font-medium bg-brand-50 text-brand-700 hover:bg-brand-100"
                          title="Vincular a uma persona"
                        >
                          <Link2 className="w-3 h-3" />
                          Vincular
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* ── Modal: Vincular grupo pendente ────────────────────────────── */}
      {modalVincularPendente && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-sm mx-4">
            <div className="flex items-center justify-between p-5 border-b border-gray-200">
              <h2 className="text-base font-semibold text-gray-900">Vincular Grupo</h2>
              <button
                onClick={() => setModalVincularPendente(null)}
                className="p-1 rounded-md hover:bg-gray-100 text-gray-400"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="p-5 space-y-4">
              <div className="bg-gray-50 rounded-lg p-3">
                <p className="text-sm font-medium text-gray-900">{modalVincularPendente.nome}</p>
                <p className="text-[10px] text-gray-400 font-mono mt-0.5">{modalVincularPendente.id_grupo_whatsapp}</p>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Vincular à persona *</label>
                <select
                  value={vincularPersonaId}
                  onChange={(e) => setVincularPersonaId(e.target.value)}
                  className="input"
                >
                  <option value="">Selecione a persona...</option>
                  {personas
                    .filter((p) => p.ativa)
                    .map((p) => (
                      <option key={p.id} value={p.id}>{p.nome}</option>
                    ))}
                </select>
              </div>
            </div>
            <div className="flex justify-end gap-3 p-5 border-t border-gray-200">
              <button onClick={() => setModalVincularPendente(null)} className="btn-secundario text-sm">
                Cancelar
              </button>
              <button
                onClick={vincularGrupoPendente}
                disabled={vinculandoPendente || !vincularPersonaId}
                className="btn-primario text-sm disabled:opacity-50"
              >
                {vinculandoPendente && <Loader2 className="w-4 h-4 animate-spin mr-1.5" />}
                Vincular
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ── Modal: Trocar persona do grupo ────────────────────────────── */}
      {modalTrocarPersona && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-sm mx-4">
            <div className="flex items-center justify-between p-5 border-b border-gray-200">
              <h2 className="text-base font-semibold text-gray-900">Alterar Persona</h2>
              <button
                onClick={() => setModalTrocarPersona(null)}
                className="p-1 rounded-md hover:bg-gray-100 text-gray-400"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="p-5 space-y-4">
              <div className="bg-gray-50 rounded-lg p-3">
                <p className="text-sm font-medium text-gray-900">{modalTrocarPersona.nome}</p>
                <p className="text-[10px] text-gray-400 font-mono mt-0.5">{modalTrocarPersona.id_grupo_whatsapp}</p>
                <p className="text-xs text-gray-500 mt-1">
                  Persona atual: <strong>{modalTrocarPersona.persona_nome}</strong>
                </p>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Nova persona *</label>
                <select
                  value={novaPersonaId}
                  onChange={(e) => setNovaPersonaId(e.target.value)}
                  className="input"
                >
                  <option value="">Selecione a persona...</option>
                  {personas
                    .filter((p) => p.ativa)
                    .map((p) => (
                      <option key={p.id} value={p.id}>{p.nome}</option>
                    ))}
                </select>
              </div>
            </div>
            <div className="flex justify-end gap-3 p-5 border-t border-gray-200">
              <button onClick={() => setModalTrocarPersona(null)} className="btn-secundario text-sm">
                Cancelar
              </button>
              <button
                onClick={trocarPersona}
                disabled={trocandoPersona || !novaPersonaId || novaPersonaId === modalTrocarPersona.persona_id}
                className="btn-primario text-sm disabled:opacity-50"
              >
                {trocandoPersona && <Loader2 className="w-4 h-4 animate-spin mr-1.5" />}
                Alterar persona
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ── Modal: Vincular manualmente ───────────────────────────────── */}
      {modalAberto && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-md mx-4">
            <div className="flex items-center justify-between p-5 border-b border-gray-200">
              <h2 className="text-lg font-semibold text-gray-900">Vincular Grupo Manualmente</h2>
              <button
                onClick={fecharModal}
                className="p-1 rounded-md hover:bg-gray-100 text-gray-400"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="p-5 space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Persona *</label>
                <select
                  value={formPersonaId}
                  onChange={(e) => setFormPersonaId(e.target.value)}
                  className="input"
                >
                  <option value="">Selecione a persona...</option>
                  {personas
                    .filter((p) => p.ativa)
                    .map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.nome}
                      </option>
                    ))}
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Nome do grupo *</label>
                <input
                  type="text"
                  value={formNome}
                  onChange={(e) => setFormNome(e.target.value)}
                  className="input"
                  placeholder="Ex: Ofertas Tech SP"
                  maxLength={200}
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">ID do grupo WhatsApp *</label>
                <input
                  type="text"
                  value={formIdGrupo}
                  onChange={(e) => setFormIdGrupo(e.target.value)}
                  className="input"
                  placeholder="Ex: 120363012345678901@g.us"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Membros estimados</label>
                <input
                  type="number"
                  value={formMembros}
                  onChange={(e) => setFormMembros(e.target.value)}
                  className="input"
                  placeholder="Opcional"
                  min={0}
                />
              </div>
            </div>
            <div className="flex justify-end gap-3 p-5 border-t border-gray-200">
              <button onClick={fecharModal} className="btn-secundario text-sm">
                Cancelar
              </button>
              <button
                onClick={adicionarGrupo}
                disabled={salvando || !formPersonaId}
                className="btn-primario text-sm disabled:opacity-50"
              >
                {salvando && <Loader2 className="w-4 h-4 animate-spin mr-1.5" />}
                Vincular grupo
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ── Modal: Importar do WhatsApp ───────────────────────────────── */}
      {modalImportarAberto && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-lg mx-4 max-h-[85vh] flex flex-col">
            <div className="flex items-center justify-between p-5 border-b border-gray-200 shrink-0">
              <h2 className="text-lg font-semibold text-gray-900">Importar Grupos do WhatsApp</h2>
              <button
                onClick={() => setModalImportarAberto(false)}
                className="p-1 rounded-md hover:bg-gray-100 text-gray-400"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-5 space-y-4">
              {/* Seletor de persona */}
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Vincular à persona *
                </label>
                <select
                  value={personaImportar}
                  onChange={(e) => setPersonaImportar(e.target.value)}
                  className="input"
                >
                  <option value="">Selecione a persona...</option>
                  {personas
                    .filter((p) => p.ativa)
                    .map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.nome}
                      </option>
                    ))}
                </select>
              </div>

              {/* Filtro de busca */}
              {!carregandoLive && gruposLive.length > 0 && (
                <div className="relative">
                  <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
                  <input
                    type="text"
                    placeholder="Filtrar grupos por nome..."
                    value={filtroGrupos}
                    onChange={(e) => setFiltroGrupos(e.target.value)}
                    className="input pl-9 text-sm"
                  />
                </div>
              )}

              {/* Lista de grupos disponíveis */}
              {carregandoLive ? (
                <div className="flex items-center justify-center py-8">
                  <Loader2 className="w-6 h-6 animate-spin text-green-600" />
                  <span className="ml-2 text-sm text-gray-500">Buscando grupos...</span>
                </div>
              ) : gruposLive.length === 0 ? (
                <div className="text-center py-8">
                  <MessageSquare className="w-8 h-8 text-gray-300 mx-auto mb-2" />
                  <p className="text-sm text-gray-500">
                    Nenhum grupo novo encontrado (todos já foram importados)
                  </p>
                </div>
              ) : (
                <div className="space-y-1">
                  {(() => {
                    const gruposFiltrados = gruposLive.filter((g) =>
                      g.nome.toLowerCase().includes(filtroGrupos.toLowerCase()),
                    )
                    return (
                      <>
                        <div className="flex items-center justify-between mb-2">
                          <p className="text-xs text-gray-500">
                            {filtroGrupos
                              ? `${gruposFiltrados.length} de ${gruposLive.length} grupo(s)`
                              : `${gruposLive.length} grupo(s) disponível(is)`}
                            {' '}&mdash; {selecionadosImportar.size} selecionado(s)
                          </p>
                          <button
                            onClick={() => {
                              const ids = gruposFiltrados.map((g) => g.id_grupo_whatsapp)
                              const todosVisiveis = ids.every((id) => selecionadosImportar.has(id))
                              if (todosVisiveis) {
                                setSelecionadosImportar((prev) => {
                                  const next = new Set(prev)
                                  ids.forEach((id) => next.delete(id))
                                  return next
                                })
                              } else {
                                setSelecionadosImportar((prev) => new Set([...prev, ...ids]))
                              }
                            }}
                            className="text-xs text-brand-600 hover:text-brand-700"
                          >
                            {gruposFiltrados.every((g) => selecionadosImportar.has(g.id_grupo_whatsapp))
                              ? 'Desmarcar visíveis'
                              : 'Selecionar visíveis'}
                          </button>
                        </div>
                        {gruposFiltrados.length === 0 ? (
                          <p className="text-center text-sm text-gray-400 py-4">
                            Nenhum grupo corresponde ao filtro
                          </p>
                        ) : gruposFiltrados.map((grupo) => (
                    <button
                      key={grupo.id_grupo_whatsapp}
                      onClick={() => toggleSelecionado(grupo.id_grupo_whatsapp)}
                      className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-left transition-colors border ${
                        selecionadosImportar.has(grupo.id_grupo_whatsapp)
                          ? 'border-green-300 bg-green-50'
                          : 'border-gray-200 hover:bg-gray-50'
                      }`}
                    >
                      <div
                        className={`w-5 h-5 rounded flex items-center justify-center shrink-0 ${
                          selecionadosImportar.has(grupo.id_grupo_whatsapp)
                            ? 'bg-green-600'
                            : 'border-2 border-gray-300'
                        }`}
                      >
                        {selecionadosImportar.has(grupo.id_grupo_whatsapp) && (
                          <Check className="w-3 h-3 text-white" />
                        )}
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium text-gray-900 truncate">{grupo.nome}</p>
                        <p className="text-[10px] text-gray-400">
                          {grupo.membros != null && `~${grupo.membros} membros · `}
                          {grupo.id_grupo_whatsapp}
                        </p>
                      </div>
                    </button>
                  ))}
                      </>
                    )
                  })()}
                </div>
              )}
            </div>

            <div className="flex justify-end gap-3 p-5 border-t border-gray-200 shrink-0">
              <button
                onClick={() => setModalImportarAberto(false)}
                className="btn-secundario text-sm"
              >
                Cancelar
              </button>
              <button
                onClick={importarGrupos}
                disabled={importando || selecionadosImportar.size === 0 || !personaImportar}
                className="btn-primario text-sm disabled:opacity-50"
              >
                {importando && <Loader2 className="w-4 h-4 animate-spin mr-1.5" />}
                Importar {selecionadosImportar.size > 0 ? `(${selecionadosImportar.size})` : ''}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ── Modal: Criar Grupo no WhatsApp ────────────────────────────── */}
      {modalCriarAberto && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-md mx-4">
            <div className="flex items-center justify-between p-5 border-b border-gray-200">
              <h2 className="text-lg font-semibold text-gray-900">Criar Grupo WhatsApp</h2>
              <button
                onClick={fecharModalCriar}
                className="p-1 rounded-md hover:bg-gray-100 text-gray-400"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {grupoCriado ? (
              /* ── Estado: grupo criado com sucesso ── */
              <div className="p-5 space-y-4">
                <div className="flex flex-col items-center text-center py-4">
                  <div className="w-12 h-12 bg-green-50 rounded-full flex items-center justify-center mb-3">
                    <Check className="w-6 h-6 text-green-600" />
                  </div>
                  <h3 className="text-sm font-semibold text-gray-900 mb-1">Grupo criado!</h3>
                  <p className="text-sm text-gray-500">{grupoCriado.nome}</p>
                  <p className="text-[10px] text-gray-400 font-mono mt-1">
                    {grupoCriado.id_grupo_whatsapp}
                  </p>
                  <p className="text-xs text-gray-500 mt-2">
                    {grupoCriado.membros} membro(s)
                  </p>
                  {/* Aviso quando não conseguiu vincular à persona */}
                  {(grupoCriado as CriarGrupoWhatsappResposta & { _naoVinculado?: boolean })._naoVinculado && (
                    <div className="mt-3 bg-amber-50 border border-amber-200 rounded-lg p-3 text-left">
                      <div className="flex items-start gap-2">
                        <AlertCircle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                        <div>
                          <p className="text-xs font-medium text-amber-800">
                            Grupo não vinculado a uma persona
                          </p>
                          <p className="text-[10px] text-amber-600 mt-0.5">
                            O grupo foi criado no WhatsApp, mas não pôde ser vinculado (limite de grupos atingido).
                            Vincule manualmente ou importe-o depois.
                          </p>
                        </div>
                      </div>
                    </div>
                  )}
                </div>
                <div className="flex justify-center">
                  <button onClick={fecharModalCriar} className="btn-primario text-sm">
                    Fechar
                  </button>
                </div>
              </div>
            ) : (
              /* ── Estado: formulário de criação ── */
              <>
                <div className="p-5 space-y-4">
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Nome do grupo *
                    </label>
                    <input
                      type="text"
                      value={criarNomeGrupo}
                      onChange={(e) => setCriarNomeGrupo(e.target.value)}
                      className="input"
                      placeholder="Ex: Ofertas Tech SP"
                      maxLength={100}
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Participantes (números de telefone)
                    </label>
                    <textarea
                      value={criarParticipantes}
                      onChange={(e) => setCriarParticipantes(e.target.value)}
                      className="input min-h-[80px] resize-y"
                      placeholder={"5511999990000\n5521988880000\n(separados por vírgula ou linha)"}
                      rows={3}
                    />
                    <p className="text-[10px] text-gray-400 mt-1">
                      Formato: código do país + DDD + número (sem espaços, traços ou +).
                      Separe múltiplos por vírgula, ponto-e-vírgula ou nova linha.
                      Deixe vazio para criar o grupo só com você.
                    </p>
                  </div>

                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Descrição do grupo
                    </label>
                    <textarea
                      value={criarDescricao}
                      onChange={(e) => setCriarDescricao(e.target.value)}
                      className="input min-h-[60px] resize-y"
                      placeholder="Descrição opcional do grupo..."
                      rows={2}
                      maxLength={2048}
                    />
                  </div>

                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Foto do grupo
                    </label>
                    {criarFotoPreview && (
                      <div className="mb-2 flex justify-center">
                        <img src={criarFotoPreview} alt="Preview" className="w-16 h-16 rounded-full object-cover border-2 border-gray-200" />
                      </div>
                    )}
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => criarFotoRef.current?.click()}
                        className="btn-secundario text-xs flex items-center gap-1"
                      >
                        <Upload className="w-3.5 h-3.5" />
                        Enviar imagem
                      </button>
                      <input
                        ref={criarFotoRef}
                        type="file"
                        accept="image/*"
                        className="hidden"
                        onChange={(e) => handleFileChange(e.target.files?.[0], setCriarFotoBase64, setCriarFotoPreview)}
                      />
                      <input
                        type="url"
                        value={criarFotoUrl}
                        onChange={(e) => setCriarFotoUrl(e.target.value)}
                        className="input flex-1 text-xs"
                        placeholder="...ou cole uma URL"
                      />
                    </div>
                    <p className="text-[10px] text-gray-400 mt-1">
                      Envie uma imagem (JPG/PNG, máx. 5 MB) ou cole uma URL. Opcional.
                    </p>
                  </div>

                  {/* Opção de vincular a uma persona */}
                  <div className="border border-gray-200 rounded-lg p-3 space-y-2">
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={criarVincular}
                        onChange={(e) => setCriarVincular(e.target.checked)}
                        className="rounded border-gray-300 text-brand-600 focus:ring-brand-500"
                      />
                      <span className="text-sm text-gray-700">
                        Vincular automaticamente a uma persona
                      </span>
                    </label>
                    {criarVincular && (
                      <select
                        value={criarPersonaId}
                        onChange={(e) => setCriarPersonaId(e.target.value)}
                        className="input text-sm"
                      >
                        <option value="">Selecione a persona...</option>
                        {personas
                          .filter((p) => p.ativa)
                          .map((p) => (
                            <option key={p.id} value={p.id}>
                              {p.nome}
                            </option>
                          ))}
                      </select>
                    )}
                  </div>
                </div>
                <div className="flex justify-end gap-3 p-5 border-t border-gray-200">
                  <button onClick={fecharModalCriar} className="btn-secundario text-sm">
                    Cancelar
                  </button>
                  <button
                    onClick={criarGrupoWhatsApp}
                    disabled={criandoGrupo || !criarNomeGrupo.trim()}
                    className="btn-primario text-sm bg-green-600 hover:bg-green-700 disabled:opacity-50"
                  >
                    {criandoGrupo && <Loader2 className="w-4 h-4 animate-spin mr-1.5" />}
                    Criar grupo
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {/* ── Modal: Editar Grupo WhatsApp ──────────────────────────────── */}
      {modalEditarAberto && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-md mx-4">
            <div className="flex items-center justify-between p-5 border-b border-gray-200">
              <h2 className="text-lg font-semibold text-gray-900">Editar Grupo</h2>
              <button
                onClick={fecharModalEditar}
                className="p-1 rounded-md hover:bg-gray-100 text-gray-400"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {carregandoInfoGrupo ? (
              <div className="flex items-center justify-center py-12">
                <Loader2 className="w-6 h-6 animate-spin text-brand-600" />
                <span className="ml-2 text-sm text-gray-500">Carregando informações...</span>
              </div>
            ) : (
              <>
                <div className="p-5 space-y-4">
                  {/* Foto atual */}
                  {editarFotoAtual && (
                    <div className="flex justify-center">
                      <img
                        src={editarFotoAtual}
                        alt="Foto do grupo"
                        className="w-20 h-20 rounded-full object-cover border-2 border-gray-200"
                        onError={(e) => {
                          (e.target as HTMLImageElement).style.display = 'none'
                        }}
                      />
                    </div>
                  )}

                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Nome do grupo
                    </label>
                    <input
                      type="text"
                      value={editarNome}
                      onChange={(e) => setEditarNome(e.target.value)}
                      className="input"
                      placeholder="Nome do grupo"
                      maxLength={100}
                    />
                  </div>

                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Descrição
                    </label>
                    <textarea
                      value={editarDescricao}
                      onChange={(e) => setEditarDescricao(e.target.value)}
                      className="input min-h-[80px] resize-y"
                      placeholder="Descrição do grupo..."
                      rows={3}
                      maxLength={2048}
                    />
                  </div>

                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      <span className="flex items-center gap-1">
                        <Image className="w-3.5 h-3.5" />
                        Nova foto
                      </span>
                    </label>
                    {editarFotoPreview && (
                      <div className="mb-2 flex justify-center">
                        <img src={editarFotoPreview} alt="Preview" className="w-16 h-16 rounded-full object-cover border-2 border-green-300" />
                      </div>
                    )}
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => editarFotoRef.current?.click()}
                        className="btn-secundario text-xs flex items-center gap-1"
                      >
                        <Upload className="w-3.5 h-3.5" />
                        Enviar imagem
                      </button>
                      <input
                        ref={editarFotoRef}
                        type="file"
                        accept="image/*"
                        className="hidden"
                        onChange={(e) => handleFileChange(e.target.files?.[0], setEditarFotoBase64, setEditarFotoPreview)}
                      />
                      <input
                        type="url"
                        value={editarFotoUrl}
                        onChange={(e) => setEditarFotoUrl(e.target.value)}
                        className="input flex-1 text-xs"
                        placeholder="...ou cole uma URL"
                      />
                    </div>
                    <p className="text-[10px] text-gray-400 mt-1">
                      Envie uma imagem ou cole uma URL para trocar. Deixe vazio para manter a atual.
                    </p>
                  </div>

                  <div className="bg-gray-50 rounded-lg p-2.5">
                    <p className="text-[10px] text-gray-400 font-mono">{editarGroupJid}</p>
                  </div>
                </div>

                <div className="flex justify-end gap-3 p-5 border-t border-gray-200">
                  <button onClick={fecharModalEditar} className="btn-secundario text-sm">
                    Cancelar
                  </button>
                  <button
                    onClick={salvarEdicaoGrupo}
                    disabled={salvandoEdicao || !editarNome.trim()}
                    className="btn-primario text-sm disabled:opacity-50"
                  >
                    {salvandoEdicao && <Loader2 className="w-4 h-4 animate-spin mr-1.5" />}
                    Salvar alterações
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}
      </div>
    </div>
  )
}
