/**
 * Admin: Gerenciar instância WhatsApp Master (número global de monitoramento).
 * Usa os mesmos endpoints /whatsapp/* do usuário admin logado.
 * O is_master=true é gerenciado no backend — capturas ficam visíveis a todos.
 */
import { useEffect, useState, useCallback, useRef } from 'react'
import {
  Smartphone,
  Loader2,
  AlertCircle,
  QrCode,
  Zap,
  Shield,
  Radio,
  CheckCircle2,
  WifiOff,
  RefreshCw,
} from 'lucide-react'
import { whatsappServico } from '../../servicos/whatsapp'
import type { WhatsappStatusResposta, WhatsappQRCodeResposta } from '../../tipos'
import toast from 'react-hot-toast'

type Etapa = 'verificando' | 'nao-provisionado' | 'aguardando-qr' | 'conectado' | 'erro'

export default function PaginaAdminWhatsApp() {
  const [etapa, setEtapa] = useState<Etapa>('verificando')
  const [statusWa, setStatusWa] = useState<WhatsappStatusResposta | null>(null)
  const [qrData, setQrData] = useState<WhatsappQRCodeResposta | null>(null)
  const [carregando, setCarregando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const etapaRef = useRef<Etapa>(etapa)
  etapaRef.current = etapa

  const pararPolling = useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current)
      pollRef.current = null
    }
  }, [])

  const carregarQRCode = useCallback(async (): Promise<boolean> => {
    try {
      const resp = await whatsappServico.obterQRCode()
      if (resp.dados?.qr_base64) {
        setQrData(resp.dados)
        return true
      }
      return false
    } catch {
      return false
    }
  }, [])

  const verificarStatus = useCallback(async () => {
    try {
      const resp = await whatsappServico.obterStatus()
      if (resp.erro) {
        setErro(resp.erro)
        setEtapa('erro')
        return
      }
      const dados = resp.dados!
      setStatusWa(dados)
      if (!dados.provisionada) {
        setEtapa('nao-provisionado')
      } else if (dados.status === 'conectado') {
        setEtapa('conectado')
        pararPolling()
      } else {
        setEtapa('aguardando-qr')
      }
    } catch {
      setErro('Erro ao verificar status do WhatsApp master')
      setEtapa('erro')
    }
  }, [pararPolling])

  const iniciarPolling = useCallback(() => {
    pararPolling()
    pollRef.current = setInterval(async () => {
      const etapaAtual = etapaRef.current
      if (etapaAtual === 'conectado' || etapaAtual === 'nao-provisionado') {
        pararPolling()
        return
      }
      await verificarStatus()
      if (etapaRef.current === 'aguardando-qr') {
        await carregarQRCode()
      }
    }, 5000)
  }, [pararPolling, verificarStatus, carregarQRCode])

  useEffect(() => {
    verificarStatus().then(() => {
      if (etapaRef.current === 'aguardando-qr') {
        carregarQRCode()
        iniciarPolling()
      }
    })
    return () => pararPolling()
  }, [verificarStatus, pararPolling, carregarQRCode, iniciarPolling])

  async function handleProvisionar() {
    setCarregando(true)
    setErro(null)
    try {
      const resp = await whatsappServico.provisionar()
      if (resp.erro) {
        toast.error(resp.erro)
        return
      }
      toast.success('Instância master criada! Aguardando container iniciar...')
      setEtapa('aguardando-qr')
      setQrData(null)
      for (const delay of [5000, 5000, 5000]) {
        await new Promise((r) => setTimeout(r, delay))
        await verificarStatus()
        if (etapaRef.current === 'conectado') break
        const ok = await carregarQRCode()
        if (ok) break
      }
      iniciarPolling()
    } catch (e: unknown) {
      const axiosErr = e as { response?: { status?: number } }
      if (axiosErr.response?.status === 409) {
        toast.error('Instância já existe. Atualizando status...')
        await verificarStatus()
        iniciarPolling()
      } else {
        toast.error('Erro ao criar instância WhatsApp master')
      }
    } finally {
      setCarregando(false)
    }
  }

  async function handleRecarregarQR() {
    setCarregando(true)
    const ok = await carregarQRCode()
    if (!ok) toast.error('QR Code ainda não disponível. Tente em alguns segundos.')
    setCarregando(false)
  }

  async function handleDesconectar() {
    if (!confirm('Desconectar o número master? Isso interromperá o monitoramento global.')) return
    setCarregando(true)
    pararPolling()
    try {
      await whatsappServico.desconectar()
      toast.success('WhatsApp master desconectado')
      setStatusWa(null)
      setQrData(null)
      setEtapa('nao-provisionado')
    } catch {
      toast.error('Erro ao desconectar')
    } finally {
      setCarregando(false)
    }
  }

  return (
    <div>
      {/* Header */}
      <div className="bg-white border-b border-gray-200 px-6 py-4 flex items-center gap-3 shrink-0">
        <Shield className="w-5 h-5 text-brand-600" />
        <div>
          <h1 className="text-lg font-bold text-gray-900">WhatsApp Master</h1>
          <p className="text-sm text-gray-500">
            Número global de monitoramento — capturas visíveis para todos os usuários
          </p>
        </div>
      </div>

      <div className="p-8">
        {/* Info banner */}
        <div className="flex items-start gap-3 bg-blue-50 border border-blue-200 rounded-lg p-4 mb-6">
          <Radio className="w-5 h-5 text-blue-600 shrink-0 mt-0.5" />
          <div>
            <p className="text-sm font-semibold text-blue-800 mb-0.5">Instância de Monitoramento Global</p>
            <p className="text-xs text-blue-700">
              Este número é o master de monitoramento da plataforma. Grupos adicionados aqui têm
              visibilidade <strong>global</strong> — todas as capturas ficam disponíveis para todos
              os usuários com acesso ao monitoramento (nível ≥ 1).
            </p>
          </div>
        </div>

        <div className="max-w-2xl">
          {/* Verificando */}
          {etapa === 'verificando' && (
            <div className="card">
              <div className="card-body flex items-center justify-center py-16">
                <Loader2 className="w-8 h-8 animate-spin text-green-600" />
                <span className="ml-3 text-sm text-gray-500">Verificando conexão master...</span>
              </div>
            </div>
          )}

          {/* Erro */}
          {etapa === 'erro' && (
            <div className="card">
              <div className="card-body flex flex-col items-center justify-center py-16 gap-3">
                <AlertCircle className="w-10 h-10 text-red-400" />
                <p className="text-sm text-red-600">{erro}</p>
                <button onClick={verificarStatus} className="btn-primario text-sm mt-2">
                  Tentar novamente
                </button>
              </div>
            </div>
          )}

          {/* Não provisionado */}
          {etapa === 'nao-provisionado' && (
            <div className="card">
              <div className="card-body flex flex-col items-center justify-center py-16 text-center">
                <div className="w-16 h-16 bg-brand-50 rounded-full flex items-center justify-center mb-5">
                  <Zap className="w-8 h-8 text-brand-600" />
                </div>
                <h3 className="text-lg font-semibold text-gray-900 mb-2">
                  Configurar número master
                </h3>
                <p className="text-sm text-gray-500 max-w-sm mb-6">
                  Crie a instância master e conecte o número de monitoramento global da plataforma.
                </p>
                <button
                  onClick={handleProvisionar}
                  disabled={carregando}
                  className="btn-primario text-sm px-6 py-2.5 disabled:opacity-50"
                >
                  {carregando ? (
                    <Loader2 className="w-4 h-4 animate-spin mr-2 inline" />
                  ) : (
                    <Smartphone className="w-4 h-4 mr-2 inline" />
                  )}
                  Provisionar instância master
                </button>
              </div>
            </div>
          )}

          {/* Aguardando QR */}
          {etapa === 'aguardando-qr' && (
            <div className="card">
              <div className="card-header">
                <h2 className="text-sm font-semibold text-gray-700 flex items-center gap-2">
                  <QrCode className="w-4 h-4" />
                  Escaneie o QR Code — Número Master
                </h2>
              </div>
              <div className="card-body flex flex-col items-center py-8">
                {qrData?.qr_base64 ? (
                  <>
                    <div className="bg-white p-4 rounded-xl border-2 border-gray-100 mb-4">
                      <img
                        src={
                          qrData.qr_base64.startsWith('data:')
                            ? qrData.qr_base64
                            : `data:image/png;base64,${qrData.qr_base64}`
                        }
                        alt="QR Code Master"
                        className="w-64 h-64"
                      />
                    </div>
                    <p className="text-xs text-gray-500 mb-4 text-center max-w-xs">
                      Abra o WhatsApp no celular → Dispositivos conectados → Conectar dispositivo
                    </p>
                    <button
                      onClick={handleRecarregarQR}
                      disabled={carregando}
                      className="btn-secundario text-sm flex items-center gap-2"
                    >
                      <RefreshCw className="w-3.5 h-3.5" />
                      Atualizar QR Code
                    </button>
                  </>
                ) : (
                  <div className="flex flex-col items-center gap-3 py-8">
                    <Loader2 className="w-8 h-8 animate-spin text-gray-400" />
                    <p className="text-sm text-gray-500">Aguardando QR Code...</p>
                    <button
                      onClick={handleRecarregarQR}
                      disabled={carregando}
                      className="btn-secundario text-sm flex items-center gap-2 mt-2"
                    >
                      <RefreshCw className="w-3.5 h-3.5" />
                      Tentar buscar QR
                    </button>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Conectado */}
          {etapa === 'conectado' && (
            <div className="card">
              <div className="card-body py-10 flex flex-col items-center gap-4">
                <div className="w-16 h-16 bg-green-50 rounded-full flex items-center justify-center">
                  <CheckCircle2 className="w-8 h-8 text-green-600" />
                </div>
                <div className="text-center">
                  <h3 className="text-lg font-semibold text-gray-900 mb-1">Master conectado</h3>
                  <p className="text-sm text-gray-500">
                    Número: <strong>{statusWa?.numero_whatsapp ?? '—'}</strong>
                  </p>
                </div>
                <div className="flex items-center gap-2 text-xs text-green-600 bg-green-50 px-3 py-1.5 rounded-full">
                  <Radio className="w-3.5 h-3.5" />
                  Monitoramento global ativo
                </div>
                <button
                  onClick={handleDesconectar}
                  disabled={carregando}
                  className="flex items-center gap-2 text-sm text-red-500 hover:text-red-700 mt-2 disabled:opacity-50"
                >
                  <WifiOff className="w-4 h-4" />
                  Desconectar master
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
