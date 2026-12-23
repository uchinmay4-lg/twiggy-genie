import os
import pwd
import sys
from pathlib import Path

user = pwd.getpwnam("twiggy")
storage = Path("/app/persist")

storage.mkdir(parents=True, exist_ok=True)
os.chown(storage, user.pw_uid, user.pw_gid)

for name in ("twiggy.db", "twiggy.db-wal", "twiggy.db-shm",
             "twiggy.db-journal", "official.json"):
    path = storage / name
    if path.is_symlink():
        raise RuntimeError("Unexpected symlink in storage")
    if path.is_file():
        os.chown(path, user.pw_uid, user.pw_gid)

os.initgroups(user.pw_name, user.pw_gid)
os.setgid(user.pw_gid)
os.setuid(user.pw_uid)

os.environ["HOME"] = user.pw_dir
os.environ["USER"] = user.pw_name
os.umask(0o077)

print("Storage ready. Starting server as non-root user.", flush=True)
os.execvp(sys.argv[1], sys.argv[1:])
