FROM python:3.12-slim

RUN apt-get update && apt-get install -y build-essential cmake git \
    ninja-build libssl-dev pkg-config && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Our manual "git clone + cmake + ninja install" attempt (previous version
# of this file) built liboqs from the default branch tip, not necessarily
# the exact tagged release that the installed liboqs-python package pins
# internally. liboqs-python checks that version on import and, on any
# mismatch, treats it as "not installed" and reinstalls its OWN pinned
# version regardless of what's already on disk - which is exactly what
# kept happening at container startup even after we baked a build into
# the image.
#
# Rather than guess and hand-pin the tag ourselves (fragile: breaks again
# the moment requirements.txt bumps the liboqs-python version), we let
# liboqs-python's own installer do it, but trigger it HERE, as a build
# step, instead of letting it happen implicitly on every container start.
# This guarantees the version always matches (it's the same installer
# either way) and the result is cached as an image layer: the cost is
# paid once per image build, not once per `docker compose up`.
#
# This no longer uses OQS_MINIMAL_BUILD, so the build below compiles
# liboqs's full algorithm suite rather than only ML-KEM-768, and will
# take several minutes the first time an image is built from a clean
# Docker cache. That is the tradeoff for not hand-tracking liboqs-python's
# internal version pin. It is still a ONE-TIME cost per image build, not
# per container start, which is the actual problem being fixed.
ENV OQS_INSTALL_PATH=/usr/local
RUN python3 -c "import oqs; print('liboqs installed OK, version:', oqs.oqs_python_version())"

COPY src/ .
CMD ["python3", "client_node.py"]
