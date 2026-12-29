#include <jni.h>
#include <unistd.h>
#include <arpa/inet.h>
#include <cerrno>
#include <cstdlib>
#include <sys/socket.h>
#include "ggml-backend.h"
#include "ggml-rpc.h"

// GGML_RPC_NO_COMM is a client setting in the pinned upstream revision.
// Also restrict every socket opened by the linked static worker code, including
// attempts to open a collective listener or connect to a second server.
extern "C" int __real_bind(int, const sockaddr *, socklen_t);

extern "C" int __wrap_bind(int fd, const sockaddr *address, socklen_t length) {
    if (address && length == sizeof(sockaddr_in) && address->sa_family == AF_INET) {
        const auto *ipv4 = reinterpret_cast<const sockaddr_in *>(address);
        if (ntohl(ipv4->sin_addr.s_addr) == INADDR_LOOPBACK && ntohs(ipv4->sin_port) == 50052) {
            return __real_bind(fd, address, length);
        }
    }
    errno = EACCES;
    return -1;
}

extern "C" int __wrap_connect(int, const sockaddr *, socklen_t) {
    errno = EACCES;
    return -1;
}

// The pinned RPC server blocks until failure. Its lifetime is confined
// to the app's dedicated Android service process.
extern "C" JNIEXPORT void JNICALL
Java_org_localaicluster_worker_NodeService_runCpu(JNIEnv *, jobject, jint threads) {
    if (threads < 1 || threads > sysconf(_SC_NPROCESSORS_ONLN) || threads > GGML_MAX_N_THREADS || setenv("GGML_RPC_NO_COMM", "1", 1) != 0) return;
    // CPU and RPC are statically linked. Do not search for external plugins.
    if (!ggml_backend_reg_by_name("CPU")) return;
    auto cpu = ggml_backend_dev_by_type(GGML_BACKEND_DEVICE_TYPE_CPU);
    if (cpu && ggml_backend_dev_type(cpu) == GGML_BACKEND_DEVICE_TYPE_CPU) {
        ggml_backend_rpc_start_server("127.0.0.1:50052", nullptr,
            static_cast<size_t>(threads), 1, &cpu);
    }
}
