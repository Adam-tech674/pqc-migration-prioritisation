from Crypto.PublicKey import RSA
from Crypto.Cipher import PKCS1_OAEP
from Crypto.Random import get_random_bytes

def generate_rsa_keypair(bits: int = 2048):
    key = RSA.generate(bits)
    return key, key.publickey()

def client_encrypt_session_key(server_public_key: RSA.RsaKey) -> tuple[bytes, bytes]:
    session_key = get_random_bytes(32)  # AES-256 symmetric key
    cipher_rsa = PKCS1_OAEP.new(server_public_key)
    encrypted_session_key = cipher_rsa.encrypt(session_key)
    return session_key, encrypted_session_key

def server_decrypt_session_key(private_key: RSA.RsaKey, encrypted_session_key: bytes) -> bytes:
    cipher_rsa = PKCS1_OAEP.new(private_key)
    return cipher_rsa.decrypt(encrypted_session_key)

if __name__ == "__main__":
    # Generate RSA keypair
    private_key, public_key = generate_rsa_keypair()

    # Client encrypts a session key
    session_key, encrypted_session_key = client_encrypt_session_key(public_key)
    print("Client generated session key:", session_key.hex())

    # Server decrypts the session key
    decrypted_session_key = server_decrypt_session_key(private_key, encrypted_session_key)
    print("Server decrypted session key:", decrypted_session_key.hex())

    # Verify both sides match
    assert session_key == decrypted_session_key, "Key exchange failed!"
    print("Handshake successful: keys match.")

