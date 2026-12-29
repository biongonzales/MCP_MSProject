# Instala o actualiza el MCP de MS Project en Windows.
# Uso:  irm https://raw.githubusercontent.com/biongonzales/MCP_MSProject/main/instalar.ps1 | iex
# Carpeta distinta: definir $env:MCP_DESTINO antes de ejecutar.
# (Texto sin tildes para que Windows PowerShell 5.1 lo lea igual en cualquier equipo.)

$ErrorActionPreference = "Stop"
$Repo = "https://github.com/biongonzales/MCP_MSProject"
$Destino = if ($env:MCP_DESTINO) { $env:MCP_DESTINO } else { "C:\mcp\msproject-mcp" }

function Buscar-Python {
    foreach ($candidato in @(@("py", "-3"), @("python"), @("python3"))) {
        $exe = $candidato[0]
        if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
        $previo = @($candidato | Select-Object -Skip 1)
        $ruta = $null
        try {
            $ErrorActionPreference = "Continue"
            $ruta = & $exe @previo -c "import sys; print(sys.executable if sys.version_info >= (3, 10) else '')" 2>$null
        } catch { }
        finally { $ErrorActionPreference = "Stop" }
        if ($ruta) { return "$ruta".Trim() }
    }
    return $null
}

function Ejecutar([string]$Programa, [string[]]$Argumentos) {
    $ErrorActionPreference = "Continue"
    & $Programa @Argumentos
    if ($LASTEXITCODE -ne 0) { throw "Fallo: $Programa $($Argumentos -join ' ')" }
}

# Agrega o reemplaza la entrada ms-project sin tocar los demas servidores.
function Actualizar-Config([string]$Archivo, [string]$Python, [string]$Servidor) {
    $config = [pscustomobject]@{}
    if (Test-Path $Archivo) {
        $texto = Get-Content -Path $Archivo -Raw -Encoding UTF8
        if ($texto -and $texto.Trim()) {
            try { $config = $texto | ConvertFrom-Json }
            catch { Write-Warning "No se modifico $Archivo : su JSON no es valido."; return $false }
        }
        Copy-Item $Archivo "$Archivo.respaldo-$(Get-Date -Format yyyyMMdd-HHmmss)"
    }
    if (-not $config.mcpServers) {
        $config | Add-Member -NotePropertyName mcpServers -NotePropertyValue ([pscustomobject]@{}) -Force
    }
    $entrada = [pscustomobject]@{ command = $Python; args = @($Servidor) }
    $config.mcpServers | Add-Member -NotePropertyName "ms-project" -NotePropertyValue $entrada -Force
    New-Item -ItemType Directory -Force (Split-Path $Archivo) | Out-Null
    # Sin BOM: con BOM, Claude Desktop puede no leer el JSON.
    [IO.File]::WriteAllText($Archivo, ($config | ConvertTo-Json -Depth 30), (New-Object Text.UTF8Encoding($false)))
    return $true
}

function Instalar-Mcp {
    if ($env:OS -ne "Windows_NT") { throw "Este instalador es solo para Windows." }
    if (-not (Test-Path "Registry::HKEY_CLASSES_ROOT\MSProject.Application")) {
        Write-Warning "No se detecto MS Project de escritorio. Se instala igual, pero no funcionara sin el."
    }

    Write-Host "1/5 Python..."
    $python = Buscar-Python
    if (-not $python) {
        if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
            throw "Instale Python 3.10+ desde https://www.python.org/downloads/ y repita."
        }
        Ejecutar "winget" @("install", "--id", "Python.Python.3.12", "-e", "--scope", "user",
                            "--accept-package-agreements", "--accept-source-agreements")
        $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                    [Environment]::GetEnvironmentVariable("Path", "User")
        $python = Buscar-Python
        if (-not $python) { throw "Python se instalo. Abra un PowerShell nuevo y repita." }
    }

    Write-Host "2/5 Descarga en $Destino ..."
    $git = Get-Command git -ErrorAction SilentlyContinue
    if ($git -and (Test-Path "$Destino\.git")) {
        Ejecutar "git" @("-C", $Destino, "pull", "--ff-only")
    } elseif ($git -and -not (Test-Path $Destino)) {
        Ejecutar "git" @("clone", "$Repo.git", $Destino)
    } else {
        $temporal = Join-Path ([IO.Path]::GetTempPath()) ([Guid]::NewGuid().ToString())
        New-Item -ItemType Directory $temporal | Out-Null
        Invoke-WebRequest "$Repo/archive/refs/heads/main.zip" -OutFile "$temporal\mcp.zip" -UseBasicParsing
        Expand-Archive "$temporal\mcp.zip" "$temporal\x"
        New-Item -ItemType Directory -Force $Destino | Out-Null
        Copy-Item "$((Get-ChildItem "$temporal\x" -Directory)[0].FullName)\*" $Destino -Recurse -Force
        Remove-Item $temporal -Recurse -Force
    }

    Write-Host "3/5 Dependencias..."
    $venvPython = "$Destino\.venv\Scripts\python.exe"
    if (-not (Test-Path $venvPython)) { Ejecutar $python @("-m", "venv", "$Destino\.venv") }
    Ejecutar $venvPython @("-m", "pip", "install", "-q", "-r", "$Destino\requirements.txt")

    Write-Host "4/5 Comprobacion del servidor..."
    Push-Location $Destino
    try { Ejecutar $venvPython @("-c", "import server; print('Servidor OK')") }
    finally { Pop-Location }

    Write-Host "5/5 Registro en Claude..."
    $carpetas = @("$env:APPDATA\Claude")
    $carpetas += Get-ChildItem "$env:LOCALAPPDATA\Packages" -Filter "Claude_*" -Directory -ErrorAction SilentlyContinue |
        ForEach-Object { "$($_.FullName)\LocalCache\Roaming\Claude" }
    foreach ($carpeta in $carpetas) {
        $archivo = "$carpeta\claude_desktop_config.json"
        if (Actualizar-Config $archivo $venvPython "$Destino\server.py") { Write-Host "  Claude Desktop: $archivo" }
    }
    if (Get-Command claude -ErrorAction SilentlyContinue) {
        $ErrorActionPreference = "Continue"
        claude mcp remove --scope user ms-project 2>$null | Out-Null
        claude mcp add --scope user ms-project -- $venvPython "$Destino\server.py"
        if ($LASTEXITCODE -ne 0) { Write-Warning "No se pudo registrar en Claude Code." }
        $ErrorActionPreference = "Stop"
    }

    Write-Host ""
    Write-Host "Listo. Cierre Claude Desktop (icono junto al reloj, Salir) y vuelva a abrirlo."
}

if (-not $env:MCP_SOLO_FUNCIONES) { Instalar-Mcp }
