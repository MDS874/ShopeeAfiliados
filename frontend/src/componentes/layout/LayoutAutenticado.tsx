import { Outlet, NavLink, useNavigate } from 'react-router-dom'
import {
  LayoutDashboard,
  Users,
  MessageSquare,
  CreditCard,
  LogOut,
  Bot,
  Shield,
  BarChart3,
  Smartphone,
  Tag,
  Radio,
  Megaphone,
  Settings,
  Package,
  QrCode,
  Cog,
  ListChecks,
} from 'lucide-react'
import { useAuthStore } from '../../contextos/authStore'
import clsx from 'clsx'

type NavItemEntry = {
  type?: 'item'
  href: string
  label: string
  icone: React.ElementType
  disabled?: boolean
}

type NavGroupEntry = {
  type: 'group'
  label: string
  icone: React.ElementType
  items: NavItemEntry[]
}

type NavEntry = NavItemEntry | NavGroupEntry

function isGroup(entry: NavEntry): entry is NavGroupEntry {
  return entry.type === 'group'
}

const navegacao: NavEntry[] = [
  { href: '/dashboard', label: 'Dashboard', icone: LayoutDashboard },
  { href: '/ofertas', label: 'Ofertas', icone: Tag },
  { href: '/carregar-produtos', label: 'Carregar produtos', icone: Package },
  {
    type: 'group',
    label: 'Operação',
    icone: Cog,
    items: [
      { href: '/personas', label: 'Personas', icone: Bot },
      { href: '/monitoramento', label: 'Monitoramento', icone: Radio },
      { href: '/campanhas', label: 'Campanhas', icone: Megaphone },
      { href: '/lista-envio', label: 'Lista de Envio', icone: ListChecks },
    ],
  },
  {
    type: 'group',
    label: 'WhatsApp',
    icone: Smartphone,
    items: [
      { href: '/whatsapp', label: 'Conectar', icone: QrCode },
      { href: '/grupos', label: 'Grupos', icone: MessageSquare },
    ],
  },
  { href: '/cobranca', label: 'Planos', icone: CreditCard },
]

const navegacaoAdmin = [
  { href: '/admin/dashboard', label: 'Gerencial', icone: BarChart3 },
  { href: '/admin/usuarios', label: 'Usuários', icone: Users },
  { href: '/admin/config', label: 'Configurações', icone: Settings },
]

export default function LayoutAutenticado() {
  const { usuario, logout } = useAuthStore()
  const navigate = useNavigate()

  function handleLogout() {
    logout()
    navigate('/login')
  }

  return (
    <div className="flex h-screen bg-gray-50">
      {/* Sidebar */}
      <aside className="w-64 flex flex-col bg-white border-r border-gray-200 shrink-0">
        {/* Logo */}
        <div className="flex items-center gap-2 px-6 py-5 border-b border-gray-200">
          <Bot className="w-7 h-7 text-brand-600" />
          <span className="text-lg font-semibold text-gray-900">AfiliadoIA</span>
        </div>

        {/* Links */}
        <nav className="flex-1 py-4 px-3 space-y-0.5 overflow-y-auto">
          {navegacao.map((entry, idx) => {
            if (isGroup(entry)) {
              const { label, icone: GrupoIcone, items } = entry
              return (
                <div key={idx} className="pt-3">
                  <div className="pb-1 px-3">
                    <p className="text-[10px] font-semibold uppercase tracking-wider text-gray-400 flex items-center gap-1.5">
                      <GrupoIcone className="w-3 h-3" />
                      {label}
                    </p>
                  </div>
                  {items.map(({ href, label: subLabel, icone: Icone }) => (
                    <NavLink
                      key={href}
                      to={href}
                      className={({ isActive }) =>
                        clsx(
                          'flex items-center gap-3 pl-6 pr-3 py-2 text-sm rounded-lg transition-colors',
                          isActive
                            ? 'bg-brand-50 text-brand-700 font-medium'
                            : 'text-gray-600 hover:bg-gray-100 hover:text-gray-900',
                        )
                      }
                    >
                      <Icone className="w-4 h-4" />
                      {subLabel}
                    </NavLink>
                  ))}
                </div>
              )
            }

            const { href, label, icone: Icone, disabled } = entry

            if (disabled) {
              return (
                <span
                  key={href}
                  className="flex items-center gap-3 px-3 py-2 text-sm rounded-lg text-gray-300 cursor-not-allowed select-none"
                >
                  <Icone className="w-5 h-5" />
                  {label}
                  <span className="ml-auto text-[9px] bg-gray-100 text-gray-400 px-1.5 py-0.5 rounded font-medium">
                    em breve
                  </span>
                </span>
              )
            }

            return (
              <NavLink
                key={href}
                to={href}
                className={({ isActive }) =>
                  clsx(
                    'flex items-center gap-3 px-3 py-2 text-sm rounded-lg transition-colors',
                    isActive
                      ? 'bg-brand-50 text-brand-700 font-medium'
                      : 'text-gray-600 hover:bg-gray-100 hover:text-gray-900',
                  )
                }
              >
                <Icone className="w-5 h-5" />
                {label}
              </NavLink>
            )
          })}

          {/* Seção Admin */}
          {usuario?.perfil_admin && (
            <>
              <div className="pt-4 pb-1 px-3">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-gray-400 flex items-center gap-1.5">
                  <Shield className="w-3 h-3" /> Administração
                </p>
              </div>
              {navegacaoAdmin.map(({ href, label, icone: Icone }) => (
                <NavLink
                  key={href}
                  to={href}
                  className={({ isActive }) =>
                    clsx(
                      'flex items-center gap-3 px-3 py-2 text-sm rounded-lg transition-colors',
                      isActive
                        ? 'bg-amber-50 text-amber-700 font-medium'
                        : 'text-gray-600 hover:bg-gray-100 hover:text-gray-900',
                    )
                  }
                >
                  <Icone className="w-5 h-5" />
                  {label}
                </NavLink>
              ))}
            </>
          )}
        </nav>

        {/* Rodapé — usuário */}
        <div className="px-4 py-4 border-t border-gray-200">
          <div className="flex items-center gap-3 mb-3">
            <div className="w-8 h-8 rounded-full bg-brand-100 flex items-center justify-center text-brand-700 font-semibold text-sm">
              {usuario?.nome.charAt(0).toUpperCase() ?? '?'}
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium text-gray-900 truncate">{usuario?.nome}</p>
              <p className="text-xs text-gray-500 truncate">{usuario?.plano?.nome ?? 'Free'}</p>
            </div>
          </div>
          <button
            onClick={handleLogout}
            className="flex items-center gap-2 w-full px-3 py-2 text-sm text-gray-600 hover:bg-gray-100 rounded-lg transition-colors"
          >
            <LogOut className="w-4 h-4" />
            Sair
          </button>
        </div>
      </aside>

      {/* Conteúdo principal */}
      <main className="flex-1 overflow-y-auto">
        <Outlet />
      </main>
    </div>
  )
}
