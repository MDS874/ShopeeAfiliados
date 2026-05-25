import { Outlet, NavLink, useNavigate, useLocation } from 'react-router-dom'
import { useState } from 'react'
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
  ChevronLeft,
  ChevronRight,
  ChevronDown,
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
  { href: '/configuracoes', label: 'Configurações', icone: Settings },
]

const navegacaoAdmin = [
  { href: '/admin/dashboard', label: 'Gerencial', icone: BarChart3 },
  { href: '/admin/usuarios', label: 'Usuários', icone: Users },
  { href: '/admin/sessoes-whatsapp', label: 'Sessões WhatsApp', icone: Smartphone },
  { href: '/admin/whatsapp', label: 'WhatsApp Master', icone: QrCode },
  { href: '/admin/monitoramento', label: 'Monitoramento Master', icone: Radio },
  { href: '/admin/config', label: 'Configurações', icone: Settings },
]

function NavItem({
  href,
  label,
  icone: Icone,
  disabled,
  collapsed,
}: NavItemEntry & { collapsed: boolean }) {
  if (disabled) {
    return (
      <span className="flex items-center gap-3 px-3 py-2.5 text-base font-semibold rounded-lg text-white/30 cursor-not-allowed select-none">
        <Icone className="w-5 h-5 shrink-0" />
        {!collapsed && <span className="truncate">{label}</span>}
      </span>
    )
  }
  return (
    <NavLink
      to={href}
      title={collapsed ? label : undefined}
      className={({ isActive }) =>
        clsx(
          'flex items-center gap-3 px-3 py-2.5 text-base font-semibold rounded-lg transition-colors',
          isActive
            ? 'bg-white/15 text-white'
            : 'text-white/70 hover:bg-white/10 hover:text-white',
        )
      }
    >
      <Icone className="w-5 h-5 shrink-0" />
      {!collapsed && <span className="truncate">{label}</span>}
    </NavLink>
  )
}

function NavGroup({
  label,
  icone: GrupoIcone,
  items,
  collapsed,
}: NavGroupEntry & { collapsed: boolean }) {
  const location = useLocation()
  const hasActive = items.some((item) => location.pathname.startsWith(item.href))
  const [open, setOpen] = useState(hasActive)

  if (collapsed) {
    return (
      <div className="pt-2">
        <div className="w-px h-px" />
        {items.map(({ href, label: subLabel, icone: Icone }) => (
          <NavLink
            key={href}
            to={href}
            title={subLabel}
            className={({ isActive }) =>
              clsx(
                'flex items-center justify-center px-3 py-2.5 rounded-lg transition-colors',
                isActive
                  ? 'bg-white/15 text-white'
                  : 'text-white/70 hover:bg-white/10 hover:text-white',
              )
            }
          >
            <Icone className="w-5 h-5" />
          </NavLink>
        ))}
      </div>
    )
  }

  return (
    <div className="pt-2">
      <button
        onClick={() => setOpen((v) => !v)}
        className="w-full flex items-center gap-3 px-3 py-2 text-xs font-semibold uppercase tracking-wider text-white/40 hover:text-white/70 transition-colors rounded-lg"
      >
        <GrupoIcone className="w-4 h-4 shrink-0" />
        <span className="flex-1 text-left">{label}</span>
        <ChevronDown className={clsx('w-3.5 h-3.5 transition-transform', open && 'rotate-180')} />
      </button>
      {open && (
        <div className="mt-0.5 space-y-0.5">
          {items.map(({ href, label: subLabel, icone: Icone }) => (
            <NavLink
              key={href}
              to={href}
              className={({ isActive }) =>
                clsx(
                  'flex items-center gap-3 pl-8 pr-3 py-2 text-base font-semibold rounded-lg transition-colors',
                  isActive
                    ? 'bg-white/15 text-white'
                    : 'text-white/70 hover:bg-white/10 hover:text-white',
                )
              }
            >
              <Icone className="w-4 h-4 shrink-0" />
              <span className="truncate">{subLabel}</span>
            </NavLink>
          ))}
        </div>
      )}
    </div>
  )
}

export default function LayoutAutenticado() {
  const { usuario, logout } = useAuthStore()
  const navigate = useNavigate()
  const [collapsed, setCollapsed] = useState(false)

  function handleLogout() {
    logout()
    navigate('/login')
  }

  const iniciais = usuario?.nome
    ? usuario.nome.split(' ').slice(0, 2).map((p) => p[0]).join('').toUpperCase()
    : '?'

  return (
    <div className="flex h-screen bg-gray-100 overflow-hidden">
      {/* Sidebar */}
      <aside
        className={clsx(
          'flex flex-col shrink-0 transition-all duration-300 ease-in-out',
          'bg-gradient-to-b from-brand-700 to-brand-900',
          collapsed ? 'w-16' : 'w-60',
        )}
      >
        {/* Logo + toggle */}
        <div className="flex items-center h-14 px-3 border-b border-white/10 shrink-0">
          {!collapsed && (
            <div className="flex items-center gap-2 flex-1 min-w-0">
              <Bot className="w-6 h-6 text-white shrink-0" />
              <span className="text-white font-bold text-base tracking-tight truncate">AfiliadoIA</span>
            </div>
          )}
          <button
            onClick={() => setCollapsed((v) => !v)}
            className={clsx(
              'p-1.5 rounded-lg text-white/60 hover:text-white hover:bg-white/10 transition-colors shrink-0',
              collapsed && 'mx-auto',
            )}
            title={collapsed ? 'Expandir menu' : 'Recolher menu'}
          >
            {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
        </div>

        {/* Navegação */}
        <nav className="flex-1 py-3 px-2 space-y-0.5 overflow-y-auto overflow-x-hidden">
          {navegacao.map((entry, idx) => {
            if (isGroup(entry)) {
              return <NavGroup key={idx} {...entry} collapsed={collapsed} />
            }
            return <NavItem key={entry.href} {...entry} collapsed={collapsed} />
          })}

          {usuario?.perfil_admin && (
            <div className="pt-3">
              {!collapsed && (
                <div className="px-3 pb-1">
                  <p className="text-[10px] font-semibold uppercase tracking-wider text-white/40 flex items-center gap-1.5">
                    <Shield className="w-3 h-3" /> Admin
                  </p>
                </div>
              )}
              {navegacaoAdmin.map(({ href, label, icone: Icone }) => (
                <NavLink
                  key={href}
                  to={href}
                  title={collapsed ? label : undefined}
                  className={({ isActive }) =>
                    clsx(
                      'flex items-center gap-3 px-3 py-2.5 text-base font-semibold rounded-lg transition-colors',
                      collapsed && 'justify-center',
                      isActive
                        ? 'bg-white/15 text-white'
                        : 'text-white/70 hover:bg-white/10 hover:text-white',
                    )
                  }
                >
                  <Icone className="w-5 h-5 shrink-0" />
                  {!collapsed && <span className="truncate">{label}</span>}
                </NavLink>
              ))}
            </div>
          )}
        </nav>

        {/* Usuário + logout */}
        <div className="px-2 py-3 border-t border-white/10 shrink-0">
          {collapsed ? (
            <button
              onClick={handleLogout}
              title="Sair"
              className="flex items-center justify-center w-full p-2 text-white/60 hover:text-white hover:bg-white/10 rounded-lg transition-colors"
            >
              <LogOut className="w-5 h-5" />
            </button>
          ) : (
            <div className="flex items-center gap-2">
              <div className="w-8 h-8 rounded-full bg-white/20 flex items-center justify-center text-white font-semibold text-xs shrink-0">
                {iniciais}
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-white truncate">{usuario?.nome}</p>
                <p className="text-xs text-white/50 truncate">{usuario?.plano?.nome ?? 'Free'}</p>
              </div>
              <button
                onClick={handleLogout}
                title="Sair"
                className="p-1.5 text-white/50 hover:text-white hover:bg-white/10 rounded-lg transition-colors shrink-0"
              >
                <LogOut className="w-4 h-4" />
              </button>
            </div>
          )}
        </div>
      </aside>

      {/* Área principal */}
      <div className="flex flex-col flex-1 min-w-0 overflow-hidden">
        {/* Conteúdo */}
        <main className="flex-1 overflow-y-auto">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
