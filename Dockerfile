FROM condaforge/miniforge3:24.11.3-2

ENV DEBIAN_FRONTEND=noninteractive
WORKDIR /app

# Single env (/app/env): MCP server, job scripts and trRNA2.predict all run on
# /app/env/bin/python. perl is needed by the MSA search scripts.
# PyRosetta is NOT installed (license); mount it, see README.
RUN mamba create -y -p /app/env -c conda-forge python=3.10 pip perl && mamba clean -afy
RUN /app/env/bin/pip install --no-cache-dir \
      torch==2.5.1 --index-url https://download.pytorch.org/whl/cu121
RUN /app/env/bin/pip install --no-cache-dir \
      fastmcp==4.1.8 mcp==2.3.0 pydantic-settings loguru click \
      numpy==2.1.2 pandas==2.3.3 scipy==1.15.2 sympy==1.13.1 tqdm \
      absl-py==2.1.0 biopython==1.85 dm-tree==0.1.9 wrapt einops==0.8.1 \
      ml-collections==1.0.0 torch-geometric==2.6.1

# trRosettaRNA2 source at the pinned commit (scripts run `python -m trRNA2.predict`
# from repo/trRosettaRNA2). Vendored MSA binaries are committed without +x.
# The repo dir is world-writable: PyRosetta mode writes init.pdb into the cwd.
ARG TRRNA2_COMMIT=72d49c7a1650851fa1b2353802ffca05d90958f3
RUN for i in 1 2 3; do git clone https://github.com/YangLab-SDU/trRosettaRNA2 /app/repo/trRosettaRNA2 && break || (rm -rf /app/repo/trRosettaRNA2; sleep 5); done \
    && git -C /app/repo/trRosettaRNA2 checkout ${TRRNA2_COMMIT} \
    && rm -rf /app/repo/trRosettaRNA2/.git \
    && chmod a+x /app/repo/trRosettaRNA2/scripts/bin/* /app/repo/trRosettaRNA2/scripts/utils/* \
    && chmod a+rwx /app/repo/trRosettaRNA2

# Pretrained weights (~108 MB) at the path scripts/lib/trrna2_utils.py expects
RUN mkdir -p /app/examples/models && cd /app/examples/models \
    && wget -q --tries=3 http://yanglab.qd.sdu.edu.cn/trRosettaRNA/download/params_trRNA2.tar.bz2 \
    && tar -jxf params_trRNA2.tar.bz2 && rm params_trRNA2.tar.bz2 \
    && printf '%s\n' \
      "09e039f3e1383366438f159d27c663a253bd110412cece7da6232d6b31b01d3b  params/models/model_1.pth.tar" \
      "23defcc04f02613c07cf9ca4653e9367845480e249a4c90e32a61cfa82bb6ec8  params/models_ss/model_1_finetune.pth.tar" \
      "79ee6324fcf377950d63643a538b1ecd8f5b768f27f40ac63f83060ad66c25a2  params/models_ss/model_2_finetune.pth.tar" \
      "6ee709e30ff32f7b90791628b8bde7aa8bc877c2e7878b9f3bcb0e66b4af4eb3  params/models_ss/model_3_finetune.pth.tar" \
      "fb8863db5c606abceda7746d42f3e8a3082190ee04f459ad2e698c8baff04af9  params/config/model_1.json" \
      | sha256sum -c - \
    && chmod -R a+rX /app/examples/models

COPY --chmod=a+rX src/ ./src/
COPY --chmod=a+rX scripts/ ./scripts/
COPY --chmod=a+rX examples/ ./examples/

RUN mkdir -p /app/jobs /app/results /app/tmp \
    && chmod a+rwx /app/jobs /app/results /app/tmp

# The scripts only accept paths under TRRNA2_ALLOWED_ROOTS (default: /app).
# Inside the container, widen it to / so mounted `pwd` paths are accepted.
ENV HOME=/tmp \
    PYTHONUNBUFFERED=1 \
    MPLCONFIGDIR=/tmp/matplotlib \
    NUMBA_CACHE_DIR=/tmp/numba_cache \
    TORCHINDUCTOR_CACHE_DIR=/tmp/torch_cache \
    TRRNA2_ALLOWED_ROOTS=/ \
    PATH=/app/env/bin:$PATH
ENTRYPOINT []
CMD ["/app/env/bin/python", "src/server.py"]
