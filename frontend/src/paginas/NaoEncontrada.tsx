import { Link } from 'react-router-dom'
import { Home } from 'lucide-react'

export default function PaginaNaoEncontrada() {
  return (
    <div className="min-h-screen bg-gray-50 flex items-center justify-center">
      <div className="text-center">
        <p className="text-6xl font-black text-gray-200 mb-4">404</p>
        <h1 className="text-xl font-bold text-gray-900 mb-2">Página não encontrada</h1>
        <p className="text-sm text-gray-500 mb-6">O endereço que você acessou não existe.</p>
        <Link to="/dashboard" className="btn-primario inline-flex">
          <Home className="w-4 h-4" />
          Voltar ao Dashboard
        </Link>
      </div>
    </div>
  )
}
