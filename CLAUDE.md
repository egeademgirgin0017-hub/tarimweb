# TarimPlatform - CLINE Agent Kuralları

Bu proje üzerinde çalışan CLINE agentları için yönergeler ve skill tanımları.

## Proje Yapısı

Bu, tarimplatform projesidir - IoT tabanlı bir tarım yönetim platformudur.

## CLINE Agent Skill'leri

Agentlar şu skill'leri otomatik olarak kullanmalıdır:

### my-skill
- **Yol**: `.agents/SKILL.md`
- **Amaç**: Tarimplatform projesi üzerinde özelleştirilmiş görevleri yürütmek
- **Komutlar**:
  - `my-skill:analyze` - Proje analizi yap
  - `my-skill:help` - Skill bilgilerini göster

## Skill Otomasyonu

Agentlar `.agents/SKILL.md` dosyasını otomatik okur ve ilgili görevlerde bu skill'leri kullanır.

CLINE agentları, görevleri yürütürken ilgili skill'leri otomatik olarak aktif etmelidir.
Örneğin, backend analizi yapılıyorsa `my-skill:analyze` komutu otomatik olarak kullanılmalıdır.
