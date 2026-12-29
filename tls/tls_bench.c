/*
 * tls_bench.c  Paired in process TLS 1.3 handshake benchmark.
 *
 * Purpose
 *   Measures the cost of one complete TLS 1.3 handshake (client and server
 *   work together) for two or three key exchange groups, for example plain
 *   X25519 and the hybrid X25519MLKEM768. The handshake runs entirely in
 *   memory (a pair of memory BIOs), so no network is involved. This is the
 *   TLS counterpart of the in process measurement used in the main study.
 *
 * Method (same ideas as the main study)
 *   - Certificates and keys are created once, outside the timed region.
 *   - A warm up is run first and is not recorded.
 *   - Groups are rotated in order from trial to trial, so every group takes
 *     every position equally often. Drift in the machine then affects all
 *     groups alike.
 *   - Only the handshake itself is timed. SSL objects are created before the
 *     clock starts and freed after it stops.
 *   - After the warm up, the program checks the negotiated TLS version and
 *     the negotiated group. If the group is not the one requested (for
 *     example if the library silently fell back to X25519), it stops. A run
 *     that completes therefore really used the requested groups.
 *   - Session tickets are switched off and the client verifies the server's
 *     RSA certificate, so the work in each handshake is the same except for
 *     the key exchange group.
 *
 * Usage
 *   tls_bench cert.pem key.pem TRIALS WARMUP out.csv GROUP1 GROUP2 [GROUP3]
 *   e.g. tls_bench cert.pem key.pem 100 10 tls_day1.csv X25519 X25519MLKEM768
 *
 * Output
 *   out.csv            trial, first_group, then one column per group in
 *                      seconds, named <group>_seconds
 *   out.csv.sizes.csv  bytes sent by the client and by the server during one
 *                      handshake for each group, plus negotiated details
 */
#define _POSIX_C_SOURCE 200809L
#include <openssl/bio.h>
#include <openssl/err.h>
#include <openssl/ssl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <time.h>

#define MAXG 3

static double now_s(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec + (double)t.tv_nsec * 1e-9;
}

static void die(const char *msg) {
    fprintf(stderr, "ERROR: %s\n", msg);
    ERR_print_errors_fp(stderr);
    exit(1);
}

static SSL_CTX *make_ctx(int server, const char *group, const char *cert,
                         const char *key) {
    SSL_CTX *ctx = SSL_CTX_new(server ? TLS_server_method() : TLS_client_method());
    if (!ctx) die("SSL_CTX_new");
    if (!SSL_CTX_set_min_proto_version(ctx, TLS1_3_VERSION) ||
        !SSL_CTX_set_max_proto_version(ctx, TLS1_3_VERSION))
        die("set protocol version");
    if (!SSL_CTX_set1_groups_list(ctx, group)) die("set groups (is the group name valid for this OpenSSL?)");
    SSL_CTX_set_session_cache_mode(ctx, SSL_SESS_CACHE_OFF);
    if (server) {
        if (SSL_CTX_use_certificate_chain_file(ctx, cert) != 1) die("load certificate");
        if (SSL_CTX_use_PrivateKey_file(ctx, key, SSL_FILETYPE_PEM) != 1) die("load private key");
        if (SSL_CTX_check_private_key(ctx) != 1) die("key does not match certificate");
        SSL_CTX_set_num_tickets(ctx, 0);
        SSL_CTX_set_options(ctx, SSL_OP_NO_TICKET);
    } else {
        if (SSL_CTX_load_verify_locations(ctx, cert, NULL) != 1) die("load CA");
        SSL_CTX_set_verify(ctx, SSL_VERIFY_PEER, NULL);
    }
    return ctx;
}

typedef struct {
    double seconds;
    size_t client_bytes, server_bytes;
    char group[64], version[16], cipher[64];
} Result;

/* One full handshake. Returns 0 on success. Fills r. */
static int one_handshake(SSL_CTX *cctx, SSL_CTX *sctx, Result *r) {
    SSL *c = SSL_new(cctx), *s = SSL_new(sctx);
    BIO *cbio = NULL, *sbio = NULL;
    if (!c || !s) die("SSL_new");
    if (!BIO_new_bio_pair(&cbio, 0, &sbio, 0)) die("BIO_new_bio_pair");
    SSL_set_bio(c, cbio, cbio);
    SSL_set_bio(s, sbio, sbio);
    SSL_set_connect_state(c);
    SSL_set_accept_state(s);
    SSL_set1_host(c, "localhost");
    SSL_set_tlsext_host_name(c, "localhost");

    int cdone = 0, sdone = 0, guard = 0, ok = 1;
    double t0 = now_s();
    while (!(cdone && sdone)) {
        if (++guard > 64) { ok = 0; break; }
        if (!cdone) {
            int rc = SSL_do_handshake(c);
            if (rc == 1) cdone = 1;
            else {
                int e = SSL_get_error(c, rc);
                if (e != SSL_ERROR_WANT_READ && e != SSL_ERROR_WANT_WRITE) { ok = 0; break; }
            }
        }
        if (!sdone) {
            int rc = SSL_do_handshake(s);
            if (rc == 1) sdone = 1;
            else {
                int e = SSL_get_error(s, rc);
                if (e != SSL_ERROR_WANT_READ && e != SSL_ERROR_WANT_WRITE) { ok = 0; break; }
            }
        }
    }
    double t1 = now_s();

    if (ok) {
        r->seconds = t1 - t0;
        r->client_bytes = (size_t)BIO_number_written(cbio);
        r->server_bytes = (size_t)BIO_number_written(sbio);
        const char *g = SSL_get0_group_name(c);
        snprintf(r->group, sizeof r->group, "%s", g ? g : "unknown");
        snprintf(r->version, sizeof r->version, "%s", SSL_get_version(c));
        snprintf(r->cipher, sizeof r->cipher, "%s", SSL_get_cipher_name(c));
    }
    SSL_free(c);
    SSL_free(s);
    return ok ? 0 : -1;
}

int main(int argc, char **argv) {
    if (argc < 8 || argc > 6 + MAXG) {
        fprintf(stderr, "usage: %s cert.pem key.pem TRIALS WARMUP out.csv GROUP1 GROUP2 [GROUP3]\n", argv[0]);
        return 2;
    }
    const char *cert = argv[1], *key = argv[2], *out = argv[5];
    int trials = atoi(argv[3]), warmup = atoi(argv[4]);
    int ng = argc - 6;
    if (ng < 2 || ng > MAXG || trials < 1 || warmup < 0) { fprintf(stderr, "bad arguments\n"); return 2; }

    SSL_CTX *cc[MAXG], *sc[MAXG];
    for (int g = 0; g < ng; g++) {
        cc[g] = make_ctx(0, argv[6 + g], cert, key);
        sc[g] = make_ctx(1, argv[6 + g], cert, key);
    }

    /* Warm up, then check what was really negotiated, once per group. */
    char sizes_path[1024];
    snprintf(sizes_path, sizeof sizes_path, "%s.sizes.csv", out);
    FILE *sz = fopen(sizes_path, "w");
    if (!sz) die("cannot open sizes file");
    fprintf(sz, "requested_group,negotiated_group,tls_version,cipher,client_bytes,server_bytes\n");
    for (int g = 0; g < ng; g++) {
        Result r;
        for (int i = 0; i < warmup; i++)
            if (one_handshake(cc[g], sc[g], &r)) die("warm up handshake failed");
        if (one_handshake(cc[g], sc[g], &r)) die("check handshake failed");
        if (strcasecmp(r.group, argv[6 + g]) != 0) {
            fprintf(stderr, "ERROR: requested group %s but negotiated %s\n", argv[6 + g], r.group);
            return 1;
        }
        if (strcmp(r.version, "TLSv1.3") != 0) { fprintf(stderr, "ERROR: version %s\n", r.version); return 1; }
        printf("%-16s negotiated=%s %s %s client_bytes=%zu server_bytes=%zu\n", argv[6 + g], r.group, r.version,
               r.cipher, r.client_bytes, r.server_bytes);
        fprintf(sz, "%s,%s,%s,%s,%zu,%zu\n", argv[6 + g], r.group, r.version, r.cipher, r.client_bytes, r.server_bytes);
    }
    fclose(sz);

    FILE *f = fopen(out, "w");
    if (!f) die("cannot open output file");
    fprintf(f, "trial,first_group");
    for (int g = 0; g < ng; g++) fprintf(f, ",%s_seconds", argv[6 + g]);
    fprintf(f, "\n");
    for (int t = 0; t < trials; t++) {
        double sec[MAXG] = {0};
        for (int k = 0; k < ng; k++) {
            int g = (t + k) % ng; /* rotate the starting group each trial */
            Result r;
            if (one_handshake(cc[g], sc[g], &r)) die("timed handshake failed");
            sec[g] = r.seconds;
        }
        fprintf(f, "%d,%s", t, argv[6 + (t % ng)]);
        for (int g = 0; g < ng; g++) fprintf(f, ",%.9f", sec[g]);
        fprintf(f, "\n");
    }
    fclose(f);
    printf("Saved %s and %s\n", out, sizes_path);
    return 0;
}
