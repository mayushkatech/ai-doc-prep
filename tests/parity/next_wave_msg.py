"""Native Outlook/MAPI body, recipient and attachment ownership cases."""

from dataclasses import replace

from fieldwork_track import fact
from fixtures import PairedCase
from office_track_msg import message


def native(key, group, probe, marker="Approved manifest 47", *, alternate=False):
    from next_wave import specimen

    subject = "Regional dispatch"
    body = marker
    options = {}
    first = [fact(marker)]
    outside, absent = [], []
    warning = ""
    if group == 1:
        options["extra"] = {0x0037001e: "Older ANSI subject",0x1000001e: "Older ANSI body"}
        absent = ["Older ANSI subject","Older ANSI body"]
    elif group == 2:
        options["attachments"] = [("stage.txt",b"Approved ordinary file")]
        options["embedded"] = [("other.msg","Public nested subject","Signed embedded message")]
        outside = [fact("Approved ordinary file",source_path=["stage.txt"]),
                   fact("Signed embedded message",source_path=["other.msg"])]
    elif group == 3:
        body = marker + "\r\n\r\nSecond published paragraph"
        options["attachments"] = [("panel.txt",b"Published panel label",{0x370b0003:12 if alternate else 3})]
        first.append(fact("Second published paragraph"))
        outside = [fact("Published panel label",source_path=["panel.txt"])]
    elif group == 4:
        body = ""
        options["html"] = f"<html><body><table><tr><th>Stage</th><th>Status</th></tr><tr><td>{marker}</td><td>Closed</td></tr></table></body></html>"
        options["extra"] = {0x10090102:b""}
        first = [fact(rows=[["Stage","Status"],[marker,"Closed"]])]
    elif group == 5:
        options["headers"] = "Subject: Previously filed draft\r\nFrom: earlier@example.invalid\r\n"
        absent = ["Previously filed draft"]
    elif group == 6:
        recipients = [("First agent","assistant@example.invalid"),("Middle clerk","clerk@example.invalid"),("Final unit","desk@example.invalid")]
        if probe == 2:
            recipients[2] = ("Middle clerk","last@example.invalid")
        options["recipients"] = recipients
        options["recipient_positions"] = [0,1,7] if alternate else [0,4,11]
        value = "; ".join(f"{name} <{address}>" for name,address in recipients)
        first.insert(0,fact("Recipients: " + value,headers={"To":value}))
    elif group == 7:
        subject = "Re: Regional dispatch"
        options["embedded"] = [("depot.msg","Re: Inner regional dispatch","Current nested approval")]
        outside = [fact("Re: Inner regional dispatch",headers={"Subject":"Re: Inner regional dispatch"},source_path=["depot.msg"]),
                   fact("Current nested approval",source_path=["depot.msg"])]
    elif group == 8:
        name = "Annexe Étage"
        options["attachments"] = [("old.txt",b"Land parcel approval",{0x3707001f:None,0x3704001f:None,0x3001001f:name})]
        outside = [fact("Land parcel approval",source_path=[name])]
    elif group == 9:
        body = marker + ("\n\n" if alternate else "\r\n\r\n") + "Next approved step"
        options["html"] = f"<p>{marker}</p><p>Next approved step</p>"
        first.append(fact("Next approved step"))
    elif group == 10:
        options["attachments"] = [("updated.txt",b"2024-06-21 17:30")]
        options["embedded"] = [("route.msg","2024-06-21 17:30","Published dispatch note")]
        outside = [fact("2024-06-21 17:30",source_path=["updated.txt"]),
                   fact("2024-06-21 17:30",source_path=["route.msg"],headers={"Subject":"2024-06-21 17:30"})]
    elif group == 11:
        options["attachments"] = [("missing.msg",b"",{0x37050003:5,0x37010102:None}),
                                  ("tail.txt",b"Ordinary readable attachment")]
        outside = [fact("Ordinary readable attachment",source_path=["tail.txt"])]
        warning = "missing.msg"
    if probe in {1,6} and group != 4:
        lead = "Near report 41" if probe==1 else "L" * 4134
        body = lead + "\r\n\r\n" + body
        if group == 9:
            options["html"] = f"<p>{lead}</p>" + options["html"]
        first.insert(1 if group==6 else 0,fact(lead))
    if probe in {2,4,5,7}:
        appendix = f"Independently signed appendix {probe}"
        options["attachments"] = [*options.get("attachments",[]),("signed.txt",appendix.encode())]
        # Native Outlook attachments appear before embedded message storages.
        pos = next((i for i,f in enumerate(outside) if f["fields"].get("source_path",[""])[0].endswith(".msg")),len(outside))
        outside.insert(pos,fact(appendix,source_path=["signed.txt"]))
    data = message(subject,body,alternate=alternate,verify=True,**options)
    case = specimen(key,data,f"Native MSG source feature group {group+1}",
                    "Independently verified MAPI property and compound storage writer",
                    facts=[fact(subject,headers={"Subject":subject}),*first,*outside], absent=absent,
                    shared=[marker] if not warning else ())
    return replace(case,status="partial",warning=warning) if warning else case


def build(key):
    group,probe=divmod(int(key[-3:])-205,8)
    if group>=13:
        from next_wave_workflows import execute

        return execute(key,probe,lambda marker:native(key,group-12,0,marker),
                       "Approved manifest 47","Approved manifest 58")
    first=native(key,group,probe)
    if probe==3:
        return PairedCase(key,{"original":first,"alternate":native(key,group,probe,alternate=True)})
    return first


RECIPES={f"MSG-{n}":build for n in [*range(213,301),*range(309,397)]}
