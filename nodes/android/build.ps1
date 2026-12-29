# Build the pinned RPC worker and minimal greedy decoder. No SDK downloads.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string] $Sdk,
    [string] $NdkVersion = '27.2.12479018',
    [string] $CMakeVersion = '4.1.1',
    [ValidateRange(1, 3)][int] $Jobs = 2
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path "$PSScriptRoot/../..").Path
$commit = '7b923e60af99239b876f33c192b736623ab573cf'
$source = (Resolve-Path "$root/.private/llama.cpp-$commit").Path
$build = "$root/.private/android-build"
$toolchain = (Resolve-Path "$Sdk/ndk/$NdkVersion/build/cmake/android.toolchain.cmake").Path
$cmake = (Resolve-Path "$Sdk/cmake/$CMakeVersion/bin/cmake.exe").Path
$ninja = (Resolve-Path "$Sdk/cmake/$CMakeVersion/bin/ninja.exe").Path
$oldTemp, $oldTmp = $env:TEMP, $env:TMP
try {
    $env:TEMP = $env:TMP = (New-Item -Type Directory -Force "$build/.tmp").FullName
    $configure = @(
        '-G', 'Ninja', '-S', $source, '-B', $build,
        "-DCMAKE_MAKE_PROGRAM=$ninja", "-DCMAKE_TOOLCHAIN_FILE=$toolchain",
        '-DCMAKE_BUILD_TYPE=Release', '-DANDROID_ABI=arm64-v8a',
        '-DANDROID_PLATFORM=android-28', '-DANDROID_STL=c++_static',
        '-DBUILD_SHARED_LIBS=OFF', '-DGGML_RPC=ON', '-DGGML_NATIVE=OFF',
        '-DGGML_OPENMP=OFF', '-DGGML_LLAMAFILE=OFF', '-DLLAMA_OPENSSL=OFF',
        '-DLLAMA_BUILD_TESTS=OFF', '-DLLAMA_BUILD_SERVER=OFF',
        '-DLLAMA_BUILD_APP=OFF', '-DLLAMA_BUILD_EXAMPLES=ON',
        '-DLLAMA_BUILD_TOOLS=ON', "-DLLAMA_BUILD_COMMIT=$commit"
    )
    & $cmake @configure
    if ($LASTEXITCODE) { throw 'Android CMake configuration failed' }
    & $cmake --build $build --target ggml-rpc-server llama-simple --parallel $Jobs
    if ($LASTEXITCODE) { throw 'Android native build failed' }
} finally {
    $env:TEMP, $env:TMP = $oldTemp, $oldTmp
}
