$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$dist = Join-Path $projectRoot 'dist'
$candidateDir = Join-Path $projectRoot 'release-candidate'
$release = Join-Path $dist '证件管家.exe'

$running = @(Get-Process -ErrorAction SilentlyContinue | Where-Object {
    $_.ProcessName -eq 'CertificateManager' -or $_.ProcessName -like '证件管家*'
})
if ($running.Count -gt 0) {
    $ids = ($running | Select-Object -ExpandProperty Id) -join ', '
    throw "证件管家仍在运行（进程：$ids）。请先从应用窗口正常退出，再重新运行此脚本。程序不会自动结束运行中的应用。"
}

$candidate = Get-ChildItem -LiteralPath $candidateDir -Filter '证件管家-更新-*.exe' -File -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 1
if (-not $candidate) {
    throw '没有待发布的修正版。请先运行 build_release.ps1。'
}
New-Item -ItemType Directory -Path $dist -Force | Out-Null

if (Test-Path -LiteralPath $release) {
    $backup = Join-Path $dist ('证件管家.previous-' + [guid]::NewGuid().ToString('N') + '.exe')
    [System.IO.File]::Replace($candidate.FullName, $release, $backup, $true)
    if (Test-Path -LiteralPath $backup) {
        Remove-Item -LiteralPath $backup -Force
    }
}
else {
    [System.IO.File]::Move($candidate.FullName, $release)
}

Get-Item -LiteralPath $release | Select-Object FullName, Length, LastWriteTime | Format-List