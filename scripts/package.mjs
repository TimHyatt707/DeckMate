import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const script = fileURLToPath(new URL("./package.py", import.meta.url));
const attempts = process.env.DECKMATE_PYTHON
  ? [[process.env.DECKMATE_PYTHON]]
  : process.platform === "win32" ? [["py", "-3"], ["python"]] : [["python3"]];

for (const [python, ...options] of attempts) {
  const result = spawnSync(python, [...options, "-c", "import zipfile"], { stdio: "ignore" });
  if (result.status === 0) {
    const packaged = spawnSync(python, [...options, script], { stdio: "inherit" });
    process.exit(packaged.status ?? 1);
  }
}
console.error("Install Python 3 or set DECKMATE_PYTHON to an existing interpreter.");
process.exit(1);
