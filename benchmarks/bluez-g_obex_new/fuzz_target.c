#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <stdio.h>
#include <glib.h>
#include "gobex/gobex.h"

static void dummy_request_handler(GObex *obex, GObexPacket *req, gpointer user_data) {
    g_obex_send_rsp(obex, G_OBEX_RSP_SUCCESS, NULL, G_OBEX_HDR_INVALID);
}

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
    if (size < 1 + 2 * sizeof(gssize) + 1) {
        return 0;
    }

    char filename[] = "/tmp/fuzz-XXXXXX";
    int fd = mkstemp(filename);
    if (fd == -1) {
        return 0;
    }

    const uint8_t *current_data = data;
    size_t remaining_size = size;

    GObexTransportType transport_type = (*current_data % 2 == 0) ? G_OBEX_TRANSPORT_STREAM : G_OBEX_TRANSPORT_PACKET;
    current_data++;
    remaining_size--;

    gssize rx_mtu;
    memcpy(&rx_mtu, current_data, sizeof(gssize));
    current_data += sizeof(gssize);
    remaining_size -= sizeof(gssize);

    gssize tx_mtu;
    memcpy(&tx_mtu, current_data, sizeof(gssize));
    current_data += sizeof(gssize);
    remaining_size -= sizeof(gssize);

    if (remaining_size > 0) {
        write(fd, current_data, remaining_size);
    }
    lseek(fd, 0, SEEK_SET);

    GIOChannel *io = g_io_channel_unix_new(fd);
    if (io == NULL) {
        close(fd);
        unlink(filename);
        return 0;
    }
    g_io_channel_set_close_on_unref(io, TRUE);

    GObex *obex = g_obex_new(io, transport_type, rx_mtu, tx_mtu);
    if (obex == NULL) {
        g_io_channel_unref(io);
        unlink(filename);
        return 0;
    }

    g_obex_add_request_function(obex, G_OBEX_OP_CONNECT, dummy_request_handler, NULL);
    g_obex_add_request_function(obex, G_OBEX_OP_PUT, dummy_request_handler, NULL);
    g_obex_add_request_function(obex, G_OBEX_OP_GET, dummy_request_handler, NULL);
    g_obex_add_request_function(obex, G_OBEX_OP_SETPATH, dummy_request_handler, NULL);

    for (int i = 0; i < 10; ++i) {
        g_main_context_iteration(NULL, FALSE);
    }

    g_obex_unref(obex);
    g_io_channel_unref(io);
    unlink(filename);

    return 0;
}
