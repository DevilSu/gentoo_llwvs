// ==============================================================================
// Project Gentoo LLWVS - Stage 2 (Phase 2.1 Full-Duplex & Phase 2.2 Half-Duplex)
// pluto_fullduplex_io.c: Low-Latency USB IIO Streamer (TX / RX / Full-Duplex)
//
// Supports:
//   -m fullduplex (default, Phase 2.1): Single-context concurrent TX + RX threads
//   -m tx         (Phase 2.2 OPi5 TX):  Dedicated half-duplex TX DMA only
//   -m rx         (Phase 2.2 PC RX):    Dedicated half-duplex RX DMA only
//   -p bytes      (Optional):           Clamp stdin/stdout pipe size via F_SETPIPE_SZ
//
//   stdin  (fd 0) -> interleaved int16_t (I, Q) -> TX DMA (cf-ad9361-dds-core-lpc)
//   stdout (fd 1) <- interleaved int16_t (I, Q) <- RX DMA (cf-ad9361-lpc)
// ==============================================================================

#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <getopt.h>
#include <iio.h>
#include <pthread.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

static volatile sig_atomic_t g_stop = 0;

static void handle_sig(int sig) {
    (void)sig;
    g_stop = 1;
}

typedef enum {
    IO_MODE_FULLDUPLEX = 0,
    IO_MODE_TX_ONLY    = 1,
    IO_MODE_RX_ONLY    = 2
} io_mode_t;

typedef struct {
    struct iio_buffer *tx_buf;
    struct iio_channel *tx_i;
    size_t buf_samples;
    uint64_t max_tx_samples;
    uint64_t total_tx_samples;
} tx_ctx_t;

typedef struct {
    struct iio_buffer *rx_buf;
    struct iio_channel *rx_i;
    size_t buf_samples;
    uint64_t max_rx_samples;
    uint64_t total_rx_samples;
} rx_ctx_t;

static double monotonic_sec(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
}

static void maybe_clamp_pipe(int fd, int pipe_bytes) {
    if (pipe_bytes <= 0) return;
#ifdef F_SETPIPE_SZ
    (void)fcntl(fd, F_SETPIPE_SZ, pipe_bytes);
#else
    (void)fd;
#endif
}

static size_t read_full(int fd, uint8_t *dst, size_t nbytes) {
    size_t got = 0;
    while (got < nbytes && !g_stop) {
        ssize_t r = read(fd, dst + got, nbytes - got);
        if (r == 0) break;
        if (r < 0) {
            if (errno == EINTR) continue;
            break;
        }
        got += (size_t)r;
    }
    return got;
}

static bool write_full(int fd, const uint8_t *src, size_t nbytes) {
    size_t sent = 0;
    while (sent < nbytes && !g_stop) {
        ssize_t w = write(fd, src + sent, nbytes - sent);
        if (w <= 0) {
            if (w < 0 && errno == EINTR) continue;
            return false;
        }
        sent += (size_t)w;
    }
    return sent == nbytes;
}

static void *tx_worker(void *arg) {
    tx_ctx_t *t = (tx_ctx_t *)arg;
    const size_t frame_bytes = t->buf_samples * 4;
    ptrdiff_t step = iio_buffer_step(t->tx_buf);

    while (!g_stop) {
        uint8_t *dst = (uint8_t *)iio_buffer_first(t->tx_buf, t->tx_i);
        if (step == 4) {
            size_t got = read_full(STDIN_FILENO, dst, frame_bytes);
            if (got < frame_bytes) {
                if (got == 0) break;
                memset(dst + got, 0, frame_bytes - got);
            }
        } else {
            return NULL;
        }
        ssize_t pushed = iio_buffer_push(t->tx_buf);
        if (pushed < 0) {
            if (!g_stop) fprintf(stderr, "[pluto_io] iio_buffer_push error: %zd\n", pushed);
            break;
        }
        t->total_tx_samples += t->buf_samples;
        if (t->max_tx_samples > 0 && t->total_tx_samples >= t->max_tx_samples) {
            break;
        }
    }
    g_stop = 1;
    return NULL;
}

static void *rx_worker(void *arg) {
    rx_ctx_t *r = (rx_ctx_t *)arg;
    ptrdiff_t step = iio_buffer_step(r->rx_buf);

    while (!g_stop) {
        ssize_t nbytes = iio_buffer_refill(r->rx_buf);
        if (nbytes < 0) {
            if (!g_stop) fprintf(stderr, "[pluto_io] iio_buffer_refill error: %zd\n", nbytes);
            break;
        }
        const uint8_t *src = (const uint8_t *)iio_buffer_first(r->rx_buf, r->rx_i);
        size_t avail_samples = (size_t)nbytes / (size_t)step;
        size_t to_emit = avail_samples;
        if (r->max_rx_samples > 0 && r->total_rx_samples + to_emit > r->max_rx_samples) {
            to_emit = (size_t)(r->max_rx_samples - r->total_rx_samples);
        }
        if (!write_full(STDOUT_FILENO, src, to_emit * 4)) {
            break;
        }
        r->total_rx_samples += to_emit;
        if (r->max_rx_samples > 0 && r->total_rx_samples >= r->max_rx_samples) {
            break;
        }
    }
    g_stop = 1;
    return NULL;
}

static void print_usage(const char *prog) {
    fprintf(stderr,
            "Usage: %s [-m fullduplex|tx|rx] [-u uri] [-b buf_samples] [-k kernel_bufs] "
            "[-s max_rx_samples] [-t max_tx_samples] [-p pipe_bytes]\n",
            prog);
}

int main(int argc, char **argv) {
    const char *uri = "usb:1.2.5";
    io_mode_t mode = IO_MODE_FULLDUPLEX;
    const char *mode_str = "fullduplex";
    size_t buf_samples = 4096;
    unsigned int kbufs = 2;
    uint64_t max_rx_samples = 0;
    uint64_t max_tx_samples = 0;
    int pipe_bytes = 0;

    static struct option long_opts[] = {
        {"mode",       required_argument, 0, 'm'},
        {"tx-only",    no_argument,       0, 'T'},
        {"rx-only",    no_argument,       0, 'R'},
        {"uri",        required_argument, 0, 'u'},
        {"buf",        required_argument, 0, 'b'},
        {"kbufs",      required_argument, 0, 'k'},
        {"rx-samples", required_argument, 0, 's'},
        {"tx-samples", required_argument, 0, 't'},
        {"pipe-bytes", required_argument, 0, 'p'},
        {"help",       no_argument,       0, 'h'},
        {0, 0, 0, 0}
    };

    int opt;
    while ((opt = getopt_long(argc, argv, "m:TRu:b:k:s:t:p:h", long_opts, NULL)) != -1) {
        switch (opt) {
            case 'm':
                if (strcmp(optarg, "tx") == 0) {
                    mode = IO_MODE_TX_ONLY;
                    mode_str = "tx";
                } else if (strcmp(optarg, "rx") == 0) {
                    mode = IO_MODE_RX_ONLY;
                    mode_str = "rx";
                } else if (strcmp(optarg, "fullduplex") == 0) {
                    mode = IO_MODE_FULLDUPLEX;
                    mode_str = "fullduplex";
                } else {
                    fprintf(stderr, "[pluto_io] ERROR: Invalid mode '%s'\n", optarg);
                    return 1;
                }
                break;
            case 'T':
                mode = IO_MODE_TX_ONLY;
                mode_str = "tx";
                break;
            case 'R':
                mode = IO_MODE_RX_ONLY;
                mode_str = "rx";
                break;
            case 'u': uri = optarg; break;
            case 'b': buf_samples = (size_t)strtoul(optarg, NULL, 10); break;
            case 'k': kbufs = (unsigned int)strtoul(optarg, NULL, 10); break;
            case 's': max_rx_samples = strtoull(optarg, NULL, 10); break;
            case 't': max_tx_samples = strtoull(optarg, NULL, 10); break;
            case 'p': pipe_bytes = atoi(optarg); break;
            default:
                print_usage(argv[0]);
                return (opt == 'h') ? 0 : 1;
        }
    }

    signal(SIGINT, handle_sig);
    signal(SIGTERM, handle_sig);
    signal(SIGPIPE, SIG_IGN);

    if (mode != IO_MODE_RX_ONLY) maybe_clamp_pipe(STDIN_FILENO, pipe_bytes);
    if (mode != IO_MODE_TX_ONLY) maybe_clamp_pipe(STDOUT_FILENO, pipe_bytes);

    struct iio_context *ctx = iio_create_context_from_uri(uri);
    if (!ctx) {
        fprintf(stderr, "[pluto_io] ERROR: Failed to open IIO context '%s'\n", uri);
        return 1;
    }
    iio_context_set_timeout(ctx, 5000);

    struct iio_device *phy = iio_context_find_device(ctx, "ad9361-phy");
    struct iio_device *tx_dev = (mode != IO_MODE_RX_ONLY) ? iio_context_find_device(ctx, "cf-ad9361-dds-core-lpc") : NULL;
    struct iio_device *rx_dev = (mode != IO_MODE_TX_ONLY) ? iio_context_find_device(ctx, "cf-ad9361-lpc") : NULL;

    if (!phy || (mode != IO_MODE_RX_ONLY && !tx_dev) || (mode != IO_MODE_TX_ONLY && !rx_dev)) {
        fprintf(stderr, "[pluto_io] ERROR: Missing required IIO devices for mode=%s\n", mode_str);
        iio_context_destroy(ctx);
        return 1;
    }

    struct iio_channel *tx_i = NULL, *tx_q = NULL;
    struct iio_channel *rx_i = NULL, *rx_q = NULL;
    struct iio_buffer *tx_buf = NULL, *rx_buf = NULL;

    if (tx_dev) {
        unsigned int n_tx_ch = iio_device_get_channels_count(tx_dev);
        for (unsigned int i = 0; i < n_tx_ch; i++) iio_channel_disable(iio_device_get_channel(tx_dev, i));
        tx_i = iio_device_find_channel(tx_dev, "voltage0", true);
        tx_q = iio_device_find_channel(tx_dev, "voltage1", true);
        if (!tx_i || !tx_q) {
            fprintf(stderr, "[pluto_io] ERROR: Missing TX voltage0/voltage1\n");
            iio_context_destroy(ctx);
            return 1;
        }
        iio_channel_enable(tx_i);
        iio_channel_enable(tx_q);
        iio_device_set_kernel_buffers_count(tx_dev, kbufs);
        tx_buf = iio_device_create_buffer(tx_dev, buf_samples, false);
        if (!tx_buf) {
            fprintf(stderr, "[pluto_io] ERROR: Failed to allocate TX IIO buffer (%zu samples)\n", buf_samples);
            iio_context_destroy(ctx);
            return 1;
        }
    }

    if (rx_dev) {
        unsigned int n_rx_ch = iio_device_get_channels_count(rx_dev);
        for (unsigned int i = 0; i < n_rx_ch; i++) iio_channel_disable(iio_device_get_channel(rx_dev, i));
        rx_i = iio_device_find_channel(rx_dev, "voltage0", false);
        rx_q = iio_device_find_channel(rx_dev, "voltage1", false);
        if (!rx_i || !rx_q) {
            fprintf(stderr, "[pluto_io] ERROR: Missing RX voltage0/voltage1\n");
            if (tx_buf) iio_buffer_destroy(tx_buf);
            iio_context_destroy(ctx);
            return 1;
        }
        iio_channel_enable(rx_i);
        iio_channel_enable(rx_q);
        iio_device_set_kernel_buffers_count(rx_dev, kbufs);
        rx_buf = iio_device_create_buffer(rx_dev, buf_samples, false);
        if (!rx_buf) {
            fprintf(stderr, "[pluto_io] ERROR: Failed to allocate RX IIO buffer (%zu samples)\n", buf_samples);
            if (tx_buf) iio_buffer_destroy(tx_buf);
            iio_context_destroy(ctx);
            return 1;
        }
    }

    tx_ctx_t tx_state = {
        .tx_buf = tx_buf,
        .tx_i = tx_i,
        .buf_samples = buf_samples,
        .max_tx_samples = max_tx_samples,
        .total_tx_samples = 0
    };
    rx_ctx_t rx_state = {
        .rx_buf = rx_buf,
        .rx_i = rx_i,
        .buf_samples = buf_samples,
        .max_rx_samples = max_rx_samples,
        .total_rx_samples = 0
    };

    double t_start = monotonic_sec();

    if (mode == IO_MODE_TX_ONLY) {
        tx_worker(&tx_state);
    } else if (mode == IO_MODE_RX_ONLY) {
        rx_worker(&rx_state);
    } else {
        pthread_t th_tx, th_rx;
        pthread_create(&th_tx, NULL, tx_worker, &tx_state);
        pthread_create(&th_rx, NULL, rx_worker, &rx_state);
        pthread_join(th_rx, NULL);
        g_stop = 1;
        iio_buffer_cancel(tx_buf);
        pthread_join(th_tx, NULL);
    }

    double elapsed = monotonic_sec() - t_start;

    char rssi_buf[64] = "N/A";
    if (mode != IO_MODE_TX_ONLY) {
        struct iio_channel *phy_rx0 = iio_device_find_channel(phy, "voltage0", false);
        if (phy_rx0) {
            iio_channel_attr_read(phy_rx0, "rssi", rssi_buf, sizeof(rssi_buf));
        }
    }

    double tx_msps = (elapsed > 0.0) ? ((double)tx_state.total_tx_samples / elapsed / 1e6) : 0.0;
    double rx_msps = (elapsed > 0.0) ? ((double)rx_state.total_rx_samples / elapsed / 1e6) : 0.0;

    fprintf(stderr,
            "[pluto_io] DONE mode=%s elapsed=%.3fs tx_samples=%llu tx_msps=%.3f rx_samples=%llu rx_msps=%.3f rssi=\"%s\" kbufs=%u buf=%zu\n",
            mode_str,
            elapsed,
            (unsigned long long)tx_state.total_tx_samples,
            tx_msps,
            (unsigned long long)rx_state.total_rx_samples,
            rx_msps,
            rssi_buf,
            kbufs,
            buf_samples);

    if (rx_buf) iio_buffer_destroy(rx_buf);
    if (tx_buf) iio_buffer_destroy(tx_buf);
    iio_context_destroy(ctx);
    return 0;
}
