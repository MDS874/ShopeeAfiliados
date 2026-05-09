param(
  [Parameter(Mandatory = $true)]
  [string]$ProdutoNome,

  [int]$MaxProdutos = 200,
  [double]$MinComissao = 0.0,
  [string]$ContainerApi = "afiliadoia_api",
  [string]$OutputDir = ".\debug_shopee"
)

$ErrorActionPreference = "Stop"

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
  throw "Docker nao encontrado no PATH."
}

New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null

$env:TARGET_PRODUTO = $ProdutoNome
$env:MAX_PRODUTOS = [string]$MaxProdutos
$env:MIN_COMISSAO = [string]$MinComissao

$pythonCode = @'
import asyncio
import json
import os

from app.modulos.scraper.shopee import buscar_todas_ofertas

TARGET = (os.getenv("TARGET_PRODUTO") or "").lower().strip()
MAX_PRODUTOS = int(os.getenv("MAX_PRODUTOS") or "200")
MIN_COMISSAO = float(os.getenv("MIN_COMISSAO") or "0")

async def main():
    ofertas = await buscar_todas_ofertas(max_produtos=MAX_PRODUTOS, min_comissao=MIN_COMISSAO)

    filtradas = []
    if TARGET:
        for item in ofertas:
            nome = (item.get("productName") or "").lower()
            if TARGET in nome:
                filtradas.append(item)

    payload = {
        "target": TARGET,
        "max_produtos": MAX_PRODUTOS,
        "min_comissao": MIN_COMISSAO,
        "total_coletado": len(ofertas),
        "total_filtrado": len(filtradas),
        "ofertas": ofertas,
        "filtradas": filtradas,
    }

    print(json.dumps(payload, ensure_ascii=False))

asyncio.run(main())
'@

Write-Host "Executando busca na Shopee via container '$ContainerApi'..."
$resultJson = $pythonCode | docker exec -i $ContainerApi python -

if (-not $resultJson) {
  throw "A execucao nao retornou JSON. Verifique logs do container $ContainerApi."
}

$data = $resultJson | ConvertFrom-Json
$timestamp = Get-Date -Format "yyyyMMdd_HHmmss"

$arquivoAll = Join-Path $OutputDir "shopee_raw_all_$timestamp.json"
$arquivoFiltrado = Join-Path $OutputDir "shopee_raw_filtrado_$timestamp.json"

$data.ofertas | ConvertTo-Json -Depth 100 | Set-Content -Path $arquivoAll -Encoding UTF8
$data.filtradas | ConvertTo-Json -Depth 100 | Set-Content -Path $arquivoFiltrado -Encoding UTF8

Write-Host ""
Write-Host "Resumo:" -ForegroundColor Cyan
Write-Host "- Produto alvo: $ProdutoNome"
Write-Host "- Total coletado: $($data.total_coletado)"
Write-Host "- Total filtrado: $($data.total_filtrado)"
Write-Host "- JSON bruto (todos): $arquivoAll"
Write-Host "- JSON filtrado: $arquivoFiltrado"

if ($data.total_filtrado -gt 0) {
  Write-Host ""
  Write-Host "Itens encontrados:" -ForegroundColor Green
  $data.filtradas | ForEach-Object {
    $nome = $_.productName
    $itemId = $_.itemId
    $comissao = $_.commissionRate
    Write-Host "- [$itemId] $nome (commissionRate=$comissao)"
  }
} else {
  Write-Host ""
  Write-Host "Nenhum item encontrou match exato por trecho de nome."
  Write-Host "Dica: tente um termo menor, ex: 'Mouse Para Jogos Gamer Rgb'."
}
