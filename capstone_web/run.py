"""Start, stop or check the local Mu'een web app with my OCR behind it.

    .venv/bin/python capstone_web/run.py start     OCR server on 127.0.0.1:8001, web app on http://127.0.0.1:3000
    .venv/bin/python capstone_web/run.py status
    .venv/bin/python capstone_web/run.py stop

Both servers listen on this computer only. macOS keeps them running (as two launchd jobs of this login, local.mueen.ocr
and local.mueen.web) after the terminal is closed, until `stop`, a logout or a restart. Their output is in
capstone_web/.run/ocr.log and web.log. The OCR server needs the PNY drive.
"""
import os, plistlib, shutil, subprocess, sys, time, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
FRONTEND, RUN = HERE / "frontend", HERE / ".run"
OCR_URL, WEB_URL = "http://127.0.0.1:8001", "http://127.0.0.1:3000"
OCR_DRIVE = Path("/Volumes/PNYRP60PSSD")
OCR_DRIVE_REQUIRED = f"ocr: connect the PNY drive at {OCR_DRIVE} and run start again."
# The addresses are built into the pages. This launcher is the local setup: the OCR on this computer and no RAG
# server (sample answers), whatever the shell or frontend/.env.local says, so that no scan leaves this computer.
PAGES = {"NEXT_PUBLIC_OCR_URL": OCR_URL, "NEXT_PUBLIC_RAG_URL": ""}
ENVIRONMENT = {**os.environ, **PAGES, "NEXT_TELEMETRY_DISABLED": "1"}
SERVERS = {   # name: command, folder, an address that answers once the server is ready, seconds it may take
    "ocr": ([str(HERE.parent / ".venv" / "bin" / "python"), "backend/ocr_api.py"], HERE, OCR_URL + "/health", 180),
    "web": ([shutil.which("node") or "node", "node_modules/next/dist/bin/next", "start", "-H", "127.0.0.1", "-p", "3000"], FRONTEND, WEB_URL, 60),
}


def answers(url):
    try:
        with urllib.request.urlopen(url, timeout=2):
            return True
    except OSError:
        return False


def job(name, action="print"):
    """Ask launchd about a server's job: (it knows the job, what it printed)."""
    asked = subprocess.run(["launchctl", action, f"gui/{os.getuid()}/local.mueen.{name}"], capture_output=True, text=True)
    return asked.returncode == 0, asked.stdout + asked.stderr


def mine(name):
    """What launchd prints about the job when it was started from this folder, otherwise nothing. Another copy of the
    project uses the same job names (and ports): its jobs are never touched from here."""
    known, printed = job(name)
    return printed if known and f"path = {RUN / (name + '.plist')}\n" in printed else ""


def running(name):
    return "state = running" in mine(name)


def ocr_drive_ready():
    return OCR_DRIVE.is_mount() and (OCR_DRIVE / "TuwaiqGraduationProject").is_dir()


def serve_ocr():
    if not ocr_drive_ready():
        print(OCR_DRIVE_REQUIRED, file=sys.stderr)
        return  # A clean exit leaves launchd idle until the drive is back and start is run again.
    command = SERVERS["ocr"][0]
    os.execv(command[0], command)  # launchd must see the OCR process's own exit status.


def build_web_app():
    """Build the pages unless the last build made here is still the one in .next, from the same sources and addresses."""
    if not (FRONTEND / "node_modules").is_dir():
        subprocess.run(["npm", "ci", "--no-audit", "--no-fund"], cwd=FRONTEND, check=True)
    built, record = FRONTEND / ".next" / "BUILD_ID", RUN / "web.build"
    sources = sorted(file for name in ("package.json", "next.config.mjs", "app", "components", "lib", "public")
                     for file in ([FRONTEND / name] if (FRONTEND / name).is_file() else (FRONTEND / name).rglob("*")) if file.is_file())
    made_from = repr((PAGES, [(str(file.relative_to(FRONTEND)), file.stat().st_mtime_ns, file.stat().st_size) for file in sources]))
    if built.is_file() and record.is_file() and record.read_text() == built.read_text() + made_from:
        return
    stop("web")                                                  # it would serve half of the old pages and half of the new
    subprocess.run(["npm", "run", "build"], cwd=FRONTEND, env=ENVIRONMENT, check=True)
    record.write_text(built.read_text() + made_from)


def start():
    RUN.mkdir(exist_ok=True)
    build_web_app()
    for name, (command, folder, url, patience) in SERVERS.items():
        current = mine(name)
        if name != "ocr" and "state = running" in current:
            print(f"{name}: already running")
            continue
        recovering = name == "ocr" and any(state in current for state in ("state = running", "state = spawn scheduled"))
        log, plist = RUN / f"{name}.log", RUN / f"{name}.plist"
        if not recovering:
            stop(name)  # An idle job is still known to launchd.
            if job(name)[0]:
                sys.exit(f"{name}: another copy of this project runs its job local.mueen.{name}; stop it there first.")
            if answers(url):
                sys.exit(f"{name}: {url} is already answered by another program; stop that one first.")
            if name == "ocr" and not ocr_drive_ready():
                sys.exit(OCR_DRIVE_REQUIRED)
            config = {
                "Label": f"local.mueen.{name}", "ProgramArguments": command, "WorkingDirectory": str(folder), "RunAtLoad": True,
                "StandardOutPath": str(log), "StandardErrorPath": str(log),
                "EnvironmentVariables": {"PATH": os.environ["PATH"], "NEXT_TELEMETRY_DISABLED": "1"}}
            if name == "ocr":
                config.update({
                    "ProgramArguments": [command[0], str(HERE / "run.py"), "_serve_ocr"],
                    "KeepAlive": {"Crashed": True}, "ThrottleInterval": 30})
            plist.write_bytes(plistlib.dumps(config))
            subprocess.run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(plist)], check=True)
        deadline = time.monotonic() + patience
        while True:
            current = mine(name)
            if "state = running" in current and answers(url):
                break
            starting = "(never exited)" in current
            if name == "ocr":
                # launchd retains the previous crash signal even when its replacement is running.
                starting = starting or "state = spawn scheduled" in current or "state = running" in current
            if not starting or time.monotonic() > deadline:
                if not recovering:
                    stop(name)
                recent = "\n".join(log.read_text(errors="replace").splitlines()[-12:]) if log.is_file() else ""
                sys.exit(f"{name}: did not start. The end of {log}:\n{recent}" if recent else f"{name}: did not start. See {log}.")
            time.sleep(1)
        print(f"{name}: started ({url})")
    print(f"\nOpen {WEB_URL} and choose + > Extract text (OCR). Stop with: {Path(sys.argv[0])} stop")


def stop(*names):
    for name in names or SERVERS:
        if mine(name):
            refused = job(name, "bootout")[1]                    # launchd ends the server and forgets the job
            deadline = time.monotonic() + 30
            while job(name)[0]:
                if time.monotonic() > deadline:
                    sys.exit(f"{name}: launchd did not stop the job local.mueen.{name}. {refused}".strip())
                time.sleep(0.2)
            print(f"{name}: stopped")


def status():
    for name, (_, _, url, _) in SERVERS.items():
        print(f"{name}: {'running' if running(name) else 'not running'}; {url} {'answers' if answers(url) else 'does not answer'}")


if __name__ == "__main__":
    action = {"start": start, "stop": stop, "status": status, "_serve_ocr": serve_ocr}.get(sys.argv[1] if len(sys.argv) == 2 else "")
    if not action:
        sys.exit(__doc__)
    action()
