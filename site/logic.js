export const day = d => new Date(d+'T12:00:00Z');
export const today = () => new Date().toISOString().slice(0,10);
export function effectiveState(call,now=new Date()) {
 if (call.state==='withdrawn') return 'withdrawn';
 if(call.deadline && call.deadline_time && call.deadline_timezone){
  const parts=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:call.deadline_timezone,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).formatToParts(now).map(p=>[p.type,p.value]));
  const local=`${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}`;
  if(local>`${call.deadline}T${call.deadline_time}`) return 'closed';
 } else if (call.deadline && call.deadline < now.toISOString().slice(0,10)) return 'closed';
 return call.state;
}
export function actionable(event,call,now=new Date()){
 const age=(now-new Date(event.last_verified))/86400000;
 // A call that opens later but already states its deadline is actionable too; the table labels it.
 return ['open','not_yet_open'].includes(effectiveState(call,now)) && !!call.deadline && event.health!=='needs_verification' && event.event_state==='announced' && age<=14;
}
// Upcoming events that may be taking papers but whose deadline is unknown, disputed or no longer
// freshly verified. Shown separately and labelled, rather than hidden. Calls for events less than
// 45 days away have almost always closed.
export function unconfirmed(event,call,now=new Date()){
 if(event.event_state!=='announced'||!event.event_start||actionable(event,call,now)) return false;
 const today=now.toISOString().slice(0,10);
 if(call.deadline) return call.deadline>=today && ['open','not_yet_open'].includes(effectiveState(call,now));
 return ['unknown','not_yet_open'].includes(call.state) && (new Date(event.event_start)-now)/86400000>=45;
}
export function filtered(items,{search='',topic='',region='',organizer=''}={}){
 const words=search.toLocaleLowerCase().trim().split(/\s+/).filter(Boolean);
 return items.filter(r=>words.every(w=>[r.name,...r.topics,...(r.organizers||[r.organizer]),r.city||'',r.country||''].join(' ').toLocaleLowerCase().includes(w)) && (!topic||r.topics.includes(topic)) && (!region||r.region===region) && (!organizer||(r.organizers||[r.organizer]).includes(organizer)));
}
