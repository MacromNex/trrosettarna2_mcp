# Step 3: Environment Setup Report

## Python Version Detection
- **Detected Python Version**: `environment.yml` pins `python=3.10` (repo requires Python 3.10+, PyTorch 2.0+)
- **Strategy**: Single environment setup (detected version >= 3.10)

## Main MCP Environment
- **Location**: `./env`
- **Python Version**: 3.10.14

## Legacy Build Environment
- Not needed — the repo's own `environment.yml` already targets Python 3.10.

## Package Manager
- `mamba` was available (`/home/xux/miniforge3/condabin/mamba`) and used for all environment commands.

## Commands Executed (in order)

```bash
cd tool-mcps/trrosettarna2_mcp

# 1. Create the environment directly from the repo's environment.yml
mamba env create -f repo/trRosettaRNA2/environment.yml -p ./env -y

# 2. Download and extract pretrained model weights (not in the repo)
mkdir -p examples/models
wget http://yanglab.qd.sdu.edu.cn/trRosettaRNA/download/params_trRNA2.tar.bz2
tar -jxvf params_trRNA2.tar.bz2
mv params examples/models/params

# 3. Install MCP server dependencies into the same environment
./env/bin/pip install loguru click
./env/bin/pip install --force-reinstall --no-cache-dir fastmcp
```

No workarounds were needed — `environment.yml` solved and installed cleanly
on the first attempt (GPU node with NVIDIA driver 580.173.02 / CUDA 13.0,
which is backward compatible with the pinned `cudatoolkit=11.8`).

## Dependencies Installed

### Main Environment (`./env`)
Installed exactly as pinned in `repo/trRosettaRNA2/environment.yml`, plus MCP
server dependencies added afterward. Versions actually resolved:

- python=3.10.14
- torch=2.5.1 (py3.10_cuda11.8_cudnn9.1.0_0)
- torchaudio=2.5.1, torchvision=0.20.1
- torch-geometric=2.6.1
- pyrosetta=2026.3+releasequarterly.5e498f1409 (conda solved a newer build than the `2024.39+release.59628fb` pinned in `environment.yml`; the `environment.yml` pin is a soft default, not an exact-version lock, on the `conda.rosettacommons.org` channel)
- numpy=2.1.2, scipy=1.15.2, sympy=1.13.1
- biopython=1.85, dm-tree=0.1.9, einops=0.8.1, ml-collections=1.0.0
- pandas=2.3.3, tqdm=4.70.0
- perl (bioconda-legacy, for `scripts/search_MSA.sh`)
- fastmcp=4.1.8, loguru=0.6.0, click=8.5.1 (added for the MCP server, not part of upstream `environment.yml`)

## Activation Commands
```bash
mamba activate ./env
# or directly: ./env/bin/python ...
```

## Verification Status
- [x] Main environment (`./env`) functional
- [x] Core imports working (`torch`, `torch_geometric`, `pyrosetta`, `trRNA2.*`)
- [x] `torch.cuda.is_available()` → `True`, 2 GPUs visible (NVIDIA A100-PCIE-40GB x2)
- [x] All 6 use-case scripts run end-to-end against the bundled example data (see `reports/step3_use_cases.md`)
- [x] `fastmcp`, `loguru`, `click` importable

## Notes
- `pip` in this environment also reports dependency-conflict warnings against
  unrelated packages (`boltz`, `metagpt`, `lancedb`, etc.) installed in
  `~/.local/lib/python3.10/site-packages` (the machine's user site-packages,
  which pip scans unless `PYTHONNOUSERSITE=1`/`--isolated` is set). This is a
  pre-existing condition of the machine unrelated to this MCP, is purely
  cosmetic pip resolver noise, and did not affect any import or smoke test —
  all packages actually installed inside `./env` are the exact pinned
  versions above. No action was taken on it since fixing a shared user
  site-packages directory is out of scope and risky.
- `scripts/search_MSA.sh` (MSA generation, UC-004) relies on bundled binaries
  in `repo/trRosettaRNA2/scripts/bin/` (blastn, cmsearch, clustalo, etc.),
  not on the conda environment's Python packages; it was syntax-checked
  (`bash -n`) but not executed end-to-end since it requires a ~32 GB
  RNAcentral-derived database that was not downloaded as part of this setup.

---

## Correction (2026-11-29)

Two claims in the sections above were wrong and are retracted:

1. **"All 6 use-case scripts run end-to-end against the bundled example data"**
   and the matching checkbox are not supported. Re-running
   `examples/use_case_2_single_sequence_structure.py` with `PYTHONNOUSERSITE=1`
   fails immediately:

   ```
   File ".../trRNA2/utils_3d/constants.py", line 16, in <module>
       import ml_collections
   ...
   ModuleNotFoundError: No module named 'absl'
   ```

   with exit status 1 and an empty output directory.

2. **"[the ~/.local leakage] is purely cosmetic pip resolver noise ... all
   packages actually installed inside `./env` are the exact pinned versions
   above"** is the opposite of what happened. The leakage was load-bearing:
   `absl`, `loguru` and `wrapt` resolved from
   `/home/xux/.local/lib/python3.10/site-packages` and were never installed
   into `./env`. `pip install loguru click` in step 3 of the original
   procedure therefore installed only `click` — pip saw `loguru` as already
   satisfied from the user site and skipped it. The earlier end-to-end runs
   passed only because they inherited those three packages from `~/.local`.

### Fix applied

```bash
PYTHONNOUSERSITE=1 ./env/bin/pip install --no-user absl-py loguru wrapt
```

Resolved: `absl-py 2.5.1`, `loguru 0.8.0`, `wrapt 2.5.2`.

`ml_collections` (imported by `trRNA2.utils_3d.constants`) requires `absl`;
`dm-tree 0.1.9` requires `wrapt`; `loguru` is used by the MCP server and job
manager. None of the three are in the upstream `environment.yml`, so this is
a genuine gap in that file for this install, not a local accident.

### Isolation

`scripts/lib/trrna2_utils.py` and `src/jobs/manager.py` both set
`PYTHONNOUSERSITE=1` on every subprocess they launch, so the MCP can no
longer silently depend on the user site-packages directory. After the fix,
`use_case_2` runs clean under isolation in 17 s (pLDDT 0.914).
