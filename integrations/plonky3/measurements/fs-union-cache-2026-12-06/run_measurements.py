from pathlib import Path
import subprocess,time
w=Path(__file__).resolve().parent
for name,command in [('full',['python3',str(w/'compare_labels.py'),'--workspace',str(w),'--output',str(w/'results')]),('api',['python3',str(w/'collect_api.py')])]:
 print('starting',name,time.strftime('%H:%M:%S',time.gmtime()),flush=True)
 with (w/(name+'-measurements.log')).open('w') as log:
  subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,check=True)
  if name=='api':
   import json
   while 'finished_utc' not in json.loads((w/'api-results/environment.json').read_text()):
    subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,check=True)
 print('finished',name,time.strftime('%H:%M:%S',time.gmtime()),flush=True)
print('all timing and heap collection complete',flush=True)
