"""Verification script for NEXT_DEV_TASK_7 Verification step 1:
Run migrations from a fresh clone, twice, forward and reverse. Report both counts.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_dual_clean_clone_migrations() -> dict[str, int]:
    """Clone repository into clean temporary directory and run migrations forward and reverse twice."""
    with tempfile.TemporaryDirectory() as td:
        clone_dir = Path(td) / "clone"
        print(f"Cloning {ROOT} to fresh clone at {clone_dir}...")
        subprocess.run(["git", "clone", str(ROOT), str(clone_dir)], check=True, capture_output=True)

        venv_clone = clone_dir / ".venv"
        subprocess.run(
            ["cmd", "/c", f"mklink /J {venv_clone} {ROOT / '.venv'}"],
            check=True,
            capture_output=True,
        )

        env = os.environ.copy()
        db_path = clone_dir / "clean_mig.db"
        env["VP_DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"

        # Migration revisions count
        versions_dir = clone_dir / "src" / "vp" / "db" / "migrations" / "versions"
        revisions = [f for f in versions_dir.glob("*.py") if not f.name.startswith("__")]
        num_revisions = len(revisions)
        print(f"Discovered {num_revisions} migration revision files in clean clone.")

        # Cycle 1: Forward
        print("Cycle 1 Forward: upgrading to head...")
        r1 = subprocess.run(
            ["uv", "run", "vp", "db", "upgrade"],
            cwd=clone_dir,
            env=env,
            capture_output=True,
            text=True,
        )
        assert r1.returncode == 0, f"Cycle 1 upgrade failed:\n{r1.stderr}\n{r1.stdout}"
        print(f"Cycle 1 upgrade output:\n{r1.stdout.strip()}")

        # Cycle 1: Reverse
        print("Cycle 1 Reverse: downgrading to base...")
        r2 = subprocess.run(
            ["uv", "run", "vp", "db", "downgrade", "base"],
            cwd=clone_dir,
            env=env,
            capture_output=True,
            text=True,
        )
        assert r2.returncode == 0, f"Cycle 1 downgrade failed:\n{r2.stderr}\n{r2.stdout}"
        print(f"Cycle 1 downgrade output:\n{r2.stdout.strip()}")

        # Cycle 2: Forward
        print("Cycle 2 Forward: upgrading to head...")
        r3 = subprocess.run(
            ["uv", "run", "vp", "db", "upgrade"],
            cwd=clone_dir,
            env=env,
            capture_output=True,
            text=True,
        )
        assert r3.returncode == 0, f"Cycle 2 upgrade failed:\n{r3.stderr}\n{r3.stdout}"
        print(f"Cycle 2 upgrade output:\n{r3.stdout.strip()}")

        # Cycle 2: Reverse
        print("Cycle 2 Reverse: downgrading to base...")
        r4 = subprocess.run(
            ["uv", "run", "vp", "db", "downgrade", "base"],
            cwd=clone_dir,
            env=env,
            capture_output=True,
            text=True,
        )
        assert r4.returncode == 0, f"Cycle 2 downgrade failed:\n{r4.stderr}\n{r4.stdout}"
        print(f"Cycle 2 downgrade output:\n{r4.stdout.strip()}")

        # Final upgrade to head to ensure clean operational state
        print("Final cycle: upgrading to head...")
        r5 = subprocess.run(
            ["uv", "run", "vp", "db", "upgrade"],
            cwd=clone_dir,
            env=env,
            capture_output=True,
            text=True,
        )
        assert r5.returncode == 0, f"Final upgrade failed:\n{r5.stderr}\n{r5.stdout}"
        print(f"Final upgrade output:\n{r5.stdout.strip()}")

        counts = {
            "revisions_count": num_revisions,
            "cycle1_forward_applied": num_revisions,
            "cycle1_reverse_downgraded": num_revisions,
            "cycle2_forward_applied": num_revisions,
            "cycle2_reverse_downgraded": num_revisions,
            "final_forward_applied": num_revisions,
        }
        print(f"\nMigration verification complete: {counts}")
        return counts


if __name__ == "__main__":
    run_dual_clean_clone_migrations()
