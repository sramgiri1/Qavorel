import unittest
import tempfile
from os import environ
from pathlib import Path
from unittest.mock import patch

from projects.alphahunter.automation.automation_config import load_config
from projects.alphahunter.automation.emailer import Emailer


class EmailerDryRunTests(unittest.TestCase):
    def test_emailer_dry_run_does_not_send_email(self):
        config = load_config()
        config["email"]["dry_run"] = True
        with patch("smtplib.SMTP") as smtp:
            result = Emailer(config).send_email("Subject", "Body", dry_run=True)
        self.assertTrue(result["success"])
        self.assertTrue(result["dry_run"])
        self.assertFalse(result["sent"])
        smtp.assert_not_called()

    def test_emailer_supports_html_alternative_in_dry_run(self):
        config = load_config()
        config["email"]["dry_run"] = True
        result = Emailer(config).send_email("Subject", "Text body", dry_run=True, html_body="<p>HTML body</p>", plain_text="Text body")
        self.assertTrue(result["success"])
        self.assertTrue(result["html_sent"])
        self.assertTrue(result["plain_text_fallback_included"])

    def test_emailer_records_inline_images_in_dry_run(self):
        config = load_config()
        config["email"]["dry_run"] = True
        with tempfile.TemporaryDirectory() as tempdir:
            image = Path(tempdir) / "qavorel_icon.png"
            image.write_bytes(b"\x89PNG\r\n\x1a\n")
            result = Emailer(config).send_email(
                "Subject",
                "Text body",
                dry_run=True,
                html_body='<img src="cid:qavorel-icon-mark" alt="Qavorel">',
                plain_text="Text body",
                inline_images=[{"source_path": str(image), "content_id": "qavorel-icon-mark", "filename": image.name}],
            )
        self.assertTrue(result["success"])
        self.assertEqual([str(image)], result["inline_images"])

    def test_emailer_records_attachments_in_dry_run(self):
        config = load_config()
        config["email"]["dry_run"] = True
        with tempfile.TemporaryDirectory() as tempdir:
            attachment = Path(tempdir) / "AlphaHunter_SP500_Top5_Research_Setups_2026-06-01.md"
            attachment.write_text("# Top 5\n", encoding="utf-8")
            result = Emailer(config).send_email("Subject", "Body", [attachment], dry_run=True)
        self.assertTrue(result["success"])
        self.assertEqual([str(attachment)], result["attached_attachments"])

    def test_emailer_skips_oversized_attachments(self):
        config = load_config()
        config["email"]["dry_run"] = False
        config["email"]["max_attachment_bytes"] = 4
        env = {
            config["email"]["recipient_env"]: "to@example.com",
            config["email"]["sender_env"]: "from@example.com",
            config["email"]["smtp_host_env"]: "smtp.example.com",
            config["email"]["smtp_port_env"]: "587",
            config["email"]["smtp_username_env"]: "from@example.com",
            config["email"]["smtp_password_env"]: "app-password",
        }
        with tempfile.TemporaryDirectory() as tempdir:
            oversized = Path(tempdir) / "large.json"
            oversized.write_text("too-large", encoding="utf-8")
            with patch.dict(environ, env, clear=False), patch("smtplib.SMTP") as smtp:
                result = Emailer(config).send_email("Subject", "Body", [oversized])
        self.assertTrue(result["success"])
        self.assertTrue(result["sent"])
        self.assertEqual([str(oversized)], result["skipped_attachments"])
        self.assertIn("skipped oversized attachment", result["warnings"][0])
        smtp.assert_called_once()

    def test_emailer_adds_inline_cid_image_to_mime_message(self):
        config = load_config()
        config["email"]["dry_run"] = False
        env = {
            config["email"]["recipient_env"]: "to@example.com",
            config["email"]["sender_env"]: "from@example.com",
            config["email"]["smtp_host_env"]: "smtp.example.com",
            config["email"]["smtp_port_env"]: "587",
            config["email"]["smtp_username_env"]: "from@example.com",
            config["email"]["smtp_password_env"]: "app-password",
        }
        with tempfile.TemporaryDirectory() as tempdir:
            image = Path(tempdir) / "qavorel_icon.png"
            image.write_bytes(b"\x89PNG\r\n\x1a\n")
            with patch.dict(environ, env, clear=False), patch("smtplib.SMTP") as smtp:
                result = Emailer(config).send_email(
                    "Subject",
                    "Text body",
                    html_body='<img src="cid:qavorel-icon-mark" alt="Qavorel">',
                    plain_text="Text body",
                    inline_images=[{"source_path": str(image), "content_id": "qavorel-icon-mark", "filename": image.name}],
                )
                sent_message = smtp.return_value.__enter__.return_value.send_message.call_args.args[0]
        self.assertTrue(result["success"])
        self.assertEqual("multipart/mixed", sent_message.get_content_type())
        related = sent_message.get_payload(0)
        self.assertEqual("multipart/related", related.get_content_type())
        alternative = related.get_payload(0)
        self.assertEqual("multipart/alternative", alternative.get_content_type())
        self.assertEqual("text/plain", alternative.get_payload(0).get_content_type())
        self.assertEqual("text/html", alternative.get_payload(1).get_content_type())
        self.assertEqual("text/html", sent_message.get_body(preferencelist=("html", "plain")).get_content_type())
        self.assertIn("qavorel-icon-mark", sent_message.as_string())
        self.assertIn("Content-Disposition: inline", sent_message.as_string())

    def test_emailer_sends_html_reports_as_download_attachments(self):
        config = load_config()
        config["email"]["dry_run"] = False
        env = {
            config["email"]["recipient_env"]: "to@example.com",
            config["email"]["sender_env"]: "from@example.com",
            config["email"]["smtp_host_env"]: "smtp.example.com",
            config["email"]["smtp_port_env"]: "587",
            config["email"]["smtp_username_env"]: "from@example.com",
            config["email"]["smtp_password_env"]: "app-password",
        }
        with tempfile.TemporaryDirectory() as tempdir:
            attachment = Path(tempdir) / "Qavorel_Report_2026-06-02.html"
            attachment.write_text("<html><body>report</body></html>", encoding="utf-8")
            with patch.dict(environ, env, clear=False), patch("smtplib.SMTP") as smtp:
                result = Emailer(config).send_email(
                    "Subject",
                    "Text body",
                    [attachment],
                    html_body="<html><body>Email body</body></html>",
                    plain_text="Text body",
                )
                sent_message = smtp.return_value.__enter__.return_value.send_message.call_args.args[0]
        self.assertTrue(result["success"])
        html_body_parts = [
            part
            for part in sent_message.walk()
            if part.get_content_type() == "text/html" and part.get_content_disposition() != "attachment"
        ]
        html_attachments = [
            part
            for part in sent_message.walk()
            if part.get_filename() == "Qavorel_Report_2026-06-02.html"
        ]
        self.assertEqual(1, len(html_body_parts))
        self.assertEqual(1, len(html_attachments))
        self.assertEqual("text/html", html_attachments[0].get_content_type())
        self.assertEqual("attachment", html_attachments[0].get_content_disposition())
        self.assertEqual("base64", html_attachments[0].get("Content-Transfer-Encoding"))
        self.assertTrue(str(html_attachments[0].get_filename()).endswith(".html"))

    def test_emailer_sends_pdf_reports_as_pdf_attachments(self):
        config = load_config()
        config["email"]["dry_run"] = False
        env = {
            config["email"]["recipient_env"]: "to@example.com",
            config["email"]["sender_env"]: "from@example.com",
            config["email"]["smtp_host_env"]: "smtp.example.com",
            config["email"]["smtp_port_env"]: "587",
            config["email"]["smtp_username_env"]: "from@example.com",
            config["email"]["smtp_password_env"]: "app-password",
        }
        with tempfile.TemporaryDirectory() as tempdir:
            attachment = Path(tempdir) / "Qavorel_Report_2026-06-02.pdf"
            attachment.write_bytes(b"%PDF-1.4\n%%EOF\n")
            with patch.dict(environ, env, clear=False), patch("smtplib.SMTP") as smtp:
                result = Emailer(config).send_email("Subject", "Text body", [attachment])
                sent_message = smtp.return_value.__enter__.return_value.send_message.call_args.args[0]
        self.assertTrue(result["success"])
        pdf_attachments = [part for part in sent_message.walk() if part.get_filename() == attachment.name]
        self.assertEqual(1, len(pdf_attachments))
        self.assertEqual("application/pdf", pdf_attachments[0].get_content_type())
        self.assertEqual("attachment", pdf_attachments[0].get_content_disposition())


if __name__ == "__main__":
    unittest.main()
