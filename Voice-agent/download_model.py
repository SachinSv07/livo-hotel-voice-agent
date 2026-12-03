from pathlib import Path
from urllib.request import urlopen, Request
import sys

BASE_DIR = Path(__file__).resolve().parent
MODEL_DIR = BASE_DIR / "models" / "piper"

FILES = {
    "en_GB-alba-medium.onnx": (
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
        "en/en_GB/alba/medium/en_GB-alba-medium.onnx",
        50_000_000,
    ),
    "en_GB-alba-medium.onnx.json": (
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
        "en/en_GB/alba/medium/en_GB-alba-medium.onnx.json",
        1_000,
    ),
}


def download_file(filename, url, minimum_size):
    destination = MODEL_DIR / filename

    if destination.exists() and destination.stat().st_size >= minimum_size:
        print(f"Already available: {filename}")
        return

    temporary = destination.with_suffix(destination.suffix + ".part")
    print(f"Downloading {filename}...")

    try:
        request = Request(url, headers={"User-Agent": "LIVO-Setup"})
        with urlopen(request, timeout=60) as response:
            total = int(response.headers.get("Content-Length", 0))
            downloaded = 0

            with temporary.open("wb") as output:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break

                    output.write(chunk)
                    downloaded += len(chunk)

                    if total:
                        percent = downloaded * 100 // total
                        print(f"\r  {percent}% ({downloaded:,} bytes)", end="")

        print()

        if temporary.stat().st_size < minimum_size:
            raise RuntimeError(f"Downloaded file is unexpectedly small: {filename}")

        temporary.replace(destination)
        print(f"Saved: {destination}")

    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def main():
    MODEL_DIR.mkdir(parents=True, exist_ok=True)

    for filename, (url, minimum_size) in FILES.items():
        download_file(filename, url, minimum_size)

    print("\nPiper Alba Medium model is ready.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"\nModel download failed: {error}")
        sys.exit(1)
