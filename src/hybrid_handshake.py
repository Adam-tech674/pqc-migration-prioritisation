import oqs
from Crypto.Hash import SHA384
from Crypto.Protocol.KDF import HKDF
from Crypto.Random import get_random_bytes

from rsa_handshake import rsa_generate_keypair, rsa_encrypt, rsa_decrypt

KEM_ALG = "ML-KEM-768"


def server_generate_kem_keypair():
    kem = oqs.KeyEncapsulation(KEM_ALG)
    public_key = kem.generate_keypair()
    return kem, public_key
    # kem object must stay alive until decapsulation


def client_encapsulate(server_public_key: bytes):
    kem = oqs.KeyEncapsulation(KEM_ALG)
    ciphertext, shared_secret = kem.encap_secret(server_public_key)
    return ciphertext, shared_secret


def server_decapsulate(kem, ciphertext: bytes) -> bytes:
    return kem.decap_secret(ciphertext)


def derive_hybrid_session_key(rsa_secret: bytes,
                               kyber_secret: bytes) -> bytes:
    # Concatenation combiner: safe if at least one component
    # remains unbroken. See Pathum and De Silva (2026) and the
    # IETF hybrid key exchange drafts (Chapter Two, Sec 2.4.2).
    combined = rsa_secret + kyber_secret
    return HKDF(combined, 32, salt=b"", hashmod=SHA384, num_keys=1)


def run_hybrid_handshake(server_rsa_private=None, server_rsa_public=None,
                          kem=None, server_kyber_public=None) -> bytes:
    """Simulate one hybrid RSA-2048 + ML-KEM-768 key exchange between
    a server and a client.

    If a server RSA keypair and Kyber keypair are not supplied, fresh
    ones are generated on the spot, convenient for a single
    standalone run (see the __main__ block below) but NOT what you
    want when benchmarking many trials: RSA-2048 key generation alone
    has high, unpredictable variance (often 50ms to well over a
    second), which would otherwise swamp the actual handshake cost
    this function is meant to measure. For benchmarking, generate
    both server keypairs once outside the timing loop and pass them
    in here, so each timed trial measures only the per-connection
    exchange, matching how a real server reuses a long-lived identity
    across many client connections rather than regenerating it every
    time.
    """
    if server_rsa_private is None or server_rsa_public is None:
        server_rsa_private, server_rsa_public = rsa_generate_keypair()
    if kem is None or server_kyber_public is None:
        kem, server_kyber_public = server_generate_kem_keypair()

    # --- Client side ---
    client_rsa_secret = get_random_bytes(32)
    rsa_ciphertext = rsa_encrypt(server_rsa_public, client_rsa_secret)
    kyber_ciphertext, client_kyber_secret = client_encapsulate(
        server_kyber_public)
    client_hybrid_key = derive_hybrid_session_key(
        client_rsa_secret, client_kyber_secret)

    # --- Server side: decrypt / decapsulate and derive the same key ---
    server_rsa_secret = rsa_decrypt(server_rsa_private, rsa_ciphertext)
    server_kyber_secret = server_decapsulate(kem, kyber_ciphertext)
    server_hybrid_key = derive_hybrid_session_key(
        server_rsa_secret, server_kyber_secret)

    assert client_hybrid_key == server_hybrid_key, \
        "Hybrid handshake mismatch!"

    return server_hybrid_key


if __name__ == "__main__":
    key = run_hybrid_handshake()
    print("Hybrid session key:", key.hex())
