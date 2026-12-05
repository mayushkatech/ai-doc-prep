"""Independent mail, transfer and archive source labels for IDs 397–404."""

from dataclasses import replace
from email import policy
from email.message import EmailMessage
from io import BytesIO
from struct import pack, unpack_from
from zipfile import ZIP_DEFLATED, ZIP_LZMA, ZIP_STORED, ZipFile, ZipInfo
from zlib import crc32

from fieldwork_track import fact


def eml_holdout(key):
    from next_wave import specimen

    number = int(key[-3:])
    message = EmailMessage(policy=policy.SMTP)
    message['From'] = 'stockroom@example.invalid'
    message['To'] = 'returns@example.invalid'
    message['Subject'] = 'Spare parts transfer'
    message.make_mixed(boundary='spare-parts-17')
    facts, excluded, warning = [], [], None

    def content(text, **headers):
        leaf = EmailMessage(policy=policy.SMTP)
        leaf.set_content(text, charset='utf-8')
        for name, value in headers.items():
            leaf[name.replace('_', '-')] = value
        return leaf

    def attachment(parent, filename, text):
        part = content(text)
        part.add_header('Content-Disposition', 'attachment', filename=filename)
        parent.attach(part)

    def related(parent, owner, text, draft):
        branch = EmailMessage(policy=policy.SMTP)
        branch.make_related(boundary=owner)
        branch.set_param('start', '<reissued@parts.invalid>')
        branch.attach(content(draft, Content_ID='<outdated@parts.invalid>'))
        branch.attach(content(text, Content_ID='<reissued@parts.invalid>'))
        parent.attach(branch)
        excluded.append(draft)

    if number == 397:
        related(message, 'warehouse-2', 'Return approved after inspection', 'Old body approval')
        facts.append(fact('Return approved after inspection'))
    elif number == 398:
        attachment(message, 'dock-41.txt', 'Approval number 0141')
        delivery = EmailMessage(policy=policy.SMTP)
        delivery.set_type('message/delivery-status')
        blocks = [EmailMessage(), EmailMessage()]
        blocks[0]['Reporting-MTA'] = 'dns; depot.example.invalid'
        blocks[1]['Final-Recipient'] = 'rfc822; vendor@example.invalid'
        blocks[1]['Action'] = 'delayed'
        delivery.set_payload(blocks)
        message.attach(delivery)
        attachment(message, 'dock-42.txt', 'Approval number 0142')
        facts.extend([fact('Approval number 0141', source_path=['dock-41.txt']),
                      fact('Action: delayed', contains=True, report_block=2),
                      fact('Approval number 0142', source_path=['dock-42.txt'])])
    elif number == 399:
        for spelling, name in [('Caf%C3%A9', 'Café final.txt'), ('Pav%C3%A9', 'Pavé final.txt')]:
            part = content('Seal number 0017')
            part['Content-Disposition'] = (f"attachment; filename*0*=utf-8''{spelling}; "
                                           'filename*1=" final.txt"; filename=lost.txt')
            message.attach(part)
            facts.append(fact('Seal number 0017', source_path=[name]))
    elif number == 400:
        related(message, 'bay-a', 'Vent inspection 031', 'Unapproved vent note')
        related(message, 'bay-b', 'Gauge inspection 032', 'Unapproved gauge note')
        facts.extend([fact('Vent inspection 031'), fact('Gauge inspection 032')])
    elif number == 401:
        value = 'Forwarded record\nFrom depot@example.invalid Sun Mar  8 01:23:45 2026\nFinal confirmation 096'
        message.attach(content(value))
        facts.append(fact(value))
    elif number == 402:
        attachment(message, 'superseded.txt', '')
        part = content('Empty shelf count 018')
        part.set_param('name', 'inventory.txt')
        part['Content-Disposition'] = 'attachment'
        message.attach(part)
        facts.append(fact('Empty shelf count 018', source_path=['inventory.txt']))
        warning = 'superseded.txt'
    elif number == 403:
        attachment(message, 'slip.txt', 'Outer receipt 047')
        forwarded = EmailMessage(policy=policy.SMTP)
        forwarded['Subject'] = 'Forwarded notice'
        forwarded['From'] = 'sender@example.invalid'
        forwarded.make_mixed(boundary='inner-slip')
        attachment(forwarded, 'slip.txt', 'Inner shipment 048')
        carrier = EmailMessage(policy=policy.SMTP)
        carrier.set_type('message/rfc822')
        carrier.set_payload([forwarded])
        carrier.add_header('Content-Disposition', 'attachment', filename='reply.eml')
        message.attach(carrier)
        facts.extend([fact('Outer receipt 047', source_path=['slip.txt']),
                      fact('Inner shipment 048', source_path=['reply.eml', 'slip.txt'])])
    else:
        attachment(message, 'opening.txt', 'Healthy first attachment')
        hidden = content('Unavailable gateway content')
        hidden.replace_header('Content-Transfer-Encoding', 'legacy-internal')
        hidden.add_header('Content-Disposition', 'attachment', filename='private.txt')
        message.attach(hidden)
        attachment(message, 'closing.txt', 'Healthy last attachment')
        facts += [fact('Subject: RE: Numéro17 ; signed', type='message_headers', contains=True),
                  fact('Healthy first attachment', source_path=['opening.txt']),
                  fact('Healthy last attachment', source_path=['closing.txt'])]
        excluded = ['Unavailable gateway content']
        warning = 'private.txt'
    data = message.as_bytes(policy=policy.SMTP.clone(refold_source='none'))
    if number == 399:
        position = 0
        for name, label in [(b'Caf%C3%A9', b'temporary-one'), (b'Pav%C3%A9', b'temporary-two')]:
            # headerregistry normally canonicalizes the continuation parameters.
            start = data.index(b'Content-Disposition: attachment', position)
            end = data.index(b'\r\n', start)
            while data[end + 2:end + 3] in {b' ', b'\t'}:
                end = data.index(b'\r\n', end + 2)
            prefix = (b"Content-Disposition: attachment; filename*0*=utf-8''" + name +
                      b';\r\n filename*1=" final.txt"; filename=' + label + b'.txt')
            data = data[:start] + prefix + data[end:]
            position = start + len(prefix)
    if number == 404:
        data = data.replace(b'Subject: Spare parts transfer',
                            b'Subject: RE: =?utf-8?Q?Num=C3=A9ro?= =?utf-8?Q?17?= ; signed', 1)
    result = specimen(key, data, 'Independent mail transfer', 'EmailMessage and original RFC message fields',
                      facts=facts, absent=excluded)
    return replace(result, status='partial', warning=warning) if warning else result


def zip_holdout(key):
    from next_wave import specimen

    number = int(key[-3:])
    output = BytesIO()
    labels, warning = [], None

    def put(archive, member, text, mode=ZIP_DEFLATED, extra=b''):
        info = ZipInfo(member, (2025, 10, 10, 14, 0, 0))
        info.compress_type, info.extra = mode, extra
        archive.writestr(info, text)
        labels.append(fact(text, source_path=[member]))

    with ZipFile(output, 'w') as archive:
        if number == 397:
            with archive.open('verified/parcel.txt', 'w', force_zip64=True) as file:
                file.write(b'Package number 0071')
            labels += [fact('Package number 0071', source_path=['verified/parcel.txt'])]
            put(archive, 'schedule.txt', 'Scheduled follow-up Monday', ZIP_STORED)
        elif number == 398:
            for ordinal, name in [(31, 'entrées.txt'), (32, 'sorties.txt')]:
                stored = f'member-{ordinal}.txt'
                body = b'\x01' + pack('<I', crc32(stored.encode())) + name.encode()
                put(archive, stored, f'Warehouse ticket 00{ordinal}', extra=pack('<HH', 0x7075, len(body)) + body)
        elif number == 399:
            put(archive, 'Upper/sort-~.txt', 'Entry stamp 047')
            put(archive, 'Lower/sort-È.txt', 'Entry stamp 047')
        elif number == 400:
            put(archive, 'outputs/report.txt', 'LZMA report revision', ZIP_LZMA)
            put(archive, 'billing.txt', 'Signed invoice 096', ZIP_STORED)
        elif number == 401:
            put(archive, 'prior/shipment.txt', 'Previously signed traffic')
            archive.mkdir('handoff/')
            put(archive, 'handoff', 'Final handoff 051')
        elif number == 402:
            from docx import Document

            archive.writestr('pending.xml', '<bad')
            document = Document()
            document.add_paragraph('Independent pallet signature 317')
            encoded = BytesIO()
            document.save(encoded)
            archive.writestr('approval.docx', encoded.getvalue())
            labels += [fact('Independent pallet signature 317', part='body', source_path=['approval.docx'])]
            warning = 'pending.xml'
        elif number == 403:
            put(archive, 'Balcon-é.txt', 'Same signature 008')
            put(archive, 'Balcon-e\u0301.txt', 'Same signature 008')
        else:
            put(archive, 'first.txt', 'First emitted traffic')
            put(archive, 'last.txt', 'Last emitted traffic')
            archive.mkdir('record-tail/')
    data = output.getvalue()
    if number == 399:
        data = data.replace(b'Upper/sort-~.txt', b'Upper/sort-\x90.txt')
        labels[0]['fields']['source_path'] = ['Upper/sort-É.txt']
    elif number == 404:
        eocd = data.rindex(b'PK\x05\x06')
        origin = unpack_from('<I', data, eocd + 16)[0]
        first_end = origin + 46 + sum(unpack_from('<HHH', data, origin + 28))
        next_end = first_end + 46 + sum(unpack_from('<HHH', data, first_end + 28))
        data = data[:origin] + data[first_end:next_end] + data[origin:first_end] + data[next_end:]
        labels.reverse()
    with ZipFile(BytesIO(data)) as inspection:
        if number == 398:
            for item, entry in zip(labels, inspection.infolist()):
                item['fields']['source_path'] = [entry.filename]
        assert inspection.testzip() is None
    result = specimen(key, data, 'Independent shipment release archive', 'Named ZIP records and independently inspected directory', facts=labels)
    return replace(result, status='partial', warning=warning) if warning else result


RECIPES = {f'{fmt}-{number}': recipe for fmt, recipe in [('EML', eml_holdout), ('ZIP', zip_holdout)]
           for number in range(397, 405)}
