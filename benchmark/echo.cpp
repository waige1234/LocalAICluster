// One client, 512 KiB per direction and a hard on-device deadline.
#include <arpa/inet.h>
#include <errno.h>
#include <netinet/tcp.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

static unsigned char payload[512 * 1024];

static bool transfer(int fd, unsigned char *data, size_t size, bool sending) {
    while (size) {
        ssize_t n = sending ? send(fd, data, size, MSG_NOSIGNAL) : recv(fd, data, size, 0);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return false;
        size -= static_cast<size_t>(n);
        data += n;
    }
    return true;
}

static bool exchange(int fd) {
    constexpr char magic[] = "LocalAICluster/1\n";
    constexpr size_t length = sizeof(magic) - 1;
    if (!transfer(fd, payload, length, false) || memcmp(payload, magic, length) ||
        !transfer(fd, payload, length, true)) return false;
    for (unsigned char i = 0; i < 12; ++i) {
        if (!transfer(fd, payload, 1, false) || payload[0] != i ||
            !transfer(fd, payload, 1, true)) return false;
    }
    // ARM64 Bionic requires at least 64-byte TLS alignment for static binaries.
    alignas(64) static thread_local unsigned char control = '+';
    return transfer(fd, payload, sizeof(payload), false) &&
           transfer(fd, &control, 1, true) &&
           transfer(fd, &control, 1, false) && control == '?' &&
           transfer(fd, payload, sizeof(payload), true);
}

int main() {
    alarm(15);
    sockaddr_in target{};
    target.sin_family = AF_INET;
    target.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    target.sin_port = htons(50053);
    const int listener = socket(AF_INET, SOCK_STREAM | SOCK_CLOEXEC, 0);
    const int yes = 1;
    if (listener < 0 ||
        setsockopt(listener, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes)) ||
        bind(listener, reinterpret_cast<sockaddr *>(&target), sizeof(target)) ||
        listen(listener, 1) || write(STDOUT_FILENO, "READY\n", 6) != 6) return 1;
    const int peer = accept(listener, nullptr, nullptr);
    close(listener);
    if (peer < 0 || setsockopt(peer, IPPROTO_TCP, TCP_NODELAY, &yes, sizeof(yes))) return 2;
    bool ok = exchange(peer);
    close(peer);
    return ok ? 0 : 3;
}
