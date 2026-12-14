"""Install AIDocPrep's pinned Apache Tika parser in its local runtime."""
import hashlib
from urllib.request import urlopen

from aidocprep.parsers.runtime import JAR_NAME, runtime_directory

JAR = runtime_directory() / JAR_NAME
DIGEST = "c59db2203a85f3019f863ae2ece714d786d35f1c2e5852f9f0f7bf8382345857"

if __name__ == "__main__":
    if not JAR.exists() or hashlib.sha256(JAR.read_bytes()).hexdigest() != DIGEST:
        url = "https://repo.maven.apache.org/maven2/org/apache/tika/tika-app/3.4.0/" + JAR.name
        with urlopen(url, timeout=120) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != DIGEST:
            raise SystemExit("Downloaded Tika archive failed the SHA-256 check.")
        JAR.parent.mkdir(parents=True, exist_ok=True)
        temporary = JAR.with_suffix(".part")
        temporary.write_bytes(data)
        temporary.replace(JAR)
    print(f"Local parser ready: {JAR.name}")
