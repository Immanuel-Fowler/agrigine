"""joblib helpers: one BLAS thread per worker, big arrays passed as arguments so they are memory-mapped, not copied."""
from __future__ import annotations

import os
from contextlib import contextmanager

from joblib import Parallel, delayed  # noqa: F401  (re-exported)

N_JOBS = os.cpu_count() or 4


@contextmanager
def single_thread():
    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=1):
        yield


def run(jobs, n_jobs: int = N_JOBS):
    """Runs delayed() jobs across the cores with memory-mapped arguments."""
    return Parallel(n_jobs=n_jobs, max_nbytes='50M')(jobs)
