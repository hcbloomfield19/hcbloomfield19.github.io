import csv, json, re, argparse, shutil, unicodedata
from pathlib import Path
from datetime import datetime
from urllib.parse import urlsplit

CONSENT = 'I agree to the information provided in this form being published on the publicly accessible ANTICIPATE Research Network website.'
def norm(s): return ' '.join(unicodedata.normalize('NFKC', s).casefold().split())
def key(p): return (norm(p['firstName']), norm(p['lastName']))
def read_people(path):
    s=path.read_text(encoding='utf-8-sig')
    # Accept JSON-style data and the earlier unquoted-key JavaScript format.
    s=re.fullmatch(r'\s*const\s+researchers\s*=\s*(\[.*\])\s*;?\s*',s,re.S).group(1)
    s=re.sub(r'(?m)^(\s*)([A-Za-z][A-Za-z0-9]*):',r'\1"\2":',s)
    return json.loads(s)
def convert(row):
    def get(prefix):
        matches=[v for k,v in row.items() if k is not None and norm(k).startswith(norm(prefix))]
        if len(matches)!=1: raise ValueError('Missing or ambiguous column: '+prefix)
        return (matches[0] or '').strip()
    def yes(prefix):
        v=get(prefix).lower()
        if v not in ('yes','no'): raise ValueError('Expected Yes/No: '+prefix)
        return v=='yes'
    def choices(prefix, allowed):
        vals=[x.strip() for x in get(prefix).split(',') if x.strip()]
        if set(vals)-set(allowed): raise ValueError('Unexpected options: '+prefix+' '+str(vals))
        return vals
    def link(prefix):
        v=get(prefix)
        if not v: return ''
        if prefix=='ORCID' and re.fullmatch(r'\d{4}-\d{4}-\d{4}-\d{3}[\dXx]',v): v='https://orcid.org/'+v
        if '://' not in v: v='https://'+v
        u=urlsplit(v)
        if u.scheme not in ('http','https') or not u.hostname or '.' not in u.hostname or any(c.isspace() for c in v): raise ValueError('Invalid link: '+prefix)
        return v
    if get('Consent to public profile publication')!=CONSENT: raise ValueError('Publication consent missing or unrecognised')
    first,last,country,institution,interests=[get(x) for x in ['First Name','Last Name','Country of Affiliation','Organisation / Institution','Keywords']]
    if not all([first,last,country,institution,interests]): raise ValueError('Required profile field missing')
    core=yes('Core group member?'); role=get('Role in ANTICIPATE') if core else ''
    if core and not role: raise ValueError('Core group role missing')
    wg=choices('WG affiliation',['WG1','WG2','WG3','WG4','WG5'])
    stsm=choices('Regarding STSMs',['Looking to do an STSM','Available to host an STSM'])
    mentor=choices('Regarding mentoring',['Available to mentor','Looking for a mentor'])
    email=get('Email')
    if email and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email): raise ValueError('Invalid email')
    return dict(name=first+' '+last,firstName=first,lastName=last,country=country,institution=institution,role=role,interests='; '.join(x.strip() for x in interests.split(';') if x.strip()),bio=get('Please provide a short biography'),website=link('Website'),orcid=link('ORCID'),linkedin=link('LinkedIn'),email=email,coreGroupMember=core,yri=yes('Young Researcher and Innovator'),mcMember=yes('Are you a Management Committee'),workingGroups=wg,availableToMentor='Available to mentor' in mentor,lookingForMentor='Looking for a mentor' in mentor,lookingForSTSM='Looking to do an STSM' in stsm,availableToHostSTSM='Available to host an STSM' in stsm)
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('csv',type=Path); ap.add_argument('--people',type=Path,default=Path('people.js')); ap.add_argument('--apply',action='store_true'); a=ap.parse_args()
    people=read_people(a.people); changes=0; errors=0
    with a.csv.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        approval=next((h for h in reader.fieldnames if norm(h)=='approved'),None)
        if not approval: raise SystemExit('Add an Approved column to the sheet; enter Yes for reviewed submissions only.')
        for n,row in enumerate(reader,2):
            if norm(row.get(approval) or '')!='yes': continue
            try:
                p=convert(row); matches=[i for i,q in enumerate(people) if key(q)==key(p)]
                if len(matches)>1: raise ValueError('Multiple matching profiles; resolve manually')
                if matches:
                    i=matches[0]; p['name']=people[i]['name']; p={**people[i],**p}
                    if p==people[i]: continue
                    print('UPDATE:',p['name']); people[i]=p
                else: print('ADD:',p['name']); people.append(p)
                changes+=1
            except ValueError as e: print(f'Row {n}: {e}'); errors+=1
    print(f'{changes} changes; {len(people)} profiles; {errors} errors.')
    if errors: raise SystemExit('No file written: correct errors first.')
    if a.apply and changes:
        backup=a.people.with_name('people.backup-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.js'); shutil.copy2(a.people,backup)
        tmp=a.people.with_suffix('.tmp'); tmp.write_text('const researchers = '+json.dumps(people,ensure_ascii=False,indent=4)+';\n',encoding='utf-8'); tmp.replace(a.people); print('Saved; backup:',backup)
    else: print('No file written. Use --apply to save reviewed changes.')
if __name__=='__main__': main()
