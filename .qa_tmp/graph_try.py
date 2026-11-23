import asyncio, sys
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
import httpx
from routes.travel_hotel_inbox import _get, _mailbox, configured
from routes.procurement_inbox import po_numbers, new_part
async def main():
    print("configured", configured())
    mb = await _mailbox()
    print("mailbox", mb)
    async with httpx.AsyncClient(timeout=httpx.Timeout(45.0, connect=10.0)) as client:
        page = await _get(client, f"/users/{mb}/mailFolders/inbox/messages", params={"$filter": "receivedDateTime gt 2026-11-23T00:00:00Z", "$orderby": "receivedDateTime asc", "$top": "50", "$select": "id,receivedDateTime,subject,from,uniqueBody"},
                          headers={"Prefer": 'IdType="ImmutableId", outlook.body-content-type="text"'})
        for m in page.get("value") or []:
            if po_numbers(m.get("subject") or ""):
                frm = ((m.get("from") or {}).get("emailAddress") or {}).get("address")
                print(m["receivedDateTime"], frm, m["subject"][:70], "|", new_part(((m.get("uniqueBody") or {}).get("content") or ""))[:120].replace("\n", " "))
asyncio.run(main())
