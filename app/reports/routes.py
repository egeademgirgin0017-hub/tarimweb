"""PDF Rapor indirme route'lari."""
from flask import Blueprint, send_file, request
from app.core.security import user_auth_required
from app.reports import generate_weekly_report, generate_monthly_report

reports_bp = Blueprint("reports", __name__, url_prefix="/api/reports")


@reports_bp.route("/weekly", methods=["GET"])
@user_auth_required
def weekly_report():
    """Haftalik PDF rapor indir."""
    buffer = generate_weekly_report(request.user_id)
    return send_file(
        buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name="toprak_haftalik_rapor.pdf",
    )


@reports_bp.route("/monthly", methods=["GET"])
@user_auth_required
def monthly_report():
    """Aylik PDF rapor indir."""
    buffer = generate_monthly_report(request.user_id)
    return send_file(
        buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name="toprak_aylik_rapor.pdf",
    )
