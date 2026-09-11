"""
Excel Export Servisi
====================
Excel dosyası oluşturma.
"""

from flask import Blueprint, jsonify, request, make_response
from app.core.security import user_auth_required
from app.database import db
from datetime import datetime, timedelta
from bson import ObjectId
import io

excel_export_bp = Blueprint("excel_export", __name__, url_prefix="/api/excel-export")


@excel_export_bp.route("/sensor-data", methods=["GET"])
@user_auth_required
def export_sensor_data():
    """Sensör verilerini Excel olarak dışa aktar."""
    try:
        device_id = request.args.get("device_id")
        days = min(int(request.args.get("days", 30)), 365)
        since = datetime.utcnow() - timedelta(days=days)
        
        query = {"timestamp": {"$gte": since}}
        if device_id:
            query["device_id"] = device_id
        else:
            # Kullanıcının tüm cihazları
            user_devices = [d["device_id"] for d in db.devices.find({"user_id": request.user_id})]
            query["device_id"] = {"$in": user_devices}
        
        readings = list(db.sensor_readings.find(query).sort("timestamp", -1))
        
        # CSV oluştur (Excel uyumlu)
        csv_lines = ["Tarih,Toprak Nem (%),Sıcaklık (°C),Nem (%),Işık,Pil (%)"]
        for r in readings:
            ts = r.get("timestamp", "")
            if isinstance(ts, datetime):
                ts = ts.strftime("%Y-%m-%d %H:%M:%S")
            csv_lines.append(f"{ts},{r.get('soil_moisture','')},{r.get('temperature','')},{r.get('humidity','')},{r.get('light','')},{r.get('battery','')}")
        
        csv_content = "\n".join(csv_lines)
        
        response = make_response(csv_content)
        response.headers["Content-Type"] = "text/csv; charset=utf-8"
        response.headers["Content-Disposition"] = f"attachment; filename=sensor_data_{datetime.utcnow().strftime('%Y%m%d')}.csv"
        
        return response
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@excel_export_bp.route("/farm-report", methods=["GET"])
@user_auth_required
def export_farm_report():
    """Çiftlik raporunu Excel olarak dışa aktar."""
    try:
        farm_id = request.args.get("farm_id")
        if not farm_id:
            return jsonify({"error": "farm_id gerekli"}), 400
        
        farm = db.farms.find_one({"_id": ObjectId(farm_id)})
        if not farm:
            return jsonify({"error": "Çiftlik bulunamadı"}), 404
        
        # Çiftlik verileri
        fields = list(db.fields.find({"farm_id": farm_id}))
        devices = list(db.devices.find({"farm_id": farm_id}))
        crops = list(db.crops.find({"farm_id": farm_id}))
        
        # CSV oluştur
        csv_lines = ["Çiftlik Raporu"]
        csv_lines.append(f"Çiftlik Adı,{farm.get('name', 'Bilinmeyen')}")
        csv_lines.append(f"Rapor Tarihi,{datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')}")
        csv_lines.append("")
        csv_lines.append["Tarlalar"]
        csv_lines.append["Ad,Alan (ha),Toprak Tipi"]
        for f in fields:
            csv_lines.append(f"{f.get('name','')},{f.get('area_hectares','')},{f.get('soil_type','')}")
        
        csv_lines.append("")
        csv_lines.append["Cihazlar"]
        csv_lines.append["Ad,Tip,Durum"]
        for d in devices:
            csv_lines.append(f"{d.get('device_name','')},{d.get('device_type','')},{d.get('status','')}")
        
        csv_lines.append("")
        csv_lines.append["Mahsuller"]
        csv_lines.append["Ad,Çeşit,Durum"]
        for c in crops:
            csv_lines.append(f"{c.get('name','')},{c.get('variety','')},{c.get('status','')}")
        
        csv_content = "\n".join(csv_lines)
        
        response = make_response(csv_content)
        response.headers["Content-Type"] = "text/csv; charset=utf-8"
        response.headers["Content-Disposition"] = f"attachment; filename=farm_report_{datetime.utcnow().strftime('%Y%m%d')}.csv"
        
        return response
    except Exception as e:
        return jsonify({"error": str(e)}), 500
