"""Verify the bundled FrontDeskAgent module with ZMath Code 0.1.16."""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", nargs="?", default="zmath")
    parser.add_argument("--write", action="store_true", help="update the checked-in generated Python file")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    source = root / "frontdeskagent/knowledge.zm"
    bundled = source.with_name("_knowledge_math.py")
    subprocess.run([args.compiler, "check", source], check=True)
    with TemporaryDirectory(prefix="frontdesk-zmath-") as tmp:
        output = Path(tmp) / bundled.name
        subprocess.run([args.compiler, "emit-host", source, "-o", output], check=True)
        generated = output.read_text("utf8")
        compile(generated, str(bundled), "exec")
        if args.write:
            bundled.write_bytes(generated.encode("utf8"))
        if generated != bundled.read_text("utf8"):
            raise SystemExit("The bundled Python module differs from the ZMath source. Review and regenerate.")
    print("Verified the bundled knowledge, routing and speech checks.")


if __name__ == "__main__":
    main()
