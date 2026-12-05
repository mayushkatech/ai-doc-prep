"""Independent mailroom messages stored as native Outlook compounds."""

from dataclasses import replace

from fieldwork_track import fact
from office_track_msg import message


def build(key):
    from next_wave import specimen

    number = int(key[-3:])
    subject, body = 'Independent handoff 036', 'Release approved for the South dock'
    expected, attachments, embedded = [], [], []
    properties, extras, absent = {}, {}, []
    diagnostic = None
    if number == 397:
        properties = {0x0c1a001f:'Central depot clerk',0x0c1f001f:'/O=Depot/OU=Main/CN=Recipients/CN=Central',
                      0x5d01001f:'depot@example.invalid'}
        extras['recipients'] = [('Roger Wilkes','roger@example.invalid'),('Monday shift','monday@example.invalid')]
        expected.append(fact('From: Central depot clerk',label='From'))
        to = 'Roger Wilkes <roger@example.invalid>; Monday shift <monday@example.invalid>'
        expected.append(fact('Recipients: '+to,headers={'To':to}))
        absent.append('/O=Depot')
    elif number == 398:
        properties = {0x0037001e:'Retired handoff 033',0x1000001e:'Draft release notes'}
        attachments.append(('approval.txt',b'Authorized case 047'))
        absent += ['Retired handoff 033','Draft release notes']
    elif number == 399:
        attachments.append(('invoice.txt',b'Receipt reference 017'))
        embedded.append(('payer.msg','Payer handoff 018','Receipt reference 017'))
    elif number == 400:
        extras['headers'] = 'From: Earlier contact <draft@example.invalid>\r\nSubject: Superseded draft note\r\n'
        absent += ['Superseded draft note','draft@example.invalid']
    elif number == 401:
        attachments.append(('earlier.txt',b'Approval from operations'))
        attachments.append(('placeholder',b'Lodged courier note',{0x3707001f:None,0x3704001f:None,0x3001001f:'Résumé du dépôt'}))
    elif number == 402:
        body += '\r\n\r\nCountersigned at noon'
        extras['html'] = '<p>Release approved for the South dock</p>\n<p>Countersigned at noon</p>'
        attachments.append(('approved.txt',b'Stamped copy remains attached'))
    elif number == 403:
        label = '2026-06-14T17:30'
        attachments.append(('saved.txt',label.encode()))
        embedded.append(('handoff.msg','Inner handoff 083','Full delegation in separate record',label))
    else:
        body = 'First approved action\r\n\r\n[Inspection object]\r\n\r\nSecond approved action'
        attachments.extend([('broken.msg',b'',{0x37050003:5,0x37010102:None}),
                            ('included.txt',b'Printed inspection certification',{0x370b0003:24})])
        diagnostic = 'broken.msg'
    header = fact(subject,headers={'Subject':subject})
    facts = [header,*expected,*[fact(part) for part in body.split('\r\n\r\n')]]
    for filename,value,*_ in attachments:
        if filename == 'placeholder':
            filename = 'Résumé du dépôt'
        if value:
            facts.append(fact(value.decode(),source_path=[filename]))
    for name,caption,value,*detail in embedded:
        facts.extend([fact(caption,source_path=[name],headers={'Subject':caption}),
                      *([fact('From: '+detail[0],source_path=[name],label='From')] if detail else []),
                      fact(value,source_path=[name])])
    encoded = message(subject,body,attachments=attachments,embedded=embedded,extra=properties,verify=True,**extras)
    case = specimen(key,encoded,'Held-out storehouse mail','Separately authored MAPI compound message',facts=facts,absent=absent)
    return replace(case,status='partial',warning=diagnostic) if diagnostic else case


RECIPES = {f'MSG-{number}':build for number in range(397,405)}
