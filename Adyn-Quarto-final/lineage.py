"""Build the "SQL and code" information shown on each dashboard card.

For every back-end chart listed in chart_meta.json this finds, from the code itself:
  * the SQL files the chart reads (by running it once on demo data and recording each source fetched), and
  * the GitHub link to the Python method that produces it.

It looks for the repository (the folder containing adyn_dash/) in ADYN_REPO, next to this folder, or in
../Adyn-Dashboard. When found, the result is also saved to lineage.json. When not found, that saved copy
is used, so the dashboard still renders on a computer without the repository.
"""
from __future__ import annotations

import inspect
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SNAPSHOT = HERE / "lineage.json"
GITHUB = "https://github.com/BlueMarginalist/DIIG-F26-Adyn"


def find_repo() -> Path | None:
    candidates = [os.environ.get("ADYN_REPO"), HERE.parent, HERE.parent / "Adyn-Dashboard"]
    for c in candidates:
        if c and (Path(c) / "adyn_dash" / "adyn_dash").is_dir():
            return Path(c).resolve()
    return None


def _git(repo: Path, *args: str) -> str:
    try:
        return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def _from_repo(repo: Path, meta: dict) -> dict:
    sys.path.insert(0, str(repo / "adyn_dash"))
    from adyn_dash import Config, DataStore, DemoBackend
    from adyn_dash.modules import ALL_MODULES

    # Link to the latest commit shared with origin/main, so links never point at unpushed work.
    ref = _git(repo, "merge-base", "HEAD", "origin/main") or "main"

    class Recorder(DataStore):
        """A DataStore that remembers which sources a chart asked for."""

        def __init__(self, backend, cfg):
            super().__init__(backend, cfg)
            self.used = {}

        def get(self, source):
            self.used[source.key] = source
            return super().get(source)

    cfg = Config(as_of="2026-11-20")

    def describe(chart_id: str) -> dict:
        module_name, chart_name = chart_id.split(".")
        klass = ALL_MODULES[module_name]
        store = Recorder(DemoBackend([klass]), cfg)
        klass(store, cfg).run(chart_name)
        method = getattr(klass, chart_name)
        path = Path(inspect.getsourcefile(method)).resolve().relative_to(repo).as_posix()
        lines, start = inspect.getsourcelines(method)
        queries = []
        for source in sorted(store.used.values(), key=lambda x: x.key):
            sql_path = (cfg.sql_dir / source.module / f"{source.name}.sql").resolve().relative_to(repo).as_posix()
            queries.append({"path": sql_path, "url": f"{GITHUB}/blob/{ref}/{sql_path}",
                            "sql": source.sql(cfg).strip()})
        return {"id": chart_id, "code_path": path,
                "code_url": f"{GITHUB}/blob/{ref}/{path}#L{start}-L{start + len(lines) - 1}",
                "queries": queries}

    return {card: [describe(c) for c in entry["backend"]] for card, entry in meta.items()}


def build_lineage() -> dict:
    meta = {k: v for k, v in json.loads((HERE / "chart_meta.json").read_text(encoding="utf-8")).items()
            if not k.startswith("_")}
    repo = find_repo()
    if repo is not None:
        charts = _from_repo(repo, meta)
        SNAPSHOT.write_text(json.dumps(charts, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    elif SNAPSHOT.exists():
        print("lineage: repository not found, using the saved lineage.json")
        charts = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    else:
        raise FileNotFoundError("Set ADYN_REPO to the repository folder, or restore lineage.json")
    return {card: {**entry, "charts": charts[card]} for card, entry in meta.items()}
