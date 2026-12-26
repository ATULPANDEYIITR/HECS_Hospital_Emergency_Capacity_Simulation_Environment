param(
    [int]$Port = 8080,
    [string]$BuildDirectory = "build"
)

$ErrorActionPreference = "Stop"
$RepositoryRoot = Split-Path -Parent $PSScriptRoot
$BuildPath = Join-Path $RepositoryRoot $BuildDirectory

if (-not (Get-Command cmake -ErrorAction SilentlyContinue)) {
    throw "CMake was not found. Install CMake 3.20 or newer and retry."
}
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "Python was not found. Install Python 3.10 or newer and retry."
}

cmake -S $RepositoryRoot -B $BuildPath -DCMAKE_BUILD_TYPE=Release -DHECS_BUILD_TESTS=ON
if ($LASTEXITCODE -ne 0) { throw "CMake configuration failed." }

cmake --build $BuildPath --config Release --parallel
if ($LASTEXITCODE -ne 0) { throw "HECS build failed." }

$Candidates = @(
    (Join-Path $BuildPath "Release\hecs_sim.exe"),
    (Join-Path $BuildPath "hecs_sim.exe"),
    (Join-Path $BuildPath "hecs_sim")
)
$Simulator = $Candidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
if (-not $Simulator) {
    throw "Could not locate the built hecs_sim executable under $BuildPath."
}

Write-Host "Starting HECS dashboard at http://127.0.0.1:$Port" -ForegroundColor Cyan
python (Join-Path $RepositoryRoot "app\server.py") --binary $Simulator --host 127.0.0.1 --port $Port
