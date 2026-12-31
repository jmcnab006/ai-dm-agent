"""Reproducible SRD 5.2.1 item catalog importer.

Reads a locally supplied CC BY 4.0 PDF. Preserves curated executable mechanics;
imports unmodeled effects as reference text, never executable Python rules.
"""
from __future__ import annotations

import argparse
import hashlib
import copy
import json
import re
from collections import defaultdict
from pathlib import Path

ATTRIBUTION = ('This work includes material from the System Reference Document 5.2.1 '
               '(“SRD 5.2.1”) by Wizards of the Coast LLC, available at '
               'https://www.dndbeyond.com/srd. The SRD 5.2.1 is licensed under '
               'the Creative Commons Attribution 4.0 International License, '
               'available at https://creativecommons.org/licenses/by/4.0/legalcode.')
URL = 'https://media.dndbeyond.com/compendium-images/srd/5.2/SRD_CC_v5.2.1.pdf'
CATEGORY = {'Wondrous Item':'wondrous', 'Weapon':'weapon', 'Armor':'armor',
            'Potion':'potion', 'Ring':'ring', 'Rod':'rod', 'Scroll':'scroll',
            'Staff':'staff', 'Wand':'wand', 'Ammunition':'ammunition'}
PRICE = re.compile(r'(?<!\w)(\d[\d,]*(?:\.\d+)?)\s*(GP|SP|CP|EP|PP)\b',re.I)
WEIGHT = re.compile(r'(\d+(?:\.\d+)?|½|1½)\s*lb\.',re.I)
RARITIES = ('Artifact','Legendary','Very Rare','Rare','Uncommon','Common')

def slug(name):
    name=name.casefold().replace('’',"'").replace('½','half')
    return re.sub(r'_+', '_', re.sub(r'[^a-z0-9]+','_',name)).strip('_')

def line_records(page):
    """Read columns independently to avoid mixing side-by-side descriptions."""
    columns = [[], []]
    for block in page.get_text('dict')['blocks']:
        for line in block.get('lines', []):
            spans=[s for s in line['spans'] if s['text'].strip()]
            if not spans: continue
            x0=min(s['bbox'][0] for s in spans); y0=min(s['bbox'][1] for s in spans)
            if y0 >= 725 or y0 < 25: continue
            if x0 < 48: continue
            text=''.join(s['text'] for s in spans).strip()
            if not text or text.startswith('System Reference Document'): continue
            size=max(s['size'] for s in spans)
            font=spans[0]['font']
            columns[0 if x0<300 else 1].append((y0,text,size,font))
    for col in columns:
        col.sort(key=lambda row:row[0])
    return columns

def join_text(lines):
    parts=[]
    for line in lines:
        t=line.strip()
        if not t:continue
        if parts and parts[-1].endswith('-') and len(t)>0 and t[0].islower():
            parts[-1]=parts[-1][:-1]+t
        else:parts.append(t)
    return ' '.join(parts)

def magic_entries(doc):
    """Find 12pt item headings and preserve all descriptive paragraphs verbatim.

    Entries may continue across columns/pages. Source page locators retain the
    first printed page of the entry. Headings split across lines are recombined.
    """
    result=[]; current=None; lines=[]; metadata=''
    def finish():
        if current is not None:
            result.append((current[0],current[1],metadata,join_text(lines)))
    for pageno in range(208,253):
        for col in line_records(doc[pageno]):
            for y,t,size,font in col:
                heading=abs(size-12)<.15 and 'GillSans-SemiBold' in font
                # Some item names wrap onto an adjacent 12pt heading line.
                if heading and current is not None and not metadata and not lines:
                    current=(current[0]+' '+t,current[1]);continue
                if heading:
                    finish(); current=(t,pageno+1);lines=[];metadata=''
                elif current is not None:
                    if not metadata:
                        metadata=t
                    elif (not lines and (metadata.count('(')>metadata.count(')')
                        or (not any(re.search(r'\b'+r+r'\b', metadata, re.I) for r in RARITIES)
                          and re.match(r'^(?:Common|Uncommon|Rare|Very Rare|Legendary|Artifact)(?:\b|$)',t)))):
                        metadata += ' ' + t
                    else:lines.append(t)
    finish()
    return result

def identify_magic(name, metadata, body, page):
    kind=metadata.split('(',1)[0].split(',',1)[0].strip()
    category=next((v for k,v in CATEGORY.items() if kind.casefold().startswith(k.casefold())), 'magic_item')
    rarity_matches=set()
    stripped_rarity=re.sub(r'\bVery Rare\b', '', metadata, flags=re.I)
    if stripped_rarity != metadata: rarity_matches.add('very_rare')
    rarity_matches.update(r.lower() for r in RARITIES if r != 'Very Rare' and re.search(r'\b'+re.escape(r)+r'\b', stripped_rarity,re.I))
    rarity='varies' if len(rarity_matches)>1 or 'Rarity Varies' in metadata else (next(iter(rarity_matches)) if rarity_matches else None)
    # Source text remains the authority; parsing metadata is advisory.
    item={
        'id':slug(name),'name':name,'category':category,'ruleset':'srd_5_2_1',
        'schema_version':1,'magic':True,'item_type':metadata,
        'source':{'document':'SRD 5.2.1','page':page,'url':URL,'license':'CC-BY-4.0'},
        'description':body,'mechanical_review':'manual',
        'notes':'Reference-only magic item; resolve complex effects through rules adjudication.'
    }
    if rarity:item['rarity']=rarity
    if re.search(r'Requires Attunement',metadata,re.I):item['attunement']=metadata
    if category in ('armor','weapon'):
        item['equip_slot']='armor' if category=='armor' else 'weapon'
    if category=='potion':item['consumable']=True
    return item

def parse_cost(text):
    match=PRICE.search(text)
    if match:
        return round(float(match.group(1).replace(',',''))*{'gp':1,'sp':.1,'cp':.01,'ep':.5,'pp':10}[match.group(2).lower()],4)
    return None

def parse_weight(text):
    match=re.search(r'^(\d+(?:\.\d+)?|1/2|1/4|½|1½|58½)\s*lb\.',text.strip(),re.I)
    if not match:return None
    return {'½':.5,'1½':1.5,'58½':58.5,'1/2':.5,'1/4':.25}.get(match.group(1),float(match.group(1)) if match.group(1).replace('.','').isdigit() else None)

def base_entry(name, page, category='adventuring_gear'):
    return {'id':slug(name),'name':name,'category':category,'ruleset':'srd_5_2_1',
            'schema_version':1,'source':{'document':'SRD 5.2.1','page':page,'url':URL,'license':'CC-BY-4.0'},
            'mechanical_review':'manual'}

def gear_table(doc):
    """Canonical SRD equipment table on printed p95 (two sequential columns)."""
    lines=[v.strip() for v in doc[94].get_text().splitlines()]
    start=lines.index('Adventuring Gear')+1
    rows=[];i=start
    while i<len(lines):
        if lines[i] in ('Item','Weight','Cost',''):i+=1;continue
        name=lines[i]
        if name.startswith('System Reference'):break
        if i+2>=len(lines):break
        weight=lines[i+1];price=lines[i+2]
        if not (weight in ('—','Varies') or re.match(r'^\d+(?:/\d+|½)?\s*lb\.',weight)) or not (price=='Varies' or PRICE.fullmatch(price)):
            i+=1;continue
        entry=base_entry(name,95)
        cost=parse_cost(price);w=parse_weight(weight)
        if cost is not None:entry['value_gp']=cost
        if w is not None:entry['weight_lb']=w
        rows.append(entry);i+=3
    return rows

def weapon_table(doc):
    """SRD p91 weapon row structure, preserving weapons without a dice roll."""
    lines=[v.strip() for v in doc[90].get_text().splitlines()]
    start=lines.index('Simple Melee Weapons')+1
    group='simple';attack='melee';i=start;out=[]
    sections={'Simple Melee Weapons':('simple','melee'),'Simple Ranged Weapons':('simple','ranged'),
              'Martial Melee Weapons':('martial','melee'),'Martial Ranged Weapons':('martial','ranged')}
    while i<len(lines):
        if lines[i] in sections:
            group,attack=sections[lines[i]];i+=1;continue
        name=lines[i]
        if i+1>=len(lines):break
        match=re.match(r'^(\d+d\d+|1)\s+(Piercing|Bludgeoning|Slashing)$',lines[i+1],re.I)
        if not match:i+=1;continue
        damage=match.group(1);dmgtype=match.group(2).lower();j=i+2;props=[]
        while j<len(lines) and not (lines[j] in ('Slow','Nick','Push','Sap','Topple','Vex','Graze','Cleave')):
            props.append(lines[j]);j+=1
        if j+2>=len(lines):break
        mastery=lines[j].lower();weight=lines[j+1];price=lines[j+2]
        if not re.match(r'^\d+(?:/\d+)?\s*lb\.|^—$',weight) or not PRICE.fullmatch(price):i+=1;continue
        it=base_entry(name,91,'weapon')
        it.update({'weapon_group':group,'attack_kind':attack,'mastery':mastery,'equip_slot':'weapon',
                   'damage':{'dice':damage if 'd' in damage else '1d1','damage_type':dmgtype},
                   'value_gp':parse_cost(price),'properties':[]})
        if damage=='1':
            # Existing runtime requires dice; fixed damage is represented only
            # as reference text, not falsely as a 1d1 executable roll.
            it.pop('damage');it['fixed_damage']=1;it['notes']='Fixed 1 piercing damage; manual resolution.'
        w=parse_weight(weight)
        if w is not None:it['weight_lb']=w
        raw=' '.join(props)
        it['description']=f'SRD weapon properties: {raw}. Damage: {damage} {dmgtype}.'
        it['properties']=[v for v in ('ammunition','finesse','heavy','light','loading','reach','thrown','two-handed','versatile') if re.search(r'\b'+v+r'\b',raw,re.I)]
        range_match=re.search(r'Range\s+(\d+)/(\d+)',raw,re.I)
        if range_match:it['range_ft']={'normal':int(range_match.group(1)),'long':int(range_match.group(2))}
        vers=re.search(r'Versatile\s*\((\d+d\d+)\)',raw,re.I)
        if vers:it['versatile_damage_dice']=vers.group(1)
        if 'ammunition' in it['properties']:
            am=re.search(r'Range\s+\d+/\d+;\s*([A-Za-z]+)',raw,re.I)
            it['ammunition']=am.group(1).lower() if am else 'unknown'
        if 'reach' in it['properties']:it['reach_ft']=10
        out.append(it);i=j+3
    return out

def armor_table(doc):
    lines=[v.strip() for v in doc[91].get_text().splitlines()]
    i=lines.index('Light Armor (1 Minute to Don or Doff)')+1;category='light';out=[]
    while i<len(lines):
        if lines[i].startswith('Medium Armor ('):category='medium';i+=1;continue
        if lines[i].startswith('Heavy Armor ('):category='heavy';i+=1;continue
        if lines[i].startswith('Shield (Utilize Action'):category='shield';i+=1;continue
        if i+5>=len(lines):break
        name=lines[i];ac,strength,stealth,weight,price=lines[i+1:i+6]
        if not PRICE.fullmatch(price) or not re.match(r'^(?:\d+|\+2)',ac):i+=1;continue
        it=base_entry(name,92,'armor')
        it['equip_slot']='shield' if category=='shield' else 'armor'
        it['value_gp']=parse_cost(price);it['weight_lb']=parse_weight(weight)
        armor={'category':category}
        if category=='shield':armor['ac_bonus']=2
        else:
            armor['base_ac']=int(re.match(r'\d+',ac).group(0))
            if category=='heavy':armor['dex_cap']=0
            elif category=='medium':armor['dex_cap']=2
            if strength.startswith('Str '):armor['strength']=int(strength[4:])
        if stealth=='Disadvantage':armor['stealth_disadvantage']=True
        it['armor']=armor;it['description']=f'SRD armor AC: {ac}; strength: {strength}; stealth: {stealth}.'
        out.append(it);i+=6
    return out

def tool_entries(doc):
    """Official tool descriptions and tool variants from printed pages 93-94."""
    out=[];seen=set()
    for ix in (92,93):
        for col in line_records(doc[ix]):
            for y,t,size,font in col:
                m=re.fullmatch(r'(.+?)\s*\((\d[\d,]*\s*(?:GP|SP|CP))\)',t)
                if (m and abs(size-12)<.2 and 'GillSans-SemiBold' in font
                    and re.search(r'(?:Supplies|Tools|Kit|Utensils)$',m.group(1))):
                    name=m.group(1)
                    if name in seen:continue
                    seen.add(name)
                    it=base_entry(name,ix+1,'tool');it['value_gp']=parse_cost(m.group(2))
                    out.append(it)
    return out


def mundane_entries(doc):
    """Extract item price/weight from the SRD gear table and textual gear headings."""
    byname={}
    # The two-column table on page 95 is a canonical list of adventuring gear;
    # use its distinct line positions rather than a text-length heuristic.
    for ix in (94,):
        page=doc[ix]
        for column in line_records(page):
            # Table uses GillSans 9.5 with separate name/weight/cost spans.
            for y,text,size,font in column:
                if abs(size-9.5)>.25 or 'GillSans' not in font:continue
                if text in ('Item','Cost','Weight','Adventuring Gear'): continue
                # Row segmentation via tabbed/padded output is unreliable; the
                # descriptive 12pt headings on pages 96-100 are the fallback.
    current=None; data=[]
    def finish():
        if current and current[0] not in byname:
            byname[current[0]]=(current[1],join_text(data),current[2])
    for ix in range(93,100):
        for column in line_records(doc[ix]):
            for y,text,size,font in column:
                if abs(size-12)<.15 and 'GillSans-SemiBold' in font and re.search(r'\((?:[\d,]+\s*(?:GP|SP|CP|EP|PP)|Varies)\)',text,re.I):
                    finish(); m=re.match(r'^(.*?)\s*\((.*?)\)\s*$',text)
                    if m:
                        if ix==93 and m.group(1) not in ('Acid', 'Alchemist’s Fire'): continue
                        current=(m.group(1),m.group(2),ix+1);data=[]
                elif current is not None and size<=10.1 and 'Cambria' in font:data.append(text)
    finish()
    for name,(price,description,page) in byname.items():
        item={'id':slug(name),'name':name,'category':'adventuring_gear',
              'ruleset':'srd_5_2_1','schema_version':1,
              'source':{'document':'SRD 5.2.1','page':page,'url':URL,'license':'CC-BY-4.0'},
              'description':description,'mechanical_review':'manual'}
        m=PRICE.search(price)
        if m:item['value_gp']=round(float(m.group(1).replace(',',''))*{'gp':1,'sp':.1,'cp':.01,'ep':.5,'pp':10}[m.group(2).lower()],4)
        yield item

def merge_existing(new, existing):
    """Keep verified local mechanics while refreshing SRD source text."""
    if not existing:return new
    result=copy.deepcopy(existing)
    for k in ('schema_version','magic','item_type','rarity','attunement','source','description'):
        if k in new:result[k]=new[k]
    if 'mechanical_review' not in result:
        result['mechanical_review']='curated' if result.get('effects') or result.get('damage') or result.get('armor') else 'manual'
    return result

def build(pdf,root,overwrite=True):
    import pymupdf
    pdf=Path(pdf);root=Path(root)
    if not pdf.is_file():raise FileNotFoundError(pdf)
    doc=pymupdf.open(pdf)
    if len(doc)!=364 or 'System Reference Document 5.2.1' not in doc[0].get_text():
        raise ValueError('Expected official 364-page SRD 5.2.1 PDF')
    catalog=root/'rules/srd_5_2_1/items'
    catalog.mkdir(parents=True,exist_ok=True)
    all_items=[];duplicates=[];conflicts=[]
    for name,page,metadata,body in magic_entries(doc):
        if not body.strip() or not metadata: conflicts.append(f'Incomplete magic item: {name} p{page}')
        all_items.append(identify_magic(name,metadata,body,page))
    all_items.extend(mundane_entries(doc))
    all_items.extend(gear_table(doc))
    all_items.extend(weapon_table(doc))
    all_items.extend(armor_table(doc))
    all_items.extend(tool_entries(doc))
    used=set();created=0;updated=0
    for item in all_items:
        k=item['id'];path=catalog/f'{k}.json'
        if k in used:
            # SRD narrative heading and equipment table describe the same item.
            # Combine complementary source fields, never create a second entry.
            old=json.loads(path.read_text(encoding='utf-8')) if path.exists() else None
            if old:
                item=merge_existing(item,old)
                if old.get('magic') and not item.get('magic'):
                    item['source']=old['source']
                # Keep the longer descriptive source passage.
                if len(old.get('description','')) > len(item.get('description','')):
                    item['description']=old['description']
            else:duplicates.append(k);continue
        used.add(k)
        if path.exists():
            existing=json.loads(path.read_text(encoding='utf-8'))
            if existing['name'].casefold().replace('’',"'") != item['name'].casefold().replace('’',"'"):
                conflicts.append(f'ID collision {k}: {existing["name"]} != {item["name"]}');continue
            item=merge_existing(item,existing);updated+=1
        else:created+=1
        if overwrite:path.write_text(json.dumps(item,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    report={'source':URL,'source_sha256':hashlib.sha256(pdf.read_bytes()).hexdigest(),'magic_headings':len(magic_entries(doc)),
            'mundane_description_headings':len(list(mundane_entries(doc))),
            'created':created,'updated':updated,
            'total_catalog':len(list(catalog.glob('*.json'))),
            'duplicates':duplicates,'conflicts':conflicts}
    (root/'reports').mkdir(exist_ok=True)
    (root/'reports/srd_5_2_1_items.json').write_text(json.dumps(report,indent=2)+'\n')
    return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf',type=Path)
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parent)
    args=parser.parse_args()
    report=build(args.pdf,args.root)
    print(json.dumps(report,indent=2))
    if report['conflicts'] or report['duplicates']:raise SystemExit(1)

if __name__=='__main__':main()
