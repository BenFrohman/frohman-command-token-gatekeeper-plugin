#!/usr/bin/env python3
"""Offline checks and launch configuration for the Frohman Command plugin (Python 3.9+)."""
import argparse
import ipaddress
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
NAME = "frohman-command-token-gatekeeper"
REPO = "https://github.com/BenFrohman/frohman-command-token-gatekeeper-plugin"
PLACEHOLDER = "https://api.frohmancommand.example/mcp"
LIVE_NOTE = (
    "Hosted Frohman Command MCP server. Paid third-party service: Solo $15/month, "
    "Team $49/month, 14-day trial. Requires the customer's TGC_API_KEY."
)
START = "<!-- launch-status:start -->"
END = "<!-- launch-status:end -->"
ALLOWED = {
    ".github/workflows/ci.yml", ".gitignore", ".grok-plugin/plugin.json", ".mcp.json",
    "LICENSE", "README.md", "examples/dry_run.sh", "examples/tool_calls.json",
    "scripts/plugin.py", "skills/" + NAME + "/SKILL.md", "tests/test_plugin.py",
}


def load(root, rel):
    return json.loads((root / rel).read_text(encoding="utf-8"))


def check_url(url):
    if not isinstance(url, str) or any(c.isspace() for c in url):
        raise ValueError("endpoint must be an HTTPS URL")
    p = urlsplit(url)
    if p.scheme != "https" or not p.hostname or p.path != "/mcp":
        raise ValueError("endpoint must be https://<host>/mcp")
    if p.username is not None or p.password is not None or p.query or p.fragment:
        raise ValueError("endpoint must not contain credentials, a query, or a fragment")
    p.port  # raises ValueError for an invalid port
    host = p.hostname.lower()
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("endpoint must use a DNS hostname, not an IP address")
    if "." not in host or not re.fullmatch(r"[a-z0-9.-]+", host):
        raise ValueError("endpoint must use a DNS hostname")
    if host.endswith((".localhost", ".local", ".internal", ".invalid", ".test")):
        raise ValueError("endpoint must use a public hostname")
    if url != PLACEHOLDER and host.endswith(".example"):
        raise ValueError("endpoint must not use another reserved placeholder")
    return p


def status_block(url):
    q = chr(96)
    p = urlsplit(url)
    origin = p.scheme + "://" + p.netloc

    def c(s):
        return q + s + q

    if url == PLACEHOLDER:
        body = (
            "> **Not launched yet.** The endpoint " + c(url) + " is a placeholder "
            "(" + c(".example") + " is reserved). Do not set a key or try to connect until launch. "
            "The maintainer must replace it with the real hosted URL before listing this plugin."
        )
    else:
        body = (
            "Start a trial on the [pricing page](" + origin + "/pricing), then get your "
            "API key from the [account page](" + origin + "/account). "
            "The MCP endpoint is " + c(url) + "."
        )
    return START + "\n" + body + "\n" + END


def repo_files(root):
    found = []
    for path in root.rglob("*"):
        rel = path.relative_to(root)
        if ".git" in rel.parts or "__pycache__" in rel.parts:
            continue
        if rel.as_posix() == "unittest.log":
            continue
        if path.is_symlink():
            raise ValueError("symlinks are not allowed: " + rel.as_posix())
        if path.is_file():
            found.append(rel.as_posix())
    return sorted(found)


def validate(root=ROOT, launch=False):
    errors = []

    def require(ok, message):
        if not ok:
            errors.append(message)

    try:
        found = repo_files(root)
        require(set(found) == ALLOWED, "repository files differ from the allowed plugin files: "
                + ", ".join(sorted(set(found) ^ ALLOWED)))
        manifest = load(root, ".grok-plugin/plugin.json")
        require(manifest.get("name") == NAME, "unexpected plugin name")
        require(bool(re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", str(manifest.get("version", "")))),
                "version must be semantic")
        require(manifest.get("license") == "MIT", "manifest license must be MIT")
        require(manifest.get("homepage") == REPO and manifest.get("repository") == REPO,
                "homepage and repository must point to this plugin")
        require(isinstance(manifest.get("description"), str) and bool(manifest["description"].strip()),
                "manifest description is missing")
        require(manifest.get("skills") == ["./skills/" + NAME], "unexpected skills path")
        require(manifest.get("mcpServers") == "./.mcp.json", "MCP config must be ./.mcp.json")
        require(not any(k in manifest for k in ("hooks", "agents", "lspServers")),
                "plugin must not add hooks, agents, or language servers")

        config = load(root, ".mcp.json")
        servers = config.get("mcpServers", {})
        require(set(config) == {"mcpServers"} and set(servers) == {NAME},
                "exactly one Frohman Command MCP server is required")
        server = servers.get(NAME, {})
        require(set(server) <= {"type", "url", "headers", "note"},
                "unsupported MCP fields; Grok setup fields support only selection menus")
        require(server.get("type") == "http", "MCP transport must be http")
        require(server.get("headers") == {"Authorization": "Bearer $" + "{TGC_API_KEY}"},
                "Authorization must reference only the TGC_API_KEY environment variable")
        url = server.get("url")
        check_url(url)
        if url == PLACEHOLDER:
            require("Pre-launch placeholder" in str(server.get("note", "")),
                    "placeholder endpoint must be marked")
            if launch:
                errors.append("replace the placeholder endpoint before launch")
        else:
            require(server.get("note") == LIVE_NOTE, "live endpoint note is missing or stale")

        skill = (root / "skills" / NAME / "SKILL.md").read_text(encoding="utf-8")
        fm = re.match(r"\A---\nname: ([^\n]+)\ndescription: ([^\n]+)\n---\n", skill)
        require(bool(fm) and fm.group(1) == NAME, "invalid skill frontmatter")
        license_text = (root / "LICENSE").read_text(encoding="utf-8")
        require(license_text.startswith("MIT License\n"), "LICENSE must be MIT")
        readme = (root / "README.md").read_text(encoding="utf-8")
        require(status_block(url) in readme, "README launch status does not match the endpoint")
        for text in ("$15", "$49", "14-day", "TGC_API_KEY",
                     "https://github.com/BenFrohman/token-gatekeeper"):
            require(text in readme, "README is missing: " + text)

        secret = re.compile(
            r"tgc_(?:live|test)_[A-Za-z0-9_-]{8,}"
            r"|sk_(?:live|test)_[A-Za-z0-9]{8,}|rk_(?:live|test)_[A-Za-z0-9]{8,}"
            r"|whsec_[A-Za-z0-9]{8,}|gh[pousr]_[A-Za-z0-9]{20,}"
            r"|github_pat_[A-Za-z0-9_]{20,}|xai-[A-Za-z0-9]{16,}"
            r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
        )
        for rel in found:
            text = (root / rel).read_text(encoding="utf-8")
            require(not secret.search(text), "possible secret in " + rel)
            if url != PLACEHOLDER:
                require(PLACEHOLDER not in text or rel in ("scripts/plugin.py", "tests/test_plugin.py"),
                        "stale placeholder in " + rel)
    except (OSError, ValueError, TypeError, AttributeError, KeyError) as exc:
        errors.append(str(exc))
    return errors


def set_url(root, url, apply=False):
    check_url(url)
    if url == PLACEHOLDER:
        raise ValueError("supply the real hosted endpoint, not the placeholder")
    current = validate(root)
    if current:
        raise ValueError("cannot update an invalid plugin: " + "; ".join(current))
    config = load(root, ".mcp.json")
    server = config["mcpServers"][NAME]
    old = server["url"]
    readme_path = root / "README.md"
    readme = readme_path.read_text(encoding="utf-8")
    server["url"] = url
    server["note"] = LIVE_NOTE
    if apply:
        (root / ".mcp.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
        readme_path.write_text(readme.replace(status_block(old), status_block(url)), encoding="utf-8")
    return old


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="validate the plugin offline")
    check.add_argument("--launch", action="store_true", help="also fail if the endpoint is a placeholder")
    change = sub.add_parser("set-url", help="preview replacing the endpoint; writes only with --publish --confirm")
    change.add_argument("url")
    change.add_argument("--publish", action="store_true", help="write local files (does not push)")
    change.add_argument("--confirm", action="store_true", help="confirm the local changes")
    args = parser.parse_args(argv)
    if args.command == "set-url":
        apply = args.publish and args.confirm
        try:
            old = set_url(ROOT, args.url, apply)
        except ValueError as exc:
            print("ERROR: " + str(exc), file=sys.stderr)
            return 1
        print(("Updated" if apply else "Dry run") + ": " + old + " -> " + args.url)
        if not apply:
            return 0
    errors = validate(ROOT, launch=args.command == "set-url" or args.launch)
    if errors:
        for error in errors:
            print("ERROR: " + error, file=sys.stderr)
        return 1
    url = load(ROOT, ".mcp.json")["mcpServers"][NAME]["url"]
    if url == PLACEHOLDER:
        print("Plugin OK (offline); pre-launch placeholder, not ready to list.")
    else:
        print("Plugin OK (offline); launch endpoint configured.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
