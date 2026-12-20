"""Deploy only the JEPAfish resources, using the active AWS CLI identity."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import secrets
import subprocess
import tempfile

here = Path(__file__).resolve().parent
stack = "JEPAfishCommunity"


def aws(*args):
    return subprocess.check_output(["aws", *args, "--region", "us-east-1", "--no-cli-pager",
                                   "--output", "text"], text=True).strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--account", required=True)
    args = parser.parse_args()
    if aws("sts", "get-caller-identity", "--query", "Account") != args.account:
        raise SystemExit("Unexpected AWS account")
    folder = Path(os.environ["LOCALAPPDATA"]) / "JEPAfish"
    folder.mkdir(exist_ok=True)
    secret = folder / "admin-password.txt"
    if not secret.exists():
        with secret.open("x", encoding="ascii") as out:
            out.write(secrets.token_urlsafe(32))
    password = secret.read_text(encoding="utf-8-sig").strip()
    if not password or not password.isascii() or not password.isprintable():
        raise SystemExit("The administrator secret must be a single line of printable ASCII.")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000)
    verifier = salt.hex() + ":" + digest.hex()
    template = json.loads((here / "stack.json").read_text())
    template["Resources"]["CommunityFunction"]["Properties"]["Code"]["ZipFile"] = (
        here / "index.py").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as work:
        source = Path(work) / "community.json"
        source.write_text(json.dumps(template), encoding="utf-8")
        # Keep the verifier out of command lines, shell history and the stack template.
        params = Path(work) / "params.json"
        params.write_text(json.dumps([{"ParameterKey": "AdminDigest", "ParameterValue": verifier}]),
                          encoding="utf-8")
        aws("cloudformation", "deploy", "--stack-name", stack, "--template-file", str(source),
            "--capabilities", "CAPABILITY_IAM", "--no-fail-on-empty-changeset",
            "--parameter-overrides", "file://" + str(params), "--tags", "Project=JEPAfish")
    endpoint = aws("cloudformation", "describe-stacks", "--stack-name", stack,
                   "--query", "Stacks[0].Outputs[?OutputKey=='ApiUrl'].OutputValue | [0]").rstrip("/")
    if not endpoint.startswith("https://") or not endpoint.endswith(".lambda-url.us-east-1.on.aws"):
        raise SystemExit("Unexpected API endpoint")
    (here.parent / "community-config.js").write_text(
        "export const communityEndpoint = "+json.dumps(endpoint)+";\n", encoding="utf8")
    print("Ready", endpoint)


if __name__ == "__main__":
    main()
