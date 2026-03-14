import { CreditCard } from 'lucide-react'

const planos = [
  { nome: 'Free', preco: 'R$ 0', personas: '1', grupos: '1', marketplaces: 'Mercado Livre', destaque: false },
  { nome: 'Starter', preco: 'R$ 97/mês', personas: '3', grupos: '5', marketplaces: 'ML + Amazon', destaque: false },
  { nome: 'Pro', preco: 'R$ 197/mês', personas: '10', grupos: '15', marketplaces: 'Todos', destaque: true },
  { nome: 'Business', preco: 'R$ 397/mês', personas: 'Ilimitado', grupos: 'Ilimitado', marketplaces: 'Todos', destaque: false },
]

export default function PaginaCobranca() {
  return (
    <div className="p-8">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900">Plano &amp; Cobrança</h1>
        <p className="text-sm text-gray-500 mt-1">Gerencie sua assinatura</p>
      </div>

      {/* Planos */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4 mb-8">
        {planos.map((plano) => (
          <div
            key={plano.nome}
            className={`card p-5 ${plano.destaque ? 'ring-2 ring-brand-500' : ''}`}
          >
            {plano.destaque && (
              <span className="badge-verde mb-3">Mais popular</span>
            )}
            <h3 className="font-semibold text-gray-900">{plano.nome}</h3>
            <p className="text-xl font-bold text-gray-900 mt-1">{plano.preco}</p>
            <ul className="mt-3 space-y-1 text-xs text-gray-500">
              <li>👤 {plano.personas} persona{plano.personas !== '1' ? 's' : ''}</li>
              <li>💬 {plano.grupos} grupo{plano.grupos !== '1' ? 's' : ''}/persona</li>
              <li>🛒 {plano.marketplaces}</li>
            </ul>
            <button className="btn-secundario w-full mt-4 text-xs" disabled>
              <CreditCard className="w-3 h-3" />
              Assinar
            </button>
          </div>
        ))}
      </div>

      <p className="text-xs text-gray-400">
        Integração Stripe disponível na Fase 4.
      </p>
    </div>
  )
}
