"""
Advanced Analytics - Time-series aggregation ve custom reports
"""
from datetime import datetime, timedelta
from typing import Optional
from bson import ObjectId
from app.database import db


class AnalyticsService:
    """Gelişmiş analitik servisi"""
    
    @staticmethod
    def get_user_activity(user_id: str, days: int = 30) -> dict:
        """Kullanıcı aktivite özeti"""
        start_date = datetime.now() - timedelta(days=days)
        
        pipeline = [
            {
                '$match': {
                    'user_id': ObjectId(user_id),
                    'timestamp': {'$gte': start_date}
                }
            },
            {
                '$group': {
                    '_id': {
                        'date': {'$dateToString': {'format': '%Y-%m-%d', 'date': '$timestamp'}},
                        'action': '$action'
                    },
                    'count': {'$sum': 1}
                }
            },
            {'$sort': {'_id.date': 1}}
        ]
        
        results = list(db.audit_logs.aggregate(pipeline))
        
        # Günlük toplam
        daily_totals = {}
        for r in results:
            date = r['_id']['date']
            daily_totals[date] = daily_totals.get(date, 0) + r['count']
        
        return {
            'period': f'{days} days',
            'total_actions': sum(daily_totals.values()),
            'daily_average': sum(daily_totals.values()) / days if days > 0 else 0,
            'daily_breakdown': daily_totals,
            'top_actions': AnalyticsService._get_top_actions(user_id, days, limit=10)
        }
    
    @staticmethod
    def _get_top_actions(user_id: str, days: int, limit: int = 10) -> list:
        """En çok yapılan aksiyonlar"""
        start_date = datetime.now() - timedelta(days=days)
        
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
                    'count': {'$sum': 1}
                }
            },
            {'$sort': {'count': -1}},
            {'$limit': limit}
        ]
        
        return list(db.audit_logs.aggregate(pipeline))
    
    @staticmethod
    def get_farm_analytics(farm_id: str, metric: str = 'all') -> dict:
        """Çiftlik analitikleri"""
        farm = db.farms.find_one({'_id': ObjectId(farm_id)})
        if not farm:
            return {'error': 'Farm not found'}
        
        analytics = {
            'farm_id': farm_id,
            'farm_name': farm.get('name', 'Unknown'),
            'period': '30 days'
        }
        
        # Sensör verileri özeti
        if metric in ('all', 'sensors'):
            analytics['sensors'] = AnalyticsService._get_sensor_summary(farm_id)
        
        # Sulama istatistikleri
        if metric in ('all', 'irrigation'):
            analytics['irrigation'] = AnalyticsService._get_irrigation_stats(farm_id)
        
        # Verim analizi
        if metric in ('all', 'yield'):
            analytics['yield'] = AnalyticsService._get_yield_analysis(farm_id)
        
        return analytics
    
    @staticmethod
    def _get_sensor_summary(farm_id: str) -> dict:
        """Sensör verileri özeti"""
        pipeline = [
            {'$match': {'farm_id': ObjectId(farm_id)}},
            {
                '$group': {
                    '_id': '$sensor_type',
                    'avg_value': {'$avg': '$value'},
                    'min_value': {'$min': '$value'},
                    'max_value': {'$max': '$value'},
                    'count': {'$sum': 1}
                }
            }
        ]
        
        results = list(db.sensor_data.aggregate(pipeline))
        return {r['_id']: r for r in results}
    
    @staticmethod
    def _get_irrigation_stats(farm_id: str) -> dict:
        """Sulama istatistikleri"""
        start_date = datetime.now() - timedelta(days=30)
        
        pipeline = [
            {
                '$match': {
                    'farm_id': ObjectId(farm_id),
                    'timestamp': {'$gte': start_date}
                }
            },
            {
                '$group': {
                    '_id': None,
                    'total_water': {'$sum': '$water_amount'},
                    'total_duration': {'$sum': '$duration'},
                    'session_count': {'$sum': 1},
                    'avg_water_per_session': {'$avg': '$water_amount'}
                }
            }
        ]
        
        results = list(db.irrigation_logs.aggregate(pipeline))
        return results[0] if results else {}
    
    @staticmethod
    def _get_yield_analysis(farm_id: str) -> dict:
        """Verim analizi"""
        pipeline = [
            {'$match': {'farm_id': ObjectId(farm_id)}},
            {
                '$group': {
                    '_id': '$crop_type',
                    'total_yield': {'$sum': '$yield_amount'},
                    'avg_yield_per_hectare': {'$avg': '$yield_per_hectare'},
                    'harvest_count': {'$sum': 1}
                }
            }
        ]
        
        results = list(db.harvests.aggregate(pipeline))
        return {r['_id']: r for r in results}
    
    @staticmethod
    def get_time_series_data(
        collection: str,
        field: str,
        start_date: datetime,
        end_date: datetime,
        interval: str = 'day',
        filters: Optional[dict] = None
    ) -> list:
        """Time-series veri toplama"""
        date_format = {
            'hour': '%Y-%m-%d-%H',
            'day': '%Y-%m-%d',
            'week': '%Y-%W',
            'month': '%Y-%m'
        }.get(interval, '%Y-%m-%d')
        
        match_stage = {
            'timestamp': {
                '$gte': start_date,
                '$lte': end_date
            }
        }
        
        if filters:
            match_stage.update(filters)
        
        pipeline = [
            {'$match': match_stage},
            {
                '$group': {
                    '_id': {'$dateToString': {'format': date_format, 'date': '$timestamp'}},
                    'value': {'$avg': f'${field}'},
                    'count': {'$sum': 1}
                }
            },
            {'$sort': {'_id': 1}}
        ]
        
        return list(db[collection].aggregate(pipeline))
    
    @staticmethod
    def generate_report(user_id: str, report_type: str = 'summary') -> dict:
        """Özel rapor oluştur"""
        user = db.users.find_one({'_id': ObjectId(user_id)})
        if not user:
            return {'error': 'User not found'}
        
        farms = list(db.farms.find({'owner_id': ObjectId(user_id)}))
        
        report = {
            'user_id': user_id,
            'user_name': user.get('name', 'Unknown'),
            'report_type': report_type,
            'generated_at': datetime.now().isoformat(),
            'farm_count': len(farms),
            'farms': []
        }
        
        for farm in farms:
            farm_report = {
                'farm_id': str(farm['_id']),
                'farm_name': farm.get('name', 'Unknown'),
                'analytics': AnalyticsService.get_farm_analytics(str(farm['_id']))
            }
            report['farms'].append(farm_report)
        
        return report
