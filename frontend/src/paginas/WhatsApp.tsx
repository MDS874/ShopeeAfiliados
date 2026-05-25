/**
 * Página WhatsApp — Conectar instância, ver QR Code, gerenciar conexão.
 * Suporta dois modos: QR Code (desktop) e Código de Pareamento (mobile/qualquer).
 */
import { useEffect, useState, useCallback, useRef } from 'react'
import {
  Smartphone,
  Loader2,
  AlertCircle,
  CheckCircle2,
  QrCode,
  Wifi,
  WifiOff,
  RefreshCw,
  ArrowRight,
  Zap,
  Hash,
  Copy,
  Check,
} from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { whatsappServico } from '../servicos/whatsapp'
import type { WhatsappStatusResposta, WhatsappQRCodeResposta } from '../tipos'
import toast from 'react-hot-toast'

type Etapa = 'verificando' | 'nao-provisionado' | 'aguardando-qr' | 'conectado' | 'erro'
type ModoConexao = 'qr' | 'pairing'

/** Detecta se o usuário está em um dispositivo mobile */
function isMobile(): boolean {
  return /Mobi|Android|iPhone|iPad|iPod|Opera Mini|IEMobile|WPDesktop/i.test(
    typeof navigator !== 'undefined' ? navigator.userAgent : '',
  )
}

/** Formata código de pareamento: "12345678" → "1234 5678" */
function formatarPairingCode(code: string): string {
  const clean = code.replace(/\s/g, '')
  return clean.length === 8 ? `${clean.slice(0, 4)} ${clean.slice(4)}` : code
}

export default function PaginaWhatsApp() {
  const navigate = useNavigate()
  const [etapa, setEtapa] = useState<Etapa>('verificando')
  const [statusWa, setStatusWa] = useState<WhatsappStatusResposta | null>(null)
  const [qrData, setQrData] = useState<WhatsappQRCodeResposta | null>(null)
  const [carregando, setCarregando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const etapaRef = useRef<Etapa>(etapa)
  etapaRef.current = etapa

  // ── Pairing Code state ─────────────────────────────────────────────
  const [modoConexao, setModoConexao] = useState<ModoConexao>(isMobile() ? 'pairing' : 'qr')
  const [numero, setNumero] = useState('')
  const [pairingCode, setPairingCode] = useState<string | null>(null)
  const [copiado, setCopiado] = useState(false)
  const mobile = isMobile()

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
      setErro('Erro ao verificar status do WhatsApp')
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
      toast.success('Instância criada! Aguardando container iniciar...')
      setEtapa('aguardando-qr')
      setQrData(null)
      setPairingCode(null)

      let qrObtido = false
      for (const delay of [5000, 5000, 5000]) {
        await new Promise((r) => setTimeout(r, delay))
        await verificarStatus()
        if (etapaRef.current === 'conectado') break
        if (modoConexao === 'qr') {
          qrObtido = await carregarQRCode()
          if (qrObtido) break
        } else {
          break // pairing mode: usuário vai solicitar o código manualmente
        }
      }
      iniciarPolling()
    } catch (e: unknown) {
      const axiosErr = e as { response?: { status?: number } }
      if (axiosErr.response?.status === 409) {
        toast.error('Instância já existe. Atualizando status...')
        await verificarStatus()
        iniciarPolling()
      } else {
        toast.error('Erro ao criar instância WhatsApp')
      }
    } finally {
      setCarregando(false)
    }
  }

  async function handleRecarregarQR() {
    setCarregando(true)
    const ok = await carregarQRCode()
    if (!ok) toast.error('QR Code ainda não disponível. Tente novamente em alguns segundos.')
    setCarregando(false)
  }

  async function handleSolicitarPairingCode() {
    const numeroLimpo = numero.replace(/\D/g, '')
    if (numeroLimpo.length < 10) {
      toast.error('Informe o número completo com código do país (ex: 5511999999999)')
      return
    }
    setCarregando(true)
    setPairingCode(null)
    try {
      const resp = await whatsappServico.solicitarPairingCode(numeroLimpo)
      if (resp.erro) {
        toast.error(resp.erro)
        return
      }
      setPairingCode(resp.dados?.pairing_code ?? null)
      iniciarPolling() // começa a aguardar conexão
    } catch (e: unknown) {
      const axiosErr = e as { response?: { data?: { detail?: string } } }
      toast.error(axiosErr.response?.data?.detail ?? 'Erro ao solicitar código')
    } finally {
      setCarregando(false)
    }
  }

  async function handleCopiarCodigo() {
    if (!pairingCode) return
    try {
      await navigator.clipboard.writeText(pairingCode.replace(/\s/g, ''))
      setCopiado(true)
      setTimeout(() => setCopiado(false), 2000)
    } catch {
      toast.error('Não foi possível copiar')
    }
  }

  async function handleDesconectar() {
    if (!confirm('Deseja realmente desconectar o WhatsApp?')) return
    setCarregando(true)
    pararPolling()
    try {
      await whatsappServico.desconectar()
      toast.success('WhatsApp desconectado')
      setStatusWa(null)
      setQrData(null)
      setPairingCode(null)
      setEtapa('nao-provisionado')
    } catch {
      toast.error('Erro ao desconectar')
    } finally {
      setCarregando(false)
    }
  }

  // ── Render ──────────────────────────────────────────────────────────

  return (
    <div>
      <div className="bg-white border-b border-gray-200 px-6 py-4 flex items-center gap-3 shrink-0">
        <Smartphone className="w-5 h-5 text-brand-600" />
        <div>
          <h1 className="text-lg font-bold text-gray-900">WhatsApp</h1>
          <p className="text-sm text-gray-500">
            Conecte seu WhatsApp para enviar mensagens automaticamente aos seus grupos
          </p>
        </div>
      </div>
      <div className="p-8">

      {/* Stepper visual */}
      <div className="flex items-center gap-3 mb-8">
        {[
          { n: 1, label: 'Conectar WhatsApp', ativo: true },
          { n: 2, label: 'Selecionar Grupos', ativo: etapa === 'conectado' },
          { n: 3, label: 'Vincular Personas', ativo: false },
        ].map(({ n, label, ativo }, idx) => (
          <div key={n} className="flex items-center gap-2">
            {idx > 0 && <ArrowRight className="w-4 h-4 text-gray-300" />}
            <div
              className={`flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-medium ${
                ativo
                  ? 'bg-green-50 text-green-700 ring-1 ring-green-200'
                  : 'bg-gray-100 text-gray-400'
              }`}
            >
              <span
                className={`w-5 h-5 rounded-full flex items-center justify-center text-[10px] font-bold ${
                  ativo ? 'bg-green-600 text-white' : 'bg-gray-300 text-white'
                }`}
              >
                {n}
              </span>
              {label}
            </div>
          </div>
        ))}
      </div>

      <div className="max-w-2xl">
        {/* Verificando... */}
        {etapa === 'verificando' && (
          <div className="card">
            <div className="card-body flex items-center justify-center py-16">
              <Loader2 className="w-8 h-8 animate-spin text-green-600" />
              <span className="ml-3 text-sm text-gray-500">Verificando conexão...</span>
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

        {/* Não provisionado — botão para iniciar */}
        {etapa === 'nao-provisionado' && (
          <div className="card">
            <div className="card-body flex flex-col items-center justify-center py-12 text-center gap-5">
              <div className="w-16 h-16 bg-green-50 rounded-full flex items-center justify-center">
                <Zap className="w-8 h-8 text-green-600" />
              </div>
              <div>
                <h3 className="text-lg font-semibold text-gray-900 mb-2">
                  Conecte seu WhatsApp
                </h3>
                <p className="text-sm text-gray-500 max-w-sm">
                  Vamos criar uma instância exclusiva para sua conta.
                </p>
              </div>

              {/* Aviso mobile */}
              {mobile && (
                <div className="bg-blue-50 border border-blue-200 rounded-lg px-4 py-3 text-xs text-blue-800 max-w-sm text-left">
                  <p className="font-semibold mb-1">📱 Acesso via celular detectado</p>
                  <p>
                    Vamos usar o <strong>Código de Pareamento</strong> — sem precisar de um segundo
                    dispositivo para escanear QR Code.
                  </p>
                </div>
              )}

              {/* Seletor de modo */}
              <div className="flex items-center gap-2 bg-gray-100 rounded-lg p-1">
                <button
                  onClick={() => setModoConexao('qr')}
                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition-colors ${
                    modoConexao === 'qr'
                      ? 'bg-white text-gray-900 shadow-sm'
                      : 'text-gray-500 hover:text-gray-700'
                  }`}
                >
                  <QrCode className="w-3.5 h-3.5" />
                  QR Code
                </button>
                <button
                  onClick={() => setModoConexao('pairing')}
                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition-colors ${
                    modoConexao === 'pairing'
                      ? 'bg-white text-gray-900 shadow-sm'
                      : 'text-gray-500 hover:text-gray-700'
                  }`}
                >
                  <Hash className="w-3.5 h-3.5" />
                  Código de Pareamento
                </button>
              </div>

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
                Iniciar conexão
              </button>
            </div>
          </div>
        )}

        {/* Aguardando conexão — QR Code ou Pairing Code */}
        {etapa === 'aguardando-qr' && (
          <div className="card">
            <div className="card-header flex items-center justify-between">
              <h2 className="text-sm font-semibold text-gray-700 flex items-center gap-2">
                {modoConexao === 'qr' ? (
                  <><QrCode className="w-4 h-4" /> Escaneie o QR Code</>
                ) : (
                  <><Hash className="w-4 h-4" /> Código de Pareamento</>
                )}
              </h2>
              {/* Toggle de modo durante a conexão */}
              <div className="flex items-center gap-1 bg-gray-100 rounded-md p-0.5">
                <button
                  onClick={() => { setModoConexao('qr'); setPairingCode(null) }}
                  className={`flex items-center gap-1 px-2 py-1 rounded text-[10px] font-medium transition-colors ${
                    modoConexao === 'qr' ? 'bg-white shadow-sm text-gray-800' : 'text-gray-500'
                  }`}
                >
                  <QrCode className="w-3 h-3" /> QR
                </button>
                <button
                  onClick={() => { setModoConexao('pairing'); setQrData(null) }}
                  className={`flex items-center gap-1 px-2 py-1 rounded text-[10px] font-medium transition-colors ${
                    modoConexao === 'pairing' ? 'bg-white shadow-sm text-gray-800' : 'text-gray-500'
                  }`}
                >
                  <Hash className="w-3 h-3" /> Código
                </button>
              </div>
            </div>

            <div className="card-body flex flex-col items-center py-8 gap-5">

              {/* ── QR Code mode ── */}
              {modoConexao === 'qr' && (
                <>
                  {qrData?.qr_base64 ? (
                    <div className="bg-white p-4 rounded-xl border-2 border-gray-100">
                      <img
                        src={
                          qrData.qr_base64.startsWith('data:')
                            ? qrData.qr_base64
                            : `data:image/png;base64,${qrData.qr_base64}`
                        }
                        alt="QR Code WhatsApp"
                        className="w-64 h-64"
                      />
                    </div>
                  ) : (
                    <div className="flex flex-col items-center py-6">
                      <Loader2 className="w-8 h-8 animate-spin text-green-600 mb-3" />
                      <p className="text-sm text-gray-500">Inicializando instância...</p>
                      <p className="text-[10px] text-gray-400 mt-1">
                        O QR Code aparecerá automaticamente quando o servidor estiver pronto
                      </p>
                    </div>
                  )}

                  <div className="bg-green-50 rounded-lg p-4 text-xs text-green-800 max-w-sm w-full">
                    <p className="font-medium mb-1">Como conectar:</p>
                    <ol className="text-left space-y-1 list-decimal list-inside">
                      <li>Abra o WhatsApp no seu celular</li>
                      <li>Toque em &quot;Mais opções&quot; (⋮) → Dispositivos conectados</li>
                      <li>Toque em &quot;Conectar um dispositivo&quot;</li>
                      <li>Escaneie o QR Code acima</li>
                    </ol>
                  </div>

                  <div className="flex items-center gap-3">
                    <button
                      onClick={handleRecarregarQR}
                      disabled={carregando}
                      className="btn-secundario text-xs"
                    >
                      <RefreshCw className={`w-3.5 h-3.5 mr-1.5 ${carregando ? 'animate-spin' : ''}`} />
                      Recarregar QR
                    </button>
                    <span className="text-[10px] text-gray-400 flex items-center gap-1">
                      <Wifi className="w-3 h-3" />
                      Verificando conexão automaticamente...
                    </span>
                  </div>
                </>
              )}

              {/* ── Pairing Code mode ── */}
              {modoConexao === 'pairing' && (
                <>
                  {/* Aviso mobile */}
                  {mobile && (
                    <div className="bg-blue-50 border border-blue-200 rounded-lg px-4 py-3 text-xs text-blue-800 max-w-sm w-full text-left">
                      <p className="font-semibold mb-1">📱 Conexão pelo celular</p>
                      <p>
                        Você pode conectar sem precisar escanear QR Code. Basta digitar o código
                        abaixo diretamente no seu WhatsApp.
                      </p>
                    </div>
                  )}

                  {/* Input de número */}
                  {!pairingCode && (
                    <div className="flex flex-col items-center gap-3 w-full max-w-sm">
                      <div className="w-full">
                        <label className="block text-xs font-medium text-gray-700 mb-1">
                          Seu número WhatsApp
                        </label>
                        <input
                          type="tel"
                          value={numero}
                          onChange={(e) => setNumero(e.target.value)}
                          placeholder="5511999999999"
                          className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-transparent"
                          onKeyDown={(e) => e.key === 'Enter' && handleSolicitarPairingCode()}
                        />
                        <p className="text-[10px] text-gray-400 mt-1">
                          Código do país + DDD + número (sem espaços ou traços)
                        </p>
                      </div>
                      <button
                        onClick={handleSolicitarPairingCode}
                        disabled={carregando || numero.replace(/\D/g, '').length < 10}
                        className="btn-primario text-sm w-full disabled:opacity-50"
                      >
                        {carregando ? (
                          <Loader2 className="w-4 h-4 animate-spin mr-2 inline" />
                        ) : (
                          <Hash className="w-4 h-4 mr-2 inline" />
                        )}
                        Gerar código
                      </button>
                    </div>
                  )}

                  {/* Código gerado */}
                  {pairingCode && (
                    <div className="flex flex-col items-center gap-4 w-full max-w-sm">
                      <div className="bg-gray-50 border-2 border-dashed border-gray-300 rounded-xl px-8 py-5 flex flex-col items-center gap-3 w-full">
                        <p className="text-xs text-gray-500 font-medium uppercase tracking-wide">
                          Código de pareamento
                        </p>
                        <p className="text-4xl font-mono font-bold text-gray-900 tracking-[0.15em]">
                          {formatarPairingCode(pairingCode)}
                        </p>
                        <button
                          onClick={handleCopiarCodigo}
                          className="flex items-center gap-1.5 text-xs text-gray-500 hover:text-gray-700"
                        >
                          {copiado ? (
                            <><Check className="w-3.5 h-3.5 text-green-500" /> Copiado!</>
                          ) : (
                            <><Copy className="w-3.5 h-3.5" /> Copiar código</>
                          )}
                        </button>
                      </div>

                      <div className="bg-green-50 rounded-lg p-4 text-xs text-green-800 w-full">
                        <p className="font-medium mb-2">Como usar o código:</p>
                        <ol className="text-left space-y-1.5 list-decimal list-inside">
                          <li>Abra o <strong>WhatsApp</strong> neste celular</li>
                          <li>
                            Vá em <strong>Configurações</strong> → <strong>Dispositivos conectados</strong>
                          </li>
                          <li>
                            Toque em <strong>Conectar um dispositivo</strong>
                          </li>
                          <li>
                            Toque em <strong>&quot;Conectar com número de telefone&quot;</strong>
                          </li>
                          <li>Digite o código acima</li>
                        </ol>
                      </div>

                      <div className="flex items-center gap-3 w-full justify-center">
                        <button
                          onClick={() => { setPairingCode(null); setNumero('') }}
                          className="btn-secundario text-xs"
                        >
                          Usar outro número
                        </button>
                        <span className="text-[10px] text-gray-400 flex items-center gap-1">
                          <Wifi className="w-3 h-3" />
                          Aguardando conexão...
                        </span>
                      </div>
                    </div>
                  )}
                </>
              )}
            </div>
          </div>
        )}

        {/* Conectado */}
        {etapa === 'conectado' && (
          <div className="space-y-4">
            <div className="card">
              <div className="card-body flex items-center justify-between py-6 px-6">
                <div className="flex items-center gap-4">
                  <div className="w-12 h-12 bg-green-50 rounded-full flex items-center justify-center">
                    <CheckCircle2 className="w-6 h-6 text-green-600" />
                  </div>
                  <div>
                    <h3 className="text-sm font-semibold text-gray-900">WhatsApp Conectado</h3>
                    <p className="text-xs text-gray-500">
                      {statusWa?.numero_whatsapp
                        ? `Número: ${statusWa.numero_whatsapp}`
                        : 'Instância ativa e pronta para enviar mensagens'}
                    </p>
                  </div>
                </div>
                <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium bg-green-50 text-green-700">
                  <span className="w-2 h-2 bg-green-500 rounded-full animate-pulse" />
                  Online
                </span>
              </div>
            </div>

            <div className="card bg-brand-50 border-brand-200">
              <div className="card-body flex items-center justify-between py-5 px-6">
                <div>
                  <h3 className="text-sm font-semibold text-gray-900">Próximo passo</h3>
                  <p className="text-xs text-gray-600">
                    Selecione os grupos que receberão suas publicações
                  </p>
                </div>
                <button
                  onClick={() => navigate('/grupos')}
                  className="btn-primario text-sm"
                >
                  Ir para Grupos
                  <ArrowRight className="w-4 h-4 ml-1.5" />
                </button>
              </div>
            </div>

            <div className="flex items-center gap-3">
              <button onClick={verificarStatus} className="btn-secundario text-xs">
                <RefreshCw className="w-3.5 h-3.5 mr-1.5" />
                Atualizar status
              </button>
              <button
                onClick={handleDesconectar}
                disabled={carregando}
                className="text-xs text-red-600 hover:text-red-700 flex items-center gap-1"
              >
                <WifiOff className="w-3.5 h-3.5" />
                Desconectar
              </button>
            </div>
          </div>
        )}
      </div>
      </div>
    </div>
  )
}

