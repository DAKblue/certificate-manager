$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $projectRoot

$venv = Join-Path $projectRoot '.venv'
$deploy = Join-Path $venv 'Scripts\pyside6-deploy.exe'
$spec = Join-Path $projectRoot 'pysidedeploy.spec'
if (-not (Test-Path -LiteralPath $deploy)) {
    throw '找不到打包工具。请先安装 requirements-dev.txt 中的依赖。'
}

$env:VIRTUAL_ENV = (Resolve-Path -LiteralPath $venv).Path
$env:NUITKA_CACHE_DIR = Join-Path $projectRoot 'build\nuitka-cache'
$buildTemp = Join-Path $projectRoot 'build\temp'
New-Item -ItemType Directory -Path $buildTemp -Force | Out-Null
$env:TEMP = $buildTemp
$env:TMP = $buildTemp
$dist = Join-Path $projectRoot 'dist'
New-Item -ItemType Directory -Path $dist -Force | Out-Null
$licenseDir = Join-Path $dist 'licenses'
New-Item -ItemType Directory -Path $licenseDir -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $projectRoot 'desktop_ui\assets\fonts\LICENSE.txt') -Destination (Join-Path $licenseDir 'HarmonyOS-Sans.txt')

try {
    & $deploy --config-file $spec
    if ($LASTEXITCODE -ne 0) {
        throw "桌面程序构建失败，退出码：$LASTEXITCODE"
    }
}
finally {
    if (Test-Path -LiteralPath $spec) {
        $specText = [System.IO.File]::ReadAllText($spec)
        $specText = [regex]::Replace($specText, '(?m)^python_path\s*=.*$', 'python_path =')
        $specText = [regex]::Replace($specText, '(?m)[ \t]+(?=\r?$)', '')
        $specText = $specText.TrimEnd() + "`n"
        [System.IO.File]::WriteAllText($spec, $specText, [System.Text.UTF8Encoding]::new($false))
    }
}

$built = Join-Path $dist 'CertificateManager.exe'
if (-not (Test-Path -LiteralPath $built)) {
    throw "构建工具没有生成预期文件：$built"
}
$candidateDir = Join-Path $projectRoot 'release-candidate'
New-Item -ItemType Directory -Path $candidateDir -Force | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$candidate = Join-Path $candidateDir ("证件管家-更新-$stamp.exe")
Move-Item -LiteralPath $built -Destination $candidate

$running = @(Get-Process -ErrorAction SilentlyContinue | Where-Object {
    $_.ProcessName -eq 'CertificateManager' -or $_.ProcessName -like '证件管家*'
})
if ($running.Count -gt 0) {
    Write-Warning '检测到正在运行的证件管家进程。为避免中断使用中的程序，旧版未替换。关闭程序后运行 promote_release.ps1。'
    Get-Item -LiteralPath $candidate | Select-Object FullName, Length, LastWriteTime | Format-List
    exit 0
}

& (Join-Path $projectRoot 'promote_release.ps1')
