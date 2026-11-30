"""POST /api/feedbacks tipo=ajuda → 201 (mock DB)."""

from __future__ import annotations

import os
import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("CRM_TRACKING_SECRET", "nina-test-secret")

from flask import Flask

from feedback_routes import feedback_bp


def main() -> None:
    app = Flask(__name__)
    app.secret_key = "t"
    app.register_blueprint(feedback_bp)

    mock_row = {
        "id": 42,
        "user_email": "oscar@oscarsarquis.com.br",
        "tipo": "ajuda",
        "status": "pendente",
        "created_at": datetime(2026, 11, 30, 12, 0, 0),
    }
    cur = MagicMock()
    cur.__enter__ = MagicMock(return_value=cur)
    cur.__exit__ = MagicMock(return_value=False)
    cur.fetchone.return_value = mock_row
    conn = MagicMock()
    conn.__enter__ = MagicMock(return_value=conn)
    conn.__exit__ = MagicMock(return_value=False)
    conn.cursor.return_value = cur

    with patch("feedback_routes.get_conn", return_value=conn), patch(
        "feedback_routes._ensure_table"
    ):
        client = app.test_client()
        with client.session_transaction() as sess:
            sess["user"] = {
                "id_clie": 17,
                "mail_clie": "oscar@oscarsarquis.com.br",
            }
        res = client.post(
            "/api/feedbacks",
            json={"tipo": "ajuda", "mensagem": "Preciso de ajuda no smoke 160"},
        )
        assert res.status_code == 201, res.get_data(as_text=True)
        body = res.get_json()
        assert body.get("success") is True
        assert body["feedback"]["tipo"] == "ajuda"

        res_bad = client.post(
            "/api/feedbacks",
            json={"tipo": "xyz", "mensagem": "x"},
        )
        assert res_bad.status_code == 400

    print("test_feedback_ajuda_post.py ok")


if __name__ == "__main__":
    main()
