param([switch]$ReuseNative,[switch]$Checks,[switch]$SideBySide)
$ErrorActionPreference = 'Stop'
Push-Location "$PSScriptRoot/../../.."
try {
    if (!$ReuseNative) {
        python -B -X utf8 -m nodes.windows.desktop.native
        if ($LASTEXITCODE) {throw 'Native build failed'}
    }
    $cpu=(Resolve-Path .private/desktop/build/bin/ggml-rpc-server.exe).Path
    $vswhere="$([Environment]::GetFolderPath('ProgramFilesX86'))\Microsoft Visual Studio\Installer\vswhere.exe"
    $csc=& $vswhere -products '*' -find 'MSBuild\Current\Bin\Roslyn\csc.exe' | Select-Object -First 1
    if (!$csc) {throw 'Visual Studio Roslyn compiler required'}
    $out=New-Item -ItemType Directory -Force -Path $(if($SideBySide){'dist/network'}else{'dist'})
    $src=(Get-ChildItem "$PSScriptRoot/*.cs").FullName
    $notices = '.private/desktop/notices.txt'
    $llama=(Get-Item '.private/desktop/llama.cpp-7b923e60af99239b876f33c192b736623ab573cf').FullName
    $notice=Get-Content "$llama/ggml/src/ggml-cpu/llamafile/sgemm.cpp" -TotalCount 21
    @("LocalAICluster", (Get-Content LICENSE -Raw), 'llama.cpp v1.2.0', (Get-Content "$llama/LICENSE" -Raw), $notice) | Set-Content -LiteralPath $notices -Encoding UTF8
    $options=@('/nologo','/langversion:7.3','/platform:x64','/optimize+','/deterministic','/codepage:65001','/r:System.Security.dll','/r:System.Web.Extensions.dll','/r:System.Windows.Forms.dll','/r:System.Drawing.dll','/r:System.Core.dll',"/resource:$cpu,CPU","/resource:.private/desktop/build/bin/task.exe,Task","/resource:$notices,Notices")
    & "$PSScriptRoot/icon.ps1" "$PWD/.private/desktop/node.ico"
    $options+=@("/win32icon:.private/desktop/node.ico","/win32manifest:$PSScriptRoot/app.manifest")
    if ($Checks) {
        & $csc @options /target:exe /main:LocalAICluster.Checks /out:.private/desktop/tests.exe @src "$PSScriptRoot/checks/Checks.cs"
    } else {
        & $csc @options /target:winexe "/out:$out\LocalAICluster-Node.exe" @src
    }
    if ($LASTEXITCODE) {throw 'Desktop build failed'}
} finally {Pop-Location}
