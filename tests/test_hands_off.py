import copy,unittest
from datetime import date
from crawler.extract import clean,deadline
from crawler.reconcile import duplicate,verify
from crawler.run import due,blocked_hosts,readable
from scripts.ingest_finds import apply,check
T=date(2026,12,27);S='2026-12-27T00:00:00+00:00'
F=dict(name='Workshop on Household Balance Sheets',organizer='X University',url='https://x.edu/w',event_start='2027-05-20',event_end='2027-05-21',event_quote='20-21 May 2027',deadline='2027-01-29',deadline_quote='Submission deadline: 29 January 2027',topics=['Household finance'])
class Wording(unittest.TestCase):
 def test_phrasings(self):
  for t in ['Submissions deadline: 15 February 2027','The deadline for paper submission is 15 February 2027 at 12:00','We invite full papers for submission until February 15, 2027','The call for papers is open until February 15, 2027','Call for papers / Closing 15 Feb 2027']:
   self.assertEqual(deadline(t)[0],'2027-02-15',t)
 def test_unrelated_open_until(self):self.assertIsNone(deadline('Registration is open until 3 March 2027')[0])
 def test_extension(self):
  t='Submission deadline: 15 January 2027. Submission deadline: 31 January 2027'
  self.assertIsNone(deadline(t)[0]);self.assertEqual(deadline(t+' (extended)')[0],'2027-01-31')
 def test_struck_through_date_ignored(self):self.assertNotIn('15 January',clean('<main><h1>W</h1><p><s>15 January 2027</s> 31 January 2027</p></main>')[1])
class Finds(unittest.TestCase):
 def test_added_then_confirmed(self):
  r=[];self.assertEqual(apply(r,F,S,T),'added');self.assertEqual(apply(r,F,S,T),'confirmed');self.assertEqual(len(r),1)
 def test_bad_finds_refused(self):
  for bad in [dict(url='https://inomics.com/x'),dict(url='http://x.edu/w'),dict(deadline='2027-01-30'),dict(event_start='2027-05-19'),dict(deadline_quote=None),dict(topics=['Astrology'])]:
   with self.assertRaises(ValueError,msg=str(bad)):check({**F,**bad},T)
 def test_conflict_flagged_not_overwritten(self):
  r=[];apply(r,F,S,T);out=apply(r,{**F,'deadline':'2027-01-20','deadline_quote':'Submission deadline: 20 January 2027'},S,T)
  self.assertIn('conflict',out);self.assertEqual(r[0]['calls'][0]['deadline'],'2027-01-29');self.assertEqual(r[0]['health'],'needs_verification')
 def test_unreadable_page_neither_refreshes_nor_discredits(self):
  r=[];apply(r,F,S,T);v=verify(r[0],'<main><h1>W</h1>Nothing useful</main>','2026-12-30T00:00:00+00:00')
  self.assertEqual((v['health'],v['last_verified']),('verified',S))
class Upkeep(unittest.TestCase):
 def test_recheck_pace(self):
  r=dict(last_checked='2026-12-26T00:00:00+00:00',calls=[dict(deadline='2027-03-01')]);self.assertFalse(due(r,T))
  r['calls'][0]['deadline']='2027-01-01';self.assertTrue(due(r,T))
 def test_empty_page_is_a_failed_fetch(self):
  with self.assertRaises(ValueError):readable('<html><body>One moment</body></html>')
  self.assertTrue(due(dict(last_checked='2026-12-27T00:00:00+00:00',health='needs_verification',calls=[]),T))
 def test_blocked_event_pages_alert(self):
  x=dict(event_start='2027-03-01',health='fetch_failed',last_verified='2026-12-12',source_url='https://www.nber.org/a');self.assertIn('www.nber.org',blocked_hosts([x,x],T));self.assertEqual(blocked_hosts([x],T),{})
 def test_partner_titles_merge(self):
  a=dict(name='Call for papers: Joint BIS, BoE, ECB and IMF 11th Spillover Conference',organizers=['BIS'],event_start='2027-04-27',source_url='https://a/1');b=dict(a,name='11th Joint BIS, BoE, ECB and IMF Spillover Conference – Call for papers',organizers=['ECB'],source_url='https://b/1')
  self.assertTrue(duplicate(a,b));self.assertFalse(duplicate(a,dict(b,event_start='2027-04-28')))
