# Windows: arranca FacturaLocal (solo 127.0.0.1) y abre la página. Cierra esta ventana para parar.
# Uso: clic derecho > "Ejecutar con PowerShell", o:  powershell -ExecutionPolicy Bypass -File scripts\iniciar.ps1
Set-Location (Join-Path $PSScriptRoot "..")
$port = if ($env:PORT) { $env:PORT } else { 8765 }
$port = & ".venv\Scripts\python.exe" scripts\puerto_libre.py $port   # salta puertos ocupados por otros programas
$api = Start-Process -FilePath ".venv\Scripts\python.exe" -ArgumentList "-m", "facturalocal", "servir", "--puerto", $port -PassThru -NoNewWindow
for ($i = 0; $i -lt 40; $i++) {
  try { Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:$port/v1/salud" | Out-Null; break } catch { Start-Sleep -Milliseconds 250 }
}
Start-Process "http://127.0.0.1:$port/"
Write-Host "FacturaLocal en http://127.0.0.1:$port/ (nada sale de este equipo). Cierra esta ventana para parar."
Wait-Process -Id $api.Id
