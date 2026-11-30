#!/usr/bin/env python3
"""RibhLab release entry point. Delegates to original GitHub Actions; no secret access."""
import argparse
import json
import re
import subprocess
import sys

SIGNER = "univcours/ribhlab"
PUBLISHER = "ribhlab/ribhlab.github.io"
KNOWN = {
    "caption-sign": (SIGNER, "rivocaption-053-original-key-signed-aab.yml"),
    "caption-publish": (PUBLISHER, "rivocaption-053-verified-production.yml"),
    "publish": (PUBLISHER, "google-play-publisher.yml"),
    "connection": (PUBLISHER, "google-play-connection-check.yml"),
}

def gh(*args):
    return subprocess.run(["gh", *args], check=True, text=True, stdout=subprocess.PIPE).stdout

def dispatch(repo, workflow, fields=()):
    meta = json.loads(gh("api", f"repos/{repo}/actions/workflows/{workflow}"))
    if meta.get("state") != "active":
        raise ValueError("Workflow is not active")
    args = ["workflow", "run", workflow, "-R", repo, "--ref", "main"]
    for key, value in fields:
        args.extend(["-f", f"{key}={value}"])
    print(gh(*args))
    print(f"Dispatched only; inspect final logs: https://github.com/{repo}/actions/workflows/{workflow}")

def parser():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("list")
    sub.add_parser("releases")
    s = sub.add_parser("status")
    s.add_argument("workflow", choices=KNOWN)
    s = sub.add_parser("logs")
    s.add_argument("workflow", choices=KNOWN)
    s.add_argument("run_id", type=int)
    sub.add_parser("connection", help="Token-only check; no temporary app edit")
    s = sub.add_parser("sign", help="Dispatch reviewed original-key signer in signing repo")
    s.add_argument("--workflow", required=True)
    s.add_argument("--confirm", choices=["SIGN"], required=True)
    s.add_argument("--verified-latest", action="store_true")
    s.add_argument("--field", action="append", default=[], help="Reviewed nonsecret workflow input NAME=VALUE")
    s = sub.add_parser("publish", help="Original generic publisher; signed AAB in publisher repo release")
    s.add_argument("--package", required=True)
    s.add_argument("--tag", required=True)
    s.add_argument("--asset", required=True)
    s.add_argument("--track", choices=["internal","alpha","beta","production"], default="internal")
    s.add_argument("--status", choices=["draft","completed"], default="draft")
    s.add_argument("--notes", default="")
    s.add_argument("--confirm", choices=["COMMIT","PUBLISH"], required=True)
    s.add_argument("--verified-latest", action="store_true")
    s.add_argument("--public-asset-approved", action="store_true")
    return p

def main(argv=None):
    a = parser().parse_args(argv)
    if a.action in ("list","releases"):
        for repo in (SIGNER,PUBLISHER):
            print(f"\n{repo}")
            args = ["workflow","list","-a","-L","100"] if a.action == "list" else ["release","list","-L","50"]
            print(gh(*args,"-R",repo))
    elif a.action in ("status","logs"):
        repo, workflow = KNOWN[a.workflow]
        if a.action == "status":
            print(gh("run","list","-R",repo,"-w",workflow,"-L","10","--json","databaseId,status,conclusion,url,createdAt"))
        else:
            if a.run_id <= 0:
                raise ValueError("Invalid run ID")
            actual = json.loads(gh("api",f"repos/{repo}/actions/runs/{a.run_id}"))
            if actual.get("path","").split("@")[0] != ".github/workflows/" + workflow:
                raise ValueError("Run does not belong to selected workflow")
            print(gh("run","view",str(a.run_id),"-R",repo,"--log"))
    elif a.action == "connection":
        dispatch(*KNOWN[a.action],[("confirm_temporary_edit","false")])
    elif a.action == "sign":
        if not a.verified_latest:
            raise ValueError("Verify newest source and candidate, original upload certificate and signer first")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*\.ya?ml",a.workflow):
            raise ValueError("Invalid workflow filename")
        if a.workflow == KNOWN["caption-sign"][1]:
            raise ValueError("Historical code27 already signed and published; do not repeat")
        if not re.search(r"sign",a.workflow,re.I):
            raise ValueError("Select a reviewed signing workflow")
        fields = []
        for field in a.field:
            key, sep, val = field.partition("=")
            if not sep or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*",key) or re.search(r"secret|password|token|keystore|credential|private.?key",key,re.I):
                raise ValueError("Only nonsecret named inputs allowed")
            fields.append((key,val))
        dispatch(SIGNER,a.workflow,fields)
    elif a.action == "publish":
        if not a.verified_latest or not a.public_asset_approved:
            raise ValueError("Verify latest source, code, certificate and Play inventory; authorize public asset first")
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+",a.package) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,99}",a.tag) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*\.aab",a.asset) or len(a.notes)>500:
            raise ValueError("Invalid package, tag, AAB filename or notes")
        prod = a.track == "production" and a.status == "completed"
        if prod and a.confirm != "PUBLISH":
            raise ValueError("Production completed requires PUBLISH")
        release = json.loads(gh("release","view",a.tag,"-R",PUBLISHER,"--json","assets,isDraft"))
        if release["isDraft"] or not any(x.get("name")==a.asset and x.get("size",0)>0 for x in release["assets"]):
            raise ValueError("Non-draft release containing exact nonempty signed AAB required")
        dispatch(*KNOWN[a.action],[("package_name",a.package),("release_tag",a.tag),("bundle_asset",a.asset),("track",a.track),("release_status",a.status),("release_notes",a.notes),("production_confirmation","PUBLISH" if prod else "")])
    return 0

if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, subprocess.CalledProcessError, OSError) as exc:
        print(f"Release hub stopped: {exc}",file=sys.stderr)
        sys.exit(1)
