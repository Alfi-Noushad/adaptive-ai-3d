param(
    [int]$FrontendPort = 5173,
    [int]$BackendPort = 8000,
    [int]$AiPort = 8001,
    [int]$MeshPort = 8002
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$python = Join-Path $root '.main\Scripts\python.exe'
$frontend = Join-Path $root 'frontend'
$logs = Join-Path $root 'logs'
$processes = [System.Collections.Generic.List[System.Diagnostics.Process]]::new()
$previousEnvironment = @{}

function Set-AppEnvironment {
    param([string]$Name, [string]$Value)

    if (-not $previousEnvironment.ContainsKey($Name)) {
        $previousEnvironment[$Name] = [Environment]::GetEnvironmentVariable($Name, 'Process')
    }
    [Environment]::SetEnvironmentVariable($Name, $Value, 'Process')
}

function Start-AppService {
    param(
        [string]$Name,
        [string]$Executable,
        [string]$Arguments,
        [string]$WorkingDirectory
    )

    $process = Start-Process -FilePath $Executable -ArgumentList $Arguments `
        -WorkingDirectory $WorkingDirectory -NoNewWindow -PassThru `
        -RedirectStandardOutput (Join-Path $logs "$Name.log") `
        -RedirectStandardError (Join-Path $logs "$Name-error.log")
    $processes.Add($process)
    Write-Host "Started $Name (logs/$Name.log)"
    return $process
}

function Wait-AppService {
    param(
        [System.Diagnostics.Process]$Process,
        [string]$Name,
        [string]$Url
    )

    $deadline = (Get-Date).AddSeconds(90)
    while ((Get-Date) -lt $deadline) {
        $Process.Refresh()
        if ($Process.HasExited) {
            $errorLog = Join-Path $logs "$Name-error.log"
            $details = if (Test-Path $errorLog) { Get-Content $errorLog -Raw } else { '' }
            throw "$Name stopped during startup. $details"
        }

        try {
            $response = Invoke-WebRequest -UseBasicParsing -Uri $Url -TimeoutSec 2
            if ($response.StatusCode -eq 200) {
                Write-Host "Ready: $Url"
                return
            }
        } catch {
            Start-Sleep -Seconds 1
        }
    }

    throw "$Name did not become ready at $Url. Check logs/$Name.log."
}

try {
    $uv = Get-Command uv -ErrorAction SilentlyContinue
    $npm = Get-Command npm.cmd -ErrorAction SilentlyContinue
    $node = Get-Command node.exe -ErrorAction SilentlyContinue
    if (-not $node) {
        throw 'Node.js is required. Install Node.js 18 or newer, then rerun this script.'
    }

    $pythonReady = $false
    if (Test-Path $python) {
        & $python -c 'import fastapi, httpx, sqlalchemy, uvicorn, pymeshlab, trimesh' 2>$null
        $pythonReady = $LASTEXITCODE -eq 0
    }
    if (-not $pythonReady) {
        if (-not $uv) {
            throw 'Python dependencies are missing. Install uv (py -m pip install --user uv), then rerun this script.'
        }
        & $uv.Source venv --allow-existing --python 3.10 (Join-Path $root '.main')
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the project Python environment.' }
        & $uv.Source pip install --python $python -r (Join-Path $root 'requirements.txt')
        if ($LASTEXITCODE -ne 0) { throw 'Could not install the project Python dependencies.' }
    }

    $vite = Join-Path $frontend 'node_modules\vite\bin\vite.js'
    if (-not (Test-Path $vite)) {
        if (-not $npm) {
            throw 'Frontend dependencies are missing. Install Node.js 18 or newer (including npm), then rerun this script.'
        }
        & $npm.Source --prefix $frontend ci --no-audit --no-fund
        if ($LASTEXITCODE -ne 0) { throw 'Could not install the frontend dependencies.' }
    }

    New-Item -ItemType Directory -Force -Path $logs, (Join-Path $root 'storage') | Out-Null

    $storage = Join-Path $root 'storage'
    $rootForUrl = $root.Replace('\', '/')
    Set-AppEnvironment 'DATABASE_URL' "sqlite:///$rootForUrl/meshgen.db"
    Set-AppEnvironment 'MESH_STORAGE_ROOT' $storage
    Set-AppEnvironment 'AI_PROJECT_ROOT' $root
    Set-AppEnvironment 'AI_SERVICE_URL' "http://127.0.0.1:$AiPort"
    Set-AppEnvironment 'MESH_SERVICE_URL' "http://127.0.0.1:$MeshPort"
    Set-AppEnvironment 'VITE_API_BASE_URL' "http://localhost:$BackendPort"

    $aiDir = Join-Path $root 'AI'
    $backendDir = Join-Path $root 'backend'
    $pythonArgs = '-m uvicorn '
    $aiProcess = Start-AppService 'ai' $python `
        ($pythonArgs + 'service:app --app-dir "' + $aiDir + '" --host 127.0.0.1 --port ' + $AiPort) $root
    $meshProcess = Start-AppService 'mesh' $python `
        ($pythonArgs + 'mesh.api.main:app --host 127.0.0.1 --port ' + $MeshPort) $root
    $backendProcess = Start-AppService 'backend' $python `
        ($pythonArgs + 'app.main:app --app-dir "' + $backendDir + '" --host 127.0.0.1 --port ' + $BackendPort) $root
    $frontendProcess = Start-AppService 'frontend' $node.Source `
        ('"' + $vite + '" --host 127.0.0.1 --port ' + $FrontendPort) $frontend

    Write-Host 'Waiting for services...'
    Wait-AppService $aiProcess 'ai' "http://127.0.0.1:$AiPort/health"
    Wait-AppService $meshProcess 'mesh' "http://127.0.0.1:$MeshPort/health"
    Wait-AppService $backendProcess 'backend' "http://127.0.0.1:$BackendPort/health"
    Wait-AppService $frontendProcess 'frontend' "http://127.0.0.1:$FrontendPort/"

    Write-Host ''
    Write-Host "Application ready: http://localhost:$FrontendPort"
    Write-Host "Backend API docs:  http://localhost:$BackendPort/docs"
    Write-Host 'Press Ctrl+C to stop all services.'
    while ($true) {
        foreach ($process in $processes) {
            $process.Refresh()
            if ($process.HasExited) {
                throw "A service stopped unexpectedly. Check the logs folder."
            }
        }
        Start-Sleep -Seconds 2
    }
} finally {
    foreach ($process in $processes) {
        $process.Refresh()
        if (-not $process.HasExited) {
            Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
        }
    }
    foreach ($name in $previousEnvironment.Keys) {
        [Environment]::SetEnvironmentVariable($name, $previousEnvironment[$name], 'Process')
    }
}
