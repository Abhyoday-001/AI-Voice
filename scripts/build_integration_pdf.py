"""One-page integration design. Optional dependency: reportlab."""
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit
ROOT=Path(__file__).resolve().parents[1]
out=ROOT/'docs/integration-design.pdf'
c=canvas.Canvas(str(out),pagesize=(595,842))
c.setTitle('Shramii - one-page integration design')
navy=HexColor('#15384b'); muted=HexColor('#516878'); teal=HexColor('#097f75')
c.setFillColor(navy); c.rect(0,730,595,112,fill=1,stroke=0)
c.setFillColor(HexColor('#8ee0cd'));c.setFont('Helvetica-Bold',9);c.drawString(36,811,'SHRAMII / INTEGRATION DESIGN')
c.setFillColor(HexColor('#ffffff'));c.setFont('Helvetica-Bold',22);c.drawString(36,777,'From booking to confirmed visit')
c.setFont('Helvetica',10);c.drawString(36,752,'Design only - proposed APIs and webhooks; not deployed endpoints')
def box(x,y,w,title,sub):
 c.setFillColor(HexColor('#edf4f7'));c.setStrokeColor(HexColor('#bdd5df'));c.roundRect(x,y,w,50,6,fill=1,stroke=1)
 c.setFillColor(navy);c.setFont('Helvetica-Bold',10);c.drawString(x+9,y+30,title)
 c.setFillColor(muted);c.setFont('Helvetica',8);c.drawString(x+9,y+14,sub)
def arrow(x1,y1,x2,y2):
 c.setStrokeColor(teal);c.setLineWidth(1.4);c.line(x1,y1,x2,y2);c.line(x2-4,y2+3,x2,y2);c.line(x2-4,y2-3,x2,y2)
box(36,654,145,'Booking platform','Visits + customer consent')
box(225,654,145,'Queue + LangGraph','Call / details / decision')
box(414,654,145,'Human console','Interrupt + verified resume')
arrow(181,679,225,679);arrow(370,679,414,679)
box(36,579,145,'Text / phone gateway','Signed call-events webhook')
box(225,579,145,'PostgreSQL','Atomic schedule + outbox')
box(414,579,145,'MongoDB','Transcript / JSON / decision')
arrow(181,604,225,604);arrow(370,604,414,604)
c.setStrokeColor(teal);c.line(297,654,297,629)
c.setFillColor(muted);c.setFont('Helvetica',8);c.drawString(36,559,'schedule.changed / customer.opted_out events return to the booking platform; trace runs to LangSmith.')
y=530
def section(title,paras):
 global y
 c.setFillColor(teal);c.setFont('Helvetica-Bold',12);c.drawString(36,y,title);y-=19
 for text in paras:
  c.setFillColor(navy);c.setFont('Helvetica',9)
  for line in simpleSplit(text,'Helvetica',9,523):
   c.drawString(36,y,line);y-=12
  y-=5
 y-=7
section('01 / API and event contracts',[
 'GET /visits?date=YYYY-MM-DD: fetch booked visits, locale and consent version. POST /confirmation-runs: enqueue with an idempotency key; return 202 + run ID.',
 'POST /webhooks/call-events: verify provider signature and timestamp, deduplicate event ID, persist before acknowledging. GET /schedule?date=...: return dispatch-ready assignments.',
 'POST /handoffs/{id}/resolve: authenticated operator, note, verified details, exact slot and hazard clearance. Recheck capacity. Outbound webhooks carry event IDs and versions.'
])
section('02 / Data ownership and consistency',[
 'PostgreSQL: customers, visits, technicians, waiting_list, call_responses, schedule, outbox. Foreign keys preserve relationships. UNIQUE(technician_id, service_date, slot) prevents collisions.',
 'One transaction releases/reserves a slot and backfills from compatible preconfirmed waiting customers. MongoDB agent_runs stores nested conversation, extracted JSON and decision history by request ID.'
])
section('03 / Failure handling and operational controls',[
 'No answer: hold capacity, bounded retry, then human review. Model timeout/schema failure or unknown FAQ: abstain and hand off. SQL failure: rollback. Mongo failure: retain outbox payload and retry.',
 'Persist graph checkpoints for restart; reconcile stale holds and partially audited runs. Dead-letter exhausted events. Confirm consent before each real call; opt-out suppresses future outbound contact.',
 'Before production: TLS, least-privilege accounts, authenticated operators, secrets management, data retention/redaction and shared checkpoints. UTC event timestamps; service dates use Asia/Kolkata.'
])
c.setStrokeColor(HexColor('#d4dfe5'));c.line(36,49,559,49)
c.setFillColor(muted);c.setFont('Helvetica',8);c.drawString(36,33,'Implemented demo: local CLI/text transport and SQL/Mongo adapters. No live platform or telephony integration.')
c.drawRightString(559,18,'1 / 1')
assert y>55, y
c.save()
print(out)
