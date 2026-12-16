from datetime import datetime
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from app import create_app
from delivery import send_notification
from notification import Attachment, MAX_FILE_SIZE, Notification
from settings import MailSettings, Settings, TelegramSettings


class FormTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.log = Path(directory.name) / "notifications.jsonl"
        with patch.dict("os.environ", {"NOTIFICATIONS_CONFIG": ""}):
            app = create_app(self.log)
        app.testing = True
        self.client = app.test_client()
        self.client.get("/")
        with self.client.session_transaction() as session:
            self.data = {
                "channel": "email",
                "recipient": "student@example.test",
                "subject": "Изменение расписания",
                "message": "Занятие начнётся в 19:00.",
                "form_token": session["form_token"],
            }

    def test_demo_records_result_without_contacting_mail(self):
        with patch("delivery.smtplib.SMTP") as smtp:
            response = self.client.post("/", data=self.data, follow_redirects=True)
        smtp.assert_not_called()
        self.assertIn("Проверено", response.get_data(as_text=True))
        self.client.get("/")
        rows = [json.loads(line) for line in self.log.read_text().splitlines()]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["recipient"], self.data["recipient"])
        self.assertEqual(rows[0]["channel"], "email")
        self.assertEqual(rows[0]["status"], "demo")
        self.assertIsNotNone(datetime.fromisoformat(rows[0]["time"]).utcoffset())
        self.assertNotIn(self.data["message"], self.log.read_text())

    def test_invalid_email_keeps_message_and_does_not_send(self):
        response = self.client.post("/", data=self.data | {"recipient": "bad-address"})
        self.assertEqual(response.status_code, 400)
        self.assertIn(self.data["message"], response.get_data(as_text=True))
        self.assertFalse(self.log.exists())

    def test_telegram_does_not_require_subject(self):
        data = self.data | {"channel": "telegram", "recipient": "-1001234567890", "subject": ""}
        response = self.client.post("/", data=data)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(json.loads(self.log.read_text())["channel"], "telegram")

    def test_file_larger_than_limit_is_rejected(self):
        upload = (io.BytesIO(b"x" * (MAX_FILE_SIZE + 1)), "file.txt")
        response = self.client.post("/", data=self.data | {"attachment": upload})
        self.addCleanup(response.request.environ["wsgi.input"].close)
        self.assertEqual(response.status_code, 400)
        self.assertIn("8 МБ", response.get_data(as_text=True))
        self.assertFalse(self.log.exists())

    def test_post_without_form_token_does_not_send(self):
        data = self.data | {"form_token": "wrong"}
        self.assertEqual(self.client.post("/", data=data).status_code, 400)
        self.assertFalse(self.log.exists())


class DeliveryTests(unittest.TestCase):
    def test_mail_uses_starttls_and_attaches_file(self):
        note = Notification("email", "student@example.test", "Пробное письмо", "Текст",
                            Attachment("Расписание.txt", b"19:00"))
        smtp = MailSettings(host="smtp.example.test", sender="club@example.test")
        with patch("delivery.smtplib.SMTP") as constructor:
            client = constructor.return_value
            client.send_message.return_value = {}
            result = send_notification(note, Settings(mode="live", smtp=smtp))

        self.assertEqual(result.status, "sent")
        client.starttls.assert_called_once()
        message = client.send_message.call_args.args[0]
        self.assertEqual(message["Subject"], note.subject)
        file = next(message.iter_attachments())
        self.assertEqual(file.get_filename(), note.attachment.name)
        self.assertEqual(file.get_payload(decode=True), note.attachment.content)

    def test_telegram_uses_correct_methods_and_passes_through_errors(self):
        telegram = TelegramSettings(token="123:test_token")
        settings = Settings(mode="live", telegram=telegram)
        note = Notification("telegram", "-1001234567890", "", "Текст")
        with patch("delivery.requests.post") as post:
            post.return_value.status_code = 200
            post.return_value.json.return_value = {"ok": True}
            self.assertEqual(send_notification(note, settings).status, "sent")
            self.assertTrue(post.call_args.args[0].endswith("/sendMessage"))
            self.assertEqual(post.call_args.kwargs["data"]["text"], note.message)
            self.assertIsNone(post.call_args.kwargs["files"])

            with_file = Notification("telegram", note.recipient, "", note.message,
                                     Attachment("test.txt", b"content"))
            post.return_value.status_code = 403
            post.return_value.json.return_value = {"ok": False}
            result = send_notification(with_file, settings)
            self.assertEqual(result.status, "error")
            self.assertTrue(post.call_args.args[0].endswith("/sendDocument"))
            self.assertEqual(post.call_args.kwargs["data"]["caption"], note.message)
            self.assertEqual(post.call_args.kwargs["files"]["document"][:2], ("test.txt", b"content"))
