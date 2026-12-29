from Crypto.PublicKey import RSA
from Crypto.Cipher import PKCS1_OAEP
from Crypto.Random import get_random_bytes


def rsa_generate_keypair():
    key = RSA.generate(2048)
    private_key = key
    public_key = key.publickey()
    return private_key, public_key


def rsa_encrypt(public_key, plaintext: bytes) -> bytes:
    cipher = PKCS1_OAEP.new(public_key)
    return cipher.encrypt(plaintext)


def rsa_decrypt(private_key, ciphertext: bytes) -> bytes:
    cipher = PKCS1_OAEP.new(private_key)
    return cipher.decrypt(ciphertext)


def run_rsa_handshake(server_private_key=None, server_public_key=None) -> bytes:
    """Simulate one RSA-2048 key exchange between a server and a client.

    If a server keypair is not supplied, one is generated on the
    spot, which is convenient for a single standalone run (see the
    __main__ block below) but NOT what you want when benchmarking
    many trials in a loop.

    RSA-2048 key generation involves a randomised search for large
    primes and has high, unpredictable variance on its own, often
    ranging from tens of milliseconds to well over a second. A real
    server generates its key pair once and reuses it across many
    client connections; it does not regenerate a fresh key pair for
    every single handshake. For benchmarking, generate the server
    keypair once outside the timing loop and pass it in here, via
    functools.partial or similar, so each timed trial measures only
    the per-connection exchange cost, not key generation noise.
    """
    if server_private_key is None or server_public_key is None:
        server_private_key, server_public_key = rsa_generate_keypair()

    # Client side: fresh random session secret, encrypted with the
    # server's public key.
    client_secret = get_random_bytes(32)
    ciphertext = rsa_encrypt(server_public_key, client_secret)

    # Server side: decrypt to recover the same secret.
    server_secret = rsa_decrypt(server_private_key, ciphertext)

    assert client_secret == server_secret, "RSA handshake mismatch!"

    return server_secret


if __name__ == "__main__":
    key = run_rsa_handshake()
    print("RSA session secret:", key.hex())
