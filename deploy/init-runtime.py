"""Create a standalone Compose env outside the checkout; never replace an existing one."""
import os
from pathlib import Path
import secrets

os.umask(0o077)
directory = Path.home() / '.config' / 'semester-scheduler'
directory.mkdir(parents=True, exist_ok=True, mode=0o700)
path = directory / 'runtime.env'
with path.open('x') as file:
    for key in ('SCHEDULER_PG_ADMIN', 'SCHEDULER_DB_PASSWORD', 'SCHEDULER_APP_SECRET'):
        file.write(f'{key}={secrets.token_hex(32)}\n')
print(path)
