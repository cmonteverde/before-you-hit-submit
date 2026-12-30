#!/usr/bin/env python3
"""Counts and quick finds for a manuscript (.docx, .txt or .md). Standard library only.
Usage: python3 precheck.py draft.docx
Results are leads. Confirm each one in the draft before reporting it."""
import re, struct, sys, zipfile
import xml.etree.ElementTree as ET
from datetime import date

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
A = '{http://schemas.openxmlformats.org/drawingml/2006/main}'
WP = '{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}'
R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
SKIP = set('January February March April May June July August September October November December Between Since In During From Until After Before By The Spring Summer Fall Winter'.split())
REF_HEAD = r'(references|reference list|bibliography|works cited|literature cited)'


def out(name, value):
    print(f'- {name}: {value}')


def image_width(data):
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return struct.unpack('>I', data[16:20])[0]
    if data[:2] == b'\xff\xd8':
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            m = data[i + 1]
            if 0xC0 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC):
                return struct.unpack('>H', data[i + 7:i + 9])[0]
            if m == 0xFF or 0xD0 <= m <= 0xD9 or m == 1:
                i += 1 if m == 0xFF else 2
                continue
            i += 2 + struct.unpack('>H', data[i + 2:i + 4])[0]
    return None


def read_docx(path):
    z = zipfile.ZipFile(path)
    names = z.namelist()
    root = ET.fromstring(z.read('word/document.xml'))
    paras = []
    for p in root.iter(W + 'p'):
        # Accepted view: deleted text is stored as delText, so reading only w:t skips it.
        paras.append(''.join('\t' if e.tag == W + 'tab' else ' ' if e.tag == W + 'br' else (e.text or '')
                             for e in p.iter() if e.tag in (W + 't', W + 'tab', W + 'br')))
    print('FILE')
    out('Continuous line numbers', 'on' if root.find('.//' + W + 'lnNumType') is not None else 'off')
    count = lambda t: len(list(root.iter(W + t)))
    out('Tracked insertions / deletions', f"{count('ins')} / {count('del')}")
    out('Comments file', 'yes' if any(n.startswith('word/comments') for n in names) else 'no')
    mar = [m.attrib for m in root.iter(W + 'pgMar')]
    if mar:
        out('Margins in inches (top, right, bottom, left)', ', '.join(
            f"{int(float(mar[0].get(W + k, 0))) / 1440:.2f}" for k in ('top', 'right', 'bottom', 'left')))
    if 'docProps/core.xml' in names:
        core = ET.fromstring(z.read('docProps/core.xml'))
        for e in core:
            tag = e.tag.split('}')[1]
            if tag in ('creator', 'lastModifiedBy', 'title') and (e.text or '').strip():
                out(f'File property {tag}', e.text.strip())
    rels = {}
    if 'word/_rels/document.xml.rels' in names:
        for r in ET.fromstring(z.read('word/_rels/document.xml.rels')):
            rels[r.get('Id')] = r.get('Target', '')
    local = [t for t in rels.values() if t.lower().startswith('file:')]
    if local:
        out('Links to someone\'s own computer', len(local))
    k = 0
    for d in list(root.iter(WP + 'inline')) + list(root.iter(WP + 'anchor')):
        ext, blip = d.find(WP + 'extent'), d.find('.//' + A + 'blip')
        if ext is None or blip is None:
            continue
        k += 1
        target = 'word/' + rels.get(blip.get(R + 'embed'), '').lstrip('/')
        px = image_width(z.read(target)) if target in names else None
        inch = int(ext.get('cx')) / 914400
        out(f'Image {k}', f'about {px / inch:.0f} DPI at {inch:.1f} in wide (uncropped)' if px and inch else 'resolution unknown')
    return paras


def main():
    path = sys.argv[1]
    if path.lower().endswith('.docx'):
        paras = read_docx(path)
    elif path.lower().endswith(('.txt', '.md')):
        paras = open(path, encoding='utf-8', errors='replace').read().split('\n')
    else:
        sys.exit('Use a .docx, .txt or .md file. Convert a PDF to text first.')
    paras = [p.strip() for p in paras if p.strip()]
    clean = [re.sub(r'^[#*\d.\s]+|[*:\s]+$', '', p).lower() for p in paras]

    def find(pattern, start=0):
        return next((i for i in range(start, len(clean)) if re.fullmatch(pattern, clean[i])), None)

    ab, intro, ref = find('abstract|summary'), find('introduction|background'), find(REF_HEAD)
    print('\nLENGTH')
    if ab is not None and intro is not None and intro > ab:
        a = ' '.join(paras[ab + 1:intro])
        out('Abstract', f"{len(a.split())} words, about {len(re.findall(r'[.!?](?=\s|$)', a))} sentences")
    else:
        out('Abstract', 'heading not found')
    body = paras[(intro if intro is not None else 0):(ref if ref is not None else len(paras))]
    text = '\n'.join(body)
    out('Introduction to the reference list, statements included', f'{len(text.split())} words')

    print('\nREFERENCES')
    if ref is None:
        out('Reference list', 'heading not found')
    else:
        stop = find(r'(figures?|tables?|figure (legends|captions)|appendix.*|appendices|supplementary.*)', ref + 1) or len(paras)
        refs = [r for r in paras[ref + 1:stop] if len(r) > 25]
        out('Entries', len(refs))
        out('Without a DOI', sum('doi' not in r.lower() for r in refs))
        for r in [r for r in refs if 'doi' not in r.lower()][:40]:
            print('    ', r[:90])
        year = lambda r: None if re.search(r'\(n\.d\.\)', r) else next(iter(re.findall(r'\((\d{4})[a-z]?[,)]', r)), None) or next(iter(re.findall(r'\b(19\d\d|20\d\d)\b', r)), None)
        yrs = [int(y) for y in map(year, refs) if y]
        if yrs:
            now = date.today().year
            n = sum(y > now - 5 for y in yrs)
            out('From the last five years', f'{n} of {len(refs)} ({100 * n // len(refs)}%)')
        cites = set()
        name = r"[A-ZÀ-Þ][\w’'\-À-ÿ]+"
        for m in re.finditer(rf"({name})(?:,? (?:&|and) {name}(?: {name})?| et al\.?)?,? \(?((?:19|20)\d\d|n\.d\.)", text):
            if m.group(1) not in SKIP:
                cites.add((m.group(1), m.group(2)))
        if len(cites) > 5:
            low = [r.lower() for r in refs]
            miss = sorted(f'{n} {y}' for n, y in cites if not any(n.lower() in r and y in r for r in low))
            out('In-text citations with no matching entry (may include false hits)', ', '.join(miss) or 'none found')
            unc = [r[:70] for r in refs if (year(r) or 'n.d.') and not re.search(re.escape(re.split(r'[,.(]', r)[0].split()[-1] if re.split(r'[,.(]', r)[0].split() else '~'), text)]
            out('Entries that may not be cited', '; '.join(unc) or 'none found')
        else:
            out('Citation style', 'looks numbered, so match the numbers by hand')

    print('\nWORDING TO LOOK AT')
    def spots(label, pattern, flags=re.I, n=8):
        hits = [text[max(0, m.start() - 30):m.end() + 30].replace('\n', ' ') for m in re.finditer(pattern, text, flags)]
        out(label, len(hits))
        for h in hits[:n]:
            print('     ...' + h + '...')
    spots('Vague amounts', r'\b(several|many|numerous|various|a number of|nearly all|a few) \w+')
    spots('"Significant"', r'\bsignifican\w+')
    spots('Causal wording', r'\b(caus(?:ed|es|ing)|led to|leads to|resulted in|results in|due to|prompted)\b')
    spots('Placeholders', r'\[(?:[^\]\n]*\b(?:insert|add|tbd|todo|xx+|citation|value|number)\b[^\]\n]*)\]|\bTODO\b|\bTBD\b|\bXX+\b|lorem ipsum')
    spots('Doubled words', r'\b([a-z]{2,}) \1\b')
    spots('Punctuation slips', r'(?<!\.)\.\.(?!\.)|[a-z]\)\.[A-Z]|[a-z],[a-z]|\s,|\.[A-Z][a-z]+ ', 0)
    ab_seen = {}
    for m in re.finditer(r'\b[A-Z]{2,}s?\b', text):
        ab_seen.setdefault(m.group().rstrip('s'), m.start())
    heads = {w for p in body if p.isupper() for w in re.findall(r'[A-Z]{2,}', p)}
    undef = [a for a in ab_seen if a not in heads and not re.search(rf'\({a}s?\b', text)]
    out('Abbreviations never defined in parentheses', ', '.join(sorted(undef)) or 'none found')
    hedge = len(re.findall(r'\b(may|might|could|suggest\w*|appear\w*|likely|possibl\w+|perhaps)\b', text, re.I))
    out('Hedges per 1,000 words', f'{1000 * hedge / max(1, len(text.split())):.1f}')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main()
