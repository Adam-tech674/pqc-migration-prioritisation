# TLS benchmark setup

The TLS benchmark source is `tls_bench.c`. It is a supplementary OpenSSL TLS 1.3 key-exchange experiment and is distinct from the Python RSA–ML-KEM handshake prototype.

Local test certificate and key files are deliberately excluded from version control:

```bash
openssl req -x509 -newkey rsa:2048 -keyout tls/key.pem -out tls/cert.pem \
  -nodes -days 365 -subj "/CN=localhost"
gcc tls/tls_bench.c -o tls/tls_bench -lssl -lcrypto
```

Do not commit `key.pem`, `cert.pem`, or the compiled `tls_bench` binary.
