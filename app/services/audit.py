"""
Audit Logging - Kullanıcı aktivite takibi
"""
from datetime import datetime
from typing import Optional
from functools import wraps
from flask import request, g
from bson import ObjectId
from app.database import db


class AuditLogger:
    """Denetim kayıtları servisi"""
    
    @staticmethod
    def log(
        action: str,
        user_id: Optional[str] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        details: Optional[dict] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ):
        """Denetim kaydı oluştur"""
        log_entry = {
            'timestamp': datetime.now(),
            'action': action,
            'user_id': ObjectId(user_id) if user_id else None,
            'resource_type': resource_type,
            'resource_id': resource_id,
            'details': details or {},
            'ip_address': ip_address or request.remote_addr,
            'user_agent': user_agent or request.headers.get('User-Agent', ''),
            'endpoint': request.endpoint,
            'method': request.method,
            'url': request.url,
            'status_code': getattr(g, 'response_status_code', None)
        }
        
        # Async olarak kaydet (performans için)
        try:
            db.audit_logs.insert_one(log_entry)
        except Exception as e:
            # Log kaydı başarısız olursa uygulama çalışmaya devam etmeli
            print(f"Audit log error: {e}")
    
    @staticmethod
    def get_user_logs(
        user_id: str,
        limit: int = 50,
        offset: int = 0,
        action: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> list:
        """Kullanıcı denetim kayıtlarını getir"""
        query = {'user_id': ObjectId(user_id)}
        
        if action:
            query['action'] = action
        
        if start_date or end_date:
            query['timestamp'] = {}
            if start_date:
                query['timestamp']['$gte'] = start_date
            if end_date:
                query['timestamp']['$lte'] = end_date
        
        logs = list(
            db.audit_logs
            .find(query)
            .sort('timestamp', -1)
            .skip(offset)
            .limit(limit)
        )
        
        # ObjectId'leri string'e çevir
        for log in logs:
            log['_id'] = str(log['_id'])
            if log.get('user_id'):
                log['user_id'] = str(log['user_id'])
        
        return logs
    
    @staticmethod
    def get_resource_logs(
        resource_type: str,
        resource_id: str,
        limit: int = 50
    ) -> list:
        """Kaynak denetim kayıtlarını getir"""
        query = {
            'resource_type': resource_type,
            'resource_id': resource_id
        }
        
        return list(
            db.audit_logs
            .find(query)
            .sort('timestamp', -1)
            .limit(limit)
        )
    
    @staticmethod
    def get_activity_summary(user_id: str, days: int = 30) -> dict:
        """Kullanıcı aktivite özeti"""
        start_date = datetime.now() - __import__('datetime').timedelta(days=days)
        
        pipeline = [
            {
                '$match': {
                    'user_id': ObjectId(user_id),
                    'timestamp': {'$gte': start_date}
                }
            },
            {
                '$group': {
                    '_id': '$action',
                    'count': {'$sum': 1},
                    'last_occurrence': {'$max': '$timestamp'}
                }
            },
            {'$sort': {'count': -1}}
        ]
        
        results = list(db.audit_logs.aggregate(pipeline))
        
        return {
            'period': f'{days} days',
            'total_actions': sum(r['count'] for r in results),
            'actions': results
        }


def audit_log(action: str, resource_type: str = None, resource_id: str = None):
    """Denetim kaydı decorator'ı"""
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            # Kullanıcı ID'sini al
            user_id = None
            if hasattr(g, 'current_user') and g.current_user:
                user_id = str(g.current_user.get('_id'))
            
            # Kaynak ID'sini al
            res_id = resource_id or kwargs.get('id') or kwargs.get(f'{resource_type}_id')
            
            # Kaydet
            AuditLogger.log(
                action=action,
                user_id=user_id,
                resource_type=resource_type,
                resource_id=str(res_id) if res_id else None,
                details={'kwargs': {k: str(v) for k, v in kwargs.items()}}
            )
            
            return f(*args, **kwargs)
        return wrapped
    return decorator


# Otomatik audit log için helper fonksiyonlar
def log_login(user_id: str):
    """Giriş kaydı"""
    AuditLogger.log(
        action='user_login',
        user_id=user_id,
        details={'ip': request.remote_addr}
    )


def log_logout(user_id: str):
    """Çıkış kaydı"""
    AuditLogger.log(
        action='user_logout',
        user_id=user_id
    )


def log_create(resource_type: str, resource_id: str, user_id: str = None, details: dict = None):
    """Oluşturma kaydı"""
    AuditLogger.log(
        action=f'{resource_type}_created',
        user_id=user_id,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details
    )


def log_update(resource_type: str, resource_id: str, user_id: str = None, details: dict = None):
    """Güncelleme kaydı"""
    AuditLogger.log(
        action=f'{resource_type}_updated',
        user_id=user_id,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details
    )


def log_delete(resource_type: str, resource_id: str, user_id: str = None):
    """Silme kaydı"""
    AuditLogger.log(
        action=f'{resource_type}_deleted',
        user_id=user_id,
        resource_type=resource_type,
        resource_id=resource_id
    )


def log_api_call(endpoint: str, user_id: str = None, details: dict = None):
    """API çağrısı kaydı"""
    AuditLogger.log(
        action='api_call',
        user_id=user_id,
        details={
            'endpoint': endpoint,
            **(details or {})
        }
    )
