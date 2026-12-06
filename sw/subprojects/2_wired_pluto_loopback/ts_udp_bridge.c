// ==============================================================================
// ts_udp_bridge.c: Zero-GIL C MPEG-TS Pipe Bridge & Zero-Latency PES->H264 AU Demuxer
//
// Modes:
//   1) Numeric port (e.g. `5014`):
//      Reads 188-byte 0x47 MPEG-TS packets from stdin (leandvb stdout) and blasts
//      7-packet (1316 B) datagrams to 127.0.0.1:<port> with MSG_DONTWAIT.
//   2) Unix socket path (e.g. `/tmp/gentoo_h264_au.sock`):
//      Zero-latency hardware-synced MPEG-TS PES -> H.264 Access Unit extractor.
//      Eliminates GStreamer `tsdemux`'s ~25-33 ms holdback and [9 ms, 61 ms]
//      oscillation by parsing exact `PES_packet_length` on video PID 0x41 and
//      flushing each complete H.264 AU datagram with MSG_DONTWAIT the instant
//      its final RF TS packet arrives!
// ==============================================================================
#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

#define MAX_AU_BYTES    196608
#define MAX_AUDIO_BYTES 4096

static void flush_au(int sock, const struct sockaddr_un *dst, uint8_t *au, size_t *au_len, size_t *expected) {
    if (*au_len > 4) {
        (void)sendto(sock, au, *au_len, MSG_DONTWAIT, (const struct sockaddr *)dst, sizeof(*dst));
    }
    *au_len = 0;
    *expected = 0;
}

static void flush_audio(int sock, const struct sockaddr_un *dst, int with_hdr,
                        uint16_t *seq, uint16_t *lost_acc, uint32_t pts90k_lo,
                        uint8_t *buf, size_t *len, size_t *expected) {
    if (*len > 0 && sock >= 0) {
        if (with_hdr) {
            uint8_t pkt[8 + MAX_AUDIO_BYTES];
            uint16_t s = (*seq)++;
            uint16_t l = *lost_acc;
            pkt[0] = (uint8_t)((s >> 8) & 0xFF);
            pkt[1] = (uint8_t)(s & 0xFF);
            pkt[2] = (uint8_t)((l >> 8) & 0xFF);
            pkt[3] = (uint8_t)(l & 0xFF);
            pkt[4] = (uint8_t)((pts90k_lo >> 24) & 0xFF);
            pkt[5] = (uint8_t)((pts90k_lo >> 16) & 0xFF);
            pkt[6] = (uint8_t)((pts90k_lo >> 8) & 0xFF);
            pkt[7] = (uint8_t)(pts90k_lo & 0xFF);
            memcpy(pkt + 8, buf, *len);
            (void)sendto(sock, pkt, 8 + *len, MSG_DONTWAIT, (const struct sockaddr *)dst, sizeof(*dst));
        } else {
            (void)sendto(sock, buf, *len, MSG_DONTWAIT, (const struct sockaddr *)dst, sizeof(*dst));
        }
        *lost_acc = 0;
    }
    *len = 0;
    *expected = 0;
}

static uint32_t parse_pes_pts_lo(const uint8_t *pay, size_t plen) {
    if (plen >= 14 && (pay[7] & 0x80) != 0 && pay[8] >= 5) {
        uint64_t pts = ((uint64_t)(pay[9] & 0x0E) << 29)
                     | ((uint64_t)pay[10] << 22)
                     | ((uint64_t)(pay[11] & 0xFE) << 14)
                     | ((uint64_t)pay[12] << 7)
                     | ((uint64_t)(pay[13] >> 1));
        return (uint32_t)(pts & 0xFFFFFFFFu);
    }
    return 0;
}

static int run_h264_au_mode(const char *sock_path, uint16_t target_pid,
                            const char *audio_sock_path, uint16_t audio_pid, int audio_hdr) {
    int sock = socket(AF_UNIX, SOCK_DGRAM, 0);
    if (sock < 0) return 1;

    int sndbuf = 524288;
    (void)setsockopt(sock, SOL_SOCKET, SO_SNDBUF, &sndbuf, sizeof(sndbuf));

    struct sockaddr_un dst;
    memset(&dst, 0, sizeof(dst));
    dst.sun_family = AF_UNIX;
    strncpy(dst.sun_path, sock_path, sizeof(dst.sun_path) - 1);

    int aud_sock = -1;
    struct sockaddr_un aud_dst;
    memset(&aud_dst, 0, sizeof(aud_dst));
    if (audio_sock_path && audio_sock_path[0] == '/') {
        aud_sock = socket(AF_UNIX, SOCK_DGRAM, 0);
        if (aud_sock >= 0) {
            int abuf = 131072;
            (void)setsockopt(aud_sock, SOL_SOCKET, SO_SNDBUF, &abuf, sizeof(abuf));
            aud_dst.sun_family = AF_UNIX;
            strncpy(aud_dst.sun_path, audio_sock_path, sizeof(aud_dst.sun_path) - 1);
        }
    }

    uint8_t inbuf[8192];
    size_t fill = 0;

    static uint8_t au[MAX_AU_BYTES];
    size_t au_len = 0;
    size_t expected = 0;
    int in_frame = 0;
    int last_cc = -1;
    int corrupt = 0;

    uint8_t aud[MAX_AUDIO_BYTES];
    size_t aud_len = 0;
    size_t aud_expected = 0;
    int aud_in_frame = 0;
    int aud_last_cc = -1;
    int aud_corrupt = 0;
    uint16_t aud_seq = 0;
    uint16_t aud_lost_acc = 0;
    uint32_t aud_pts_lo = 0;

    while (1) {
        ssize_t r = read(STDIN_FILENO, inbuf + fill, sizeof(inbuf) - fill);
        if (r == 0) break;
        if (r < 0) {
            if (errno == EINTR) continue;
            break;
        }
        fill += (size_t)r;

        while (fill >= 188 * 2) {
            if (inbuf[0] != 0x47 || inbuf[188] != 0x47) {
                size_t shift = 1;
                while (shift < fill && inbuf[shift] != 0x47) shift++;
                memmove(inbuf, inbuf + shift, fill - shift);
                fill -= shift;
                continue;
            }

            const uint8_t *p = inbuf;
            uint16_t pid = (uint16_t)(((p[1] & 0x1F) << 8) | p[2]);
            int pusi = (p[1] & 0x40) != 0;
            int tei  = (p[1] & 0x80) != 0;
            int afc  = (p[3] >> 4) & 0x03;
            int cc   = p[3] & 0x0F;

            if (pid == 0x1FFF) {
                // Null stuffing after an unbounded (pes_len==0) frame signals AU completion
                if (in_frame && expected == 0 && au_len > 0 && !corrupt) {
                    flush_au(sock, &dst, au, &au_len, &expected);
                    in_frame = 0;
                }
            } else if (pid == target_pid && !tei) {
                size_t off = 4;
                if (afc == 2 || afc == 3) {
                    off += 1 + (size_t)p[4];
                }
                if ((afc == 1 || afc == 3) && off < 188) {
                    const uint8_t *pay = p + off;
                    size_t plen = 188 - off;

                    if (pusi) {
                        if (in_frame && au_len > 0 && !corrupt) {
                            flush_au(sock, &dst, au, &au_len, &expected);
                        }
                        au_len = 0;
                        expected = 0;
                        in_frame = 0;
                        corrupt = 0;
                        last_cc = cc;

                        // Parse PES header (00 00 01 Ex)
                        if (plen >= 9 && pay[0] == 0x00 && pay[1] == 0x00 && pay[2] == 0x01 && (pay[3] & 0xF0) == 0xE0) {
                            uint16_t pes_len = (uint16_t)((pay[4] << 8) | pay[5]);
                            size_t hdr_ext = (size_t)pay[8];
                            size_t hdr_total = 9 + hdr_ext;
                            if (hdr_total <= plen) {
                                if (pes_len > (3 + hdr_ext)) {
                                    expected = (size_t)pes_len - (3 + hdr_ext);
                                } else {
                                    expected = 0; // Unbounded video PES (> 65535 B)
                                }
                                size_t body_len = plen - hdr_total;
                                if (expected > 0 && body_len > expected) {
                                    body_len = expected;
                                }
                                if (body_len <= MAX_AU_BYTES) {
                                    memcpy(au, pay + hdr_total, body_len);
                                    au_len = body_len;
                                    in_frame = 1;
                                    if (expected > 0 && au_len >= expected) {
                                        flush_au(sock, &dst, au, &au_len, &expected);
                                        in_frame = 0;
                                    }
                                }
                            }
                        }
                    } else if (in_frame) {
                        if (last_cc >= 0 && ((last_cc + 1) & 0x0F) != cc) {
                            corrupt = 1;
                        }
                        last_cc = cc;
                        if (!corrupt) {
                            size_t copy_len = plen;
                            if (expected > 0 && au_len + copy_len > expected) {
                                copy_len = expected - au_len;
                            }
                            if (au_len + copy_len <= MAX_AU_BYTES) {
                                memcpy(au + au_len, pay, copy_len);
                                au_len += copy_len;
                            } else {
                                corrupt = 1;
                            }
                            if (expected > 0 && au_len >= expected) {
                                flush_au(sock, &dst, au, &au_len, &expected);
                                in_frame = 0;
                            }
                        }
                    }
                }
            } else if (aud_sock >= 0 && pid == audio_pid) {
                if (tei) {
                    aud_corrupt = 1;
                } else {
                    size_t off = 4;
                    if (afc == 2 || afc == 3) {
                        off += 1 + (size_t)p[4];
                    }
                    if ((afc == 1 || afc == 3) && off < 188) {
                        const uint8_t *pay = p + off;
                        size_t plen = 188 - off;

                        if (pusi) {
                            if (aud_in_frame && aud_len > 0 && !aud_corrupt) {
                                flush_audio(aud_sock, &aud_dst, audio_hdr,
                                            &aud_seq, &aud_lost_acc, aud_pts_lo,
                                            aud, &aud_len, &aud_expected);
                            } else if (aud_in_frame && aud_corrupt && aud_lost_acc < 1000) {
                                aud_lost_acc++;
                            }
                            if (aud_last_cc >= 0) {
                                int gap = (cc - ((aud_last_cc + 1) & 0x0F)) & 0x0F;
                                if (gap > 0 && (uint32_t)aud_lost_acc + (uint32_t)gap < 1000u) {
                                    aud_lost_acc = (uint16_t)(aud_lost_acc + gap);
                                }
                            }
                            aud_last_cc = cc;
                            aud_len = 0;
                            aud_expected = 0;
                            aud_in_frame = 0;
                            aud_corrupt = 0;

                            // Parse audio PES header (00 00 01 BD for Opus private_stream_1, or 0xC0..0xDF)
                            if (plen >= 9 && pay[0] == 0x00 && pay[1] == 0x00 && pay[2] == 0x01 &&
                                (pay[3] == 0xBD || (pay[3] & 0xE0) == 0xC0)) {
                                uint16_t pes_len = (uint16_t)((pay[4] << 8) | pay[5]);
                                size_t hdr_ext = (size_t)pay[8];
                                size_t hdr_total = 9 + hdr_ext;
                                if (hdr_total <= plen && pes_len > (3 + hdr_ext)) {
                                    aud_expected = (size_t)pes_len - (3 + hdr_ext);
                                    aud_pts_lo = parse_pes_pts_lo(pay, plen);
                                    size_t body_len = plen - hdr_total;
                                    if (body_len > aud_expected) body_len = aud_expected;
                                    if (body_len <= MAX_AUDIO_BYTES) {
                                        memcpy(aud, pay + hdr_total, body_len);
                                        aud_len = body_len;
                                        aud_in_frame = 1;
                                        if (aud_len >= aud_expected) {
                                            flush_audio(aud_sock, &aud_dst, audio_hdr,
                                                        &aud_seq, &aud_lost_acc, aud_pts_lo,
                                                        aud, &aud_len, &aud_expected);
                                            aud_in_frame = 0;
                                        }
                                    }
                                }
                            }
                        } else if (aud_in_frame) {
                            if (aud_last_cc >= 0 && ((aud_last_cc + 1) & 0x0F) != cc) {
                                aud_corrupt = 1;
                            }
                            aud_last_cc = cc;
                            if (!aud_corrupt) {
                                size_t copy_len = plen;
                                if (aud_expected > 0 && aud_len + copy_len > aud_expected) {
                                    copy_len = aud_expected - aud_len;
                                }
                                if (aud_len + copy_len <= MAX_AUDIO_BYTES) {
                                    memcpy(aud + aud_len, pay, copy_len);
                                    aud_len += copy_len;
                                } else {
                                    aud_corrupt = 1;
                                }
                                if (aud_expected > 0 && aud_len >= aud_expected) {
                                    flush_audio(aud_sock, &aud_dst, audio_hdr,
                                                &aud_seq, &aud_lost_acc, aud_pts_lo,
                                                aud, &aud_len, &aud_expected);
                                    aud_in_frame = 0;
                                }
                            }
                        }
                    }
                }
            }

            memmove(inbuf, inbuf + 188, fill - 188);
            fill -= 188;
        }
    }

    if (aud_sock >= 0) close(aud_sock);
    close(sock);
    return 0;
}

int main(int argc, char **argv) {
    if (argc > 1 && argv[1][0] == '/') {
        uint16_t pid = 0x0041;
        const char *audio_sock = NULL;
        uint16_t audio_pid = 0x0042;
        int audio_hdr = 0;
        for (int i = 2; i < argc; i++) {
            if (!strcmp(argv[i], "--audio-sock") && i + 1 < argc) {
                audio_sock = argv[++i];
            } else if (!strcmp(argv[i], "--audio-pid") && i + 1 < argc) {
                audio_pid = (uint16_t)strtol(argv[++i], NULL, 0);
            } else if (!strcmp(argv[i], "--audio-hdr")) {
                audio_hdr = 1;
            } else if (i == 2 && argv[i][0] != '-') {
                pid = (uint16_t)strtol(argv[i], NULL, 0);
            } else if (argv[i][0] == '/' && !audio_sock) {
                audio_sock = argv[i];
            }
        }
        return run_h264_au_mode(argv[1], pid, audio_sock, audio_pid, audio_hdr);
    }

    int port = (argc > 1) ? atoi(argv[1]) : 5014;
    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock < 0) return 1;

    struct sockaddr_in dst;
    memset(&dst, 0, sizeof(dst));
    dst.sin_family = AF_INET;
    dst.sin_port = htons((uint16_t)port);
    inet_pton(AF_INET, "127.0.0.1", &dst.sin_addr);

    uint8_t buf[8192];
    size_t fill = 0;

    while (1) {
        ssize_t r = read(STDIN_FILENO, buf + fill, sizeof(buf) - fill);
        if (r == 0) break;
        if (r < 0) {
            if (errno == EINTR) continue;
            break;
        }
        fill += (size_t)r;

        while (fill >= 188 * 7) {
            if (buf[0] == 0x47 && buf[188] == 0x47) {
                (void)sendto(sock, buf, 188 * 7, MSG_DONTWAIT, (struct sockaddr *)&dst, sizeof(dst));
                memmove(buf, buf + 188 * 7, fill - 188 * 7);
                fill -= 188 * 7;
            } else {
                size_t shift = 1;
                while (shift < fill && buf[shift] != 0x47) shift++;
                memmove(buf, buf + shift, fill - shift);
                fill -= shift;
            }
        }
    }
    close(sock);
    return 0;
}
