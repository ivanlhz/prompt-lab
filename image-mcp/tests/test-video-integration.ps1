# Prueba de integración manual de vídeo (GASTA DINERO REAL, ~1 USD con los 3 providers).
#
# Lanza un clip de 5s NOMINALES por provider (la normalización ajusta: Veo 6s $0.30,
# LTX-2.3 Fast 6s 1080p $0.36, Seedance Fast 5s 480p $0.40) y sondea hasta terminar.
#
# AVISO PiAPI/Seedance: entre las 09:00 y las 15:00 GMT las colas pueden ser de HORAS.
# En ese horario sube -MaxPolls, o corta con Ctrl+C y consulta más tarde:
#   uv run --native-tls python tests/video_cli.py status <task_id>
# (el task persiste en output/video-tasks/ y sobrevive a reinicios).
#
# Uso (desde image-mcp\):
#   .\tests\test-video-integration.ps1                    # los 3 providers
#   .\tests\test-video-integration.ps1 -Provider gemini   # solo uno
param(
  [ValidateSet('gemini', 'fal', 'piapi', 'all')] [string]$Provider = 'all',
  [int]$PollSeconds = 20,
  [int]$MaxPolls = 60
)

$ErrorActionPreference = 'Stop'
$prompt = 'A red paper boat sailing across a puddle in the rain, cinematic close-up, soft light'

Write-Host '=== Catálogo de modelos y precios ===' -ForegroundColor Cyan
uv run --native-tls python tests/video_cli.py models

$providers = if ($Provider -eq 'all') { @('gemini', 'fal', 'piapi') } else { @($Provider) }
$results = @()

foreach ($p in $providers) {
  Write-Host "`n=== Submit en $p (duration=5 nominal) ===" -ForegroundColor Cyan
  $submitOut = uv run --native-tls python tests/video_cli.py submit --provider $p --prompt $prompt --duration 5 2>&1 | Out-String
  Write-Host $submitOut
  if ($LASTEXITCODE -ne 0) {
    $results += [pscustomobject]@{ Provider = $p; TaskId = 'SUBMIT FALLIDO'; Estado = 'failed'; Fichero = ''; Coste = '' }
    continue
  }

  $taskId = ([regex]::Match($submitOut, 'vid_[0-9]{8}-[0-9]{6}_[0-9a-f]{6}')).Value
  if (-not $taskId) {
    Write-Warning "No se pudo extraer el task_id de la salida de $p"
    continue
  }
  Write-Host "Task de ${p}: $taskId" -ForegroundColor Yellow

  $estado = 'timeout'
  $statusOut = ''
  for ($i = 0; $i -lt $MaxPolls; $i++) {
    Start-Sleep -Seconds $PollSeconds
    $statusOut = uv run --native-tls python tests/video_cli.py status $taskId 2>&1 | Out-String
    Write-Host ("[{0}/{1}] {2}" -f ($i + 1), $MaxPolls, ($statusOut.Trim() -split "`n")[0])
    if ($statusOut -match 'completado|falló|expirado') {
      if ($statusOut -match '✅') { $estado = 'completed' }
      elseif ($statusOut -match '⌛') { $estado = 'expired' }
      else { $estado = 'failed' }
      break
    }
  }

  $fichero = ([regex]::Match($statusOut, 'Fichero local: (.+)')).Groups[1].Value.Trim()
  $coste = ([regex]::Match($statusOut, 'Coste[^\n]*')).Value.Trim()
  $results += [pscustomobject]@{ Provider = $p; TaskId = $taskId; Estado = $estado; Fichero = $fichero; Coste = $coste }
  Write-Host $statusOut
}

Write-Host "`n=== Resumen ===" -ForegroundColor Cyan
$results | Format-Table -AutoSize
Write-Host 'Los costes quedan registrados en output/generations.jsonl (kind="video").'
