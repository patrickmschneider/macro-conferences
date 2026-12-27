import copy,re
from datetime import date
from .extract import clean, deadline, dates, MONTHS
from .research_events import structured_date_evidence

def norm(s): return re.sub(r'\s+',' ',s).strip().casefold()
def verify(old,html,stamp):
 r=copy.deepcopy(old); r['last_checked']=stamp
 title,text,_=clean(html)
 if re.search('blocked|access denied|just a moment',title,re.I): raise ValueError('Access blocked')
 # Evidence fragments can have different whitespace, but cannot disappear unnoticed.
 evidence=[r['evidence'].get('event_dates')]+[c.get('evidence') for c in r['calls'] if c.get('deadline')]
 # Evidence read by the weekly web search may quote a page this crawler cannot parse. The crawler
 # may confirm or contradict it, but absence alone neither refreshes nor discredits it.
 searched=[e for e in evidence if e and e.get('kind')=='search' and norm(e['text']) not in norm(text)]
 evidence=[e for e in evidence if e not in searched]
 supported=all(e and (structured_date_evidence(html,e) if e.get('kind')=='jsonld' else norm(e['text']) in norm(text)) for e in evidence)
 new_date,quote,certainty=deadline(text)
 if len(r['calls'])==1 and new_date and not r['calls'][0].get('deadline') and new_date<=r['event_start'] and supported:
  c=r['calls'][0]; c.update(deadline=new_date,evidence={'url':r['source_url'],'text':quote},state='open')
  r['history'].append({'at':stamp,'field':'deadline','old':None,'new':new_date,'evidence':quote})
 if len(r['calls'])==1 and new_date and r['calls'][0].get('deadline') and new_date!=r['calls'][0]['deadline']:
  # Conflicting old and new dates are not extensions unless the source explicitly says so.
  if re.search(r'deadline\s+(?:has been\s+)?extended|extended to|new deadline|\(extended\)|extended\s+(?:submission\s+)?deadline',text,re.I) and new_date>=r['calls'][0]['deadline'] and new_date<=r['event_start']:
   before=r['calls'][0]['deadline']; r['calls'][0]['deadline']=new_date
   r['calls'][0]['evidence']={'url':r['source_url'],'text':quote}; r['calls'][0]['deadline_time']=None; r['calls'][0]['deadline_timezone']=None
   r['history'].append({'at':stamp,'field':'deadline','old':before,'new':new_date,'evidence':quote})
   e=r['evidence']['event_dates'];supported=structured_date_evidence(html,e) if e.get('kind')=='jsonld' else norm(e['text']) in norm(text)
  else: certainty='conflict'
 if certainty=='conflict': supported=False
 if searched and supported and not (new_date and any(c.get('deadline')==new_date for c in r['calls'])): return r
 if supported:
  r['last_verified']=stamp; r['health']='verified'
  r['verification_method']='source evidence recheck'
  r.pop('check_error',None)
 else: r['health']='needs_verification'
 # Never infer cancellations from a generic word elsewhere in a page.
 if re.search(r'(?:this|the) (?:conference|event|workshop) (?:has been|is) cancel(?:l)?ed',text,re.I):
  r['event_state']='cancelled'; r['health']='verified'; r['last_verified']=stamp
 elif re.search(r'(?:this|the) (?:conference|event|workshop) (?:has been|is) postponed',text,re.I):
  r['event_state']='postponed'; r['health']='needs_verification'
 for c in r['calls']:
  if re.search(r'no longer receiving submissions|deadline to submit a paper for consideration has passed|no longer accepting submissions',text,re.I): c['state']='closed'
  # Time-based closure is computed at display time in the source timezone.
 return r

GENERIC=set('the a an of on and for in to at with call papers paper submission deadline conference workshop meeting symposium annual joint new'.split())
def tokens(name):
 name=re.sub(r'\b\d+(?:st|nd|rd|th)?\b',' ',name.casefold())
 return {t for t in re.findall(r'[a-z]{2,}',name) if t not in GENERIC and t not in {m.lower() for m in MONTHS}}

def merge(keep,other):
 """Fold a second announcement of the same event into the first, keeping any known deadline."""
 urls=keep.setdefault('supporting_urls',[])
 for u in [other['source_url'],*other.get('supporting_urls',[])]:
  if u!=keep['source_url'] and u not in urls:urls.append(u)
 for k in ('event_end','city','country','region','series_id'):
  if not keep.get(k) and other.get(k):keep[k]=other[k]
 return keep

def consolidate(records):
 result=[]
 for r in records:
  i=next((i for i,x in enumerate(result) if duplicate(r,x)),None)
  if i is None:result.append(r);continue
  x=result[i];score=lambda e:(any(c.get('deadline') for c in e['calls']),e['health']=='verified',e.get('last_verified') or '')
  result[i]=merge(r,x) if score(r)>score(x) else merge(x,r)
 return result

def duplicate(a,b):
 urls_a={a['source_url'].rstrip('/'),*[u.rstrip('/') for u in a.get('supporting_urls',[])]}
 urls_b={b['source_url'].rstrip('/'),*[u.rstrip('/') for u in b.get('supporting_urls',[])]}
 if urls_a & urls_b: return True
 def title(s):
  s=re.sub(r'\b(?:NBER|annual|fall|spring|summer|winter|20\d{2}|\d+(?:st|nd|rd|th))\b','',s,flags=re.I)
  return re.sub(r'[^a-z0-9]','',s.lower())
 orgs_a={v.strip().casefold() for x in a['organizers'] for v in x.split('/')}
 orgs_b={v.strip().casefold() for x in b['organizers'] for v in x.split('/')}
 if not a['event_start'] or a['event_start']!=b['event_start']:return False
 # Two pages of one monitored series starting the same day are one edition.
 if a.get('series_id') and a.get('series_id')==b.get('series_id'):return True
 # Partners often title one event differently; same day, compatible city and mostly shared
 # distinctive words identify it.
 wa,wb=tokens(a['name']),tokens(b['name']);shared=wa&wb
 if len(shared)>=3 and len(shared)/min(len(wa),len(wb))>=0.75 and not (a.get('city') and b.get('city') and norm(a['city'])!=norm(b['city'])):return True
 ta,tb=title(a['name']),title(b['name']);short=min(len(ta),len(tb))
 # Co-organised events are announced by each partner under slightly different titles
 # ("Bank of Finland and CEPR Joint Conference on X" / "X"). Same start date plus one
 # title containing the other is decisive only for titles long enough to be specific.
 same=ta==tb or (short>=25 and (ta in tb or tb in ta))
 return same and (bool(orgs_a & orgs_b) or short>=20)
