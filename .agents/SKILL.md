# my-skill - CLINE Agent Skill

## Açıklama
Tarimplatform projesi üzerinde çalışan CLINE agentları için özelleştirilmiş görevleri tanımlar.

## Kullanım Alanları
- Proje yapısı ve kod base'i hakkında bilgi
- Django/Flask tabanlı backend işlemleri
- Tarım IoT ve cihaz yönetimi operasyonları
- Veri analizi ve raporlama görevleri

## Agent Yapılandırması
```yaml
name: cline-agent
description: CLINE agent profili - tarimplatform projesi için
version: 1.0.0
capabilities:
  - code_analysis
  - debugging
  - refactoring
  - documentation
  - testing
skills:
  - my-skill
tools:
  - file_operations
  - code_search
  - terminal_commands
  - git_operations
```

## Örnek Komutlar
- `my-skill:analyze` - Proje analizi yap
- `my-skill:help` - Skill bilgilerini göster

## Nasıl Çalışır
CLINE agentları CLAUDE.md dosyasından skill referanslarını okur ve ilgili görevlerde otomatik olarak bu skill'leri kullanır.
