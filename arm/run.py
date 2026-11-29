"""Start the actual operator workstation and shared API from the repository."""

import argparse
import os
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "apps" / "web"
SERVER = ROOT / "server"


def main() -> None:
    parser = argparse.ArgumentParser(description="VeMOtex — АРМ оператора")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    if not (WEB / "index.html").is_file() or not (SERVER / "app.py").is_file():
        parser.error("Нужны apps/web/ и server/ из полного репозитория VeMOtex")
    simulator = Path(os.environ.get("AMRSIM_ROOT", ROOT / "simulator"))
    if not (simulator / "amrsim").is_dir():
        parser.error("Укажите AMRSIM_ROOT — путь к неизменённому пакету amr-sim")

    sys.path.insert(0, str(SERVER))
    try:
        import uvicorn
    except ImportError:
        parser.error("Установите зависимости: py -3 -m pip install -r arm/requirements.txt")

    print(f"АРМ оператора: http://{args.host}:{args.port}/", flush=True)
    uvicorn.run("app:app", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
