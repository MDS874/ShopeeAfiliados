/**
 * Zustand store de autenticação.
 * Persiste token no localStorage para manter sessão entre recarregamentos.
 */
import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import type { UsuarioResposta } from '../tipos'

interface AuthState {
  token: string | null
  usuario: UsuarioResposta | null
  autenticado: boolean
  salvarToken: (token: string) => void
  salvarUsuario: (usuario: UsuarioResposta) => void
  logout: () => void
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      token: null,
      usuario: null,
      autenticado: false,

      salvarToken(token) {
        set({ token, autenticado: true })
      },

      salvarUsuario(usuario) {
        set({ usuario })
      },

      logout() {
        set({ token: null, usuario: null, autenticado: false })
      },
    }),
    {
      name: 'afiliadoia-auth',
      // Persiste apenas o token — dados do usuário são recarregados on mount
      partialize: (state) => ({ token: state.token, autenticado: state.autenticado }),
    },
  ),
)
