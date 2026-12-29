# Run in an x64 Native Tools shell with CMake and Ninja.
param([switch]$CPU, [ValidateRange(1,16)][int]$Jobs=3,
      [ValidatePattern('^(native|[0-9]+)$')][string]$Architecture='native',
      [switch]$WorkerOnly)
$ErrorActionPreference='Stop'
Push-Location "$PSScriptRoot/../.."
try {
    $name = python scripts/fetch_runtime.py
    if ($LASTEXITCODE -ne 0) {throw 'Source verification failed'}
    $dir = if ($CPU) {'.private/cpu'} else {'.private/windows'}
    $mode = if ($CPU) {'OFF'} else {'ON'}
    $extra = if ($CPU) {
        '-DGGML_NATIVE=OFF','-DGGML_AVX2=OFF','-DGGML_FMA=OFF','-DGGML_F16C=OFF','-DGGML_AVX=OFF','-DBUILD_SHARED_LIBS=OFF'
    } else { "-DCMAKE_CUDA_ARCHITECTURES=$Architecture" }
    cmake -S ".private/$name" -B $dir -G Ninja -DCMAKE_BUILD_TYPE=Release -DGGML_RPC=ON "-DGGML_CUDA=$mode" -DLLAMA_OPENSSL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_USE_PREBUILT_UI=OFF -DLLAMA_BUILD_UI=OFF -DLLAMA_BUILD_APP=OFF -DGGML_CCACHE=OFF -DLLAMA_SUBPROCESS=OFF @extra
    if ($LASTEXITCODE -ne 0) {throw 'CMake configuration failed'}
    $targets = @('ggml-rpc-server')
    if (!$WorkerOnly) { $targets += 'llama-server','llama-completion','llama-bench' }
    cmake --build $dir --parallel $Jobs --target @targets
    if ($LASTEXITCODE -ne 0) {throw 'Build failed'}
} finally {Pop-Location}
