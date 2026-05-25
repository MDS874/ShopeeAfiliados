import api from './api'
import type { RespostaBase, StatusCredenciaisShopee } from '../tipos'

export const afiliadosServico = {
  async obterStatusShopee(): Promise<RespostaBase<StatusCredenciaisShopee>> {
    const { data } = await api.get<RespostaBase<StatusCredenciaisShopee>>('/afiliados/shopee')
    return data
  },

  async salvarCredenciaisShopee(appId: string, secretKey: string): Promise<RespostaBase<StatusCredenciaisShopee>> {
    const { data } = await api.put<RespostaBase<StatusCredenciaisShopee>>('/afiliados/shopee', {
      app_id: appId,
      secret_key: secretKey,
    })
    return data
  },

  async removerCredenciaisShopee(): Promise<RespostaBase<{ removido: boolean }>> {
    const { data } = await api.delete<RespostaBase<{ removido: boolean }>>('/afiliados/shopee')
    return data
  },

  async testarCredenciaisShopee(): Promise<RespostaBase<{ valido: boolean; link_teste?: string; erro?: string }>> {
    const { data } = await api.post<RespostaBase<{ valido: boolean; link_teste?: string; erro?: string }>>(
      '/afiliados/shopee/testar',
    )
    return data
  },

  async obterLinkAfiliadoShopee(
    shopeeProductId: string,
  ): Promise<RespostaBase<{ link: string; cache: boolean }>> {
    const { data } = await api.post<RespostaBase<{ link: string; cache: boolean }>>(
      '/afiliados/shopee/link',
      { shopee_product_id: shopeeProductId },
    )
    return data
  },
}
