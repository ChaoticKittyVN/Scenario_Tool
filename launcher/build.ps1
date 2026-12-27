param(
    [string]$OutputPath = ""
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$source = Join-Path $PSScriptRoot "ScenarioToolLauncher.cs"
if (-not $OutputPath) {
    $OutputPath = Join-Path $repoRoot "ScenarioTool.exe"
}

$compilerCandidates = @(
    "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe",
    "$env:WINDIR\Microsoft.NET\Framework\v4.0.30319\csc.exe"
)
$compiler = $compilerCandidates |
    Where-Object { Test-Path -LiteralPath $_ } |
    Select-Object -First 1
if (-not $compiler) {
    throw "Windows C# compiler csc.exe was not found."
}

$compilerArgs = @(
    "/nologo",
    "/target:winexe",
    "/optimize+",
    "/platform:anycpu",
    "/reference:System.dll",
    "/reference:System.Windows.Forms.dll",
    "/out:$OutputPath",
    $source
)
& $compiler $compilerArgs
if ($LASTEXITCODE -ne 0) {
    throw "Launcher compilation failed with exit code $LASTEXITCODE."
}

$result = Get-Item -LiteralPath $OutputPath
Write-Output "Launcher created: $($result.FullName) ($($result.Length) bytes)"
