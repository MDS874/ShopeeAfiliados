import api from './api'
import type {
  LoginUsuario,
  RegistroUsuario,
  RespostaBase,
  TokenResposta,
  UsuarioResposta,
  LimitePlanoResposta,
} from '../tipos'

export const autenticacaoServico = {
  async registrar(dados: RegistroUsuario): Promise<RespostaBase<{ mensagem: string; email: string }>> {
    const { data } = await api.post('/auth/registrar', dados)
    return data
  },

  async verificarCodigo(email: string, codigo: string): Promise<RespostaBase<TokenResposta>> {
    const { data } = await api.post<RespostaBase<TokenResposta>>('/auth/verificar', { email, codigo })
    return data
  },

  async reenviarCodigo(email: string): Promise<RespostaBase<{ mensagem: string }>> {
    const { data } = await api.post('/auth/reenviar-codigo', { email })
    return data
  },

  async login(dados: LoginUsuario): Promise<RespostaBase<TokenResposta>> {
    const { data } = await api.post<RespostaBase<TokenResposta>>('/auth/login', dados)
    return data
  },

  async obterUsuarioAtual(): Promise<RespostaBase<UsuarioResposta>> {
    const { data } = await api.get<RespostaBase<UsuarioResposta>>('/usuarios/me')
    return data
  },

  async obterLimitesPlano(): Promise<RespostaBase<LimitePlanoResposta>> {
    const { data } = await api.get<RespostaBase<LimitePlanoResposta>>('/usuarios/me/limites')
    return data
  },
}
