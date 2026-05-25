import { useEffect, useState } from 'react'
import { Smartphone, RefreshCw, CheckCircle, XCircle, Clock, Shield } from 'lucide-react'
import toast from 'react-hot-toast'
import { adminServico } from '../../servicos/admin'
import type { AdminSessaoWhatsApp } from '../../tipos'

const NIVEIS_WARMING = [
  { dias: 4, label: 'Semana 1 — Iniciante (20 msg/dia)' },
  { dias: 10, label: 'Semana 2 — Aquecendo (50 msg/dia)' },
  { dias: 17, label: 'Semana 3 — Normal (100 msg/dia)' },
  { dias: 24, label: 'Semana 4 — Estabelecido (200 msg/dia)' },
  { dias: 35, label: 'Mês 2+ — Aquecido (500 msg/dia)' },
]

function BadgeStatus({ status }: { status: string }) {
  if (status === 'conectado') {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-green-100 text-green-800">
        <CheckCircle className="w-3 h-3" />
        Conectado
      </span>
    )
  }
  if (status === 'desconectado') {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-red-100 text-red-800">
        <XCircle className="w-3 h-3" />
        Desconectado
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-yellow-100 text-yellow-800">
      <Clock className="w-3 h-3" />
      Pendente
    </span>
  )
}

function BadgeNivel({ label }: { label: string }) {
  const cor = label.startsWith('Mês')
    ? 'bg-purple-100 text-purple-800'
    : label.startsWith('Semana 4')
      ? 'bg-blue-100 text-blue-800'
      : label.startsWith('Semana 3')
        ? 'bg-teal-100 text-teal-800'
        : label.startsWith('Semana 2')
          ? 'bg-orange-100 text-orange-800'
          : 'bg-gray-100 text-gray-700'
  return (
    <span className={`inline-block px-2 py-0.5 rounded-full text-xs font-medium ${cor}`}>
      {label}
    </span>
  )
}

export default function PaginaAdminSessoesWhatsApp() {
  const [sessoes, setSessoes] = useState<AdminSessaoWhatsApp[]>([])
  const [carregando, setCarregando] = useState(true)
  const [salvando, setSalvando] = useState<string | null>(null)
  const [overrides, setOverrides] = useState<Record<string, string>>({})

  useEffect(() => {
    carregar()
  }, [])

  async function carregar() {
    setCarregando(true)
    try {
      const resp = await adminServico.listarSessoesWhatsApp()
      if (resp.dados) {
        setSessoes(resp.dados)
        const init: Record<string, string> = {}
        for (const s of resp.dados) {
          init[s.id] = s.warming_override_dias !== null ? String(s.warming_override_dias) : ''
        }
        setOverrides(init)
      }
    } catch {
      toast.error('Erro ao carregar sessões')
    } finally {
      setCarregando(false)
    }
  }

  async function salvarOverride(id: string) {
    const val = overrides[id]
    const override = val === '' ? null : Number(val)
    if (override !== null && (isNaN(override) || override < 0)) {
      toast.error('Valor inválido para nível de warming')
      return
    }
    setSalvando(id)
    try {
      const resp = await adminServico.atualizarWarming(id, override)
      if (resp.dados) {
        setSessoes((prev) => prev.map((s) => (s.id === id ? resp.dados! : s)))
        toast.success('Nível de warming atualizado')
      }
    } catch {
      toast.error('Erro ao salvar override')
    } finally {
      setSalvando(null)
    }
  }

  function handleOverrideChange(id: string, value: string) {
    setOverrides((prev) => ({ ...prev, [id]: value }))
  }

  function handleNivelSelect(id: string, dias: string) {
    setOverrides((prev) => ({ ...prev, [id]: dias }))
  }

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="bg-white border-b border-gray-200 px-6 py-4 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3">
          <Smartphone className="w-5 h-5 text-brand-600" />
          <div>
            <h1 className="text-base font-semibold text-gray-900">Sessões WhatsApp</h1>
            <p className="text-xs text-gray-500 mt-0.5">
              Todas as instâncias WhatsApp e seus níveis de warming
            </p>
          </div>
        </div>
        <button
          onClick={carregar}
          disabled={carregando}
          className="flex items-center gap-2 px-3 py-1.5 text-sm text-gray-600 hover:text-gray-900 border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors disabled:opacity-50"
        >
          <RefreshCw className={`w-4 h-4 ${carregando ? 'animate-spin' : ''}`} />
          Atualizar
        </button>
      </div>

      {/* Conteúdo */}
      <div className="flex-1 overflow-auto p-6">
        {carregando ? (
          <div className="flex items-center justify-center h-32">
            <RefreshCw className="w-6 h-6 text-brand-500 animate-spin" />
          </div>
        ) : sessoes.length === 0 ? (
          <div className="text-center text-gray-400 py-16">
            <Smartphone className="w-10 h-10 mx-auto mb-2 opacity-40" />
            <p className="text-sm">Nenhuma sessão encontrada</p>
          </div>
        ) : (
          <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-gray-50 border-b border-gray-200 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Número</th>
                  <th className="px-4 py-3">Usuário</th>
                  <th className="px-4 py-3 text-center">Monitorados</th>
                  <th className="px-4 py-3 text-center">Envio</th>
                  <th className="px-4 py-3 text-center">Dias Ativo</th>
                  <th className="px-4 py-3">Nível Warming</th>
                  <th className="px-4 py-3">Override Nível</th>
                  <th className="px-4 py-3"></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {sessoes.map((s) => (
                  <tr key={s.id} className="hover:bg-gray-50 transition-colors">
                    <td className="px-4 py-3">
                      <div className="flex flex-col gap-1">
                        <BadgeStatus status={s.status} />
                        {s.is_master && (
                          <span className="inline-flex items-center gap-0.5 text-xs text-brand-600 font-medium">
                            <Shield className="w-3 h-3" />
                            Master
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3 font-mono text-gray-700 text-xs">
                      {s.numero_whatsapp ?? <span className="text-gray-400">—</span>}
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-medium text-gray-900 truncate max-w-[160px]">{s.usuario_nome}</p>
                      <p className="text-xs text-gray-400 truncate max-w-[160px]">{s.usuario_email}</p>
                    </td>
                    <td className="px-4 py-3 text-center font-medium text-gray-700">
                      {s.grupos_monitorados}
                    </td>
                    <td className="px-4 py-3 text-center font-medium text-gray-700">
                      {s.grupos_envio}
                    </td>
                    <td className="px-4 py-3 text-center text-gray-600">
                      {s.dias_ativo}d
                      {s.warming_override_dias !== null && (
                        <span className="block text-[10px] text-amber-500 font-medium">
                          override: {s.warming_override_dias}d
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <BadgeNivel label={s.label_nivel} />
                      <p className="text-xs text-gray-400 mt-0.5">{s.limite_diario} msg/dia</p>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-col gap-1.5">
                        <select
                          className="text-xs border border-gray-300 rounded px-1.5 py-1 bg-white focus:outline-none focus:ring-1 focus:ring-brand-500"
                          value={overrides[s.id] ?? ''}
                          onChange={(e) => handleNivelSelect(s.id, e.target.value)}
                        >
                          <option value="">— Automático —</option>
                          {NIVEIS_WARMING.map((n) => (
                            <option key={n.dias} value={n.dias}>
                              {n.label}
                            </option>
                          ))}
                        </select>
                        <input
                          type="number"
                          min={0}
                          placeholder="Dias customizados"
                          value={overrides[s.id] ?? ''}
                          onChange={(e) => handleOverrideChange(s.id, e.target.value)}
                          className="text-xs border border-gray-300 rounded px-1.5 py-1 w-full focus:outline-none focus:ring-1 focus:ring-brand-500"
                        />
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <button
                        onClick={() => salvarOverride(s.id)}
                        disabled={salvando === s.id}
                        className="px-3 py-1.5 text-xs font-medium text-white bg-brand-600 hover:bg-brand-700 rounded-lg disabled:opacity-50 transition-colors whitespace-nowrap"
                      >
                        {salvando === s.id ? 'Salvando...' : 'Salvar'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
