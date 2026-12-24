"""SleePO inside Outlook (Sam, 16 Dec 2026: "let's try and do this custom add-in in Outlook and see if that works"; his tenant lets
him upload a custom add-in from a file, while SleePO's own Microsoft sign-in still waits for IT, see outlook_drafts.py).

A task pane in Outlook's reading view: on the email open in Outlook it shows SleePO's reply for that email (the one he is
working on, else the recommended one), lets him change it (Revise / Write new, the Inbox's own writer, replies.start), and
Reply / Reply all opens Outlook's own reply in the email's thread with the text in it (Office.js displayReplyForm). Outlook
sends; SleePO never does. Nothing leaves this Mac: the pane is served by this server and talks only to it.

Outlook loads an add-in's pages over https only, so the server also listens on https://localhost:PORT (127.0.0.1 only) with
a self-signed certificate for localhost made here (`assist.cli outlook-addin setup`), which the user trusts for SSL on
localhost alone in their login keychain (`trust_command`). The listener starts with the server when the certificate exists;
the demo copy never starts it. The pane's files are assist/outlook_pane/; the manifest the user uploads is written by
`manifest()`. The email is found by its Message-ID, which Outlook gives the add-in and SleePO keeps for every message.
Tests: tests/test_outlook_addin.py."""
import json
import os
import subprocess
import tempfile
import threading
import uuid
from pathlib import Path

from . import db

PORT = 8767
ORIGINS = {f"https://{h}:{PORT}" for h in ("localhost", "127.0.0.1")}
WEB = Path(__file__).resolve().parent / "outlook_pane"
FILES = {"taskpane.html", "taskpane.js", "taskpane.css", "commands.html",
         "icon-16.png", "icon-32.png", "icon-64.png", "icon-80.png", "icon-128.png"}
APP_ID = str(uuid.uuid5(uuid.NAMESPACE_URL, "https://sleepo.ai/outlook-addin"))   # one id, so uploading again replaces the add-in
VERSION = "1.0.0.0"


def folder():
    return db.db_path().parent / "outlook-addin"


def cert():
    return folder() / "localhost.pem"


def key():
    return folder() / "localhost-key.pem"


def ready():
    return cert().exists() and key().exists()


def base():
    return f"https://localhost:{PORT}/outlook"


_CONF = """[req]
distinguished_name = dn
prompt = no
x509_extensions = ext
[dn]
CN = localhost
O = SleePO on this Mac
[ext]
basicConstraints = critical, CA:FALSE
keyUsage = critical, digitalSignature, keyEncipherment
extendedKeyUsage = serverAuth
subjectAltName = DNS:localhost, IP:127.0.0.1
"""


def make_cert(force=False):
    """A self-signed certificate for localhost and 127.0.0.1 only (not a certificate authority, so trusting it lets nothing
    else pass as another site), 800 days (macOS refuses longer for TLS). The key never leaves the folder (0600)."""
    if ready() and not force:
        return False
    d = folder()
    d.mkdir(parents=True, exist_ok=True)
    os.chmod(d, 0o700)
    with tempfile.NamedTemporaryFile("w", suffix=".cnf", delete=False) as f:
        f.write(_CONF)
    try:
        subprocess.run(["/usr/bin/openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-sha256", "-days", "800",
                        "-keyout", str(key()), "-out", str(cert()), "-config", f.name],
                       check=True, capture_output=True, timeout=60)
    finally:
        os.unlink(f.name)
    os.chmod(key(), 0o600)
    return True


def trust_command():
    """What the user runs once (macOS asks for their password): trust this certificate for SSL on localhost only."""
    kc = Path.home() / "Library" / "Keychains" / "login.keychain-db"
    return f'security add-trusted-cert -r trustRoot -p ssl -s localhost -k "{kc}" "{cert()}"'


def trusted():
    """True when macOS accepts the certificate for https://localhost (checked the way Outlook's web view will)."""
    if not ready():
        return False
    r = subprocess.run(["/usr/bin/security", "verify-cert", "-c", str(cert()), "-p", "ssl", "-s", "localhost", "-q"],
                       capture_output=True, timeout=20)
    return r.returncode == 0


def manifest():
    """The add-in's manifest (Outlook's XML add-in manifest): a SleePO button on a message being read opens the pane, which
    can stay pinned and follows the selected email. ReadItem is enough to read the open email and open a reply."""
    b = base()
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<OfficeApp xmlns="http://schemas.microsoft.com/office/appforoffice/1.1" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:bt="http://schemas.microsoft.com/office/officeappbasictypes/1.0" xmlns:mailappor="http://schemas.microsoft.com/office/mailappversionoverrides/1.0" xsi:type="MailApp">
  <Id>{APP_ID}</Id>
  <Version>{VERSION}</Version>
  <ProviderName>SleePO</ProviderName>
  <DefaultLocale>en-US</DefaultLocale>
  <DisplayName DefaultValue="SleePO"/>
  <Description DefaultValue="SleePO's reply for the email you are reading, from the SleePO running on this Mac. Opens Outlook's own reply with it; never sends."/>
  <IconUrl DefaultValue="{b}/icon-64.png"/>
  <HighResolutionIconUrl DefaultValue="{b}/icon-128.png"/>
  <SupportUrl DefaultValue="{b}/taskpane.html"/>
  <Hosts>
    <Host Name="Mailbox"/>
  </Hosts>
  <Requirements>
    <Sets>
      <Set Name="Mailbox" MinVersion="1.1"/>
    </Sets>
  </Requirements>
  <FormSettings>
    <Form xsi:type="ItemRead">
      <DesktopSettings>
        <SourceLocation DefaultValue="{b}/taskpane.html"/>
        <RequestedHeight>450</RequestedHeight>
      </DesktopSettings>
    </Form>
  </FormSettings>
  <Permissions>ReadItem</Permissions>
  <Rule xsi:type="RuleCollection" Mode="Or">
    <Rule xsi:type="ItemIs" ItemType="Message" FormType="Read"/>
  </Rule>
  <DisableEntityHighlighting>true</DisableEntityHighlighting>
  <VersionOverrides xmlns="http://schemas.microsoft.com/office/mailappversionoverrides" xsi:type="VersionOverridesV1_0">
    <VersionOverrides xmlns="http://schemas.microsoft.com/office/mailappversionoverrides/1.1" xsi:type="VersionOverridesV1_1">
      <Requirements>
        <bt:Sets DefaultMinVersion="1.5">
          <bt:Set Name="Mailbox"/>
        </bt:Sets>
      </Requirements>
      <Hosts>
        <Host xsi:type="MailHost">
          <DesktopFormFactor>
            <FunctionFile resid="Commands.Url"/>
            <ExtensionPoint xsi:type="MessageReadCommandSurface">
              <OfficeTab id="TabDefault">
                <Group id="sleepoReadGroup">
                  <Label resid="Group.Label"/>
                  <Control xsi:type="Button" id="sleepoOpenPane">
                    <Label resid="Pane.Label"/>
                    <Supertip>
                      <Title resid="Pane.Label"/>
                      <Description resid="Pane.Tooltip"/>
                    </Supertip>
                    <Icon>
                      <bt:Image size="16" resid="Icon.16"/>
                      <bt:Image size="32" resid="Icon.32"/>
                      <bt:Image size="80" resid="Icon.80"/>
                    </Icon>
                    <Action xsi:type="ShowTaskpane">
                      <SourceLocation resid="Pane.Url"/>
                      <SupportsPinning>true</SupportsPinning>
                    </Action>
                  </Control>
                </Group>
              </OfficeTab>
            </ExtensionPoint>
          </DesktopFormFactor>
        </Host>
      </Hosts>
      <Resources>
        <bt:Images>
          <bt:Image id="Icon.16" DefaultValue="{b}/icon-16.png"/>
          <bt:Image id="Icon.32" DefaultValue="{b}/icon-32.png"/>
          <bt:Image id="Icon.80" DefaultValue="{b}/icon-80.png"/>
        </bt:Images>
        <bt:Urls>
          <bt:Url id="Commands.Url" DefaultValue="{b}/commands.html"/>
          <bt:Url id="Pane.Url" DefaultValue="{b}/taskpane.html"/>
        </bt:Urls>
        <bt:ShortStrings>
          <bt:String id="Group.Label" DefaultValue="SleePO"/>
          <bt:String id="Pane.Label" DefaultValue="SleePO"/>
        </bt:ShortStrings>
        <bt:LongStrings>
          <bt:String id="Pane.Tooltip" DefaultValue="SleePO's reply for this email, ready to open as your reply."/>
        </bt:LongStrings>
      </Resources>
    </VersionOverrides>
  </VersionOverrides>
</OfficeApp>
"""


def write_manifest(dest=None):
    p = Path(dest) if dest else Path.home() / "Downloads" / "sleepo-outlook-manifest.xml"
    p.write_text(manifest())
    return p


def _bare(mid):
    return (mid or "").strip().strip("<>").strip().lower()


def lookup(con, mid):
    """The email Outlook has open, by its Message-ID: SleePO's record of it (the Inbox copy before the Sent one), whether it
    waits on the user (replies.inbox, the Inbox's own rule), and the reply to show: the one being worked on, else the
    recommended one. Reads only."""
    bare = _bare(mid)
    if not bare:
        return {"found": False}
    rows = con.execute("SELECT m.item_id, m.folder, m.subject, m.from_name, m.from_address, m.received_at, m.sent_at, m.internet_message_id "
                       "FROM mail_messages m WHERE lower(trim(m.internet_message_id, '<> ')) = ? "
                       "ORDER BY CASE m.folder WHEN 'inbox' THEN 0 ELSE 1 END, m.item_id DESC", (bare,)).fetchall()
    if not rows:
        newest = con.execute("SELECT MAX(received_at) FROM mail_messages WHERE folder='inbox'").fetchone()[0]
        return {"found": False, "newest": newest}
    m = rows[0]
    out = {"found": True, "item_id": m["item_id"], "folder": m["folder"], "subject": m["subject"] or "",
           "from_name": m["from_name"] or m["from_address"] or "", "received_at": m["received_at"] or m["sent_at"],
           "href": f"http://localhost:{db.PORT}/#/inbox?open={m['item_id']}"}
    from . import replies, reply_working
    row = next((r for r in replies.inbox(con, days=30) if r["id"] == m["item_id"]), None)
    out.update({"needs_reply": bool(row and row.get("needs_reply")), "why": (row or {}).get("reply_why") or "",
                "answered": bool(row and row.get("answered")), "response": (row or {}).get("response") or None})
    w = reply_working.get(con, m["item_id"]) if db.has_table(con, "reply_working") else None
    p = replies.predraft_get(con, m["item_id"])
    if w and (w.get("body") or "").strip():
        out["draft"] = {"body": w["body"], "mode": w.get("mode") or "reply", "source": w.get("source") or "edit", "at": w.get("updated_at"),
                        "to": w["recipients"] if w.get("mode") == "forward" else []}
    elif p and p.get("status") == "ok" and (p.get("body") or "").strip():
        try:
            to = [str(x) for x in json.loads(p.get("recipients") or "[]")][:20]
        except ValueError:
            to = []
        out["draft"] = {"body": p["body"], "mode": p.get("mode") or "reply", "source": "recommended", "at": p.get("created_at"),
                        "notes": p.get("notes") or "", "why": p.get("why") or "", "to": to}
    else:
        out["draft"] = None
        out["predraft"] = (p or {}).get("status") or ("waiting" if out["needs_reply"] else None)
    return out


def serve_in_background(app):
    """The https listener for Outlook, beside the usual one, in this process (so it restarts with the server). Its lifespan
    is off: the server's own startup hooks already ran. Not in the demo copy, and not before the certificate exists."""
    if db.DEMO or not ready():
        return None
    import uvicorn
    cfg = uvicorn.Config(app, host="127.0.0.1", port=PORT, ssl_certfile=str(cert()), ssl_keyfile=str(key()),
                         log_level="warning", lifespan="off", access_log=False)
    srv = uvicorn.Server(cfg)
    t = threading.Thread(target=srv.run, name="outlook-addin-https", daemon=True)
    t.start()
    return srv
