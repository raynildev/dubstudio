# DubStudio mimarisi

A0'da çalışan çekirdek bileşenler sistem sorguları ve web istemcisi kaynaklarıdır. FastAPI yolları ve adaptör sözleşmeleri tanımlıdır. A1 yerel dosya, kuyruk, worker ve adım düzeyinde kurtarmayı uygular. Aşağıdaki çok dilli işlem grafiği uzun vadeli tasarımdır.

## A1 uygulama sınırı

FastAPI akışı depolamaya yazar ve FFprobe ile yüklemeyi doğrular. Yalnız yerel CPU sağlayıcısı iş kabul eder. Ayrı Python süreci her seferinde bir işi alır. SQLite erişimi [Repository](../packages/engine/repository.py) içinde kalır. Her kısa işlem için yerel dizin kilidi, BEGIN IMMEDIATE, WAL, synchronous=FULL, foreign_keys ve 5 saniye busy timeout kullanılır. Kilit bağlantının kapanışını da kapsar. Bu, [SQLite WAL sıfırlama hatası](https://www.sqlite.org/wal.html#walreset) nedeniyle eski SQLite paketlerinde ayrı bağlantıların yazma ve checkpoint işlemlerinin çakışmasını önlemeye yönelik ek bir tedbirdir. Başka araçlarla aynı veritabanına yazmayın. Ağ diskleri desteklenmez.

[İşçi](../packages/engine/worker.py) adım girdilerini ve çıktıları SHA-256 ile denetler. Eksik veya bozuk çıktı ilk geçersiz adımdan itibaren yeniden üretilir. Bir adımın yarısında kesilen FFmpeg işlemi baştan başlar. A1 tek kaynak ve ilk ses akışıyla sınırlıdır. Daha sonraki model adaptörleri, çoklu dil bağımlılıkları ve PostgreSQL burada uygulanmadı. [A1 raporu](a1-report.md) gerçek şema ve ölçümleri içerir.

## Kararlar

| Katman | Karar ve gerekçe |
|---|---|
| Arayüz | React ve TypeScript. A0 ekranı sistem kontrolü yapar. Web istemcisi daha sonra aynı sürümlü HTTP sözleşmesiyle masaüstü ve mobil istemcilere örnek olur. Sunucunun GPU'su ile telefonun yetenekleri ayrı raporlanır. |
| Kontrol | Python 3.12 ve FastAPI. API yalnızca doğrulama, durum, düzenleme ve iş komutlarını yönetir. Model başına ayrı işlem ve gerektiğinde ayrı bağımlılık ortamı seçilir. API süreçlerine model yüklemek [RAM kullanımını çoğaltır](https://fastapi.tiangolo.com/deployment/concepts/). |
| Çalıştırma | CPU için CTranslate2 INT8 adayı, modelin özgün uygulaması için PyTorch. [ONNX Runtime](https://onnxruntime.ai/docs/execution-providers/) yalnız dışa aktarımı, dinamik uzunluğu, çıktının eşdeğerliği ve sağlayıcısı doğrulanan ağlarda değerlendirilir. CUDA sürücüsü, runtime ve gerçek operatör testi ayrı kaydedilir. Açıkça CUDA istenen iş sessizce CPU'ya taşınmaz. |
| Medya | Gerektiğinde dış süreç olarak FFprobe ve FFmpeg. Orijinal akışı sakla, her model için ayrı örnekleme türevi üret. Yüz değişmiyorsa uyumlu video akışını yeniden kodlamadan aktar. |
| Durum | Aynı makinede yerel diskte SQLite, WAL ve tek işçi. [WAL aynı anda tek yazıcı kabul eder](https://www.sqlite.org/wal.html). Ağ dosya sisteminde kullanılmaz. Kilit zaman aşımı ve kısa işlemler, çökme dayanıklılığı için synchronous=FULL. Kullanılacak SQLite yamasını kurulumda denetle. |
| Ölçek | Birden fazla işçi makinesi veya ölçülen yazma çekişmesi ortaya çıkarsa PostgreSQL ve [FOR UPDATE SKIP LOCKED](https://www.postgresql.org/docs/current/sql-select.html) ile iş talebi. Kuyruk durumu aynı veritabanında kalır. Redis ve ayrı broker maliyeti A0 için gerekmez. |
| Dağıtım | Yerel sanal ortam temel yol. Sonradan Docker Compose ile API, web, işçi ve isteğe bağlı PostgreSQL profilleri. Sürümlü imaj, özel volume, root olmayan UID, kısıtlı kaynak ve kapalı ağ. CUDA imajı ayrı. A0'da daemon, konteyner veya port oluşturulmaz. |

## Veri akışı ve yeniden başlatma

```mermaid
flowchart TD
  I[Değişmez kaynak] --> P[İnceleme ve ses türevleri]
  P --> S[İsteğe bağlı konuşma / müzik / efekt]
  P --> A[ASR ve dil]
  P --> D[Konuşmacı aralıkları]
  S -. temiz konuşma seçildiyse .-> A
  S -. temiz konuşma seçildiyse .-> D
  A --> F[Kelime hizalama]
  F --> E[Düzenlenebilir kaynak zaman çizelgesi]
  D --> E
  E --> T[Hedef dil ve bağlam bloğu başına çeviri]
  T --> V[İzin denetimi ve segment sentezi]
  V --> R[Süre uyarlama]
  R --> M[Miks]
  S --> M
  R --> L[İsteğe bağlı dudak uyumu]
  M --> X[Kodlama ve doğrulama]
  L --> X
  I --> X
```

- Kaynak ve ara ürünler özel nesne deposunda, veritabanında kimlik, sağlama toplamı, boyut ve sürüm tutulur. Kullanıcı yol veya komut sağlayamaz. Zaman aralıkları tam sayı örnek veya PTS ve rasyonel zaman tabanıyla, başlangıç dahil bitiş hariç tutulur. Değişken kare hızı ve başlangıç ofseti korunur.
- Kaynak aşamaları diller arasında paylaşılır. Uzun sesler sessiz sınırlarda, gerektiğinde örtüşmeli parçalara ayrılır. Sınır sözcüklerini tekilleştir, konuşmacı kümelerini kayıt genelinde uzlaştır, çakışan aralıkları ayrı sakla. Aynı projede anonim konuşmacı etiketi izin kanıtı olamaz.
- Her iş birimi için anahtar, proje kapsamı + aşama + parça/aralık + sıralı girdi özetleri + şema + adaptör/kod ve ağırlık revizyonları + ayarlar, dil ve ilgili izin sürümünden türetilir. Bağlam penceresi, sözlük, ses seçimi, tohum ve hassasiyet çıktıyı etkiliyorsa anahtara girer. Başka kullanıcıyla önbellek paylaşılmaz.
- Önerilen tablolar projects, jobs, units, dependencies, artifacts, timeline_revisions, grants ve events. units içinde unique(project_id, cache_key), state, attempt, next_run, lease_until, lease_token ve output_manifest bulunur. Kullanıcı düzenlemeleri sürümlüdür. Eski işçi yeni düzenlemeyi ezemez.
- İşçi kısa bir BEGIN IMMEDIATE işleminde bağımlılıkları doğrulanmış bekleyen satırı süreli kiralar. Çalışırken kilit tutmaz, kirayı yeniler. Geçici çıktıyı aynı dosya sistemine yazıp doğrular, fsync ve atomik yeniden adlandırmayla değişmez nesneye taşır, dizini senkronize eder. Ardından kira ve izin hâlâ geçerliyse manifest ile başarıyı tek DB işleminde kaydeder. API iptal edebilir. Başarı yalnız bu işlemden sonra görünür.
- Yeniden açılışta süresi dolmuş işler tekrar alınır. Kayıtsız artıklar bekleme süresinden sonra temizlenir. Başarılı ürünün özetini ve erişim iznini denetle. Bozuk veya eksik ürünü ve bağımlılarını geçersiz kıl. Geçici hatalarda sınırlı artan bekleme, geçersiz medya veya izin sorununda kullanıcı müdahalesi gerekir. En az bir kez yürütme ve tek geçerli sonuç hedeflenir.
- Örnek olarak Arapça 42. segmentin çevirisini düzeltmek o segmentin sentezini, süre ayarını, etkilenen miks parçasını ve çıktıyı yeniler. Yalnız değişen bağlama bağımlı komşular tekrar çevrilir. Türkçe hedef, ortak ASR ve konuşmacı ayrımı korunur. Miks kaplaması gereken komşu bloklar da anahtara dahildir.

## Bu makine için başlangıç bütçesi

Ölçüm öncesi koruyucu öneri olarak tek aktif aşama, iki CPU iş parçacığı, batch 1, en çok 3 GiB işçi RSS hedefi ve diğer hizmetler için en az 2 GiB kullanılabilir RAM ile 10 GiB boş disk rezervi seçildi. Bunlar garanti veya kullanıcı kotası değildir. Her iş öncesi kullanılabilir kaynak ve tahmini çıktı yeniden değerlendirilir. Aşırı yükte işi ertele, kullanıcıya nedeni göster. GPU aşamalarını otomatik olarak üçüncü tarafa gönderme.

48 kHz stereo float32 PCM saatte 1.3824 GB yer tutar. Üç stem yaklaşık 4.15 GB/saat, 16 kHz mono PCM16 yaklaşık 115.2 MB/saat ekler. Girdi, dışa aktarım, geçici dosyalar ve ağırlıklar ayrıca sayılır. Parçalı kayıpsız depolama ve gereksiz türevlerin silinmesi uzun işler için önemlidir.
