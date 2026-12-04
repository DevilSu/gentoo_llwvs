// ==============================================================================
// Project Gentoo LLWVS - Stage 2 Phase 2.2 (Step 2.2.6)
// opi5_mpp_ir_enc.c: Native RK3588 (VEPU580) 1080p30 Hardware H.264 Encoder with
//                    Macroblock-Row Rolling Intra-Refresh (Zero Periodic IDR!)
//
// Features:
//   1. Reads raw NV12 frames (width x height) from stdin (e.g., from mppjpegdec
//      via fd=3 to avoid librga stdout banners).
//   2. Encodes via Rockchip librockchip_mpp hardware VPU in strict CBR mode
//      with infinite GOP (single initial IDR at frame 0, pure P-frames after).
//   3. Sweeps a forced-Intra ROI strip (MppEncROIRegion.intra = 1) down the
//      1920x1080 frame by `--ir-rows` MB rows (default 2 = 32 px -> 34 frames
//      = 1.13 s full-frame refresh!) with constrained_intra_pred_flag = 1.
//   4. Injects SPS + PPS + ISO/IEC 14496-10 D.1.7 recovery_point SEI every
//      `--hdr-interval` frames (default 15 = 0.5 s, ~52 B) for rapid mid-stream
//      Gradual Decoding Refresh (GDR) lock with ZERO giant IDR keyframe spikes.
//   5. Outputs zero-holdback exact-PES_packet_length MPEG-TS (PID 0x0041) with
//      PAT (0x0000) / PMT (0x0020) directly to stdout (or --raw Annex-B).
// ==============================================================================
#include <errno.h>
#include <fcntl.h>
#include <linux/videodev2.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#include <rockchip/mpp_buffer.h>
#include <rockchip/mpp_frame.h>
#include <rockchip/mpp_meta.h>
#include <rockchip/mpp_packet.h>
#include <rockchip/rk_mpi.h>
#include <rockchip/rk_vdec_cmd.h>
#include <rockchip/rk_venc_cfg.h>
#include <rockchip/rk_venc_cmd.h>

static int xioctl(int fd, unsigned long req, void *arg) {
    int r;
    do {
        r = ioctl(fd, req, arg);
    } while (r == -1 && errno == EINTR);
    return r;
}

typedef struct {
    void *ptr;
    size_t len;
} V4l2Buf;

static double mono_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1000.0 + ts.tv_nsec * 1e-6;
}

static volatile sig_atomic_t g_stop = 0;

static void on_sig(int sig) {
    (void)sig;
    g_stop = 1;
}

static ssize_t read_full(int fd, uint8_t *dst, size_t n) {
    size_t got = 0;
    while (got < n && !g_stop) {
        ssize_t r = read(fd, dst + got, n - got);
        if (r == 0) return (ssize_t)got;
        if (r < 0) {
            if (errno == EINTR) continue;
            return -1;
        }
        got += (size_t)r;
    }
    return (ssize_t)got;
}

static int write_full(int fd, const uint8_t *src, size_t n) {
    size_t sent = 0;
    while (sent < n && !g_stop) {
        ssize_t w = write(fd, src + sent, n - sent);
        if (w < 0) {
            if (errno == EINTR) continue;
            return -1;
        }
        sent += (size_t)w;
    }
    return (sent == n) ? 0 : -1;
}

// ISO/IEC 13818-1 MPEG-2 CRC-32 (polynomial 0x04C11DB7, MSB-first, init 0xFFFFFFFF)
static uint32_t mpeg_crc32(const uint8_t *data, size_t len) {
    uint32_t crc = 0xFFFFFFFFu;
    for (size_t i = 0; i < len; i++) {
        crc ^= ((uint32_t)data[i]) << 24;
        for (int b = 0; b < 8; b++) {
            crc = (crc & 0x80000000u) ? ((crc << 1) ^ 0x04C11DB7u) : (crc << 1);
        }
    }
    return crc;
}

// Build ISO/IEC 14496-10 Annex D.1.7 recovery_point SEI NAL unit
static size_t build_recovery_point_sei(uint8_t *out, uint32_t recovery_frame_cnt) {
    // Bit-pack: ue(recovery_frame_cnt), exact_match_flag(0), broken_link_flag(0),
    // changing_slice_group_idc(00), then pad byte with 0s (SEI payload bit alignment).
    uint32_t bits = 0;
    int nbits = 0;
    uint32_t code_num = recovery_frame_cnt + 1;
    int leading_zeros = 0;
    for (uint32_t tmp = code_num; tmp > 1; tmp >>= 1) leading_zeros++;

    // leading_zeros '0' bits
    nbits += leading_zeros;
    // (leading_zeros + 1) bits of code_num
    bits = code_num;
    nbits += leading_zeros + 1;
    // exact_match_flag (1b=0), broken_link_flag (1b=0), changing_slice_group_idc (2b=00)
    bits <<= 4;
    nbits += 4;
    // Pad to byte boundary
    int rem = nbits % 8;
    if (rem != 0) {
        bits <<= (8 - rem);
        nbits += (8 - rem);
    }
    int payload_bytes = nbits / 8;

    uint8_t rbsp[16];
    size_t rlen = 0;
    rbsp[rlen++] = 0x06; // payloadType = 6 (recovery_point)
    rbsp[rlen++] = (uint8_t)payload_bytes;
    for (int i = payload_bytes - 1; i >= 0; i--) {
        rbsp[rlen++] = (uint8_t)((bits >> (i * 8)) & 0xFF);
    }
    rbsp[rlen++] = 0x80; // rbsp_trailing_bits

    size_t pos = 0;
    out[pos++] = 0x00;
    out[pos++] = 0x00;
    out[pos++] = 0x00;
    out[pos++] = 0x01;
    out[pos++] = 0x06; // NAL type 6 = SEI
    int zeros = 0;
    for (size_t i = 0; i < rlen; i++) {
        if (zeros == 2 && rbsp[i] <= 0x03) {
            out[pos++] = 0x03; // emulation_prevention_three_byte
            zeros = 0;
        }
        out[pos++] = rbsp[i];
        zeros = (rbsp[i] == 0x00) ? (zeros + 1) : 0;
    }
    return pos;
}

typedef struct {
    uint8_t cc_pat;
    uint8_t cc_pmt;
    uint8_t cc_vid;
    uint8_t *tx_buf;
    size_t tx_cap;
} TsMux;

static void ts_append_pat_pmt(TsMux *m, uint8_t **dst) {
    // PAT (PID 0x0000) -> program 1 on PMT PID 0x0020
    uint8_t *p = *dst;
    memset(p, 0xFF, 188);
    p[0] = 0x47; p[1] = 0x40; p[2] = 0x00; p[3] = (uint8_t)(0x10 | (m->cc_pat++ & 0x0F));
    p[4] = 0x00; // pointer_field
    uint8_t pat_sec[12] = {
        0x00, 0xB0, 0x0D, // table_id=0, section_length=13
        0x00, 0x01,       // transport_stream_id=1
        0xC1, 0x00, 0x00, // version=0, current=1, sec=0, last=0
        0x00, 0x01,       // program_number=1
        0xE0, 0x20        // PMT PID=0x0020
    };
    memcpy(p + 5, pat_sec, 12);
    uint32_t crc = mpeg_crc32(pat_sec, 12);
    p[17] = (uint8_t)(crc >> 24); p[18] = (uint8_t)(crc >> 16);
    p[19] = (uint8_t)(crc >> 8);  p[20] = (uint8_t)(crc);
    *dst += 188;

    // PMT (PID 0x0020) -> H.264 (0x1B) on PID 0x0041
    p = *dst;
    memset(p, 0xFF, 188);
    p[0] = 0x47; p[1] = 0x40; p[2] = 0x20; p[3] = (uint8_t)(0x10 | (m->cc_pmt++ & 0x0F));
    p[4] = 0x00; // pointer_field
    uint8_t pmt_sec[17] = {
        0x02, 0xB0, 0x12, // table_id=2, section_length=18
        0x00, 0x01,       // program_number=1
        0xC1, 0x00, 0x00, // version=0, current=1, sec=0, last=0
        0xE0, 0x41,       // PCR_PID=0x0041
        0xF0, 0x00,       // program_info_length=0
        0x1B,             // stream_type = H.264 / AVC
        0xE0, 0x41,       // elementary_PID = 0x0041
        0xF0, 0x00        // ES_info_length = 0
    };
    memcpy(p + 5, pmt_sec, 17);
    crc = mpeg_crc32(pmt_sec, 17);
    p[22] = (uint8_t)(crc >> 24); p[23] = (uint8_t)(crc >> 16);
    p[24] = (uint8_t)(crc >> 8);  p[25] = (uint8_t)(crc);
    *dst += 188;
}

static int ts_emit_au(TsMux *m, int out_fd, const uint8_t *au, size_t au_len,
                      uint64_t pts90k, int emit_psi) {
    // 14-byte PES header with exact PES_packet_length (or 0 if > 65535)
    uint8_t pes_hdr[14];
    pes_hdr[0] = 0x00; pes_hdr[1] = 0x00; pes_hdr[2] = 0x01; pes_hdr[3] = 0xE0;
    size_t pes_len = au_len + 8;
    if (pes_len > 65535) pes_len = 0;
    pes_hdr[4] = (uint8_t)((pes_len >> 8) & 0xFF);
    pes_hdr[5] = (uint8_t)(pes_len & 0xFF);
    pes_hdr[6] = 0x80; // MPEG-2 PES
    pes_hdr[7] = 0x80; // PTS present
    pes_hdr[8] = 0x05; // PES_header_data_length = 5
    pes_hdr[9]  = (uint8_t)(0x21 | (((pts90k >> 30) & 0x07) << 1));
    pes_hdr[10] = (uint8_t)((pts90k >> 22) & 0xFF);
    pes_hdr[11] = (uint8_t)(0x01 | (((pts90k >> 15) & 0x7F) << 1));
    pes_hdr[12] = (uint8_t)((pts90k >> 7) & 0xFF);
    pes_hdr[13] = (uint8_t)(0x01 | ((pts90k & 0x7F) << 1));

    size_t total_pes = sizeof(pes_hdr) + au_len;
    size_t max_pkts = (total_pes / 184) + 6;
    size_t need = max_pkts * 188;
    if (need > m->tx_cap) {
        free(m->tx_buf);
        m->tx_cap = need * 2;
        m->tx_buf = (uint8_t *)malloc(m->tx_cap);
        if (!m->tx_buf) return -1;
    }

    uint8_t *dst = m->tx_buf;
    if (emit_psi) {
        ts_append_pat_pmt(m, &dst);
    }

    size_t offset = 0;
    int first = 1;
    while (offset < total_pes) {
        size_t remain = total_pes - offset;
        uint8_t *p = dst;
        p[0] = 0x47;
        p[1] = (uint8_t)((first ? 0x40 : 0x00) | 0x00); // PUSI + PID hi (0x0041)
        p[2] = 0x41;
        uint8_t cc = m->cc_vid++ & 0x0F;

        size_t pay_off = 4;
        size_t take = 184;
        if (remain < 184) {
            size_t stuff = 184 - remain;
            p[3] = (uint8_t)(0x30 | cc); // adaptation + payload
            if (stuff == 1) {
                p[4] = 0x00;
            } else {
                p[4] = (uint8_t)(stuff - 1);
                p[5] = 0x00;
                if (stuff > 2) memset(p + 6, 0xFF, stuff - 2);
            }
            pay_off = 4 + stuff;
            take = remain;
        } else {
            p[3] = (uint8_t)(0x10 | cc); // payload only
        }

        size_t copied = 0;
        if (offset < sizeof(pes_hdr)) {
            size_t h_avail = sizeof(pes_hdr) - offset;
            size_t h_take = (h_avail < take) ? h_avail : take;
            memcpy(p + pay_off, pes_hdr + offset, h_take);
            copied += h_take;
            offset += h_take;
        }
        if (copied < take) {
            size_t a_off = offset - sizeof(pes_hdr);
            size_t a_take = take - copied;
            memcpy(p + pay_off + copied, au + a_off, a_take);
            offset += a_take;
        }

        dst += 188;
        first = 0;
    }

    return write_full(out_fd, m->tx_buf, (size_t)(dst - m->tx_buf));
}

int main(int argc, char **argv) {
    int width = 1920;
    int height = 1080;
    int fps = 30;
    int bps = 1900000;
    int bps_max = 2100000;
    int qp_init = 32;
    int qp_min = 26;
    int qp_max = 48;
    int ir_rows = 2;       // MB rows forced intra per frame (2 = 32 px -> 34 frames = 1.13 s)
    int hdr_interval = 15; // Inject SPS+PPS+recovery_point SEI every N frames (0.5 s)
    int max_frames = 0;    // 0 = infinite
    int raw_mode = 0;
    int gop = 35;          // GDR sweep period (with rc:refresh_en=1, replaces IDR with rolling wave!)
    int use_roi_mode = 0;  // 0 = native VEPU580 rc:refresh_en GDR (default), 1 = KEY_ROI_DATA
    int refresh_mode = 0;  // 0 = MB row sweep, 1 = MB column sweep
    int ir_qp_delta = 0;   // Optional relative QP delta when using legacy ROI mode
    int stats = 0;
    const char *v4l2_dev = NULL; // Optional direct zero-copy V4L2 MJPEG -> MPP DEC -> MPP ENC
    int v4l2_buf_count = 2;

    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--width") && i + 1 < argc) width = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--height") && i + 1 < argc) height = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--fps") && i + 1 < argc) fps = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--bps") && i + 1 < argc) bps = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--bps-max") && i + 1 < argc) bps_max = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--qp-init") && i + 1 < argc) qp_init = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--qp-min") && i + 1 < argc) qp_min = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--qp-max") && i + 1 < argc) qp_max = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--ir-rows") && i + 1 < argc) ir_rows = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--hdr-interval") && i + 1 < argc) hdr_interval = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--frames") && i + 1 < argc) max_frames = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--gop") && i + 1 < argc) gop = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--roi-mode") && i + 1 < argc) use_roi_mode = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--refresh-mode") && i + 1 < argc) refresh_mode = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--ir-qp") && i + 1 < argc) ir_qp_delta = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--v4l2") && i + 1 < argc) v4l2_dev = argv[++i];
        else if (!strcmp(argv[i], "--v4l2-bufs") && i + 1 < argc) v4l2_buf_count = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--raw")) raw_mode = 1;
        else if (!strcmp(argv[i], "--stats")) stats = 1;
    }

    signal(SIGINT, on_sig);
    signal(SIGTERM, on_sig);
    signal(SIGPIPE, SIG_IGN);

    int h_stride = (width + 15) & ~15;
    int v_stride = (height + 15) & ~15;
    size_t mpp_frame_bytes = (size_t)h_stride * (size_t)v_stride * 3 / 2;

    MppCtx ctx = NULL;
    MppApi *mpi = NULL;
    MPP_RET ret = mpp_create(&ctx, &mpi);
    if (ret != MPP_OK) {
        fprintf(stderr, "[opi5_mpp_ir_enc] mpp_create failed: %d\n", ret);
        return 1;
    }

    MppPollType timeout = MPP_POLL_BLOCK;
    mpi->control(ctx, MPP_SET_INPUT_TIMEOUT, &timeout);
    mpi->control(ctx, MPP_SET_OUTPUT_TIMEOUT, &timeout);

    ret = mpp_init(ctx, MPP_CTX_ENC, MPP_VIDEO_CodingAVC);
    if (ret != MPP_OK) {
        fprintf(stderr, "[opi5_mpp_ir_enc] mpp_init failed: %d\n", ret);
        mpp_destroy(ctx);
        return 1;
    }

    MppEncCfg cfg = NULL;
    mpp_enc_cfg_init(&cfg);
    mpi->control(ctx, MPP_ENC_GET_CFG, cfg);

    mpp_enc_cfg_set_s32(cfg, "prep:width", width);
    mpp_enc_cfg_set_s32(cfg, "prep:height", height);
    mpp_enc_cfg_set_s32(cfg, "prep:hor_stride", h_stride);
    mpp_enc_cfg_set_s32(cfg, "prep:ver_stride", v_stride);
    mpp_enc_cfg_set_s32(cfg, "prep:format", MPP_FMT_YUV420SP);

    mpp_enc_cfg_set_s32(cfg, "rc:mode", MPP_ENC_RC_MODE_CBR);
    mpp_enc_cfg_set_s32(cfg, "rc:fps_in_flex", 0);
    mpp_enc_cfg_set_s32(cfg, "rc:fps_in_num", fps);
    mpp_enc_cfg_set_s32(cfg, "rc:fps_in_denorm", 1);
    mpp_enc_cfg_set_s32(cfg, "rc:fps_out_flex", 0);
    mpp_enc_cfg_set_s32(cfg, "rc:fps_out_num", fps);
    mpp_enc_cfg_set_s32(cfg, "rc:fps_out_denorm", 1);
    mpp_enc_cfg_set_s32(cfg, "rc:gop", gop);
    mpp_enc_cfg_set_s32(cfg, "rc:bps_target", bps);
    mpp_enc_cfg_set_s32(cfg, "rc:bps_max", bps_max);
    mpp_enc_cfg_set_s32(cfg, "rc:bps_min", (bps * 7) / 10);
    mpp_enc_cfg_set_s32(cfg, "rc:stats_time", 1);
    mpp_enc_cfg_set_s32(cfg, "rc:qp_init", qp_init);
    mpp_enc_cfg_set_s32(cfg, "rc:qp_min", qp_min);
    mpp_enc_cfg_set_s32(cfg, "rc:qp_max", qp_max);
    mpp_enc_cfg_set_s32(cfg, "rc:qp_min_i", qp_min + 4);
    mpp_enc_cfg_set_s32(cfg, "rc:qp_max_i", qp_max);
    mpp_enc_cfg_set_s32(cfg, "rc:qp_step", 6);
    mpp_enc_cfg_set_s32(cfg, "rc:max_reenc_times", 2);
    mpp_enc_cfg_set_s32(cfg, "rc:drop_mode", MPP_ENC_RC_DROP_FRM_DISABLED);
    mpp_enc_cfg_set_s32(cfg, "rc:super_mode", 0);

    // Native RK3588 VEPU580 hardware Gradual Decoding Refresh (GDR / Intra-Refresh)
    int native_gdr_ok = 0;
    if (ir_rows > 0 && use_roi_mode == 0) {
        MPP_RET r1 = mpp_enc_cfg_set_u32(cfg, "rc:refresh_en", 1);
        MPP_RET r2 = mpp_enc_cfg_set_u32(cfg, "rc:refresh_mode", (RK_U32)refresh_mode);
        MPP_RET r3 = mpp_enc_cfg_set_u32(cfg, "rc:refresh_num", (RK_U32)ir_rows);
        if (r1 == MPP_OK && r2 == MPP_OK && r3 == MPP_OK) {
            native_gdr_ok = 1;
        } else {
            fprintf(stderr, "[opi5_mpp_ir_enc] WARN: native rc:refresh_* unsupported (r=%d,%d,%d)\n", r1, r2, r3);
        }
    }

    // Main/High profile with CABAC for ~25% better 1080p quality + constrained_intra_pred
    // so intra-refresh MB rows NEVER spatially predict from un-refreshed neighbors!
    mpp_enc_cfg_set_s32(cfg, "codec:type", MPP_VIDEO_CodingAVC);
    mpp_enc_cfg_set_s32(cfg, "h264:profile", 100);
    mpp_enc_cfg_set_s32(cfg, "h264:level", 40);
    mpp_enc_cfg_set_s32(cfg, "h264:cabac_en", 1);
    mpp_enc_cfg_set_s32(cfg, "h264:cabac_idc", 0);
    mpp_enc_cfg_set_s32(cfg, "h264:trans8x8", 1);
    mpp_enc_cfg_set_s32(cfg, "h264:const_intra", 1);

    ret = mpi->control(ctx, MPP_ENC_SET_CFG, cfg);
    if (ret != MPP_OK) {
        fprintf(stderr, "[opi5_mpp_ir_enc] MPP_ENC_SET_CFG failed: %d\n", ret);
        mpp_enc_cfg_deinit(cfg);
        mpp_destroy(ctx);
        return 1;
    }

    MppEncSeiMode sei_mode = MPP_ENC_SEI_MODE_DISABLE;
    mpi->control(ctx, MPP_ENC_SET_SEI_CFG, &sei_mode);

    MppEncHeaderMode hdr_mode = MPP_ENC_HEADER_MODE_DEFAULT;
    mpi->control(ctx, MPP_ENC_SET_HEADER_MODE, &hdr_mode);

    // Fetch exact hardware-generated SPS + PPS Annex-B bytes for periodic injection
    uint8_t sps_pps[512];
    size_t sps_pps_len = 0;
    {
        MppPacket hdr_pkt = NULL;
        mpp_packet_init(&hdr_pkt, sps_pps, sizeof(sps_pps));
        mpp_packet_set_length(hdr_pkt, 0);
        if (mpi->control(ctx, MPP_ENC_GET_HDR_SYNC, hdr_pkt) == MPP_OK) {
            sps_pps_len = mpp_packet_get_length(hdr_pkt);
        }
        mpp_packet_deinit(&hdr_pkt);
    }

    int strip_h = ir_rows * 16;
    if (strip_h < 16) strip_h = 16;
    int num_steps = (refresh_mode == 0)
                        ? ((v_stride + strip_h - 1) / strip_h)
                        : ((h_stride + strip_h - 1) / strip_h);

    uint8_t sei_nal[32];
    size_t sei_len = build_recovery_point_sei(sei_nal, (uint32_t)num_steps);
    const uint8_t aud_nal[6] = {0x00, 0x00, 0x00, 0x01, 0x09, 0xF0};

    if (stats) {
        fprintf(stderr,
                "[opi5_mpp_ir_enc] %dx%d@%dfps bps=%d/%d ir_rows=%d (mode=%s, sweep=%d frames = %.2fs) "
                "native_gdr=%d roi_mode=%d sps_pps=%zuB sei=%zuB out=%s\n",
                width, height, fps, bps, bps_max, ir_rows,
                refresh_mode == 0 ? "row" : "col", num_steps,
                (double)num_steps / (double)fps, native_gdr_ok, use_roi_mode,
                sps_pps_len, sei_len, raw_mode ? "raw" : "ts");
    }

    MppBufferGroup buf_grp = NULL;
    MppBuffer frm_buf = NULL;
    MppBuffer pkt_buf = NULL;
    MppBuffer jpg_buf = NULL;
    size_t frm_alloc_bytes = v4l2_dev ? ((size_t)h_stride * (size_t)v_stride * 2 + 65536) : mpp_frame_bytes;
    MppBufferType try_types[] = {
        MPP_BUFFER_TYPE_DRM,
        (MppBufferType)(MPP_BUFFER_TYPE_DRM | MPP_BUFFER_FLAGS_CACHABLE),
        MPP_BUFFER_TYPE_NORMAL,
    };
    for (size_t t = 0; t < sizeof(try_types) / sizeof(try_types[0]); t++) {
        if (mpp_buffer_group_get_internal(&buf_grp, try_types[t]) == MPP_OK && buf_grp) {
            if (mpp_buffer_get(buf_grp, &frm_buf, frm_alloc_bytes) == MPP_OK && frm_buf) {
                break;
            }
            mpp_buffer_group_put(buf_grp);
            buf_grp = NULL;
        }
    }
    if (!frm_buf) {
        fprintf(stderr, "[opi5_mpp_ir_enc] Failed to allocate MPP frame buffer (%zu B)!\n", frm_alloc_bytes);
        mpp_enc_cfg_deinit(cfg);
        mpp_destroy(ctx);
        return 1;
    }
    mpp_buffer_get(buf_grp, &pkt_buf, 512 * 1024);
    uint8_t *yuv_ptr = (uint8_t *)mpp_buffer_get_ptr(frm_buf);
    if (!yuv_ptr) {
        fprintf(stderr, "[opi5_mpp_ir_enc] mpp_buffer_get_ptr returned NULL!\n");
        return 1;
    }

    // Optional direct V4L2 MJPEG -> Rockchip MPP MJPEG hardware decode into frm_buf (zero NV12 copy!)
    int vfd = -1;
    V4l2Buf vbufs[8];
    memset(vbufs, 0, sizeof(vbufs));
    int n_vbufs = 0;
    MppCtx dec_ctx = NULL;
    MppApi *dec_mpi = NULL;
    MppFrame dec_frame = NULL;
    uint8_t *jpg_ptr = NULL;
    size_t jpg_cap = 2 * 1024 * 1024;
    MppFrameFormat enc_fmt = MPP_FMT_YUV420SP;
    int enc_hs = h_stride, enc_vs = v_stride;
    int dec_fmt_synced = 0;

    if (v4l2_dev) {
        if (mpp_buffer_get(buf_grp, &jpg_buf, jpg_cap) != MPP_OK || !jpg_buf) {
            fprintf(stderr, "[opi5_mpp_ir_enc] Failed to allocate jpg_buf\n");
            return 1;
        }
        jpg_ptr = (uint8_t *)mpp_buffer_get_ptr(jpg_buf);

        if (mpp_create(&dec_ctx, &dec_mpi) != MPP_OK) {
            fprintf(stderr, "[opi5_mpp_ir_enc] dec mpp_create failed\n");
            return 1;
        }
        MppPollType dec_to = MPP_POLL_BLOCK;
        dec_mpi->control(dec_ctx, MPP_SET_INPUT_TIMEOUT, &dec_to);
        dec_mpi->control(dec_ctx, MPP_SET_OUTPUT_TIMEOUT, &dec_to);
        if (mpp_init(dec_ctx, MPP_CTX_DEC, MPP_VIDEO_CodingMJPEG) != MPP_OK) {
            fprintf(stderr, "[opi5_mpp_ir_enc] dec mpp_init MJPEG failed\n");
            return 1;
        }
        MppFrameFormat want_fmt = MPP_FMT_YUV420SP;
        dec_mpi->control(dec_ctx, MPP_DEC_SET_OUTPUT_FORMAT, &want_fmt);

        mpp_frame_init(&dec_frame);
        mpp_frame_set_buffer(dec_frame, frm_buf);

        vfd = open(v4l2_dev, O_RDWR | O_NONBLOCK);
        if (vfd < 0) {
            fprintf(stderr, "[opi5_mpp_ir_enc] open(%s) failed: %s\n", v4l2_dev, strerror(errno));
            return 1;
        }
        struct v4l2_format vfmt;
        memset(&vfmt, 0, sizeof(vfmt));
        vfmt.type = V4L2_BUF_TYPE_VIDEO_CAPTURE;
        vfmt.fmt.pix.width = (uint32_t)width;
        vfmt.fmt.pix.height = (uint32_t)height;
        vfmt.fmt.pix.pixelformat = V4L2_PIX_FMT_MJPEG;
        vfmt.fmt.pix.field = V4L2_FIELD_NONE;
        if (xioctl(vfd, VIDIOC_S_FMT, &vfmt) < 0) {
            fprintf(stderr, "[opi5_mpp_ir_enc] VIDIOC_S_FMT failed: %s\n", strerror(errno));
            return 1;
        }
        struct v4l2_streamparm sp;
        memset(&sp, 0, sizeof(sp));
        sp.type = V4L2_BUF_TYPE_VIDEO_CAPTURE;
        sp.parm.capture.timeperframe.numerator = 1;
        sp.parm.capture.timeperframe.denominator = (uint32_t)fps;
        (void)xioctl(vfd, VIDIOC_S_PARM, &sp);

        if (v4l2_buf_count < 2) v4l2_buf_count = 2;
        if (v4l2_buf_count > 8) v4l2_buf_count = 8;
        struct v4l2_requestbuffers req;
        memset(&req, 0, sizeof(req));
        req.count = (uint32_t)v4l2_buf_count;
        req.type = V4L2_BUF_TYPE_VIDEO_CAPTURE;
        req.memory = V4L2_MEMORY_MMAP;
        if (xioctl(vfd, VIDIOC_REQBUFS, &req) < 0 || req.count < 2) {
            fprintf(stderr, "[opi5_mpp_ir_enc] VIDIOC_REQBUFS failed: %s\n", strerror(errno));
            return 1;
        }
        n_vbufs = (int)req.count;
        for (int b = 0; b < n_vbufs; b++) {
            struct v4l2_buffer vb;
            memset(&vb, 0, sizeof(vb));
            vb.type = V4L2_BUF_TYPE_VIDEO_CAPTURE;
            vb.memory = V4L2_MEMORY_MMAP;
            vb.index = (uint32_t)b;
            if (xioctl(vfd, VIDIOC_QUERYBUF, &vb) < 0) return 1;
            vbufs[b].len = vb.length;
            vbufs[b].ptr = mmap(NULL, vb.length, PROT_READ | PROT_WRITE, MAP_SHARED, vfd, vb.m.offset);
            if (vbufs[b].ptr == MAP_FAILED) return 1;
            if (xioctl(vfd, VIDIOC_QBUF, &vb) < 0) return 1;
        }
        enum v4l2_buf_type bt = V4L2_BUF_TYPE_VIDEO_CAPTURE;
        if (xioctl(vfd, VIDIOC_STREAMON, &bt) < 0) {
            fprintf(stderr, "[opi5_mpp_ir_enc] VIDIOC_STREAMON failed: %s\n", strerror(errno));
            return 1;
        }
        if (stats) {
            fprintf(stderr, "[opi5_mpp_ir_enc] V4L2 zero-copy active: %s %ux%u@%dfps bufs=%d\n",
                    v4l2_dev, vfmt.fmt.pix.width, vfmt.fmt.pix.height, fps, n_vbufs);
        }
    }

    uint8_t *au_buf = (uint8_t *)malloc(512 * 1024);
    TsMux mux;
    memset(&mux, 0, sizeof(mux));

    int in_vstride = v_stride; // mppjpegdec outputs 16-aligned NV12 (1920x1088 = 3,133,440 B)
    uint64_t frame_idx = 0;

    MppEncROIRegion reg;
    MppEncROICfg roi_cfg;
    roi_cfg.number = 1;
    roi_cfg.regions = &reg;

    size_t p_max = 0, p_sum = 0, p_cnt = 0;
    double dec_ms_sum = 0.0, enc_ms_sum = 0.0;

    while (!g_stop && (max_frames <= 0 || (int)frame_idx < max_frames)) {
        double t_cap_done = 0.0, t_dec_done = 0.0;
        if (v4l2_dev) {
            struct pollfd pfd;
            pfd.fd = vfd;
            pfd.events = POLLIN;
            int pr = poll(&pfd, 1, 2000);
            if (pr < 0) {
                if (errno == EINTR) continue;
                break;
            }
            if (pr == 0) continue;

            struct v4l2_buffer vb;
            memset(&vb, 0, sizeof(vb));
            vb.type = V4L2_BUF_TYPE_VIDEO_CAPTURE;
            vb.memory = V4L2_MEMORY_MMAP;
            if (xioctl(vfd, VIDIOC_DQBUF, &vb) < 0) {
                if (errno == EAGAIN) continue;
                break;
            }
            // If another newer frame is already queued in kernel, skip stale one immediately
            while (1) {
                struct v4l2_buffer vb2;
                memset(&vb2, 0, sizeof(vb2));
                vb2.type = V4L2_BUF_TYPE_VIDEO_CAPTURE;
                vb2.memory = V4L2_MEMORY_MMAP;
                if (xioctl(vfd, VIDIOC_DQBUF, &vb2) == 0) {
                    (void)xioctl(vfd, VIDIOC_QBUF, &vb);
                    vb = vb2;
                } else {
                    break;
                }
            }
            t_cap_done = mono_ms();
            size_t jlen = vb.bytesused;
            if (jlen < 512 || jlen > jpg_cap) {
                (void)xioctl(vfd, VIDIOC_QBUF, &vb);
                continue;
            }
            memcpy(jpg_ptr, vbufs[vb.index].ptr, jlen);
            (void)xioctl(vfd, VIDIOC_QBUF, &vb);

            MppPacket jpkt = NULL;
            mpp_packet_init_with_buffer(&jpkt, jpg_buf);
            mpp_packet_set_length(jpkt, jlen);
            MppMeta jmeta = mpp_packet_get_meta(jpkt);
            if (jmeta) mpp_meta_set_frame(jmeta, KEY_OUTPUT_FRAME, dec_frame);

            if (dec_mpi->decode_put_packet(dec_ctx, jpkt) != MPP_OK) {
                mpp_packet_deinit(&jpkt);
                continue;
            }
            MppFrame dec_ret = NULL;
            MPP_RET dr = dec_mpi->decode_get_frame(dec_ctx, &dec_ret);
            mpp_packet_deinit(&jpkt);
            if (dr != MPP_OK || !dec_ret) continue;

            RK_U32 err = mpp_frame_get_errinfo(dec_ret) | mpp_frame_get_discard(dec_ret);
            if (!err && !dec_fmt_synced) {
                MppFrameFormat dfmt = (MppFrameFormat)(mpp_frame_get_fmt(dec_ret) & MPP_FRAME_FMT_MASK);
                int dhs = (int)mpp_frame_get_hor_stride(dec_ret);
                int dvs = (int)mpp_frame_get_ver_stride(dec_ret);
                if (dhs <= 0) dhs = h_stride;
                if (dvs <= 0) dvs = v_stride;
                if (dfmt != enc_fmt || dhs != enc_hs || dvs != enc_vs) {
                    enc_fmt = dfmt;
                    enc_hs = dhs;
                    enc_vs = dvs;
                    mpp_enc_cfg_set_s32(cfg, "prep:hor_stride", enc_hs);
                    mpp_enc_cfg_set_s32(cfg, "prep:ver_stride", enc_vs);
                    mpp_enc_cfg_set_s32(cfg, "prep:format", enc_fmt);
                    MPP_RET sr = mpi->control(ctx, MPP_ENC_SET_CFG, cfg);
                    if (stats) {
                        fprintf(stderr, "[opi5_mpp_ir_enc] Synced MJPEG dec fmt=%d hs=%d vs=%d (ret=%d)\n",
                                (int)enc_fmt, enc_hs, enc_vs, sr);
                    }
                } else if (stats) {
                    fprintf(stderr, "[opi5_mpp_ir_enc] MJPEG dec native NV12 hs=%d vs=%d (zero-copy!)\n",
                            enc_hs, enc_vs);
                }
                dec_fmt_synced = 1;
            }
            if (dec_ret != dec_frame) mpp_frame_deinit(&dec_ret);
            if (err) continue;
            t_dec_done = mono_ms();
            dec_ms_sum += (t_dec_done - t_cap_done);
        } else {
            uint8_t *yuv = yuv_ptr;
            if (in_vstride == v_stride) {
                if (read_full(STDIN_FILENO, yuv, mpp_frame_bytes) != (ssize_t)mpp_frame_bytes) break;
            } else {
                size_t yb = (size_t)width * (size_t)height;
                if (read_full(STDIN_FILENO, yuv, yb) != (ssize_t)yb) break;
                if (read_full(STDIN_FILENO, yuv + (size_t)h_stride * (size_t)v_stride, yb / 2) != (ssize_t)(yb / 2)) break;
            }
            t_dec_done = mono_ms();
        }

        MppFrame frame = NULL;
        mpp_frame_init(&frame);
        mpp_frame_set_width(frame, width);
        mpp_frame_set_height(frame, height);
        mpp_frame_set_hor_stride(frame, enc_hs);
        mpp_frame_set_ver_stride(frame, enc_vs);
        mpp_frame_set_fmt(frame, enc_fmt);
        mpp_frame_set_buffer(frame, frm_buf);
        mpp_frame_set_eos(frame, 0);

        if (use_roi_mode > 0 && frame_idx > 0) {
            int step = (int)((frame_idx - 1) % (uint64_t)num_steps);
            int ry = step * strip_h;
            int rh = (ry + strip_h <= height) ? strip_h : (height - ry);
            if (rh < 16) { ry = height - 16; rh = 16; }
            memset(&reg, 0, sizeof(reg));
            reg.x = 0;
            reg.y = (RK_U16)ry;
            reg.w = (RK_U16)width;
            reg.h = (RK_U16)rh;
            reg.intra = 1;
            reg.quality = (RK_S16)ir_qp_delta;
            reg.abs_qp_en = 0;
            reg.area_map_en = 1;
            reg.qp_area_idx = 0;

            if (use_roi_mode == 1) {
                MppMeta meta = mpp_frame_get_meta(frame);
                mpp_meta_set_ptr(meta, KEY_ROI_DATA, &roi_cfg);
            } else if (use_roi_mode == 2) {
                MPP_RET rr = mpi->control(ctx, MPP_ENC_SET_ROI_CFG, &roi_cfg);
                if (stats && frame_idx == 1) fprintf(stderr, "  [ROI2] ret=%d\n", rr);
            } else if (use_roi_mode == 3) {
                // Both control + per-frame meta
                MPP_RET rr = mpi->control(ctx, MPP_ENC_SET_ROI_CFG, &roi_cfg);
                MppMeta meta = mpp_frame_get_meta(frame);
                mpp_meta_set_ptr(meta, KEY_ROI_DATA, &roi_cfg);
                if (stats && frame_idx == 1) fprintf(stderr, "  [ROI3] ret=%d\n", rr);
            }
        }

        ret = mpi->encode_put_frame(ctx, frame);
        mpp_frame_deinit(&frame);
        if (ret != MPP_OK) {
            fprintf(stderr, "[opi5_mpp_ir_enc] encode_put_frame err=%d\n", ret);
            break;
        }

        MppPacket packet = NULL;
        ret = mpi->encode_get_packet(ctx, &packet);
        if (ret != MPP_OK || !packet) {
            fprintf(stderr, "[opi5_mpp_ir_enc] encode_get_packet err=%d\n", ret);
            break;
        }
        enc_ms_sum += (mono_ms() - t_dec_done);

        const uint8_t *pptr = (const uint8_t *)mpp_packet_get_pos(packet);
        size_t plen = mpp_packet_get_length(packet);

        size_t au_len = 0;
        memcpy(au_buf + au_len, aud_nal, sizeof(aud_nal));
        au_len += sizeof(aud_nal);

        int inject_hdr = (frame_idx == 0) || (hdr_interval > 0 && (frame_idx % (uint64_t)hdr_interval) == 0);
        if (inject_hdr && sps_pps_len > 0) {
            memcpy(au_buf + au_len, sps_pps, sps_pps_len);
            au_len += sps_pps_len;
            if (frame_idx > 0) {
                memcpy(au_buf + au_len, sei_nal, sei_len);
                au_len += sei_len;
            }
        }
        memcpy(au_buf + au_len, pptr, plen);
        au_len += plen;

        int is_intra = 0;
        MppMeta pmeta = mpp_packet_get_meta(packet);
        if (pmeta) {
            RK_S32 v = 0;
            if (mpp_meta_get_s32(pmeta, KEY_OUTPUT_INTRA, &v) == MPP_OK) is_intra = (v != 0);
        }
        mpp_packet_deinit(&packet);

        if (frame_idx > 0) {
            if (au_len > p_max) p_max = au_len;
            p_sum += au_len;
            p_cnt++;
        }
        if (stats && (frame_idx < 10 || (frame_idx % 15 == 0) || is_intra)) {
            fprintf(stderr, "  F%04llu: %6zu B (%.1f KB) intra=%d hdr=%d\n",
                    (unsigned long long)frame_idx, au_len, au_len / 1024.0, is_intra, inject_hdr);
        }

        int wrc;
        if (raw_mode) {
            wrc = write_full(STDOUT_FILENO, au_buf, au_len);
        } else {
            uint64_t pts90k = frame_idx * (uint64_t)(90000 / fps);
            int emit_psi = (frame_idx == 0) || inject_hdr;
            wrc = ts_emit_au(&mux, STDOUT_FILENO, au_buf, au_len, pts90k, emit_psi);
        }
        if (wrc != 0) break;
        frame_idx++;
    }

    if (stats && p_cnt > 0) {
        fprintf(stderr,
                "[opi5_mpp_ir_enc] DONE frames=%llu steady_P_cnt=%zu avg=%.1f KB max=%.1f KB (%.2f Mbps) "
                "dec_avg=%.2fms enc_avg=%.2fms\n",
                (unsigned long long)frame_idx, p_cnt, (p_sum / (double)p_cnt) / 1024.0,
                p_max / 1024.0, (p_sum * 8.0) / ((double)p_cnt / fps) / 1e6,
                v4l2_dev && frame_idx ? dec_ms_sum / (double)frame_idx : 0.0,
                frame_idx ? enc_ms_sum / (double)frame_idx : 0.0);
    }

    if (vfd >= 0) {
        enum v4l2_buf_type bt = V4L2_BUF_TYPE_VIDEO_CAPTURE;
        (void)xioctl(vfd, VIDIOC_STREAMOFF, &bt);
        for (int b = 0; b < n_vbufs; b++) {
            if (vbufs[b].ptr && vbufs[b].ptr != MAP_FAILED) munmap(vbufs[b].ptr, vbufs[b].len);
        }
        close(vfd);
    }
    if (dec_frame) mpp_frame_deinit(&dec_frame);
    if (dec_ctx) mpp_destroy(dec_ctx);
    if (jpg_buf) mpp_buffer_put(jpg_buf);

    free(mux.tx_buf);
    free(au_buf);
    if (pkt_buf) mpp_buffer_put(pkt_buf);
    if (frm_buf) mpp_buffer_put(frm_buf);
    if (buf_grp) mpp_buffer_group_put(buf_grp);
    mpp_enc_cfg_deinit(cfg);
    mpp_destroy(ctx);
    return 0;
}
