"""Deploy VeMOtex and genuine simulator artifacts. Password only from environment."""
import os
from ipaddress import IPv4Address
from pathlib import Path
import paramiko

ROOT=Path(__file__).resolve().parent.parent
SIM = Path(os.environ.get("AMRSIM_ROOT", ROOT / "simulator")).expanduser()
try:
    HOST = str(IPv4Address(os.environ.get("AMR_DEPLOY_HOST", "194.67.113.113")))
except ValueError:
    raise SystemExit("AMR_DEPLOY_HOST must be an IPv4 address") from None
required_simulator_files = (
    "amrsim/__main__.py", "baseline/controller.py",
    "scenarios/01_clear.json", "scenarios/02_gnss_shadow.json",
    "scenarios/03_fog_snow.json", "scenarios/04_busy_yard.json",
)
missing = [name for name in required_simulator_files if not (SIM / name).is_file()]
if missing:
    raise SystemExit("Check AMRSIM_ROOT. Missing simulator files: " + ", ".join(missing))
debug_apks = sorted((ROOT / "apps/android/build/outputs/apk/debug").glob("*-debug.apk"))
if len(debug_apks) > 1:
    raise SystemExit("Expected at most one Android debug APK")

client=paramiko.SSHClient()
client.load_host_keys(str(Path.home()/".ssh"/"known_hosts"))
client.set_missing_host_key_policy(paramiko.RejectPolicy())
client.connect(HOST,username="root",password=os.environ["AMR_DEPLOY_PASSWORD"],timeout=20)
def run(command):
    _,stdout,stderr=client.exec_command(command,timeout=300)
    # Drain before status to avoid SSH channel buffer deadlock.
    output=stdout.read()+stderr.read()
    code=stdout.channel.recv_exit_status()
    print(output.decode("utf-8","replace").encode("ascii","backslashreplace").decode("ascii"))
    if code: raise RuntimeError("Remote command failed: "+command)
run("apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y python3-venv nginx")
run("mkdir -p /opt/amr-dispatch/server /opt/amr-backups /var/www/letsencrypt")
for name in ("dispatcher","vector"):
    run(f"""if test -f /opt/amr-dispatch/server/{name}.db; then python3 -c "import sqlite3,time; a=sqlite3.connect('/opt/amr-dispatch/server/{name}.db'); b=sqlite3.connect('/opt/amr-backups/{name}-'+str(int(time.time()))+'.db'); a.backup(b); b.close(); a.close()"; fi""")
sftp=client.open_sftp()
def put(local,remote):
    parts=Path(remote).as_posix().split("/")
    # remote paths are explicit absolute POSIX paths
    directory="/".join(remote.split("/")[:-1])
    current=""
    for part in directory.split("/"):
        if not part: continue
        current+="/"+part
        try:sftp.stat(current)
        except FileNotFoundError:sftp.mkdir(current)
    sftp.put(str(local),remote)
for rel in (
    "server/app.py", "server/engineering_runner.py", "server/requirements.txt",
    "apps/web/index.html", "apps/web/app.js", "apps/web/style.css",
    "apps/web/workspace.css", "apps/web/favicon.svg", "apps/web/logo.svg", "apps/web/icons.svg",
):
    put(ROOT/rel,"/opt/amr-dispatch/"+rel)
for filename in ("controller.py", "navigation.py", "relocalization.py", "APPROACH.md"):
    put(ROOT / filename, "/opt/amr-dispatch/controller/" + filename)
for folder in ("test-results/baseline","test-results/vector","test-results/recovery-regression","test-results/engineering","results"):
    for file in (ROOT/folder).rglob("*"):
        if file.is_file() and file.suffix in {".py",".txt",".md",".json",".jsonl"} and "__pycache__" not in file.parts and not file.name.startswith("debug_"):
            put(file,"/opt/amr-dispatch/"+file.relative_to(ROOT).as_posix())
for folder in ("amrsim","baseline","scenarios"):
    for file in (SIM/folder).rglob("*"):
        if file.is_file() and file.suffix in {".py",".json"}:
            put(file,"/opt/amr-dispatch/simulator/"+file.relative_to(SIM).as_posix())
if debug_apks:
    put(debug_apks[0], "/opt/amr-dispatch/apps/web/downloads/vektor.apk")
put(ROOT/"server/deploy/amr-dispatch.service","/etc/systemd/system/amr-dispatch.service")
for filename, site in (
    ("nginx.conf", "amr-dispatch-tls"),
    ("nginx-bootstrap.conf", "amr-dispatch-bootstrap"),
):
    template = (ROOT / "server/deploy" / filename).read_text()
    with sftp.file("/etc/nginx/sites-available/" + site, "w") as destination:
        destination.write(template.replace("__VEMOTEX_HOST__", HOST).encode())
put(ROOT/"server/deploy/vector-cert-renew.service","/etc/systemd/system/vector-cert-renew.service")
put(ROOT/"server/deploy/vector-cert-renew.timer","/etc/systemd/system/vector-cert-renew.timer")
sftp.close()
run("python3 -m venv /opt/amr-dispatch/.venv && /opt/amr-dispatch/.venv/bin/pip install -q -r /opt/amr-dispatch/server/requirements.txt")
run("python3 -m venv /opt/vector-certbot && /opt/vector-certbot/bin/pip install -q 'certbot>=5.4,<6'")
run("if test -L /etc/nginx/sites-enabled/default; then unlink /etc/nginx/sites-enabled/default; fi; if ! test -f /etc/letsencrypt/live/vector-ip/fullchain.pem; then ln -sf /etc/nginx/sites-available/amr-dispatch-bootstrap /etc/nginx/sites-enabled/amr-dispatch; nginx -t && systemctl reload nginx; fi")
run("/opt/vector-certbot/bin/certbot certonly --non-interactive --agree-tos --register-unsafely-without-email --webroot --webroot-path /var/www/letsencrypt --ip-address "+HOST+" --preferred-profile shortlived --cert-name vector-ip --keep-until-expiring")
run("ln -sf /etc/nginx/sites-available/amr-dispatch-tls /etc/nginx/sites-enabled/amr-dispatch && nginx -t")
run("id amr-dispatch >/dev/null 2>&1 || useradd --system --home /opt/amr-dispatch --shell /usr/sbin/nologin amr-dispatch")
run("chown -R amr-dispatch:amr-dispatch /opt/amr-dispatch && systemctl daemon-reload && systemctl enable --now amr-dispatch nginx vector-cert-renew.timer && systemctl restart amr-dispatch && systemctl reload nginx")
run("curl --retry 5 --retry-connrefused --retry-delay 1 --fail --silent https://"+HOST+"/api/health")
client.close()
print("Deployment complete: https://"+HOST)
