"""Check publishable files for known local credentials and common API key patterns."""
import json
import re
import subprocess
import shutil
import os
from pathlib import Path
from datetime import datetime, timezone
from dotenv import dotenv_values
ROOT = Path(__file__).resolve().parents[1]


def publishable_files():
    git = os.getenv('GIT_EXECUTABLE') or shutil.which('git') or 'git'
    result = subprocess.run([git,'ls-files','--cached','--others','--exclude-standard','-z'], cwd=ROOT, capture_output=True, check=True)
    ignored = subprocess.run([git,'check-ignore','--no-index','--stdin','-z'], cwd=ROOT,
                             input=result.stdout, capture_output=True)
    if ignored.returncode not in {0, 1}:
        raise RuntimeError('Could not inspect repository ignore rules')
    excluded = set(ignored.stdout.split(b'\0'))
    return [ROOT/name.decode() for name in result.stdout.split(b'\0')
            if name and name not in excluded and (ROOT/name.decode()).is_file()]


def scan():
    files = publishable_files()
    values = dotenv_values(ROOT/'.env')
    secrets = [v.encode() for k,v in values.items() if k.endswith('API_KEY') and v]
    patterns = [rb'lsv2_[a-z]{2}_[0-9a-f]{32}_[0-9a-f]{10}', rb'sk-proj-[A-Za-z0-9_-]{30,}', rb'AQ\.[A-Za-z0-9_-]{35,}', rb'https://(?:aws\.|eu\.|apac\.)?smith\.langchain\.com/o/[A-Za-z0-9-]+/']
    hits = []
    for path in files:
        if not path.is_file(): continue
        payload = path.read_bytes()
        if any(s in payload for s in secrets) or any(re.search(pattern,payload) for pattern in patterns):
            hits.append(str(path.relative_to(ROOT)))
    report = {'checked_at':datetime.now(timezone.utc).isoformat(), 'passed':not hits, 'scanned_files':len(files), 'flagged_paths':hits,
              'checks':['exact configured API key values','LangSmith PAT pattern','OpenAI project key pattern','Google authorization key pattern']}
    (ROOT/'artifacts/secret-scan.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
    return not hits

if __name__ == '__main__':
    raise SystemExit(0 if scan() else 1)
