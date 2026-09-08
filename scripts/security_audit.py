#!/usr/bin/env python3
"""
TOPRAK - Security Audit Script
Güvenlik açıklarını tarar ve raporlar.
Kullanım: python scripts/security_audit.py
"""
import os
import sys
import re
from pathlib import Path


class SecurityAuditor:
    """Güvenlik denetim aracı."""
    
    def __init__(self, project_root="."):
        self.project_root = Path(project_root)
        self.issues = []
        self.warnings = []
        self.passed = []
    
    def run_all_checks(self):
        """Tüm güvenlik kontrollerini çalıştır."""
        print("=" * 60)
        print("TOPRAK - Security Audit")
        print("=" * 60)
        
        self.check_env_variables()
        self.check_hardcoded_secrets()
        self.check_dependencies()
        self.check_docker_security()
        self.check_flask_config()
        self.check_cors_config()
        self.check_rate_limiting()
        
        self.print_report()
    
    def check_env_variables(self):
        """Çevre değişkenlerini kontrol et."""
        print("\n[1/7] Çevre değişkenleri kontrol ediliyor...")
        
        required_vars = [
            "SECRET_KEY",
            "MONGO_URI",
            "REDIS_URL",
            "RATELIMIT_STORAGE_URI",
        ]
        
        env_file = self.project_root / ".env"
        if not env_file.exists():
            self.warnings.append(".env dosyası bulunamadı")
        
        for var in required_vars:
            if not os.getenv(var):
                self.warnings.append(f"{var} ortam değişkeni ayarlanmamış")
            else:
                self.passed.append(f"{var} ayarlanmış")
    
    def check_hardcoded_secrets(self):
        """Hardcoded secret'ları kontrol et."""
        print("[2/7] Hardcoded secret'lar kontrol ediliyor...")
        
        secret_patterns = [
            r'password\s*=\s*["\'][^"\']+["\']',
            r'secret\s*=\s*["\'][^"\']+["\']',
            r'api_key\s*=\s*["\'][^"\']+["\']',
            r'token\s*=\s*["\'][^"\']+["\']',
        ]
        
        python_files = list(self.project_root.rglob("*.py"))
        
        for file in python_files:
            if ".venv" in str(file) or "__pycache__" in str(file):
                continue
            
            try:
                content = file.read_text(encoding="utf-8")
                for pattern in secret_patterns:
                    matches = re.findall(pattern, content, re.IGNORECASE)
                    for match in matches:
                        if "os.getenv" not in match and "config" not in match.lower():
                            self.issues.append(
                                f"Potansiyel hardcoded secret: {file}:{match}"
                            )
            except Exception:
                pass
        
        if not any("Potansiyel hardcoded secret" in i for i in self.issues):
            self.passed.append("Hardcoded secret bulunamadı")
    
    def check_dependencies(self):
        """Bağımlılıkları kontrol et."""
        print("[3/7] Bağımlılıklar kontrol ediliyor...")
        
        requirements = self.project_root / "requirements.txt"
        if requirements.exists():
            content = requirements.read_text()
            
            # Kontrol: flask-limiter var mı?
            if "flask-limiter" not in content:
                self.issues.append("flask-limiter yüklü değil (rate limiting için gerekli)")
            else:
                self.passed.append("flask-limiter yüklü")
            
            # Kontrol: redis var mı?
            if "redis" not in content:
                self.warnings.append("redis paketi yüklü değil (cache için önerilir)")
            else:
                self.passed.append("redis yüklü")
            
            # Kontrol: psutil var mı?
            if "psutil" not in content:
                self.warnings.append("psutil yüklü değil (monitoring için önerilir)")
            else:
                self.passed.append("psutil yüklü")
    
    def check_docker_security(self):
        """Docker güvenliğini kontrol et."""
        print("[4/7] Docker güvenliği kontrol ediliyor...")
        
        dockerfile = self.project_root / "docker" / "Dockerfile.prod"
        if dockerfile.exists():
            content = dockerfile.read_text()
            
            if "USER" in content:
                self.passed.append("Dockerfile'da non-root kullanıcı tanımlı")
            else:
                self.warnings.append("Dockerfile'da non-root kullanıcı tanımlanmamış")
            
            if "HEALTHCHECK" in content:
                self.passed.append("Dockerfile'da HEALTHCHECK tanımlı")
            else:
                self.warnings.append("Dockerfile'da HEALTHCHECK tanımlanmamış")
        else:
            self.warnings.append("Dockerfile.prod bulunamadı")
    
    def check_flask_config(self):
        """Flask yapılandırmasını kontrol et."""
        print("[5/7] Flask yapılandırması kontrol ediliyor...")
        
        config_file = self.project_root / "app" / "core" / "config.py"
        if config_file.exists():
            content = config_file.read_text()
            
            if "TRUST_PROXY" in content:
                self.passed.append("TRUST_PROXY ayarı mevcut")
            else:
                self.issues.append("TRUST_PROXY ayarı eksik")
            
            if "SESSION_COOKIE_SECURE" in content:
                self.passed.append("SESSION_COOKIE_SECURE ayarı mevcut")
            else:
                self.warnings.append("SESSION_COOKIE_SECURE ayarı eksik")
            
            if "CSRFProtect" in content:
                self.passed.append("CSRF koruması aktif")
            else:
                self.issues.append("CSRF koruması eksik")
    
    def check_cors_config(self):
        """CORS yapılandırmasını kontrol et."""
        print("[6/7] CORS yapılandırması kontrol ediliyor...")
        
        init_file = self.project_root / "app" / "__init__.py"
        if init_file.exists():
            content = init_file.read_text()
            
            if "CORS" in content:
                self.passed.append("CORS yapılandırması mevcut")
            else:
                self.warnings.append("CORS yapılandırması eksik")
    
    def check_rate_limiting(self):
        """Rate limiting yapılandırmasını kontrol et."""
        print("[7/7] Rate limiting kontrol ediliyor...")
        
        init_file = self.project_root / "app" / "__init__.py"
        if init_file.exists():
            content = init_file.read_text()
            
            if "limiter" in content:
                self.passed.append("Rate limiting aktif")
            else:
                self.issues.append("Rate limiting aktif değil")
        
        nginx_conf = self.project_root / "docker" / "nginx.conf"
        if nginx_conf.exists():
            content = nginx_conf.read_text()
            
            if "limit_req" in content:
                self.passed.append("Nginx rate limiting aktif")
            else:
                self.warnings.append("Nginx rate limiting aktif değil")
    
    def print_report(self):
        """Raporu yazdır."""
        print("\n" + "=" * 60)
        print("SONUÇLAR")
        print("=" * 60)
        
        print(f"\n✅ Geçen kontroller: {len(self.passed)}")
        for p in self.passed:
            print(f"  ✓ {p}")
        
        print(f"\n⚠️  Uyarılar: {len(self.warnings)}")
        for w in self.warnings:
            print(f"  ⚠ {w}")
        
        print(f"\n❌ Sorunlar: {len(self.issues)}")
        for i in self.issues:
            print(f"  ✗ {i}")
        
        print("\n" + "=" * 60)
        if self.issues:
            print("DÜZELTILMESİ GEREKEN SORUNLAR VAR!")
            sys.exit(1)
        elif self.warnings:
            print("UYARELAR MEVCUT - İNCELENMELİ")
            sys.exit(0)
        else:
            print("TÜM KONTROLLER GEÇTİ!")
            sys.exit(0)


if __name__ == "__main__":
    project_root = sys.argv[1] if len(sys.argv) > 1 else "."
    auditor = SecurityAuditor(project_root)
    auditor.run_all_checks()
