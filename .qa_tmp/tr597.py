import asyncio, sys, time
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv; load_dotenv("/app/backend/.env")
from routes.tutorials import translate
from helpers.tutorial_content import TUTORIALS
async def main():
    t0 = time.time()
    async def one(k, c):
        r = await translate(k, c, force="--force" in sys.argv)
        print(k, c, "ok" if r else "FAILED", round(time.time() - t0), flush=True)
    await asyncio.gather(*[one(t["key"], c) for t in TUTORIALS for c in ("ml", "tl", "hi")])
asyncio.run(main())
