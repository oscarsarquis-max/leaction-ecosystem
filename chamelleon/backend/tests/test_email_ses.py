"""Região e remetente do SES vêm das variáveis. O log não leva o código de acesso."""

from __future__ import annotations

import io
import os
import threading
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from app.infrastructure import email_service as ses

_ENV_KEYS = (
    "AWS_SES_REGION",
    "AWS_DEFAULT_REGION",
    "AWS_REGION",
    "CHAMELLEON_EMAIL_FROM",
    "EMAIL_SENDER",
    "MAIL_USERNAME",
    "FLASK_DEBUG",
)


class SesConfigTests(unittest.TestCase):
    def setUp(self):
        self._saved = {key: os.environ.get(key) for key in _ENV_KEYS}
        for key in _ENV_KEYS:
            os.environ.pop(key, None)
        ses.logger.handlers.clear()
        ses.logger.propagate = True

    def tearDown(self):
        for key, value in self._saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        ses.logger.handlers.clear()
        ses.logger.propagate = True
        for thread in threading.enumerate():
            if thread.name.startswith("ses-"):
                thread.join(timeout=2)

    def test_region_and_sender_come_from_env(self):
        os.environ["AWS_REGION"] = "us-east-1"
        os.environ["AWS_SES_REGION"] = "us-east-2"
        os.environ["EMAIL_SENDER"] = "remetente-antigo@chamelleon.com.br"
        os.environ["CHAMELLEON_EMAIL_FROM"] = "noreply@chamelleon.com.br"
        captured: dict = {}

        class FakeClient:
            def send_email(self, **kwargs):
                captured["send"] = kwargs
                return {"MessageId": "mid-teste"}

        with patch("boto3.client", return_value=FakeClient()) as client:
            with self.assertLogs("app.infrastructure.email_service", level="INFO") as logs:
                ok = ses.send_access_code_email_ses(
                    "pessoa@example.com",
                    "LA-SECRET",
                    access_url_base="https://chamelleon.com.br",
                )

        self.assertTrue(ok)
        self.assertEqual(client.call_args.kwargs["region_name"], "us-east-2")
        self.assertEqual(captured["send"]["Source"], "noreply@chamelleon.com.br")
        self.assertIn("LA-SECRET", captured["send"]["Message"]["Body"]["Text"]["Data"])
        text = "\n".join(logs.output)
        self.assertNotIn("LA-SECRET", text)
        self.assertIn("região=us-east-2", text)
        self.assertIn("remetente=noreply@chamelleon.com.br", text)
        self.assertIn("Resultado=aceito", text)
        self.assertIn("MessageId=mid-teste", text)

    def test_dispatch_log_omits_the_access_code(self):
        os.environ["AWS_SES_REGION"] = "us-east-2"
        os.environ["CHAMELLEON_EMAIL_FROM"] = "remetente-antigo@chamelleon.com.br"
        os.environ["FLASK_DEBUG"] = "0"
        with patch.object(ses, "send_access_code_email_ses", return_value=True):
            with self.assertLogs("app.infrastructure.email_service", level="INFO") as logs:
                ses.dispatch_access_code_email("pessoa@example.com", "LA-SECRET")
        text = "\n".join(logs.output)
        self.assertNotIn("LA-SECRET", text)
        self.assertIn("região=us-east-2", text)
        self.assertIn("remetente=remetente-antigo@chamelleon.com.br", text)

    def test_debug_failure_does_not_print_the_access_code(self):
        os.environ["FLASK_DEBUG"] = "1"
        os.environ["AWS_SES_REGION"] = "us-east-2"
        buffer = io.StringIO()
        with patch.object(ses, "send_access_code_email_ses", return_value=False):
            with redirect_stdout(buffer):
                with self.assertLogs("app.infrastructure.email_service", level="INFO"):
                    ses.dispatch_access_code_email("pessoa@example.com", "LA-SECRET")
                for thread in threading.enumerate():
                    if thread.name.startswith("ses-"):
                        thread.join(timeout=2)
        self.assertNotIn("LA-SECRET", buffer.getvalue())

    def test_default_sender_is_the_chamelleon_address(self):
        self.assertEqual(ses._resolve_email_sender(), "noreply@chamelleon.com.br")

    def test_legacy_email_sender_is_used_when_the_new_var_is_empty(self):
        os.environ["EMAIL_SENDER"] = "remetente-antigo@chamelleon.com.br"
        self.assertEqual(ses._resolve_email_sender(), "remetente-antigo@chamelleon.com.br")

    def test_ses_region_wins_over_the_machine_region(self):
        os.environ["AWS_REGION"] = "us-east-1"
        os.environ["AWS_SES_REGION"] = "us-east-2"
        self.assertEqual(ses._resolve_ses_region(), "us-east-2")
