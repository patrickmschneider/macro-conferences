"""Add calls found by the weekly web search. Usage: python scripts/ingest_finds.py finds.json

Each find: name, organizer, url (the organiser's own https page or PDF), event_start, event_end,
event_quote, deadline, deadline_quote, topics; optional city, country, region, type, deadline_url (when the organiser
states the deadline on another of its pages). url must be specific to the event, not a shared listing.
deadline and deadline_quote may both be null. Quotes are verbatim from the announcement and must
contain the date claimed. A find that fails any check is reported and skipped; nothing is guessed."""
import copy,hashlib,json,re,sys
from datetime import date
from pathlib import Path
from urllib.parse import urlparse
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from crawler.common import read,write,now
from crawler.extract import TOPICS,dates,event_date_detail
from crawler.reconcile import duplicate,consolidate
from crawler.validate import validate
# Listings are leads, never evidence.
AGGREGATORS=re.compile(r'(?:^|\.)(?:inomics\.com|faeconf\.com|callforpaper\.org|internationalconferencealerts\.com|conferencealerts\.\w+|wikicfp\.com|waset\.org|allconferencealert\.\w+|financejobrumor\.com|conferenceindex\.org)$')
REGIONS={'Europe','North America','Latin America','Asia','Oceania','Africa','Middle East','Global'}

def check(f,today):
 for k in ('name','organizer','url','event_start','event_quote','topics'):
  if not f.get(k):raise ValueError(f'missing {k}')
 u=urlparse(f['url'])
 if u.scheme!='https' or not u.hostname:raise ValueError('organiser https page required')
 if any(AGGREGATORS.search(urlparse(x).hostname or '') for x in (f['url'],f.get('deadline_url') or f['url'])):raise ValueError('aggregator is not a primary source')
 if set(f['topics'])-set(TOPICS):raise ValueError(f"unknown topics {sorted(set(f['topics'])-set(TOPICS))}")
 if f.get('region') and f['region'] not in REGIONS:raise ValueError('unknown region')
 start=date.fromisoformat(f['event_start'])
 if not today<=start<=date(today.year+2,12,31):raise ValueError('event outside publication window')
 got=event_date_detail(f['event_quote'])[:2]
 if got[0]!=f['event_start'] and f['event_start'] not in {d for d,_ in dates(f['event_quote'])}:raise ValueError('event_quote does not state event_start')
 if f.get('event_end') and got[0] and got[1] and got[1]!=f['event_end']:raise ValueError('event_quote disagrees with event_end')
 if bool(f.get('deadline'))!=bool(f.get('deadline_quote')):raise ValueError('deadline and deadline_quote go together')
 if f.get('deadline'):
  if f['deadline'] not in {d for d,_ in dates(f['deadline_quote'])}:raise ValueError('deadline_quote does not state deadline')
  if date.fromisoformat(f['deadline'])>start:raise ValueError('deadline after event')

def record(f,stamp,today):
 id='event-'+hashlib.sha256(f['url'].encode()).hexdigest()[:14];d=f.get('deadline')
 return dict(id=id,series_id=None,name=f['name'],organizers=[f['organizer']],event_type=f.get('type') or ('Workshop' if 'workshop' in f['name'].lower() else 'Conference'),
  event_start=f['event_start'],event_end=f.get('event_end'),city=f.get('city'),country=f.get('country'),region=f.get('region'),topics=f['topics'],source_url=f['url'],event_state='announced',
  calls=[dict(id=id+'-papers',kind='Paper submission',deadline=d,deadline_time=None,deadline_timezone=None,state=('open' if d>=today.isoformat() else 'closed') if d else 'unknown',source_url=f['url'],evidence=dict(url=f.get('deadline_url') or f['url'],text=f['deadline_quote'],kind='search') if d else None)],
  notes='',evidence={'event_dates':dict(url=f['url'],text=f['event_quote'],kind='search')},history=[],health='verified',discovered_at=stamp,last_checked=stamp,last_verified=stamp,verification_method='weekly web search',source_id='web-search')

def apply(records,f,stamp,today):
 check(f,today);new=record(f,stamp,today)
 old=next((r for r in records if duplicate(new,r)),None)
 if not old:records.append(new);return 'added'
 if f['url']!=old['source_url'] and f['url'] not in old.setdefault('supporting_urls',[]):old['supporting_urls'].append(f['url'])
 nc=new['calls'][0]
 if not nc['deadline']:return 'known'
 if any(c.get('deadline')==nc['deadline'] for c in old['calls']):
  old.update(last_verified=stamp,health='verified',verification_method='weekly web search');old.pop('check_error',None);return 'confirmed'
 if len(old['calls'])!=1:return 'conflict: several calls on record'
 c=old['calls'][0]
 if c.get('deadline') and not (nc['deadline']>c['deadline'] and re.search(r'extended|new deadline',f['deadline_quote'],re.I)):
  old['health']='needs_verification';return f"conflict: {c['deadline']} on record, {nc['deadline']} found"
 old['history'].append({'at':stamp,'field':'deadline','old':c.get('deadline'),'new':nc['deadline'],'evidence':f['deadline_quote']})
 c.update(deadline=nc['deadline'],state=nc['state'],evidence=nc['evidence'],deadline_time=None,deadline_timezone=None)
 old.update(last_verified=stamp,health='verified',verification_method='weekly web search');old.pop('check_error',None)
 return 'deadline added'

def main(path):
 records=read('data/conferences.json');stamp=now();today=date.today()
 for f in json.loads(Path(path).read_text()):
  try:
   trial=copy.deepcopy(records);outcome=apply(trial,f,stamp,today);validate(trial);records=trial
  except Exception as ex:outcome=f'SKIPPED: {str(ex)[:160]}'
  print(f"{outcome} | {f.get('name')}")
 records=consolidate(records);validate(records);write('data/conferences.json',records)
if __name__=='__main__':main(sys.argv[1])
