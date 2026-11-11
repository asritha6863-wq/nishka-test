"""Dry-run of fill_blank_heads — prints what WOULD change, writes nothing."""
import asyncio
import sys

sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv  # noqa: E402
load_dotenv('/app/backend/.env')

from helpers import transfers  # noqa: E402


class _Users:
    def __init__(self, real):
        self.real = real

    def __getattr__(self, k):
        return getattr(self.real, k)

    async def update_one(self, *a, **k):
        return None


class _DB:
    def __init__(self, real):
        self.real = real

    def __getattr__(self, k):
        return _Users(self.real.users) if k == 'users' else getattr(self.real, k)


async def main():
    transfers.db = _DB(transfers.db)
    import routes.users as ru
    ru._bump_users_cache = lambda: None
    import helpers.audit as ha

    async def _noop(**k):
        return None
    ha.log_audit = _noop
    print({k: v for k, v in (await transfers.department_heads()).items()})
    for f in await transfers.fill_blank_heads():
        print(f)

asyncio.run(main())
