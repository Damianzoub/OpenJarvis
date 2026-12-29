import json 
import asyncio
import redis 
from datetime import datetime
from zoneinfo import ZoneInfo
from auth.google_auth import get_credentials
from googleapiclient.discovery import build

r = redis.Redis(host='localhost',port=6379,decode_responses=True)

def _service():
    return build("calendar", "v3", credentials=get_credentials())

async def sync_today_events():
    service = await asyncio.to_thread(_service)
    now = datetime.now(ZoneInfo("Europe/Athens")).replace(microsecond=0)
    end_of_day = now.replace(hour=23, minute=59, second=59)

    events_result = await asyncio.to_thread(
        lambda: service.events().list(
            calendarId='primary',
            timeMin=now.isoformat(),
            timeMax=end_of_day.isoformat(),
            singleEvents=True,
            orderBy='startTime'
        ).execute()
    )
    
    events = events_result.get('items', [])
    r.set('today_events', json.dumps(events))
    print(f"Synced {len(events)} today's events to Redis.")

