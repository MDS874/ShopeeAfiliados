param(
  [string[]]$ItemIds = @("23798560672"),
  [string]$ContainerApi = "afiliadoia_api",
  [string]$OutputDir = ".\debug_shopee"
)

$ErrorActionPreference = "Stop"

New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null

$pythonCode = @'
import asyncio
import hashlib
import json
import os
import time

import httpx

from app.nucleo.config import obter_configuracoes

_cfg = obter_configuracoes()
_GRAPHQL_URL = "https://open-api.affiliate.shopee.com.br/graphql"
TARGET_IDS = [int(x) for x in (os.getenv("TARGET_IDS") or "").split(",") if x.strip()]

FIELDS = """
      itemId
      productName
      commissionRate
      commission
      price
      priceMin
      priceMax
      priceDiscountRate
      sales
      imageUrl
      offerLink
      productLink
      productCatIds
      ratingStar
      shopId
      shopName
      periodStartTime
      periodEndTime
"""

def _auth_headers(payload_str: str) -> dict:
    ts = int(time.time())
    factor = f"{_cfg.shopee_app_id}{ts}{payload_str}{_cfg.shopee_secret_key}"
    sign = hashlib.sha256(factor.encode("utf-8")).hexdigest()
    return {
        "Authorization": f"SHA256 Credential={_cfg.shopee_app_id}, Timestamp={ts}, Signature={sign}",
        "Content-Type": "application/json",
    }

async def graphql(query: str) -> dict:
    payload = {"query": query}
    payload_str = json.dumps(payload, separators=(",", ":"))
    headers = _auth_headers(payload_str)
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(_GRAPHQL_URL, content=payload_str, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        if "errors" in data:
            raise RuntimeError(f"GraphQL error: {data['errors']}")
        return data

async def buscar_por_item_id(item_id: int) -> dict | None:
    """Busca um único produto pelo parâmetro itemId."""
    query = f"""
{{
  productOfferV2(itemId: {item_id}) {{
    nodes {{{FIELDS}}}
  }}
}}"""
    data = await graphql(query)
    nodes = data.get("data", {}).get("productOfferV2", {}).get("nodes", [])
    return nodes[0] if nodes else None

async def main():
    resultado = {"ids_alvo": TARGET_IDS, "produtos": [], "erros": {}}

    for item_id in TARGET_IDS:
        try:
            node = await buscar_por_item_id(item_id)
            if node:
                resultado["produtos"].append(node)
            else:
                resultado["erros"][str(item_id)] = "Produto não encontrado"
        except Exception as e:
            resultado["erros"][str(item_id)] = str(e)

    print(json.dumps(resultado, ensure_ascii=False, indent=2))

asyncio.run(main())
'@

$idsLabel = $ItemIds -join "_"
$idsEnv = $ItemIds -join ","
Write-Host "Consultando produtos na Shopee via container '$ContainerApi'..."
Write-Host "IDs: $($ItemIds -join ', ')"
Write-Host ""

$resultJson = $pythonCode | docker exec -i -e "TARGET_IDS=$idsEnv" $ContainerApi python -

if (-not $resultJson) {
    throw "Sem resposta do container $ContainerApi."
}

$data = $resultJson | ConvertFrom-Json

$timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$arquivo = Join-Path $OutputDir "shopee_ids_${idsLabel}_${timestamp}.json"
$resultJson | Set-Content -Path $arquivo -Encoding UTF8

Write-Host "Produtos encontrados: $($data.produtos.Count) / $($data.ids_alvo.Count)" -ForegroundColor Cyan
Write-Host ""

foreach ($p in $data.produtos) {
    Write-Host "--- itemId: $($p.itemId) ---" -ForegroundColor Yellow
    Write-Host "  Nome:          $($p.productName)"
    Write-Host "  Comissao:      $([math]::Round([double]$p.commissionRate * 100, 2))%"
    Write-Host "  Preco:         R$ $($p.price)"
    Write-Host "  Vendas:        $($p.sales)"
    Write-Host "  Avaliacao:     $($p.ratingStar)"
    Write-Host "  productCatIds: $($p.productCatIds -join ', ')"
    Write-Host "  offerLink:     $($p.offerLink)"
    Write-Host ""
}

if ($data.PSObject.Properties["erros"] -and $data.erros.PSObject.Properties.Count -gt 0) {
    Write-Host "Erros:" -ForegroundColor DarkYellow
    foreach ($prop in $data.erros.PSObject.Properties) {
        Write-Host "  itemId $($prop.Name): $($prop.Value)" -ForegroundColor DarkYellow
    }
}

Write-Host "JSON completo salvo em: $arquivo" -ForegroundColor Green
