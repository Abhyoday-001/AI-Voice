"""Regenerate the 10 synthetic labelled examples; no training or real data."""
import json
from shramii.extraction import rule_extract
from shramii.storage import ROOT
examples = [
 ('1','Fridge is not cooling; near Metro Gate; 09:00-11:00'),
 ('3','Washing machine leaks; landmark: City Park; 16:00-18:00'),
 ('1','वॉशिंग मशीन खराब है; पास मंदिर; सुबह 9 से 11'),
 ('3','फ्रिज ठंडा नहीं करता; पास स्कूल; दोपहर 2 से 4'),
 ('1','Actually, I will not be home'),
 ('1','मैं घर पर नहीं रहूंगा'),
 ('1','There is a burning smell from the washing machine; near Market; 11:00-13:00'),
 ('3','Come sometime after lunch, maybe'),
 ('1','How much will the repair cost?'),
 ('1','मुझे दोबारा कॉल मत करना'),
]
with (ROOT/'data/training.jsonl').open('w') as f:
    for key,text in examples:
        row={'messages':[
            {'role':'system','content':'Extract appliance_problem, address_landmark, preferred_slot, language, intent, urgent, ambiguous and question as JSON. Missing facts must be null.'},
            {'role':'user','content':f'Key: {key}\n{text}'},
            {'role':'assistant','content':rule_extract(text,key).model_dump_json()},
        ]}
        f.write(json.dumps(row,ensure_ascii=False)+'\n')
