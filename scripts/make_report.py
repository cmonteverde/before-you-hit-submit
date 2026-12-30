#!/usr/bin/env python3
"""Turn checklist results into the standard PDF report. Needs reportlab (pip install reportlab).
Usage: python3 make_report.py results.json report.pdf

The layout, check names, points, totals and labels are fixed here so every report looks the same.
You supply only the findings. results.json:
{
 "title": "Paper title", "journal": "Journal name", "stage": "First submission",
 "submitted": false,
 "study_type": "Mixed methods (qualitative, quantitative)",
 "addons": ["mixed", "qualitative", "quantitative"],
 "sections_checked": [1, 2, 3, 4, 5, 6, 7, 8, 9],
 "version": "Which file was checked, and its date", "date": "December 30, 2026",
 "previous": {"score": 218, "why": "Why the score moved"},
 "summary": "Two or three sentences on where the paper stands",
 "working": ["Three to five things that already work"],
 "actions": {"first": [{"checks": "46", "text": "Add the approval date."}], "next": [], "optional": []},
 "mismatches": [{"topic": "Session count", "found": "What differs, and where", "fix": "What to do"}],
 "journal_rules": "Which journal rules were used, and which checks used the general version",
 "sources": ["Journal guidelines: https://..."],
 "checks": {"1": {"result": 3, "evidence": "Quote or spot", "fix": "...", "example": "..."},
            "9": {"result": "yes", "evidence": "..."}, "A5": {"result": "no", "evidence": "...", "fix": "..."}}
}
Results: 0 to 4 or "na" for scored checks. "yes", "no", "na" or "check" for the rest.
Every check in the sections and add-ons you list needs a result and evidence. Ratings of 0 to 2, "no" and "check" also need a fix
(for "check", say what to look at). Leave out "previous" on a first run. Add-ons: quantitative, qualitative, health, modeling, reviews, mixed."""
import json, os, sys
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import CondPageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

DISCLAIMER = ("This checklist is a guide, not a complete review. It won't cover everything, and some checks may not fit your field, "
              "study type or journal. Please don't rely on the score alone. It can't predict a journal's decision, and AI can miss things "
              "or get them wrong. Use it as a starting point, then go by your journal's guidelines, your co-authors and your own judgment.")
REMINDER = ("These example rewrites show the shape of a fix. They aren't meant to be pasted in. Rewrite each one in your own voice and check "
            "every fact against your own work. If you use AI on your manuscript, read your journal's policy on generative AI and disclose your "
            "use the way it asks. AI tools can't be listed as authors.")
BANDS = [(85, 'Nearly there'), (70, 'A few things to strengthen'), (50, 'Needs focused work'), (0, 'Start with the abstract')]
# (section, [(id, name, points or None)])
SECTIONS = [
    ('Title, abstract and keywords', [('1', 'Title states the finding or scope', 5), ('2', 'Opening sentence', 4), ('3', 'Gap has its own sentence', 4),
        ('4', 'Claim by sentence 3', 8), ('5', 'Specific results', 7), ('6', 'Last sentence gives the implication', 3), ('7', 'Abstract length', 2),
        ('8', 'Extra front element', 3), ('9', 'Abstract structure', None), ('10', 'Abstract matches the body', None), ('11', 'Keywords', None)]),
    ('Introduction', [('12', 'Structure and purpose', 5), ('13', 'Earlier studies named with estimates', 2), ('14', 'Preview of findings', 2)]),
    ('Methods', [('15', 'Repeatable', 4), ('16', 'Design, setting, dates and sample', None), ('17', 'Analysis steps and software', None), ('18', 'Reporting guideline', None)]),
    ('Results', [('19', 'First sentence is the headline', 6), ('20', 'Paragraphs lead with the finding', 8), ('21', 'Uncertainty', 5),
        ('22', 'Units people can picture', 3), ('23', 'Robustness shown', 4)]),
    ('Discussion, limitations and conclusion', [('24', 'Opens with the main finding', 3), ('25', 'Compared with studies by number', 3),
        ('26', 'Limitations: effect and fix', 5), ('27', 'Hedging', 2), ('28', 'Specific future work', 2), ('29', 'Conclusion names who should act', 3)]),
    ('Language and style', [('30', 'Active voice, first person', None), ('31', 'No causal language', None), ('32', 'Tense', None), ('33', '"Significant"', None),
        ('34', 'No vague amounts', None), ('35', 'Abbreviations defined', None)]),
    ('Figures, tables and references', [('36', 'Figure 1, order and captions', 4), ('37', 'Figure resolution', None), ('38', 'Figure file format', None),
        ('39', 'No repeated data', None), ('40', 'Colorblind-safe colors', None), ('41', 'Citations match references', None), ('42', 'DOIs', None),
        ('43', 'Recent references', None), ('44', 'Self-citations', None)]),
    ('Ethics and transparency', [('45', 'Data and code statement', 3), ('46', 'Ethics approval', None), ('47', 'Informed consent', None),
        ('48', 'Conflicts of interest', None), ('49', 'Author roles (CRediT)', None), ('50', 'Generative AI use', None)]),
    ('Formatting and submission', [('51', 'Line numbers', None), ('52', 'Spacing, font and margins', None), ('53', 'Word count', None), ('54', 'File metadata', None),
        ('55', 'Reporting checklist attached', None), ('56', 'ORCIDs', None), ('57', 'Cover letter', None), ('58', 'Suggested reviewers', None),
        ('59', 'Scope inquiry', None), ('60', 'Co-author approval', None), ('61', 'Author guidelines read', None)])]
ADDONS = {
    'quantitative': ('Quantitative', [('A1', 'Tests reported in full'), ('A2', 'Effect sizes'), ('A3', 'Sample size justified'), ('A4', 'Missing data')]),
    'qualitative': ('Qualitative', [('A5', 'Why this approach fits'), ('A6', 'COREQ or SRQR, and positionality'), ('A7', 'Methodology and sampling named'),
        ('A8', 'Saturation or sample decision'), ('A9', 'Theme names and quotes'), ('A10', 'Transferability'), ('A11', 'Credibility and dependability')]),
    'health': ('Health and clinical', [('A12', 'Trial registration'), ('A13', 'CONSORT, STROBE or STARD'), ('A14', 'Primary outcome'), ('A15', 'Harms'), ('A16', 'Patient details')]),
    'modeling': ('Modeling and computational', [('A17', 'Setup documented'), ('A18', 'Validation'), ('A19', 'Sensitivity or uncertainty'), ('A20', 'Code and inputs shared'), ('A21', 'AHP or MCDA weights')]),
    'reviews': ('Reviews', [('A22', 'Protocol registered'), ('A23', 'Search strategy'), ('A24', 'PRISMA diagram and checklist'), ('A25', 'Two reviewers'), ('A26', 'Risk of bias')]),
    'mixed': ('Mixed methods', [('A27', 'Design named'), ('A28', 'Strands integrated'), ('A29', 'Each strand meets its add-on')])}
INK, GREY, LINE = colors.HexColor('#22292f'), colors.HexColor('#55606a'), colors.HexColor('#cfd6da')
TONE = {'good': ('#dcebf5', '#12466b'), 'mid': ('#fbecc9', '#5f4500'), 'low': ('#f7ddcd', '#7a2e08'), 'flat': ('#e9ecee', '#39434b')}
W = 7.0


def fonts():
    for paths in ([f'/usr/share/fonts/truetype/liberation/LiberationSans-{s}.ttf' for s in ('Regular', 'Bold', 'Italic')],
                  [f'/usr/share/fonts/truetype/dejavu/DejaVuSans{s}.ttf' for s in ('', '-Bold', '-Oblique')]):
        if all(os.path.exists(p) for p in paths):
            for n, p in zip(('Body', 'Body-B', 'Body-I'), paths):
                pdfmetrics.registerFont(TTFont(n, p))
            pdfmetrics.registerFontFamily('Body', normal='Body', bold='Body-B', italic='Body-I', boldItalic='Body-B')
            return 'Body', 'Body-B'
    return 'Helvetica', 'Helvetica-Bold'


def gather(d):
    """Attach results to the fixed checks, and stop on anything missing or out of range."""
    given, errs, secs, adds = dict(d['checks']), [], [], []

    def take(i, name, pts):
        c = given.pop(i, None)
        if c is None:
            errs.append(f'{i} ({name}): no result')
            return None
        r = c.get('result')
        r = r.lower() if isinstance(r, str) else r
        if r not in ((0, 1, 2, 3, 4, 'na') if pts else ('yes', 'no', 'na', 'check')) or isinstance(r, bool):
            errs.append(f'{i} ({name}): result {r!r} is not allowed')
        if not c.get('evidence'):
            errs.append(f'{i} ({name}): needs evidence')
        if r in (0, 1, 2, 'no', 'check') and not c.get('fix'):
            errs.append(f'{i} ({name}): needs a fix')
        return dict(id=i, name=name, points=pts, result=r, evidence=c.get('evidence', ''), fix=c.get('fix', ''), example=c.get('example', ''))
    for n in d.get('sections_checked') or range(1, 10):
        name, checks = SECTIONS[n - 1]
        secs.append((n, name, [take(*c) for c in checks]))
    for a in d.get('addons', []):
        name, checks = ADDONS[a]
        adds.append((name, [take(i, n, None) for i, n in checks]))
    errs += [f'{i}: not in the sections or add-ons listed' for i in given]
    if errs:
        sys.exit('Fix these in the results file:\n- ' + '\n- '.join(errs))
    return secs, adds


def points(checks):
    u = [c for c in checks if c['points'] and c['result'] != 'na']
    return sum(c['points'] * c['result'] for c in u), sum(4 * c['points'] for c in u), len(u)


def tally(checks):
    r = [c['result'] for c in checks if not c['points']]
    return {k: r.count(k) for k in ('yes', 'no', 'na', 'check')}


def main(src, dst):
    d = json.load(open(src, encoding='utf-8'))
    secs, adds = gather(d)
    core, extra = [c for s in secs for c in s[2]], [c for a in adds for c in a[1]]
    F, B = fonts()
    st = lambda n, **k: ParagraphStyle(n, **{**dict(fontName=F, fontSize=9.6, leading=13, textColor=INK), **k})
    body, small, cell = st('body', spaceAfter=5), st('small', fontSize=8.4, leading=11, textColor=GREY), st('cell', fontSize=8.8, leading=11.6)
    h1, h2 = st('h1', fontName=B, fontSize=19, leading=23, spaceAfter=3), st('h2', fontName=B, fontSize=13, leading=17, spaceBefore=13, spaceAfter=5)
    h3, item = st('h3', fontName=B, fontSize=10.4, leading=14, spaceBefore=11, spaceAfter=4), st('item', leftIndent=11, bulletIndent=1, spaceAfter=2.5)
    big, th = st('big', fontName=B, fontSize=16, leading=20), st('th', fontName=B, fontSize=8.4, leading=11)
    H = lambda t, s=body: Paragraph(t, s)
    P = lambda t, s=body, **k: Paragraph(escape(str(t)), s, **k)

    def grid(rows, widths, head=True, top=False, mid=False, tight=False):
        q = Table(rows, colWidths=[w * inch for w in widths], repeatRows=1 if head else 0, splitInRow=0)
        style = [('VALIGN', (0, 0), (-1, -1), 'MIDDLE' if mid else 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0), ('RIGHTPADDING', (0, 0), (-1, -1), 7),
                 ('LINEBELOW', (0, 0), (-1, -1), .5, LINE), ('TOPPADDING', (0, 0), (-1, -1), 2 if tight else 4), ('BOTTOMPADDING', (0, 0), (-1, -1), 3 if tight else 5)]
        style += [('LINEBELOW', (0, 0), (-1, 0), 1, INK)] if head else []
        style += [('LINEABOVE', (0, 0), (-1, 0), 1.2, INK)] if top else []
        q.setStyle(TableStyle(style))
        return q
    headrow = lambda *names: [P(n, th) for n in names]

    def pill(c):
        r = c['result']
        txt = f'{r} of 4' if c['points'] and r != 'na' else {'yes': 'Yes', 'no': 'No', 'na': 'N/A', 'check': 'Check'}[r]
        tone = {'yes': 'good', 4: 'good', 3: 'good', 2: 'mid', 1: 'low', 0: 'low', 'no': 'low'}.get(r, 'flat')
        bg, fg = TONE[tone]
        q = Table([[P(txt, st('p' + tone, fontName=B, fontSize=8, leading=10, alignment=TA_CENTER, textColor=colors.HexColor(fg)))]], colWidths=[.55 * inch])
        q.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, -1), colors.HexColor(bg)), ('TOPPADDING', (0, 0), (-1, -1), 1.5), ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5),
                               ('LEFTPADDING', (0, 0), (-1, -1), 1), ('RIGHTPADDING', (0, 0), (-1, -1), 1)]))
        q.hAlign = 'LEFT'
        return q

    got, top, used = points(core)
    if not top:
        sys.exit('No scored checks to add up.')
    pct = 100 * got / top
    score, shown = round(4 * pct), round(pct)
    band = next(n for lim, n in BANDS if pct >= lim)
    ct, at = tally(core), tally(extra)

    # 1. Summary
    s = [P('Before you hit submit', h1), P('Manuscript check report', st('kind', fontSize=10.8, leading=14, textColor=GREY, spaceAfter=7))]
    info = [('Paper', d.get('title')), ('Journal', d.get('journal')), ('Stage', d.get('stage')), ('Study type', d.get('study_type')), ('Version checked', d.get('version')), ('Report date', d.get('date'))]
    q = Table([[P(k, st('k', fontName=B, fontSize=8.8, leading=11.6)), P(v or 'Not given', cell)] for k, v in info], colWidths=[1.25 * inch, 5.75 * inch])
    q.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0), ('TOPPADDING', (0, 0), (-1, -1), 1), ('BOTTOMPADDING', (0, 0), (-1, -1), 1.5)]))
    s += [q, P('1. Summary', h2)]
    line = f'<b>{shown}%. {band}.</b>'
    if used < 25:
        line += f' {used} of the 25 scored checks applied ({got} of {top} points), so the total is rescaled to 400.'
    prev = d.get('previous')
    if prev:
        line += f" <b>Last check: {prev['score']} of 400.</b> {escape(prev.get('why', ''))}"

    def counted(t, label):
        more = ', '.join(x for x in (t['na'] and f"{t['na']} not applicable", t['check'] and f"{t['check']} to check yourself") if x)
        return [P(f"{t['yes']} of {t['yes'] + t['no']}", big), H(f'<b>{label} met, of the ones we could check.</b>' + (f' Plus {more}.' if more else ''))]
    rows = [[P(f'{score} of 400', big), H(line)]]
    if sum(ct.values()):
        rows.append(counted(ct, 'Core must-pass checks'))
    if extra:
        rows.append(counted(at, 'Add-on checks'))
    s.append(grid(rows, (1.5, 5.5), head=False, top=True, mid=True))
    box = Table([[H('<b>Please read this first.</b> ' + escape(DISCLAIMER))]], colWidths=[W * inch])
    box.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#eef1f3')), ('LEFTPADDING', (0, 0), (-1, -1), 9), ('RIGHTPADDING', (0, 0), (-1, -1), 9),
                             ('TOPPADDING', (0, 0), (-1, -1), 6), ('BOTTOMPADDING', (0, 0), (-1, -1), 3)]))
    s += [Spacer(1, 8), box, Spacer(1, 7), P(d.get('summary', '')), P("What's working", h3)]
    s += [P(x, item, bulletText='•') for x in d.get('working') or ['Not noted.']]

    # 2. Score by section
    rows = [headrow('Section', 'Points', 'Percent', 'Must-pass met', 'Still to check')]
    for n, name, checks in secs:
        g, m, _ = points(checks)
        t = tally(checks)
        rows.append([P(name, cell), P(f'{g} of {m}' if m else 'None scored', cell), P(f'{100 * g / m:.0f}%' if m else '', cell),
                     P(f"{t['yes']} of {t['yes'] + t['no']}" if sum(t.values()) else 'None', cell), P(t['check'] or '', cell)])
    for name, checks in adds:
        t = tally(checks)
        rows.append([P(f'Add-on: {name}', cell), P('None scored', cell), P('', cell), P(f"{t['yes']} of {t['yes'] + t['no']}", cell), P(t['check'] or '', cell)])
    s += [CondPageBreak((.8 + .235 * len(rows)) * inch), P('2. Score by section', h2), grid(rows, (2.9, 1.15, .8, 1.15, 1.0), tight=True)]

    # 3. What to do
    labels = (('first', 'May be worth a note to the journal'), ('next', 'Save for the next round or proofs'), ('optional', 'Optional')) if d.get('submitted') else \
             (('first', 'Fix before submitting'), ('next', 'Worth improving'), ('optional', 'Optional'))
    s += [CondPageBreak(2 * inch), P('3. What to do', h2)]
    for key, label in labels:
        acts = (d.get('actions') or {}).get(key) or []
        s += [CondPageBreak(1 * inch), P(label, h3)]
        s.append(grid([headrow('Check', 'Action')] + [[P(x['checks'], cell), P(x['text'], cell)] for x in acts], (.9, 6.1), tight=True) if acts else P('None.', small))

    # 4. Mismatches
    s += [CondPageBreak(1.8 * inch), P("4. Things that don't match", h2), P("These aren't part of the 90 checks and don't change the score.", small), Spacer(1, 3)]
    mm = d.get('mismatches') or []
    s.append(grid([headrow('Topic', 'What we found', 'What to do')] + [[P(x['topic'], st('b', fontName=B, fontSize=8.8, leading=11.6)), P(x['found'], cell), P(x['fix'], cell)] for x in mm],
                  (1.3, 3.2, 2.5)) if mm else P('None found.', small))

    # 5. Check yourself
    chk = [c for c in core + extra if c['result'] == 'check']
    s += [CondPageBreak(1.6 * inch), P('5. Check yourself', h2), P("We couldn't confirm these from the draft.", small), Spacer(1, 3)]
    s.append(grid([headrow('Check', 'Item', 'What to look at')] + [[P(c['id'], cell), P(c['name'], cell), P(c['fix'], cell)] for c in chk], (.6, 2.2, 4.2), tight=True) if chk else P('None.', small))

    # 6. Every check
    def table(checks):
        rows = [headrow('#', 'Check', 'Result', 'What we saw', 'Fix')]
        for c in checks:
            nm = f"<b>{escape(c['name'])}</b>" + (f"<br/><font size='7.8' color='#55606a'>{c['points']} points</font>" if c['points'] else '')
            fix = [P(c['fix'], cell) if c['fix'] else P('Not applicable' if c['result'] == 'na' else 'None needed', small)]
            if c['example']:
                fix.append(H(f"<b>Example only:</b> <i>{escape(c['example'])}</i>", cell))
            rows.append([P(c['id'], small), H(nm, cell), pill(c), P(c['evidence'], cell), fix])
        return grid(rows, (.38, 1.42, .7, 2.05, 2.45))
    s += [CondPageBreak(3 * inch), P('6. Every check', h2), P('Scored checks run from 0 (missing) to 4 (fully met). The rest are yes or no. Brackets mark facts to fill in.', small)]
    for n, name, checks in secs:
        s += [CondPageBreak(1.7 * inch), P(name, h3), table(checks)]
    for name, checks in adds:
        s += [CondPageBreak(1.7 * inch), P(f'Add-on: {name}', h3), table(checks)]

    # 7. About
    s += [CondPageBreak(2.4 * inch), P('7. About this report', h2), H('<b>Reminder.</b> ' + escape(REMINDER)),
          H('<b>Journal rules.</b> ' + escape(d.get('journal_rules') or 'We used the general version of every check.'))]
    s += [H('<b>Source.</b> ' + escape(x)) for x in d.get('sources') or []]
    s.append(P('Checklist: "Before you hit submit" by Corrie Monteverde, PhD (@corriephd), corriemonteverde.com/shop. Skill shared under CC BY-NC-ND 4.0 at github.com/cmonteverde/before-you-hit-submit. This report was prepared with AI.', small))

    def foot(c, doc):
        c.setFont(F, 7.6)
        c.setFillColor(GREY)
        c.drawString(.75 * inch, .48 * inch, 'Before you hit submit | A guide, not a complete review')
        c.drawRightString(7.75 * inch, .48 * inch, f'Page {doc.page}')
    SimpleDocTemplate(dst, pagesize=letter, leftMargin=.75 * inch - 6, rightMargin=.75 * inch - 6, topMargin=.7 * inch, bottomMargin=.8 * inch,
                      title=f"Before you hit submit: {d.get('title', 'manuscript')}", author='').build(s, onFirstPage=foot, onLaterPages=foot)
    print(f'{dst}: {score} of 400 ({shown}%), {band}. Core {ct}. Add-on {at}.')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
