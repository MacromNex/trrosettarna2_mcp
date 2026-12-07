"""MCP server for trRosettaRNA2.

Exposes the six verified use cases of the trRosettaRNA2 RNA structure
prediction protocol, each in a synchronous form (blocks until done) and a
``submit_*`` form that returns a job id for long runs, plus the usual job
management tools.

Upstream: https://github.com/YangLab-SDU/trRosettaRNA2
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Literal, Optional

from fastmcp import FastMCP

SCRIPT_DIR = Path(__file__).resolve().parent
MCP_ROOT = SCRIPT_DIR.parent
SCRIPTS_DIR = MCP_ROOT / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))
sys.path.insert(0, str(SCRIPTS_DIR))

from jobs.manager import job_manager  # noqa: E402
from lib.trrna2_utils import default_pyrosetta_tmpdir  # noqa: E402

try:
    from loguru import logger
except ImportError:  # pragma: no cover
    import logging

    logger = logging.getLogger(__name__)

logger.info(f"trRosettaRNA2 MCP server starting (scripts={SCRIPTS_DIR})")

mcp = FastMCP("trRosettaRNA2")

SSFormat = Literal["dot_bracket", "ct", "bpseq", "prob"]
JobState = Literal["pending", "running", "completed", "failed", "cancelled"]

# Sync tools block the client, so they carry a wall-clock ceiling. 3D folding
# of a short RNA takes ~20 s on an A100; PyRosetta refinement is far slower,
# which is why it is offered only in submit form.
SYNC_TIMEOUT = 1800.0


def _structure_args(
    input_file: str,
    output_dir: str,
    ss_file: Optional[str] = None,
    ss_format: SSFormat = "dot_bracket",
    pyrosetta: bool = False,
    fasta_file: Optional[str] = None,
    nmodels: int = 5,
    dcut: float = 0.45,
    gpu: int = 0,
    nrows: int = 500,
    num_recycles: int = 3,
    tmpdir: Optional[str] = None,
) -> dict:
    args = {"input": input_file, "output": output_dir,
            "gpu": gpu, "nrows": nrows, "num-recycles": num_recycles}
    if ss_file:
        args["ss"] = ss_file
        args["ss-format"] = ss_format
    if pyrosetta:
        args["pyrosetta"] = True
        args["fasta"] = fasta_file
        args["nmodels"] = nmodels
        args["dcut"] = dcut
        args["tmpdir"] = str(tmpdir or default_pyrosetta_tmpdir())
    return args


# ==============================================================================
# Job management
# ==============================================================================

@mcp.tool()
def get_job_status(job_id: str) -> dict:
    """Get the status of a submitted job.

    Args:
        job_id: Job ID returned by a submit_* tool.
    """
    return job_manager.get_job_status(job_id)


@mcp.tool()
def get_job_result(job_id: str) -> dict:
    """Get the result of a finished job, including output file paths.

    Args:
        job_id: Job ID of a completed job.
    """
    return job_manager.get_job_result(job_id)


@mcp.tool()
def get_job_log(job_id: str, tail: int = 50) -> dict:
    """Get the tail of a job's log.

    Args:
        job_id: Job ID to inspect.
        tail: Number of trailing lines to return (0 for the whole log).
    """
    return job_manager.get_job_log(job_id, tail=tail)


@mcp.tool()
def cancel_job(job_id: str) -> dict:
    """Request cancellation of a running job.

    Args:
        job_id: Job ID to cancel.
    """
    return job_manager.cancel_job(job_id)


@mcp.tool()
def list_jobs(status: Optional[JobState] = None) -> dict:
    """List submitted jobs, most recent first.

    Args:
        status: Optional filter: pending, running, completed, failed, cancelled.
    """
    return job_manager.list_jobs(status=status)


# ==============================================================================
# Synchronous prediction tools
# ==============================================================================

@mcp.tool()
def predict_structure_from_msa(
    input_file: str,
    output_dir: str,
    gpu: int = 0,
    nrows: int = 500,
    num_recycles: int = 3,
) -> dict:
    """Predict an RNA 3D structure from a multiple sequence alignment.

    Runs the full trRosettaRNA2 pipeline: the internal trRNA2-SS model
    predicts secondary structure, then the end-to-end network folds the RNA.
    Returns the predicted PDB files, the 2D geometry npz and mean pLDDT.

    Args:
        input_file: Input MSA in A3M format.
        output_dir: Directory for the predicted models and pLDDT.
        gpu: GPU index to run on, or -1 for CPU.
        nrows: Maximum number of MSA rows fed to the network.
        num_recycles: Number of recycling iterations.
    """
    return job_manager.run_sync(
        "predict_structure.py",
        _structure_args(input_file, output_dir, gpu=gpu, nrows=nrows, num_recycles=num_recycles),
        timeout_seconds=SYNC_TIMEOUT,
    )


@mcp.tool()
def predict_single_sequence_structure(
    input_file: str,
    output_dir: str,
    gpu: int = 0,
    nrows: int = 500,
    num_recycles: int = 3,
) -> dict:
    """Predict an RNA 3D structure from a single sequence, without homologs.

    Same network as predict_structure_from_msa, but the input holds only the
    query sequence. Use this when no usable MSA exists; accuracy is lower
    than with a deep alignment.

    Args:
        input_file: Query sequence in A3M or FASTA format (one sequence).
        output_dir: Directory for the predicted models and pLDDT.
        gpu: GPU index to run on, or -1 for CPU.
        nrows: Maximum number of MSA rows fed to the network.
        num_recycles: Number of recycling iterations.
    """
    return job_manager.run_sync(
        "predict_structure.py",
        _structure_args(input_file, output_dir, gpu=gpu, nrows=nrows, num_recycles=num_recycles),
        timeout_seconds=SYNC_TIMEOUT,
    )


@mcp.tool()
def predict_secondary_structure(
    input_file: str,
    output_dir: str,
    nrows: int = 500,
    threshold: float = 0.5,
    gpu: int = 0,
) -> dict:
    """Predict RNA secondary structure with the trRNA2-SS model ensemble.

    Averages three fine-tuned RNAformer models to produce a base-pair
    probability matrix, and writes a CT file of pairs above the threshold.

    Args:
        input_file: Input MSA in A3M format.
        output_dir: Directory for ss_prob.txt and ss.ct.
        nrows: Maximum number of MSA rows fed to the model.
        threshold: Base-pair probability threshold for the CT file.
        gpu: GPU index, or -1 to run on CPU.
    """
    return job_manager.run_sync(
        "predict_secondary_structure.py",
        {"input": input_file, "output": output_dir,
         "nrows": nrows, "threshold": threshold, "gpu": gpu},
        timeout_seconds=SYNC_TIMEOUT,
    )


@mcp.tool()
def predict_structure_with_custom_ss(
    input_file: str,
    ss_file: str,
    output_dir: str,
    ss_format: SSFormat = "dot_bracket",
    gpu: int = 0,
    nrows: int = 500,
    num_recycles: int = 3,
) -> dict:
    """Predict a 3D structure using a secondary structure you supply.

    Skips the internal trRNA2-SS model and folds under the given constraint.
    Use this when you have experimental or curated base pairing.

    Args:
        input_file: Input MSA in A3M format.
        ss_file: Secondary structure file.
        output_dir: Directory for the predicted models and pLDDT.
        ss_format: One of dot_bracket, ct, bpseq, prob.
        gpu: GPU index to run on, or -1 for CPU.
        nrows: Maximum number of MSA rows fed to the network.
        num_recycles: Number of recycling iterations.
    """
    return job_manager.run_sync(
        "predict_structure.py",
        _structure_args(input_file, output_dir, ss_file=ss_file, ss_format=ss_format,
                        gpu=gpu, nrows=nrows, num_recycles=num_recycles),
        timeout_seconds=SYNC_TIMEOUT,
    )


# ==============================================================================
# Asynchronous (submit) tools
# ==============================================================================

@mcp.tool()
def submit_structure_from_msa(
    input_file: str,
    output_dir: str,
    gpu: int = 0,
    nrows: int = 500,
    num_recycles: int = 3,
    job_name: Optional[str] = None,
) -> dict:
    """Submit MSA-based 3D structure prediction as a background job.

    Args:
        input_file: Input MSA in A3M format.
        output_dir: Directory for the predicted models and pLDDT.
        gpu: GPU index to run on, or -1 for CPU.
        nrows: Maximum number of MSA rows fed to the network.
        num_recycles: Number of recycling iterations.
        job_name: Optional label for the job.
    """
    return job_manager.submit_job(
        "predict_structure.py",
        _structure_args(input_file, output_dir, gpu=gpu, nrows=nrows, num_recycles=num_recycles), job_name
    )


@mcp.tool()
def submit_single_sequence_structure(
    input_file: str,
    output_dir: str,
    gpu: int = 0,
    nrows: int = 500,
    num_recycles: int = 3,
    job_name: Optional[str] = None,
) -> dict:
    """Submit single-sequence 3D structure prediction as a background job.

    Args:
        input_file: Query sequence in A3M or FASTA format (one sequence).
        output_dir: Directory for the predicted models and pLDDT.
        gpu: GPU index to run on, or -1 for CPU.
        nrows: Maximum number of MSA rows fed to the network.
        num_recycles: Number of recycling iterations.
        job_name: Optional label for the job.
    """
    return job_manager.submit_job(
        "predict_structure.py",
        _structure_args(input_file, output_dir, gpu=gpu, nrows=nrows, num_recycles=num_recycles), job_name
    )


@mcp.tool()
def submit_secondary_structure(
    input_file: str,
    output_dir: str,
    nrows: int = 500,
    threshold: float = 0.5,
    gpu: int = 0,
    job_name: Optional[str] = None,
) -> dict:
    """Submit secondary structure prediction as a background job.

    Args:
        input_file: Input MSA in A3M format.
        output_dir: Directory for ss_prob.txt and ss.ct.
        nrows: Maximum number of MSA rows fed to the model.
        threshold: Base-pair probability threshold for the CT file.
        gpu: GPU index, or -1 to run on CPU.
        job_name: Optional label for the job.
    """
    return job_manager.submit_job(
        "predict_secondary_structure.py",
        {"input": input_file, "output": output_dir,
         "nrows": nrows, "threshold": threshold, "gpu": gpu},
        job_name,
    )


@mcp.tool()
def submit_structure_with_custom_ss(
    input_file: str,
    ss_file: str,
    output_dir: str,
    ss_format: SSFormat = "dot_bracket",
    gpu: int = 0,
    nrows: int = 500,
    num_recycles: int = 3,
    job_name: Optional[str] = None,
) -> dict:
    """Submit constrained 3D structure prediction as a background job.

    Args:
        input_file: Input MSA in A3M format.
        ss_file: Secondary structure file.
        output_dir: Directory for the predicted models and pLDDT.
        ss_format: One of dot_bracket, ct, bpseq, prob.
        gpu: GPU index to run on, or -1 for CPU.
        nrows: Maximum number of MSA rows fed to the network.
        num_recycles: Number of recycling iterations.
        job_name: Optional label for the job.
    """
    return job_manager.submit_job(
        "predict_structure.py",
        _structure_args(input_file, output_dir, ss_file=ss_file, ss_format=ss_format,
                        gpu=gpu, nrows=nrows, num_recycles=num_recycles),
        job_name,
    )


@mcp.tool()
def submit_pyrosetta_refinement(
    input_file: str,
    fasta_file: str,
    output_dir: str,
    nmodels: int = 5,
    dcut: float = 0.45,
    gpu: int = 0,
    nrows: int = 500,
    num_recycles: int = 3,
    job_name: Optional[str] = None,
    tmpdir: Optional[str] = None,
) -> dict:
    """Submit PyRosetta restraint-based folding and energy minimisation.

    Converts the predicted geometric restraints into Rosetta energy terms and
    generates refined decoys. Slower than the default pipeline; use it when
    the standard prediction shows steric clashes. Submit-only by design.

    Args:
        input_file: Input MSA in A3M format.
        fasta_file: Query sequence in FASTA format.
        output_dir: Directory for the refined models.
        nmodels: Number of decoys to generate.
        dcut: Distance-restraint cutoff.
        gpu: GPU index to run on, or -1 for CPU.
        nrows: Maximum number of MSA rows fed to the network.
        num_recycles: Number of recycling iterations.
        job_name: Optional label for the job.
        tmpdir: Optional scratch directory; defaults to a data-root tmp path.
    """
    return job_manager.submit_job(
        "predict_structure.py",
        _structure_args(input_file, output_dir, pyrosetta=True,
                        fasta_file=fasta_file, nmodels=nmodels, dcut=dcut,
                        gpu=gpu, nrows=nrows, num_recycles=num_recycles,
                        tmpdir=tmpdir),
        job_name,
    )


@mcp.tool()
def submit_msa_generation(
    input_file: str,
    output_dir: str,
    database: str,
    cpu: int = 4,
    job_name: Optional[str] = None,
) -> dict:
    """Submit RNAcentral MSA generation as a background job.

    BLASTN plus an Infernal covariance-model search over ~34 million
    RNAcentral sequences. Submit-only by design: a query with many homologs
    runs well past any sensible synchronous ceiling (a 76-nt tRNA exceeded
    30 minutes), so there is no blocking form of this tool. Poll with
    get_job_status and collect with get_job_result.

    Args:
        input_file: Query sequence in FASTA format.
        output_dir: Directory for the generated MSA.
        database: Path to the RNAcentral-derived database FASTA.
        cpu: Number of CPU cores for the search.
        job_name: Optional label for the job.
    """
    return job_manager.submit_job(
        "generate_msa.py",
        {"input": input_file, "output": output_dir, "database": database, "cpu": cpu},
        job_name,
    )


if __name__ == "__main__":
    mcp.run()
