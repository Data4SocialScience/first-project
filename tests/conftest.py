"""Shared fixtures: temp SQLite DB with migrations, targets document, dirs."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from vp.db.session import make_engine, session_scope
from vp.profiles.targets import TargetsDocument, load_targets_document, resolve_targets

ROOT = Path(__file__).resolve().parents[1]

# The real recogniser takes minutes. A test that needs a listener brings its own.
os.environ["VP_VOICE_LISTENER"] = "off"


@pytest.fixture(autouse=True)
def plain_cli_output(monkeypatch):
    """Keep CLI assertions independent of runner ANSI colour support."""
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("TERM", "dumb")
    monkeypatch.delenv("FORCE_COLOR", raising=False)


@pytest.fixture(autouse=True)
def picture_direction_off(monkeypatch):
    """Tests of the stock search count its model calls. tests/test_picture_direction.py turns
    the picture direction on, as it is in a real run."""
    monkeypatch.setenv("VP_PICTURE_DIRECTION", "off")
    # The order of the calls is part of many tests. tests/test_pictures_at_once.py sets more.
    monkeypatch.setenv("VP_PICTURES_AT_ONCE", "1")


@pytest.fixture(autouse=True)
def legacy_editorial_test_planner(request, monkeypatch):
    """Older editorial fixtures exercise pre-intent responses, not visual selection.

    Keep their real provider parser, but omit the new guide contract in those
    narrowly scoped fixtures. Task16 exercises the guide/intents separately.
    """
    legacy = {"test_r7_verification_e2e.py", "test_r9_task2_script_review.py",
              "test_r11_verification_e2e.py", "test_r11_item4_db_resolution.py",
              "test_r13_verification_e2e.py"}
    if request.path.name in legacy:
        from vp.providers.ollama import OllamaCloudShotPlanner
        original = OllamaCloudShotPlanner.execute

        def execute(self, req):
            return original(self, req.model_copy(update={"params": {**req.params, "visual_news_guide": ""}}))

        monkeypatch.setattr(OllamaCloudShotPlanner, "execute", execute)


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--reverse",
        action="store_true",
        default=False,
        help="Run tests in reverse order",
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--reverse"):
        items.reverse()



import sys
from typing import Any

_ARTIFACTS_DIR = (ROOT / "artifacts").resolve()
_GUARD_ACTIVE = True


def _audit_hook(event: str, args: tuple[Any, ...]) -> None:
    if not _GUARD_ACTIVE:
        return
    if event in (
        "open",
        "os.mkdir",
        "os.remove",
        "os.rmdir",
        "os.rename",
        "os.scandir",
        "os.listdir",
        "sqlite3.connect",
    ):
        if not args:
            return
        target = args[0]
        if isinstance(target, (str, bytes, Path)):
            s = target.decode("utf-8", "replace") if isinstance(target, bytes) else str(target)
            if s.startswith("file:"):
                s = s[5:].split("?")[0]
            target_path = Path(s)
            dir_fd = None
            if event in ("os.remove", "os.rmdir") and len(args) > 1:
                dir_fd = args[1]
            elif event in ("os.mkdir", "os.rename") and len(args) > 2:
                dir_fd = args[2]
            if not target_path.is_absolute() and isinstance(dir_fd, int) and dir_fd >= 0:
                try:
                    target_path = Path(os.readlink(f"/proc/self/fd/{dir_fd}")) / target_path
                except OSError as exc:
                    raise RuntimeError(
                        "Cannot safely resolve test audit directory descriptor"
                    ) from exc
            try:
                p = target_path.resolve()
            except Exception:
                return
            if p == _ARTIFACTS_DIR or _ARTIFACTS_DIR in p.parents:
                raise RuntimeError(
                    f"Test isolation violation: test performed '{event}' on repository artifacts directory: {p}"
                )
            if event == "sqlite3.connect" or (isinstance(target, (str, bytes, Path)) and str(target).endswith(".db")):
                if s and s != ":memory:" and not s.startswith("file::memory:"):
                    import tempfile
                    temp_dir = Path(tempfile.gettempdir()).resolve()
                    is_temp = temp_dir in p.parents or "pytest" in str(p).lower()
                    if p.name == "vp_dev.db" or (not is_temp and (p == ROOT or ROOT in p.parents)):
                        raise RuntimeError(
                            f"Test isolation violation: test performed '{event}' on database file outside tmp_path: {p}"
                        )


sys.addaudithook(_audit_hook)


@pytest.fixture(autouse=True)
def guard_repo_artifacts(request: pytest.FixtureRequest):
    """Guard against tests reading or writing to the repository's artifacts directory."""
    global _GUARD_ACTIVE
    artifacts_dir = _ARTIFACTS_DIR
    _GUARD_ACTIVE = False
    try:
        before_exists = artifacts_dir.exists()
        before_files: dict[Path, float] = {}
        if before_exists:
            for p in artifacts_dir.rglob("*"):
                if p.is_file():
                    try:
                        before_files[p] = p.stat().st_mtime
                    except OSError:
                        pass
    finally:
        _GUARD_ACTIVE = True

    yield

    _GUARD_ACTIVE = False
    try:
        after_exists = artifacts_dir.exists()
        if not before_exists and after_exists:
            pytest.fail(
                f"Test isolation violation: test '{request.node.name}' created repository artifacts directory: {artifacts_dir}"
            )
        if after_exists:
            after_files: dict[Path, float] = {}
            for p in artifacts_dir.rglob("*"):
                if p.is_file():
                    try:
                        after_files[p] = p.stat().st_mtime
                    except OSError:
                        pass
            new_or_modified = [
                p for p, mtime in after_files.items()
                if p not in before_files or mtime != before_files[p]
            ]
            if new_or_modified:
                pytest.fail(
                    f"Test isolation violation: test '{request.node.name}' modified repository artifacts: {new_or_modified}"
                )
    finally:
        _GUARD_ACTIVE = True


@pytest.fixture(autouse=True)
def clean_ledger_registry():
    from vp.ledger.service import LedgerService

    LedgerService.clear_registry()
    yield
    LedgerService.clear_registry()


_REAL_SPEND_DB: Path | None = None


@pytest.fixture(autouse=True, scope="session")
def real_spend_record_untouched():
    """The owner's one shared spend record is never read or changed by tests.

    Its place comes from `vp.ledger.shared.fixed_record_path`, read here before
    any test redirects it, so this guard follows the record wherever it lives.
    """
    global _REAL_SPEND_DB
    from vp.ledger import shared

    _REAL_SPEND_DB = shared.SPEND_DB_PATH
    before = _REAL_SPEND_DB.stat().st_mtime if _REAL_SPEND_DB.exists() else None
    yield
    after = _REAL_SPEND_DB.stat().st_mtime if _REAL_SPEND_DB.exists() else None
    assert after == before, f"the test session changed the real spend record {_REAL_SPEND_DB}"


@pytest.fixture(autouse=True)
def shared_spend_record(tmp_path_factory: pytest.TempPathFactory, monkeypatch):
    """Each test gets its own empty shared spend record, so totals never leak between tests."""
    from vp.ledger import shared

    record = tmp_path_factory.mktemp("spend") / "spend.db"
    monkeypatch.setattr(shared, "SPEND_DB_PATH", record)
    shared.init(by="pytest")
    return record


@pytest.fixture(autouse=True, scope="session")
def isolated_jobs_registry(tmp_path_factory: pytest.TempPathFactory):
    """Tests keep job records in their own folder and never touch real ones.

    Child processes inherit the variable. Earlier the session deleted the
    repository's `.vp_jobs.json` at the end, which also deleted the owner's
    live-job records and, with several test processes, records in use.
    """
    import os

    registry = tmp_path_factory.mktemp("vp_jobs_registry")
    previous = os.environ.get("VP_JOBS_REGISTRY_DIR")
    os.environ["VP_JOBS_REGISTRY_DIR"] = str(registry)
    real = [ROOT / ".vp_jobs.json", ROOT / ".vp_jobs"]

    def snapshot() -> dict[Path, float]:
        found: dict[Path, float] = {}
        for item in real:
            paths = [item] if item.is_file() else list(item.rglob("*")) if item.is_dir() else []
            for path in paths:
                found[path] = path.stat().st_mtime
        return found

    before = snapshot()
    yield registry
    if previous is None:
        os.environ.pop("VP_JOBS_REGISTRY_DIR", None)
    else:
        os.environ["VP_JOBS_REGISTRY_DIR"] = previous
    assert snapshot() == before, "the test session changed the repository's real job records"


@pytest.fixture()
def sqlite_url(tmp_path: Path) -> str:
    return f"sqlite:///{(tmp_path / 'test.db').as_posix()}"


@pytest.fixture()
def migrated_engine(sqlite_url: str):
    """Engine with the full schema applied via alembic programmatically."""
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", sqlite_url)
    command.upgrade(cfg, "head")
    engine = make_engine(sqlite_url)
    yield engine
    engine.dispose()


@pytest.fixture()
def session(migrated_engine) -> Session:
    with session_scope(migrated_engine) as s:
        yield s


@pytest.fixture()
def targets_doc() -> TargetsDocument:
    return load_targets_document(ROOT / "config" / "targets.yaml")


@pytest.fixture()
def targets(targets_doc):
    return resolve_targets(targets_doc, fmt="long_form")
