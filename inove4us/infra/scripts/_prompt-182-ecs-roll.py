#!/usr/bin/env python3
"""182 — task definition v2.3.20 + rolling update (min healthy 100%)."""
from __future__ import annotations

import json
import subprocess
import sys
import time

REGION = "us-east-2"
CLUSTER = "inove4us-prod"
SERVICE = "inove4us-prod"
IMAGE = "253137917703.dkr.ecr.us-east-2.amazonaws.com/inove4us:v2.3.20"
VERSION = "2.3.20"
SHA = (sys.argv[1] if len(sys.argv) > 1 else "").strip() or "unknown"
DROP = {
    "status",
    "revision",
    "taskDefinitionArn",
    "requiresAttributes",
    "compatibilities",
    "registeredAt",
    "registeredBy",
    "deregisteredAt",
}


def aws_json(args: list[str]) -> dict:
    raw = subprocess.check_output(["aws", *args, "--region", REGION, "--output", "json"])
    return json.loads(raw)


def main() -> None:
    td = aws_json(["ecs", "describe-task-definition", "--task-definition", "inove4us-prod"])[
        "taskDefinition"
    ]
    for key in list(td):
        if key in DROP:
            td.pop(key)
    ctn = td["containerDefinitions"][0]
    ctn["image"] = IMAGE
    env = {e["name"]: e["value"] for e in ctn.get("environment", [])}
    env["GIT_SHA"] = SHA
    env["APP_VERSION"] = VERSION
    env["INOVE4US_VERSION"] = VERSION
    ctn["environment"] = [{"name": k, "value": v} for k, v in sorted(env.items())]
    out = r"C:\Projetos\_hub-sync-main\.tmp\inove-td-182.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(td, f)
    reg = aws_json(
        ["ecs", "register-task-definition", "--cli-input-json", f"file://{out}"]
    )
    rev = reg["taskDefinition"]["revision"]
    print("registered", reg["taskDefinition"]["taskDefinitionArn"], "rev", rev)
    aws_json(
        [
            "ecs",
            "update-service",
            "--cluster",
            CLUSTER,
            "--service",
            SERVICE,
            "--task-definition",
            f"inove4us-prod:{rev}",
            "--force-new-deployment",
            "--deployment-configuration",
            "maximumPercent=200,minimumHealthyPercent=100",
        ]
    )
    print("update-service ok")
    for i in range(72):
        time.sleep(10)
        try:
            svc = aws_json(
                ["ecs", "describe-services", "--cluster", CLUSTER, "--services", SERVICE]
            )["services"][0]
        except Exception as exc:
            print("wait_err", i, exc)
            continue
        deps = svc.get("deployments") or []
        primary = next((d for d in deps if d.get("status") == "PRIMARY"), deps[0] if deps else {})
        running = int(svc.get("runningCount") or 0)
        desired = int(svc.get("desiredCount") or 0)
        rollout = primary.get("rolloutState") or "?"
        print(
            f"wait {i} running={running} desired={desired} deps={len(deps)} "
            f"primary_running={primary.get('runningCount')} rollout={rollout} failed={primary.get('failedTasks')}"
        )
        if (
            len(deps) == 1
            and running == desired
            and desired > 0
            and rollout == "COMPLETED"
        ):
            print("STABLE")
            print("REVISION", rev)
            return
    raise SystemExit("timeout waiting for stable deployment")


if __name__ == "__main__":
    main()
