"""Ejecuta un workflow público existente con sus entradas predeterminadas."""

import argparse
import json
import os
import re
import subprocess


def _gh(*args, watch=False):
    return subprocess.run(
        ["gh", *args], stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL if watch else subprocess.PIPE,
        stderr=subprocess.DEVNULL, check=True, encoding="utf-8",
        env={**os.environ, "GH_PROMPT_DISABLED": "1", "GH_HOST": "github.com"},
    ).stdout


def _api(path, *args):
    data = json.loads(_gh("api", "--hostname", "github.com", "-H",
                          "X-GitHub-Api-Version: 2026-03-10", path, *args))
    if not isinstance(data, dict):
        raise ValueError
    return data


def ejecutar(repo: str, workflow: str, ref: str) -> dict:
    result = {"ok": False, "url": "", "sha": ""}
    if (not re.fullmatch(r"trading-optimizer-lab-org/[A-Za-z0-9_.-]+", repo)
            or repo.split("/")[1] in (".", "..")
            or not re.fullmatch(r"[1-9][0-9]*|[A-Za-z0-9_.-]+\.ya?ml", workflow)
            or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_./-]*", ref)
            or ".." in ref or any(part in ("", ".") for part in ref.split("/"))):
        return dict(result, error="Repositorio, workflow o rama no admitidos")

    base = f"repos/{repo}"
    stage = "verificar repositorio"
    try:
        info = _api(base)
        if (info["visibility"] != "public" or info["private"] is not False
                or info["full_name"].lower() != repo.lower()):
            return dict(result, error="El repositorio debe ser público y coincidir")
        stage = "verificar rama"
        branch = _api(f"{base}/git/ref/heads/{ref}")
        sha = branch["object"]["sha"]
        if (branch["ref"] != f"refs/heads/{ref}" or branch["object"]["type"] != "commit"
                or not re.fullmatch("[0-9a-f]{40}", sha)):
            raise ValueError
        result["sha"] = sha
        stage = "verificar workflow"
        flow = _api(f"{base}/actions/workflows/{workflow}")
        wid = flow["id"]
        if type(wid) is not int or wid <= 0 or flow["state"] != "active":
            raise ValueError
        stage = "lanzar workflow (comprueba Actions antes de repetir)"
        dispatch = _api(f"{base}/actions/workflows/{wid}/dispatches",
                        "-X", "POST", "-f", f"ref={ref}")
        rid = dispatch["workflow_run_id"]
        if type(rid) is not int or rid <= 0:
            raise ValueError
        result["url"] = f"https://github.com/{repo}/actions/runs/{rid}"
        stage = "esperar ejecución"
        _gh("run", "watch", str(rid), "-R", f"github.com/{repo}", "--compact", watch=True)
        stage = "verificar ejecución"
        run = _api(f"{base}/actions/runs/{rid}")
        if (run["id"] != rid or run["workflow_id"] != wid or run["head_sha"] != sha
                or run["event"] != "workflow_dispatch" or run["head_branch"] != ref
                or run["status"] != "completed" or run["run_attempt"] != 1):
            raise ValueError
        return dict(result, ok=run["conclusion"] == "success", conclusion=run["conclusion"])
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError):
        return dict(result, error=f"Fallo al {stage}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", help="trading-optimizer-lab-org/nombre")
    parser.add_argument("workflow", help="archivo YAML o ID")
    parser.add_argument("ref", help="rama pública")
    result = ejecutar(**vars(parser.parse_args()))
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
