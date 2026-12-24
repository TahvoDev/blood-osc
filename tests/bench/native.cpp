#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <lo/lo.h>
#include "osc/OscOutboundPacketStream.h"
#include "osc/OscReceivedElements.h"

static int via_liblo(int i) {
    lo_message m = lo_message_new();
    if (lo_message_add(m, "ifs", i, 0.5, "gain")) std::abort();
    size_t size;
    void *wire = lo_message_serialise(m, "/mix", nullptr, &size);
    lo_message decoded = lo_message_deserialise(wire, size, nullptr);
    if (!decoded || std::strcmp(static_cast<char *>(wire), "/mix") ||
        std::strcmp(lo_message_get_types(decoded), "ifs")) std::abort();
    lo_arg **a = lo_message_get_argv(decoded);
    int n;
    float f;
    std::memcpy(&n, a[0], sizeof n);
    std::memcpy(&f, a[1], sizeof f);
    if (f != 0.5f || std::strcmp(reinterpret_cast<char *>(a[2]), "gain")) std::abort();
    lo_message_free(decoded);
    std::free(wire);
    lo_message_free(m);
    return n;
}

static int via_oscpack(int i) {
    alignas(8) char buffer[128];
    osc::OutboundPacketStream out(buffer, sizeof buffer);
    out << osc::BeginMessage("/mix") << i << 0.5f << "gain" << osc::EndMessage;
    osc::ReceivedMessage msg(osc::ReceivedPacket(out.Data(), out.Size()));
    osc::int32 n;
    float f;
    const char *s;
    msg.ArgumentStream() >> n >> f >> s >> osc::EndMessage;
    if (std::strcmp(msg.AddressPattern(), "/mix") || f != 0.5f ||
        std::strcmp(s, "gain")) std::abort();
    return n;
}

int main(int argc, char **argv) {
    if (argc != 2) return 1;
    auto run = std::strcmp(argv[1], "liblo") == 0 ? via_liblo : via_oscpack;
    long long sum = 0;
    for (int i = 0; i < 1000000; ++i) sum += run(i);
    std::printf("%lld\n", sum);
}
