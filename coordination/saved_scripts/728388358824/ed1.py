import re,sys
p='jobs.py'; s=open(p,encoding='utf-8').read()
s=s.replace("""                ['python', '/job/bundle/worker.py', '--root', '/job'])""","""                ['python', '/job/bundle/worker.py', '--root', '/job',
                 '--order-sha256', sha256(self.store.root / 'order.json')])""")
s=s.replace("""    def status(self):
        \"\"\"Ask""","""    def close_unsent(self, *, by, evidence):
        \"\"\"A person saw at the provider that this job never existed.\"\"\"
        with self.store.lock():
            if not by.strip() or not evidence.strip():
                raise ValueError('NAME_AND_EVIDENCE_REQUIRED')
            if not self._has('invoked.json') or self._has('job.json'):
                raise ValueError('NOTHING_UNCLEAR_TO_CLOSE')
            if self.hub.find(self.plan['identity']):
                raise OutcomeUnknown('The job does exist at Hugging Face')
            self.store.put('finished.json', {'state': 'NEVER_EXISTED', 'by': by,
                                             'evidence': evidence, 'at': utc()})

    def status(self):
        \"\"\"Ask""")
open(p,'w',encoding='utf-8',newline='\n').write(s)
