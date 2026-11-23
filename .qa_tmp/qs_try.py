import asyncio, sys, time, json
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from routes import procurement_quotescan as qs


async def one(f):
    data = open(f, 'rb').read()
    pages = qs._to_png_pages(data, 'pdf')
    t = time.time()
    r = await qs._extract(pages)
    print(f.split('/')[-1], round(time.time()-t, 1), 's', {k: r.get(k) for k in ('ref_no', 'currency', 'subtotal', 'vat_pct', 'vat_amount', 'total', 'vat_applies')})
    for l in r['lines']:
        print('   ', l['description'][:40], l['qty'], l['list_price'], l['discount'], l['total'], l['unit_price'])
    print('   check', json.dumps(r['check']))


async def main():
    for f in sys.argv[1:]:
        await one(f)
asyncio.run(main())
