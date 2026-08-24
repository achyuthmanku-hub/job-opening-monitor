from email.mime.multipart import MIMEMultipart

from src.notifier import _html_body, email_href, send_email


def test_encodes_workday_double_hyphens_so_mail_clients_keep_the_full_path():
    url = (
        "https://geico.wd1.myworkdayjobs.com/External/job/Richardson-TX/"
        "Senior-Software-Engineer---Underwriting-Engineering--Hybrid-_R0065369"
    )
    href = email_href(url)
    assert "--" not in href
    assert "%2D%2D%2D" in href
    assert href.startswith("https://geico.wd1.myworkdayjobs.com/External/job/")


def test_html_body_puts_the_encoded_url_in_href(make_job):
    url = "https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite/job/US-CA/Engineer--GPU_JR1"
    job = make_job("Engineer (GPU)", company="NVIDIA", url=url, source="workday:nvidia/NVIDIAExternalCareerSite")
    html = _html_body([job])
    assert 'href="https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite/job/US-CA/Engineer%2D%2DGPU_JR1"' in html
    assert "--" not in html


def test_email_href_inserts_missing_workday_site_slug():
    href = email_href(
        "https://caci.wd1.myworkdayjobs.com/job/Austin-TX-US/Engineer_1",
        "workday:caci/External",
    )
    assert href == "https://caci.wd1.myworkdayjobs.com/External/job/Austin-TX-US/Engineer_1"


def test_send_email_uses_html_alternative(make_job, monkeypatch):
    sent = {}

    class FakeSMTP:
        def __init__(self, host, port):
            sent["host"] = host
            sent["port"] = port

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self):
            sent["tls"] = True

        def login(self, user, password):
            sent["user"] = user

        def send_message(self, msg):
            sent["msg"] = msg

    monkeypatch.setattr("src.notifier.smtplib.SMTP", FakeSMTP)

    send_email(
        [make_job(url="https://example.com/a--b")],
        {
            "host": "smtp.example.com",
            "port": 587,
            "user": "alerts@example.com",
            "password": "secret",
            "notify_email": "me@example.com",
        },
    )

    msg = sent["msg"]
    assert isinstance(msg, MIMEMultipart)
    assert msg.get_content_subtype() == "alternative"
    html = next(
        part.get_payload(decode=True).decode("utf-8")
        for part in msg.walk()
        if part.get_content_type() == "text/html"
    )
    plain = next(
        part.get_payload(decode=True).decode("utf-8")
        for part in msg.walk()
        if part.get_content_type() == "text/plain"
    )
    assert "a%2D%2Db" in html
    assert "a%2D%2Db" in plain
