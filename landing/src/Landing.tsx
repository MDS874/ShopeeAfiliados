import { Zap, Tag, Bot, TrendingUp } from 'lucide-react'

/**
 * URL base do app (ex: https://app.achadinhosia.com.br)
 * Configurada via VITE_APP_URL no build / .env.local para dev.
 */
const APP_URL = import.meta.env.VITE_APP_URL ?? ''

export default function Landing() {
  return (
    <div className="min-h-screen bg-gradient-to-br from-brand-600 to-brand-800 flex flex-col">

      {/* ── Nav ── */}
      <header className="flex items-center justify-between px-8 py-5">
        <div className="flex items-center gap-2 text-white">
          <Zap className="w-7 h-7" />
          <span className="text-xl font-bold tracking-tight">AchadinhosIA</span>
        </div>
        <div className="flex items-center gap-3">
          <a
            href={`${APP_URL}/login`}
            className="px-4 py-2 text-sm font-semibold text-white border border-white/40 rounded-lg hover:bg-white/10 transition-colors"
          >
            Entrar
          </a>
          <a
            href={`${APP_URL}/registro`}
            className="px-4 py-2 text-sm font-semibold bg-white text-brand-700 rounded-lg hover:bg-gray-100 transition-colors"
          >
            Cadastrar grátis
          </a>
        </div>
      </header>

      {/* ── Hero ── */}
      <main className="flex-1 flex flex-col items-center justify-center px-6 text-center py-20">
        <span className="inline-block bg-white/20 text-white text-xs font-semibold px-3 py-1 rounded-full mb-6 tracking-wider uppercase">
          Powered by IA
        </span>
        <h1 className="text-4xl md:text-6xl font-extrabold text-white leading-tight max-w-3xl mb-6">
          Venda mais com ofertas inteligentes no WhatsApp
        </h1>
        <p className="text-lg text-white/80 max-w-xl mb-10">
          Conecte Amazon, Mercado Livre e Shopee. Nossa IA seleciona, gera e envia as melhores
          ofertas automaticamente para seus grupos de WhatsApp.
        </p>
        <a
          href={`${APP_URL}/registro`}
          className="px-8 py-4 bg-white text-brand-700 font-bold text-lg rounded-xl hover:bg-gray-100 transition-colors shadow-lg"
        >
          Começar gratuitamente
        </a>
        <p className="mt-4 text-sm text-white/60">7 dias grátis · Sem cartão de crédito</p>
      </main>

      {/* ── Features ── */}
      <section className="bg-white/10 backdrop-blur-sm py-16 px-6">
        <div className="max-w-4xl mx-auto grid grid-cols-1 md:grid-cols-3 gap-8 text-white">
          <div className="flex flex-col items-center text-center gap-3">
            <div className="w-12 h-12 bg-white/20 rounded-xl flex items-center justify-center">
              <Tag className="w-6 h-6" />
            </div>
            <h3 className="font-bold text-lg">Melhores ofertas</h3>
            <p className="text-white/70 text-sm">
              Identificação automática de produtos com alto potencial de conversão.
            </p>
          </div>
          <div className="flex flex-col items-center text-center gap-3">
            <div className="w-12 h-12 bg-white/20 rounded-xl flex items-center justify-center">
              <Bot className="w-6 h-6" />
            </div>
            <h3 className="font-bold text-lg">IA que escreve</h3>
            <p className="text-white/70 text-sm">
              Mensagens persuasivas geradas por IA com a voz da sua persona.
            </p>
          </div>
          <div className="flex flex-col items-center text-center gap-3">
            <div className="w-12 h-12 bg-white/20 rounded-xl flex items-center justify-center">
              <TrendingUp className="w-6 h-6" />
            </div>
            <h3 className="font-bold text-lg">Piloto automático</h3>
            <p className="text-white/70 text-sm">
              Envios programados, filas inteligentes e monitoramento em tempo real.
            </p>
          </div>
        </div>
      </section>

      {/* ── Footer ── */}
      <footer className="py-6 text-center text-white/40 text-xs">
        © {new Date().getFullYear()} AchadinhosIA. Todos os direitos reservados.
      </footer>

    </div>
  )
}
