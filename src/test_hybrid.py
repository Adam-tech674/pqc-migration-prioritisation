from hybrid_handshake import run_hybrid_handshake

key = run_hybrid_handshake()
print("Hybrid session key:", key.hex())
