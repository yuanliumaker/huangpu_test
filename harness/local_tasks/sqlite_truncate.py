"""Local adaptation of terminal-bench/sqlite-db-truncate.

The truncated database is copied from the cloned terminal-bench repo; the
verifier reproduces the published check (recover >= 7 of 8 rows).
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from ..tasks import LocalTask

SOLN = [
    ("testword02", 10.0),
    ("testword03", 25.0),
    ("testword04", 42.0),
    ("testword05", 50.0),
    ("testword06", 75.0),
    ("testword07", 99.0),
    ("testword08", 99.99),
    ("testword09", 0.5),
]

RECOVER_SCRIPT = r'''import struct, json
data = open('trunc.db','rb').read()
results, found = [], set()
for i in range(len(data)):
    if data[i:i+8] != b'testword':
        continue
    try:
        word = data[i:i+10].decode('utf-8')
    except UnicodeDecodeError:
        continue
    if word in found or len(word) != 10:
        continue
    raw = data[i+10:i+18]
    if len(raw) < 8:
        continue
    if raw[1] == 0x0f:
        value = float(raw[0])
    else:
        try:
            value = struct.unpack('>d', raw)[0]
        except struct.error:
            continue
        if not (0.1 <= value <= 1000.0 or -1000.0 <= value <= -0.1):
            continue
    results.append({"word": word, "value": value})
    found.add(word)
results.sort(key=lambda x: x['word'])
json.dump(results, open('recover.json','w'))
print('recovered', len(results), 'rows')'''


def setup(sandbox: Path, tb_tasks: Path) -> None:
    shutil.copyfile(tb_tasks / "sqlite-db-truncate" / "environment" / "trunc.db", sandbox / "trunc.db")


def verify(sandbox: Path) -> tuple[bool, str]:
    rec = sandbox / "recover.json"
    if not rec.exists():
        return False, "recover.json not found"
    try:
        data = json.loads(rec.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        return False, f"recover.json is not valid JSON: {e}"
    if not isinstance(data, list):
        return False, "recover.json must be a list"

    data_tuples = set()
    for item in data:
        try:
            data_tuples.add((item["word"], float(item["value"])))
        except (KeyError, TypeError, ValueError):
            continue
    matches = data_tuples & set(SOLN)
    score = len(matches)
    if score > 6:
        return True, f"recovered {score}/8 rows"
    return False, f"only recovered {score}/8 rows (need > 6)"


def make(tb_tasks: Path) -> LocalTask:
    return LocalTask(
        name="sqlite-truncate",
        title="SQLite: recover truncated database",
        category="data-processing",
        difficulty="medium",
        instruction=(
            "I have a sqlite database in `trunc.db` (in the current directory) "
            "that was corrupted through binary truncation. Recover as many of "
            "the rows as possible, and create a JSON file `recover.json` in the "
            "current directory. The output should have the format "
            '[{"word": "testwordXY", "value": M}, {"word": "testwordZZ", "value": N}, ...]'
        ),
        setup=lambda s: setup(s, tb_tasks),
        verify=verify,
        oracle_commands=[f"python - <<'PY'\n{RECOVER_SCRIPT}\nPY"],
        source="terminal-bench/sqlite-db-truncate",
    )
