import asyncio, sys
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from routes.procurement import fix_vat_pos_580
print(asyncio.run(fix_vat_pos_580()))
