"""E-posta bildirim endpoint'leri."""

from bson import ObjectId
from flask import Blueprint
from flask import jsonify
from flask import request

from app.core.security import user_auth_required
from app.email_templates import send_weekly_summary_email

email_bp = Blueprint("email", __name__, url_prefix="/api/email")


@email_bp.route("/welcome", methods=["POST"])
@user_auth_required
def welcome():
    """Hosgeldin e-postasi gonder."""
    from app.database import db

    user = db.users.find_one({"_id": ObjectId(request.user_id)})
    if not user:
        return jsonify({"error": "Kullanici bulunamadi"}), 404

    sent = send_weekly_summary_email(user["email"], user.get("name", ""))
    return (
        jsonify(
            {
                "sent": sent,
                "message": (
                    "Hosgeldin e-postasi gonderildi"
                    if sent
                    else "E-posta gonderilemedi"
                ),
            }
        ),
        200,
    )


@email_bp.route("/weekly-summary", methods=["POST"])
@user_auth_required
def weekly_summary():
    """Haftalik ozet e-postasi gonder."""
    from app.database import db

    user = db.users.find_one({"_id": ObjectId(request.user_id)})
    if not user:
        return jsonify({"error": "Kullanici bulunamadi"}), 404

    sent = send_weekly_summary_email(user["email"], user.get("name", ""))
    return (
        jsonify(
            {
                "sent": sent,
                "message": (
                    "Haftalik ozet gonderildi" if sent else "E-posta gonderilemedi"
                ),
            }
        ),
        200,
    )


@email_bp.route("/test", methods=["POST"])
@user_auth_required
def test_email():
    """Test e-postasi gonder."""
    from app.database import db

    user = db.users.find_one({"_id": ObjectId(request.user_id)})
    if not user:
        return jsonify({"error": "Kullanici bulunamadi"}), 404

    sent = send_weekly_summary_email(user["email"], user.get("name", ""))
    return (
        jsonify(
            {
                "sent": sent,
                "message": (
                    "Test e-postasi gonderildi" if sent else "E-posta gonderilemedi"
                ),
            }
        ),
        200,
    )
