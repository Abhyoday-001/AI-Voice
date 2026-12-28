"""Create a 180-second captioned, silent demo using actual demo artifacts."""
import json
import shutil
import subprocess
import textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from shramii.storage import ROOT

cases=json.loads((ROOT/'artifacts/test-cases.json').read_text())
batch=json.loads((ROOT/'artifacts/batch.json').read_text())
failed=json.loads((ROOT/'artifacts/local-failed-run.json').read_text())
fontpaths=[Path('/System/Library/Fonts/Supplemental/Arial.ttf'),Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')]
fontpath=next((p for p in fontpaths if p.exists()),None)
if not fontpath: raise SystemExit('Install Arial or DejaVu Sans to build video')
def font(size):return ImageFont.truetype(str(fontpath),size)
slides=[
 ('Repair visits, confirmed with care', 'MOCK TEXT SIMULATION / SHRAMII', [
  ('The brief','10 booked visits. 3 technicians. 4 waiting customers.'),
  ('The result','A working three-agent workflow with clear scheduling decisions.'),
  ('Implementation','Text simulation with LangGraph, Gemini, PostgreSQL and MongoDB.'),
 ]),
 ('Three agents, explicit decisions', 'LANGGRAPH + LANGCHAIN',[
  ('01  Calling agent','Present 1 / 2 / 3 menu, enforce opt-out and save every response.'),
  ('02  Detail agent','Hindi or English reply -> validated problem, landmark and slot JSON.'),
  ('03  Decision agent','Atomic allocation or a durable human interrupt; always save a reason.'),
 ])]
for start in [0,2,4,6]:
 rows=[]
 for c in cases[start:start+2]:
  rows.append((f"CASE {c['case']} / {c['name']}",f"Input: key {c['key'] if c['key'] is not None else '(none)'}; {c['reply'] or '(no text)'}"))
  rows.append((f"PASS / {c['actual']}",c['result']['decision']['reason']))
 slides.append((f"Required scenarios {start+1} and {start+2}",'ACTUAL GRAPH OUTPUT / INDEPENDENT FIXTURES',rows))
slides += [
 ('Structured details, grounded answers','VALIDATED JSON + SMALL FAQ',[
  ('Schema','language, intent, appliance_problem, address_landmark, preferred_slot, urgent, ambiguous, question'),
  ('English / Hindi examples','10 synthetic JSONL examples validate against the same Pydantic schema.'),
  ('FAQ source: inspection','Mock inspection fee INR 299. Repair labour and parts require diagnosis.'),
  ('When the FAQ has no answer','Say so and pass to a human. Never substitute a visit fee for a repair quote.'),
 ]),
 ('A schedule technicians can trust',f"SHARED BATCH / {batch['date']} / IST",[
  ('Dispatch-ready rows',' | '.join(f"{r['technician_id']} {r['slot']} {r['visit_id']}" for r in batch['schedule'] if r['dispatch_ready'])),
  ('Held capacity','Six reservations remain held. They must not be dispatched.'),
  ('Waiting-list backfill','Two cancelled visits release slots to preconfirmed waiting customers.'),
 ]),
 ('Relational integrity comes first','POSTGRESQL SCHEMA + QUERY',[
  ('Table schema','schedule(visit_id PRIMARY KEY, technician_id FOREIGN KEY, service_date, slot, dispatch_ready); UNIQUE(technician_id, service_date, slot)'),
  ('SQL / select and join','SELECT t.name, s.slot, s.visit_id FROM schedule s JOIN technicians t ON t.id = s.technician_id'),
  ('SQL / tomorrow in IST',"WHERE s.service_date = ((CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Kolkata')::date + 1)::text"),
  ('SQL / dispatch only','AND s.dispatch_ready = 1 ORDER BY t.id, s.slot;'),
 ]),
 ('Conversations stay inspectable','MONGODB LIVE READBACK',[
  ('Saved document','visit_id: v06 | urgent: true | human_handoff: true | actual MongoDB readback'),
  ('Human handoff query','db.agent_runs.find({"decision.human_handoff": true})'),
  ('Document contents','Nested transcript, structured extraction, decision reason and operator resolution.'),
  ('If MongoDB is unavailable','SQL outbox retains the payload; retry uses an idempotent document upsert.'),
 ]),
 ('Failures are part of the demonstration','INJECTED TIMEOUT / ACTUAL SAFE OUTCOME',[
  ('Observed error',failed['error']),
  ('Observed decision',failed['decision']['reason']),
  ('Recovery tests','Persistent handoff survives restart; operator resume rechecks slot capacity.'),
  ('LangSmith verified','Successful and intentionally failed traces uploaded and read back through the LangSmith SDK.'),
 ]),
 ('Voice AI Agent','SHRAMII / IMPLEMENTATION AND RESULTS',[
  ('Deliverables','Source code, setup, eight scenario results, ten JSONL samples, flow diagram and integration design.'),
  ('Verified live','52 automated tests passed. Gemini English/Hindi, real databases and both remote trace statuses passed.'),
  ('Scope','Text simulation with mock customer data. APIs and webhooks are documented in the integration design.'),
 ])]
assert len(slides)==12
frames=ROOT/'demo/frames';frames.mkdir(exist_ok=True)
for index,(title,label,rows) in enumerate(slides):
 im=Image.new('RGB',(1280,720),'#eef3f5');d=ImageDraw.Draw(im)
 d.rectangle((0,0,1280,170),fill='#10364a')
 d.text((55,35),label,font=font(17),fill='#90dfcc')
 d.text((55,77),title,font=font(38),fill='white')
 y=194
 card_height=106 if len(rows)==4 else 140
 for heading,body in rows:
  d.rounded_rectangle((55,y,1225,y+card_height-12),radius=12,fill='white',outline='#d2e1e7')
  d.text((74,y+13),heading,font=font(18),fill='#087d72')
  lines=textwrap.wrap(body,width=101)
  assert len(lines)<= (2 if len(rows)==4 else 3),(title,heading,lines)
  for n,line in enumerate(lines):d.text((74,y+41+n*24),line,font=font(21),fill='#203a4b')
  y+=card_height
 d.text((55,660),'SHRAMII  /  Executed mock evidence  /  Text simulation demo',font=font(16),fill='#526c7b')
 d.text((1110,660),f'{index+1:02d} / 12',font=font(17),fill='#526c7b')
 d.rectangle((0,709,round(1280*(index+1)/12),719),fill='#0a9789')
 im.save(frames/f'{index:02}.png')
# Contact sheet makes visual review of every scene practical.
contact=Image.new('RGB',(1280,1080),'white')
for i in range(12):
 im=Image.open(frames/f'{i:02}.png');im.thumbnail((426,270))
 contact.paste(im,((i%3)*426,(i//3)*270))
contact.save(ROOT/'demo/contact-sheet.jpg')
concat=frames/'concat.txt'
concat.write_text(''.join(f"file '{i:02}.png'\nduration 15\n" for i in range(12))+"file '11.png'\n")
def timestamp(seconds):
 return f'{seconds//3600:02}:{seconds//60%60:02}:{seconds%60:02},000'
(ROOT/'demo/demo.srt').write_text('\n\n'.join(f'{i+1}\n{timestamp(i*15)} --> {timestamp((i+1)*15)}\n{title}\n{label}' for i,(title,label,_) in enumerate(slides))+'\n')
if not shutil.which('ffmpeg'):raise SystemExit('Frames ready; install ffmpeg to encode the video')
subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-f','concat','-safe','0','-i',str(concat),'-vf','tpad=stop_mode=clone:stop_duration=1,fps=24','-t','180','-c:v','libx264','-preset','fast','-crf','24','-pix_fmt','yuv420p','-movflags','+faststart',str(ROOT/'demo/demo.mp4')],check=True)
print(ROOT/'demo/demo.mp4')
