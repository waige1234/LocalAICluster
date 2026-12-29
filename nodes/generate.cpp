// Shared, bounded decoder for independent jobs. Inputs come only from the
// authenticated node service. Never load plugins or accept remote file names.
#include "llama.h"
#include <memory>
#include <string>
#include <vector>

static std::string generate(const char * path, int threads, int steps, const std::string & prompt) {
    if (threads < 1 || steps < 1 || steps > 64 || prompt.empty() || prompt.size() > 4096) return {};
    static const bool initialized = [] { llama_backend_init(); return true; }();
    (void) initialized;
    auto mp = llama_model_default_params();
    mp.n_gpu_layers = 0;
    std::unique_ptr<llama_model, decltype(&llama_model_free)> model(
        llama_model_load_from_file(path, mp), llama_model_free);
    if (!model) return {};
    auto vocab = llama_model_get_vocab(model.get());
    std::vector<llama_token> tokens(448);
    int count = llama_tokenize(vocab, prompt.data(), (int) prompt.size(), tokens.data(), 448, true, true);
    if (count <= 0 || count > 448) return {};
    auto cp = llama_context_default_params();
    cp.n_ctx = 512;
    cp.n_threads = cp.n_threads_batch = threads;
    std::unique_ptr<llama_context, decltype(&llama_free)> ctx(
        llama_init_from_model(model.get(), cp), llama_free);
    if (!ctx) return {};
    std::unique_ptr<llama_batch_ext, decltype(&llama_batch_ext_free)> batch(
        llama_batch_ext_init(ctx.get()), llama_batch_ext_free);
    std::unique_ptr<llama_sampler, decltype(&llama_sampler_free)> sampler(
        llama_sampler_init_greedy(), llama_sampler_free);
    if (!batch || !sampler) return {};
    std::string answer;
    llama_pos pos = 0;
    for (int i = 0; i < steps; ++i) {
        llama_batch_ext_clear(batch.get());
        for (int j = 0; j < count; ++j) {
            int index = llama_batch_ext_add_token(batch.get(), 0, tokens[j]);
            if (index < 0) return {};
            llama_batch_ext_set_pos(batch.get(), index, &pos);
            ++pos;
            if (j == count - 1) llama_batch_ext_set_output_logits(batch.get(), index, true);
        }
        if (llama_process(ctx.get(), LLAMA_PROCESS_TYPE_DECODE, batch.get())) return {};
        auto token = llama_sampler_sample(sampler.get(), ctx.get(), -1);
        if (llama_vocab_is_eog(vocab, token)) break;
        char buf[256];
        int n = llama_token_to_piece(vocab, token, buf, sizeof buf, 0, true);
        if (n < 0) return {};
        answer.append(buf, n);
        tokens[0] = token;
        count = 1;
    }
    return answer;
}

#ifdef __ANDROID__
#include <jni.h>
extern "C" JNIEXPORT jbyteArray JNICALL
Java_org_localaicluster_worker_Peer_generate(JNIEnv *env, jobject, jstring file,
                                             jint threads, jint steps, jbyteArray input) {
    const char * path = env->GetStringUTFChars(file, nullptr);
    if (!path) return nullptr;
    std::string model(path);
    env->ReleaseStringUTFChars(file, path);
    std::string prompt(env->GetArrayLength(input), '\0');
    env->GetByteArrayRegion(input, 0, (jsize)prompt.size(), (jbyte*) prompt.data());
    try {
        auto answer = generate(model.c_str(), threads, steps, prompt);
        auto result = env->NewByteArray((jsize)answer.size());
        if (result) env->SetByteArrayRegion(result, 0, (jsize)answer.size(), (const jbyte*)answer.data());
        return result;
    } catch (...) { return nullptr; }
}
#else
#include <fcntl.h>
#include <io.h>
#include <cstdio>
int main(int argc, char **argv) {
    if (argc != 3) return 2;
    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
    char input[4097];
    auto n = fread(input, 1, sizeof input, stdin);
    auto result = generate("smol.gguf", atoi(argv[1]), atoi(argv[2]), std::string(input, n));
    if (result.empty()) return 3;
    return fwrite(result.data(), 1, result.size(), stdout) == result.size() ? 0 : 4;
}
#endif
